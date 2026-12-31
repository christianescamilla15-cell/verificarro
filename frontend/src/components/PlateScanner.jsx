import { useEffect, useRef, useState } from 'react'
import {
  X, Camera, Image as ImageIcon, ScanLine, AlertTriangle, RefreshCcw, CheckCircle2,
} from 'lucide-react'
import { api } from '../lib/api.js'
import { prepararFoto } from '../lib/foto.js'
import { leerQrDeFactura } from '../lib/leerQr.js'
import { faltaDelNiv, limpiar, placaValida } from '../lib/niv.js'
import { pesos } from '../lib/pesos.js'
import { useModalA11y } from '../hooks/useModalA11y.js'
import { analyzeFrame, extractLuma } from '../lib/frameAnalyzer.js'
import Spinner from './Spinner.jsx'

/**
 * Pide la placa (o el NIV) o la factura: escrita, con la cámara o con una foto guardada.
 *
 * - `modo="placa"`: lo primero es escribirla; no sale a la red. Con foto la lee la IA.
 * - `modo="factura"`: la cámara busca el código QR, que se lee en el teléfono.
 *
 * En los dos modos se reconoce lo que aparezca: la placa o el NIV salen por `onResult({plate, vin})` y la factura por
 * `onFactura(datos)`.
 *
 * ### Auto-capture inteligente (TIER 1 — heurísticas client-side)
 *
 * Reemplaza el viejo countdown ciego de 2s por un watcher que analiza
 * frames del stream a 10fps con `frameAnalyzer.js` (sharpness +
 * brightness + edge density + stability). Cuando el frame cumple las
 * 4 heurísticas durante 3 frames consecutivos → captura automática.
 *
 * Si nunca se cumplen las heurísticas en `AUTO_CAPTURE_FALLBACK_MS`,
 * dispara captura forzada igual (no quedamos esperando para siempre).
 *
 * El UX feedback (hint) se muestra en tiempo real para que el usuario
 * sepa qué corregir ("Necesita más luz", "Mantén firme", etc.).
 */
const AUTO_CAPTURE_RETRY_DELAY_MS = 2500    // entre reintentos a Claude
const AUTO_CAPTURE_MAX_ATTEMPTS = 3         // ~3 × $0.006 = $0.018 USD máximo
const AUTO_CAPTURE_FALLBACK_MS = 8000       // si heurísticas nunca pasan, capturar igual
const AUTO_CAPTURE_READY_FRAMES = 3         // frames "ready" consecutivos antes de disparar
const FRAME_POLL_INTERVAL_MS = 100          // 10fps de análisis
const ANALYZE_W = 320                       // downscale para perf/batería
const ANALYZE_H = 240

const QR_POLL_MS = 250

const PISTA = { placa: 'Acerca la placa al recuadro', factura: 'Apunta al código QR' }

const seRevisaEnElSat = (f) => Boolean(f?.folio_fiscal_uuid && f.rfc_emisor && f.rfc_receptor && f.total)

export default function PlateScanner({ modo = 'placa', onResult, onFactura, onClose }) {
  const esFactura = modo === 'factura'
  const videoRef = useRef(null)
  const canvasRef = useRef(null)
  const fileInputRef = useRef(null)
  const streamRef = useRef(null)
  const autoCaptureCancelRef = useRef(false)
  const modalRef = useRef(null)
  // Watcher state — analyze loop persistente
  const watcherTimerRef = useRef(null)
  const analyzeCanvasRef = useRef(null)
  const prevLumaRef = useRef(null)
  const readyStreakRef = useRef(0)
  const watcherStartedAtRef = useRef(0)
  const inFlightRef = useRef(false)
  const precheckInFlightRef = useRef(false)
  const qrTimerRef = useRef(null)
  const qrCanvasRef = useRef(null)
  // Recolecta el { status, message } de cada intento fallido para
  // mostrarle al user el detail tecnico cuando se agotan los 3 intentos.
  const attemptErrorsRef = useRef([])
  // MOD-028: ESC + focus trap + restore focus.
  useModalA11y(modalRef, onClose)
  const [stage, setStage] = useState('mode')
  // mode | camera | scanning | invoice_detected | error
  const [error, setError] = useState(null)
  const [detalle, setDetalle] = useState('') // para diagnosticar; la persona sólo ve `error`
  const [cameraError, setCameraError] = useState(null)
  const [escrito, setEscrito] = useState('')
  const [conNiv, setConNiv] = useState(false)
  const [captureAttempt, setCaptureAttempt] = useState(0)
  // Auto-capture inteligente — hint que se muestra al usuario sobre
  // qué falta para que el frame esté listo (luz, foco, posición, etc.)
  const [autoHint, setAutoHint] = useState(PISTA[modo])
  const [autoReady, setAutoReady] = useState(false)
  // Smart scanner: cuando detecta factura, almacenamos los datos
  // extraídos y mostramos un panel especial pidiendo placa/VIN.
  const [invoiceData, setInvoiceData] = useState(null)
  const archivoFacturaRef = useRef(null)

  // La factura ya leída viaja con la placa o el NIV: así llega al reporte y se revisa en el SAT.
  const conFactura = (cuerpo) => (invoiceData ? { ...cuerpo, invoice_extra: invoiceData } : cuerpo)

  function stopStream() {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop())
      streamRef.current = null
    }
    clearTimeout(qrTimerRef.current)
    qrTimerRef.current = null
    stopWatcher()
  }

  function stopWatcher() {
    if (watcherTimerRef.current) {
      clearInterval(watcherTimerRef.current)
      watcherTimerRef.current = null
    }
    prevLumaRef.current = null
    readyStreakRef.current = 0
    precheckInFlightRef.current = false
  }

  useEffect(() => {
    return () => {
      autoCaptureCancelRef.current = true
      stopStream()
    }
  }, [])

  async function openCamera() {
    setStage('camera')
    setError(null)
    autoCaptureCancelRef.current = false
    setCaptureAttempt(0)
    setAutoHint(PISTA[modo])
    setAutoReady(false)
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } },
        audio: false,
      })
      streamRef.current = stream
      if (videoRef.current) {
        videoRef.current.srcObject = stream
      }
      // Arrancar el watcher de heurísticas en lugar del countdown ciego
      startAutoCaptureWatcher()
      buscarQr()
    } catch (err) {
      setCameraError(err.message || 'No pudimos acceder a la cámara')
      setStage('mode')
    }
  }

  /**
   * Watcher de auto-captura inteligente (TIER 1).
   *
   * Cada FRAME_POLL_INTERVAL_MS:
   *   1. Downscale del frame del video a ANALYZE_W × ANALYZE_H
   *   2. Convierte a luma BT.601
   *   3. analyzeFrame() devuelve {ready, hint}
   *   4. Si ready 3 frames seguidos → trigger captura full-res a Claude
   *
   * Fallback: si en AUTO_CAPTURE_FALLBACK_MS las heurísticas nunca
   * dispararon, capturamos igual (no nos quedamos esperando para siempre).
   * Esto preserva el peor caso del flow viejo (~8s vs 2s del countdown).
   */
  function startAutoCaptureWatcher() {
    stopWatcher()
    watcherStartedAtRef.current = Date.now()
    if (!analyzeCanvasRef.current) {
      analyzeCanvasRef.current = document.createElement('canvas')
      analyzeCanvasRef.current.width = ANALYZE_W
      analyzeCanvasRef.current.height = ANALYZE_H
    }
    watcherTimerRef.current = setInterval(tickWatcher, FRAME_POLL_INTERVAL_MS)
  }

  /** Mientras la cámara está abierta busca el QR de la factura; si aparece, gana sobre todo lo demás. */
  async function buscarQr() {
    const video = videoRef.current
    if (!streamRef.current || autoCaptureCancelRef.current) return
    if (video?.videoWidth) {
      const lienzo = qrCanvasRef.current ??= document.createElement('canvas')
      lienzo.width = video.videoWidth
      lienzo.height = video.videoHeight
      lienzo.getContext('2d', { willReadFrequently: true }).drawImage(video, 0, 0)
      const texto = await leerQrDeFactura(lienzo)
      if (!streamRef.current || autoCaptureCancelRef.current) return
      if (texto) {
        autoCaptureCancelRef.current = true // la captura de placa que esté en camino ya no cuenta
        const foto = lienzo.toDataURL('image/jpeg', 0.9).split(',')[1]
        stopStream()
        await mandarFoto({ image_base64: foto, media_type: 'image/jpeg', invoice_qr: texto })
        return
      }
    }
    qrTimerRef.current = setTimeout(buscarQr, QR_POLL_MS)
  }

  function tickWatcher() {
    if (
      autoCaptureCancelRef.current
      || inFlightRef.current
      || precheckInFlightRef.current
    ) return
    const video = videoRef.current
    const canvas = analyzeCanvasRef.current
    if (!video || !canvas || video.readyState < 2) return

    const ctx = canvas.getContext('2d', { willReadFrequently: true })
    ctx.drawImage(video, 0, 0, ANALYZE_W, ANALYZE_H)
    let imageData
    try {
      imageData = ctx.getImageData(0, 0, ANALYZE_W, ANALYZE_H)
    } catch {
      // Algunos browsers throw SecurityError si el video no es CORS-safe.
      // En ese caso desactivamos el watcher y caemos al fallback inmediato.
      stopWatcher()
      triggerCapture()
      return
    }
    const luma = extractLuma(imageData.data, ANALYZE_W, ANALYZE_H)
    const result = analyzeFrame(prevLumaRef.current, luma, ANALYZE_W, ANALYZE_H)
    prevLumaRef.current = luma

    setAutoHint(result.hint)
    setAutoReady(result.ready)

    if (result.ready) {
      readyStreakRef.current += 1
      if (readyStreakRef.current >= AUTO_CAPTURE_READY_FRAMES) {
        // TIER 3: precheck con Haiku ANTES de gastar Sonnet. Si Haiku
        // dice none/unclear, el watcher sigue mirando.
        runPrecheck()
        return
      }
    } else {
      readyStreakRef.current = 0
    }

    // Fallback de seguridad — captura forzada si el watcher se atascó
    const elapsed = Date.now() - watcherStartedAtRef.current
    if (elapsed > AUTO_CAPTURE_FALLBACK_MS) {
      setAutoHint('Capturando (sin verificación previa)')
      triggerCapture()
    }
  }

  /**
   * Precheck barato con Haiku 4.5 antes de gastar Sonnet (TIER 3).
   *
   * Solo se llama cuando las heurísticas TIER 1 detectan READY_FRAMES
   * consecutivos. Manda el frame downscaleado (ya está en analyzeCanvas
   * 320×240) al endpoint /api/scan/precheck. Costo ~$0.0003 vs $0.005
   * del smart_scan completo.
   *
   * Si Haiku confirma plate/vin/invoice → triggerCapture() con full-res.
   * Si dice none/unclear → reset streak, watcher sigue mirando.
   * Si la API falla → fallback a triggerCapture (no bloqueamos al user).
   */
  async function runPrecheck() {
    if (precheckInFlightRef.current || autoCaptureCancelRef.current) return
    precheckInFlightRef.current = true
    setAutoHint('Verificando documento…')

    const canvas = analyzeCanvasRef.current
    if (!canvas) {
      precheckInFlightRef.current = false
      triggerCapture()
      return
    }
    const dataUrl = canvas.toDataURL('image/jpeg', 0.7)
    const base64 = dataUrl.split(',')[1]

    const res = await api.post('/api/scan/precheck', {
      image_base64: base64,
      media_type: 'image/jpeg',
    })

    precheckInFlightRef.current = false
    if (autoCaptureCancelRef.current) return

    // API falló (red, rate limit, 5xx) → no penalizamos al user, capturamos.
    if (!res.ok) {
      triggerCapture()
      return
    }

    const detectedType = res.data?.type
    if (detectedType === 'plate' || detectedType === 'vin' || detectedType === 'invoice') {
      triggerCapture()
      return
    }

    // Falso positivo del TIER 1 — reset streak y sigue mirando.
    readyStreakRef.current = 0
    setAutoReady(false)
    if (detectedType === 'none') {
      setAutoHint(PISTA[modo])
    } else {
      setAutoHint('Acerca el documento al centro')
    }
  }

  async function triggerCapture() {
    if (inFlightRef.current || autoCaptureCancelRef.current) return
    inFlightRef.current = true
    stopWatcher()
    await runRetryLoop()
    inFlightRef.current = false
  }

  /**
   * Loop de reintentos a Claude. Si la captura falla (low confidence),
   * espera AUTO_CAPTURE_RETRY_DELAY_MS y reinicia el watcher para la
   * siguiente oportunidad. Máximo MAX_ATTEMPTS llamadas a la API.
   *
   * Recolecta el error de cada intento en `attemptErrorsRef` para
   * mostrarle al user qué falló específicamente cuando se agotan los
   * 3 intentos. Sin esta visibilidad solo veía "no pudimos leer" sin
   * pista de si era OCR, red, rate limit, o validación.
   */
  async function runRetryLoop() {
    attemptErrorsRef.current = []
    for (let attempt = 1; attempt <= AUTO_CAPTURE_MAX_ATTEMPTS; attempt++) {
      if (autoCaptureCancelRef.current) return
      setCaptureAttempt(attempt)

      const success = await tryAutoCapture()
      if (success) return

      if (attempt < AUTO_CAPTURE_MAX_ATTEMPTS && !autoCaptureCancelRef.current) {
        setAutoHint('Reintentando — reposiciona el documento')
        await sleep(AUTO_CAPTURE_RETRY_DELAY_MS)
        // Reanudar watcher para siguiente captura
        if (!autoCaptureCancelRef.current) startAutoCaptureWatcher()
      }
    }

    if (!autoCaptureCancelRef.current) {
      setDetalle(attemptErrorsRef.current.map((e, i) => `Intento ${i + 1}: ${e.status || 'red'} — ${e.message}`).join(' | '))
      setError(esFactura
        ? 'No encontramos el código QR. Acércate hasta que llene la mitad de la pantalla y evita reflejos.'
        : 'No pudimos leerla. Acércate hasta que la placa llene el recuadro, sin reflejos, o escríbela.')
      setStage('error')
      stopStream()
    }
  }

  async function tryAutoCapture() {
    const video = videoRef.current
    const canvas = canvasRef.current
    if (!video || !canvas) {
      attemptErrorsRef.current.push({
        status: 'frontend',
        message: 'video o canvas no disponible',
      })
      return false
    }

    // La cámara va a 1920 para leer el QR; a la IA le bastan 1280 y así la foto viaja rápido con datos móviles.
    const escala = Math.min(1, 1280 / (video.videoWidth || 1280))
    canvas.width = Math.round((video.videoWidth || 1280) * escala)
    canvas.height = Math.round((video.videoHeight || 720) * escala)
    canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height)
    // 0.92 (no 0.85): a Claude Vision le importan los pixels de los caracteres
    // de la placa. JPEG agresivo come las orillas de letras pequeñas → OCR mal.
    // ~30% más bytes, ~40% mejor hit rate empíricamente.
    const dataUrl = canvas.toDataURL('image/jpeg', 0.92)
    const base64 = dataUrl.split(',')[1]
    const sizeKb = Math.round(base64.length * 3 / 4 / 1024)

    const res = await api.post('/api/scan/plate', conFactura({
      image_base64: base64,
      media_type: 'image/jpeg',
    }))

    if (autoCaptureCancelRef.current) return false

    if (res.ok) {
      // Smart scanner detectó factura — flujo especial: mostrar datos
      // extraídos y pedir al usuario escanear placa/VIN para completar.
      if (res.data.detected_type === 'invoice' && !res.data.report_id) {
        autoCaptureCancelRef.current = true
        stopStream()
        setInvoiceData(res.data.invoice_extra || {})
        setStage('invoice_detected')
        return true
      }
      // Plate o VIN normal → preview
      stopStream()
      autoCaptureCancelRef.current = true
      onResult(res.data)
      return true
    }
    // Falló — recolectar el detail real para reportar al user al final
    attemptErrorsRef.current.push({
      status: res.status || 0,
      message: (res.error || 'sin detail').slice(0, 180) + ` (img ${sizeKb}KB)`,
    })
    return false
  }

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms))
  }

  function handleOverlayClick() {
    autoCaptureCancelRef.current = true
    stopStream()
    onClose()
  }

  async function handleFileUpload(e) {
    const file = e.target.files?.[0]
    if (!file) return
    setError(null)
    e.target.value = '' // para poder elegir otra vez la misma foto
    setStage('scanning')
    await mandarFoto(await prepararFoto(file))
  }

  async function mandarFoto(cuerpo) {
    setStage('scanning')
    const res = await api.post('/api/scan/plate', conFactura(cuerpo))
    if (!res.ok) {
      const sizeKb = Math.round(cuerpo.image_base64.length * 3 / 4 / 1024)
      setDetalle(`[HTTP ${res.status || 'red'}] img ${sizeKb}KB, ${cuerpo.media_type}`)
      setError(res.error || 'No pudimos leer la foto. Intenta otra vez.')
      setStage('error')
      return
    }
    // Smart scanner detectó factura
    if (res.data.detected_type === 'invoice' && !res.data.report_id) {
      setInvoiceData(res.data.invoice_extra || {})
      setStage('invoice_detected')
      return
    }
    onResult(res.data)
  }

  function submitManual(e) {
    e.preventDefault()
    const valor = limpiar(escrito)
    const falta = conNiv ? faltaDelNiv(valor)
      : placaValida(valor) ? null : 'La placa lleva de 5 a 7 letras y números.'
    setError(falta)
    if (!falta) onResult(conNiv ? { vin: valor } : { plate: valor })
  }

  return (
    <div
      className="vin-scanner-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="plate-scanner-title"
      onClick={handleOverlayClick}
    >
      <div className="vin-scanner" ref={modalRef} onClick={(e) => e.stopPropagation()}>
        <div className="vin-scanner-header">
          <h2 id="plate-scanner-title"><ScanLine size={20} style={{ verticalAlign: '-3px', marginRight: 6, color: 'var(--accent-text)' }} />{esFactura || stage === 'invoice_detected' ? 'Factura del auto' : 'Placa del auto'}</h2>
          <button onClick={handleOverlayClick} className="close-btn" aria-label="Cerrar">
            <X size={22} />
          </button>
        </div>

        {stage === 'mode' && (
          <div className="scan-modes">
            {esFactura ? (
              <p className="muted">
                Busca el código QR de la factura: con él sabemos los datos exactos. Si la tienes en PDF, tómale captura y súbela.
              </p>
            ) : (
              <form onSubmit={submitManual} className="manual-form" noValidate>
                <label>
                  {conNiv ? 'NIV (17 letras y números)' : 'Escribe la placa'}
                  <input
                    type="text" className="campo-placa" maxLength={conNiv ? 24 : 10} value={escrito}
                    onChange={(e) => { setEscrito(e.target.value.toUpperCase()); setError(null) }}
                    placeholder={conNiv ? '3VWFE21C04M000001' : 'ABC123D'}
                    autoComplete="off" autoCapitalize="characters" spellCheck={false}
                    aria-invalid={Boolean(error)} autoFocus
                  />
                </label>
                {error && <p className="error" role="alert"><AlertTriangle size={16} /> {error}</p>}
                <button type="submit" className="primary big">Seguir</button>
                <button type="button" className="link-button" onClick={() => { setConNiv(!conNiv); setEscrito(''); setError(null) }}>
                  {conNiv ? 'Mejor la placa' : 'No tengo la placa, tengo el NIV'}
                </button>
              </form>
            )}
            <button onClick={openCamera} className={esFactura ? 'primary big' : 'secondary big'}>
              <Camera size={20} strokeWidth={2.2} />
              {esFactura ? 'Abrir cámara' : 'Escanear con la cámara'}
            </button>
            <button onClick={() => fileInputRef.current?.click()} className="secondary big">
              <ImageIcon size={20} strokeWidth={2.2} />
              Subir una foto
            </button>
            {/* Sin `capture`: con él, Android abre la cámara y no deja elegir de la galería. */}
            <input
              ref={fileInputRef} type="file" accept="image/*" onChange={handleFileUpload}
              aria-label={esFactura ? 'Foto de la factura' : 'Foto de la placa'} style={{ display: 'none' }}
            />
            {cameraError && (
              <p className="muted small">No pudimos abrir la cámara. {esFactura ? 'Sube una foto.' : 'Escribe la placa o sube una foto.'}</p>
            )}
          </div>
        )}

        {stage === 'camera' && (
          <>
            <p className="muted">
              {esFactura ? 'Apunta al código QR de la factura. Se lee solo.' : 'Pon la placa dentro del recuadro. Se lee sola.'}
              {captureAttempt > 0 && ` · Intento ${captureAttempt}/${AUTO_CAPTURE_MAX_ATTEMPTS}`}
            </p>
            <div className="camera-preview">
              <video ref={videoRef} autoPlay playsInline muted className="camera-video" />
              <div className={`vin-guide ${autoReady ? 'vin-guide-ready' : ''}`} />
              <div className={`auto-hint ${autoReady ? 'auto-hint-ready' : ''}`}>
                {inFlightRef.current
                  ? <span>Leyendo con IA…</span>
                  : <>
                      <span className="auto-hint-dot" aria-hidden="true" />
                      <span>{autoHint}</span>
                    </>
                }
              </div>
            </div>
            <p className="muted small" style={{ textAlign: 'center', marginTop: 8 }}>
              Toca fuera de este recuadro para cerrar
            </p>
          </>
        )}

        {stage === 'scanning' && (
          <Spinner message="Leyendo la foto… tarda unos segundos" />
        )}

        {stage === 'invoice_detected' && (
          <div className="invoice-detected">
            <div className="invoice-detected-banner">
              <CheckCircle2 size={22} />
              <strong>Leímos la factura</strong>
            </div>
            <p className="muted">
              {invoiceData?.leido_de === 'qr'
                ? 'Leímos el código QR: estos son los datos exactos de la factura. Compáralos con lo que trae impreso.'
                : 'Leímos estos datos de la foto. Revisa que sean iguales a los de la factura: con un solo carácter distinto, el SAT no la encuentra.'}
            </p>
            <div className="invoice-detected-fields">
              {invoiceData?.folio_fiscal_uuid && (
                <div className="invoice-field">
                  <span className="invoice-field-label">Folio fiscal</span>
                  <code className="invoice-field-value">{invoiceData.folio_fiscal_uuid}</code>
                </div>
              )}
              {invoiceData?.rfc_emisor && (
                <div className="invoice-field">
                  <span className="invoice-field-label">RFC de quien facturó</span>
                  <code className="invoice-field-value">{invoiceData.rfc_emisor}</code>
                </div>
              )}
              {invoiceData?.rfc_receptor && (
                <div className="invoice-field">
                  <span className="invoice-field-label">RFC a quien se facturó</span>
                  <code className="invoice-field-value">{invoiceData.rfc_receptor}</code>
                </div>
              )}
              {(invoiceData?.marca || invoiceData?.modelo || invoiceData?.ano) && (
                <div className="invoice-field">
                  <span className="invoice-field-label">Auto en factura</span>
                  <span className="invoice-field-value">
                    {[invoiceData?.marca, invoiceData?.modelo, invoiceData?.ano].filter(Boolean).join(' ')}
                  </span>
                </div>
              )}
              {invoiceData?.niv && (
                <div className="invoice-field">
                  <span className="invoice-field-label">NIV en la factura</span>
                  <code className="invoice-field-value">{invoiceData.niv}</code>
                </div>
              )}
              {invoiceData?.total && (
                <div className="invoice-field">
                  <span className="invoice-field-label">Total</span>
                  <span className="invoice-field-value">{pesos(invoiceData.total)}</span>
                </div>
              )}
            </div>
            <p className="muted small">
              {seRevisaEnElSat(invoiceData)
                ? 'Con estos datos ya se le puede preguntar al SAT si la factura es válida.'
                : 'Para preguntarle al SAT hacen falta el folio, los dos RFC y el total. Acércate al código QR: ahí vienen todos.'}
            </p>
            {invoiceData?.leido_de === 'qr' && !invoiceData.marca && !invoiceData.niv && (
              <p className="muted small">
                El QR no dice de qué auto es la factura. Sube una foto de la hoja completa para comparar marca, modelo y NIV.
              </p>
            )}
            <input
              ref={archivoFacturaRef} type="file" accept="image/*" onChange={handleFileUpload}
              aria-label="Foto de la factura completa" style={{ display: 'none' }}
            />
            <div className="actions">
              <button onClick={() => onFactura(invoiceData)} className="primary">
                <CheckCircle2 size={18} /> Guardar y seguir
              </button>
              {invoiceData?.leido_de === 'qr' && !invoiceData.marca && !invoiceData.niv && (
                <button onClick={() => archivoFacturaRef.current?.click()} className="secondary">
                  <ImageIcon size={18} /> Subir la factura completa
                </button>
              )}
              {invoiceData?.leido_de !== 'qr' && (
                <button onClick={() => { setInvoiceData(null); openCamera() }} className="secondary">
                  <ScanLine size={18} /> Escanear el QR de la factura
                </button>
              )}
            </div>
          </div>
        )}

        {stage === 'error' && (
          <div className="error-box">
            <p className="error" role="alert">
              <AlertTriangle size={18} /> {error}
            </p>
            <div className="actions">
              <button onClick={() => { setError(null); setStage('mode') }} className="primary">
                <RefreshCcw size={18} /> {esFactura ? 'Intentar otra vez' : 'Escribirla o intentar otra vez'}
              </button>
            </div>
            {detalle && <details className="muted small"><summary>Detalle técnico</summary>{detalle}</details>}
          </div>
        )}

        {/* Canvas único siempre montado: visible en preview, oculto en otros stages.
            React no debe desmontarlo al cambiar stage o se pierde el dibujo del frame. */}
        <canvas
          ref={canvasRef}
          className={stage === 'preview' ? 'capture-canvas' : ''}
          style={stage === 'preview' ? undefined : { display: 'none' }}
        />
      </div>
    </div>
  )
}
