import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../lib/api.js'
import { guardarInforme } from '../lib/reporte.js'
import Carro from '../carro/Carro.jsx'
import Pantalla from '../components/Pantalla.jsx'
import Retro from '../components/Retro.jsx'
import Spinner from '../components/Spinner.jsx'
import ReportView from './Report.jsx'

const POLL_INTERVAL_MS = 2500
const MAX_POLL_ATTEMPTS = 120  // ~5 min
const VUELTA = ['frente', 'puerta', 'costado', 'atras'] // mientras espera, el carro da la vuelta

export default function CheckoutSuccess() {
  const [params] = useSearchParams()
  // MP redirige con `external_reference` o `preference_id` según config
  const externalRef =
    params.get('external_reference') ||
    params.get('preference_id') ||
    params.get('payment_id')

  const [paymentStatus, setPaymentStatus] = useState(null)
  const [report, setReport] = useState(null)
  const [token, setToken] = useState(null)
  const [auto, setAuto] = useState(null) // el auto guardado al que pertenece este reporte, si está en este teléfono
  const [error, setError] = useState(null)
  const [attempts, setAttempts] = useState(0)
  const attemptsRef = useRef(0)  // MOD-006: leer attempts sin re-disparar effect

  useEffect(() => {
    if (!externalRef) {
      setError('No encontramos tu pago. Si ya pagaste, contáctanos.')
      return
    }

    // MOD-005: el polling token vive en localStorage; lo guardamos antes
    // del redirect a MP. Sin él el backend rechaza con 401.
    let pollingToken = null
    try {
      pollingToken = localStorage.getItem(`verificarro_polling_${externalRef}`)
    } catch { /* modo privado, lo manejamos abajo */ }

    if (!pollingToken) {
      setError(
        'No encontramos tu sesión de pago. Si ya pagaste, te llegará el ' +
        'reporte por email en ~1 min. Si tienes dudas escríbenos por WhatsApp.',
      )
      return
    }

    let mounted = true
    let timer

    async function poll() {
      const res = await api.get(
        `/api/payments/${externalRef}?token=${encodeURIComponent(pollingToken)}`,
      )
      if (!mounted) return
      if (!res.ok) {
        if (res.status === 404) {
          setError('Pago no encontrado. Si pagaste, espera unos segundos y refresca.')
          return
        }
        if (res.status === 401) {
          setError(
            'No pudimos validar tu sesión. Si ya pagaste te llegará el ' +
            'reporte por email; si tienes dudas escríbenos por WhatsApp.',
          )
          return
        }
        setError(res.error)
        return
      }
      setPaymentStatus(res.data.status)
      if (res.data.report_status === 'unlocked' && res.data.report_json) {
        // El token se conserva: lo pide la descarga del PDF, y borrarlo dejaba sin reporte a quien recargaba la página.
        setToken(pollingToken)
        setAuto(guardarInforme(externalRef, res.data.report_json))
        setReport(res.data.report_json)
        return
      }
      if (res.data.status === 'failed') {
        setError('El pago falló. Intenta de nuevo desde la página principal.')
        return
      }
      // MOD-006: usamos ref para chequear cap sin re-disparar el effect.
      attemptsRef.current += 1
      setAttempts(attemptsRef.current)
      if (attemptsRef.current < MAX_POLL_ATTEMPTS) {
        timer = setTimeout(poll, POLL_INTERVAL_MS)
      } else {
        setError(
          'Tu reporte está tardando más de lo esperado. Te avisaremos al ' +
          'email cuando esté listo.',
        )
      }
    }

    poll()
    return () => {
      mounted = false
      if (timer) clearTimeout(timer)
    }
    // MOD-006: SIN `attempts` en deps — antes el effect se re-disparaba
    // cada incremento, generando timers paralelos y duplicando el polling.
  }, [externalRef])

  if (report) {
    return <ReportView reportData={report} pago={{ externalRef, token }} auto={auto} onReporte={setReport} />
  }

  return (
    <Pantalla fondo={error ? 'amarillo' : 'lila'} className="auth-card">
      <div className="escenario"><Carro vista={VUELTA[attempts % VUELTA.length]} vidrio="" /></div>
      {error ? (
        <>
          <h1>{error}</h1>
          <a href="/autos" className="primary">Volver a mis autos</a>
          <Retro />
        </>
      ) : (
        <>
          <h1>{paymentStatus === 'paid' ? 'Armando tu reporte' : 'Confirmando pago'}</h1>
          <Spinner message={paymentStatus === 'paid'
            ? 'Tarda como medio minuto. No cierres esta página.' : 'Esperando a Mercado Pago…'} />
        </>
      )}
    </Pantalla>
  )
}
