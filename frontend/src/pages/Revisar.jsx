import { useEffect, useRef, useState } from 'react'
import { Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Check, ExternalLink, HelpCircle, X } from 'lucide-react'
import Captura from '../components/Captura.jsx'
import PaywallModal from '../components/PaywallModal.jsx'
import RepuveScreenshotUploader from '../components/RepuveScreenshotUploader.jsx'
import { IconoColor } from '../components/Semaforo.jsx'
import Volver from '../components/Volver.jsx'
import { cambiar, facturaCompleta, nivDePapeles, responder, useAuto } from '../lib/expediente.js'
import { PASOS, pasoPorId } from '../lib/guia.js'
import { sePuedePedir } from '../lib/reporte.js'
import { estadoDePaso } from '../lib/semaforo.js'

const REPUVE = 'https://www2.repuve.gob.mx:8443/ciudadania/'
const SAT = 'https://verificacfdi.facturaelectronica.sat.gob.mx/default.aspx'

/** La guía de un auto: una pregunta por pantalla. */
export default function Revisar() {
  const { id } = useParams()
  const auto = useAuto(id)
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const titulo = useRef(null)
  const [cambiando, setCambiando] = useState(false)

  const pendiente = (p) => auto && estadoDePaso(p, auto).estado === 'falta'
  const paso = pasoPorId(params.get('paso')) ?? PASOS.find(pendiente) ?? PASOS[0]
  const actual = paso.id

  useEffect(() => {
    setCambiando(false)
    window.scrollTo?.(0, 0)
    titulo.current?.focus() // el lector de pantalla anuncia la pregunta nueva
  }, [actual])

  if (!auto) return <Navigate to="/autos" replace />
  const n = PASOS.indexOf(paso)
  const { estado, fuente, texto, accion } = estadoDePaso(paso, auto)
  const contestado = estado !== 'falta' && !cambiando

  // La siguiente sin contestar, de aquí en adelante; si ya no hay, el resultado.
  function seguir() {
    const otro = PASOS.slice(n + 1).find(pendiente)
    navigate(otro ? `/auto/${id}/revisar?paso=${otro.id}` : `/auto/${id}`)
  }
  function contestar(respuesta) {
    responder(id, actual, respuesta)
    setCambiando(false)
    if (respuesta !== 'no') seguir()
  }

  return (
    <main className="pagina revisar">
      <Volver a={`/auto/${id}`}>Ver cómo va</Volver>
      <div className="avance" role="img" aria-label={`Paso ${n + 1} de ${PASOS.length}`}>
        {PASOS.map((p) => <i key={p.id} className={p === paso ? 'actual' : estadoDePaso(p, auto).estado === 'falta' ? '' : 'hecha'} />)}
        <span>{n + 1} de {PASOS.length}{paso.esencial && ' · Esencial'}</span>
      </div>
      <h1 ref={titulo} tabIndex={-1}>{paso.pregunta}</h1>
      <p className="como-se-revisa">{paso.como}</p>

      {contestado ? (
        <>
          <div className={`hallazgo-suelto es-${estado === 'bien' ? 'verde' : estado}`} role="status">
            <IconoColor color={estado === 'bien' ? 'verde' : estado} />
            <div>
              <strong>{estado === 'bien' ? paso.bien : texto}</strong>
              <p>{estado === 'bien' ? (fuente === 'comprobado' ? 'Comprobado.' : 'Lo revisaste tú.') : estado === 'gris' ? 'Queda pendiente.' : accion}</p>
            </div>
          </div>
          <button className="primary big ancho" onClick={seguir}>Seguir</button>
          <button className="link-button" onClick={() => setCambiando(true)}>{fuente === 'comprobado' ? 'Revisarlo otra vez' : 'Cambiar mi respuesta'}</button>
        </>
      ) : (
        <>
          {actual === 'robo' && <Robo auto={auto} />}
          {actual === 'niv' && <CompararNiv auto={auto} />}
          {actual === 'factura' && <Factura auto={auto} />}
          <div className="respuestas">
            <button className="respuesta" onClick={() => contestar('si')}><Check size={24} aria-hidden="true" /> Sí</button>
            <button className="respuesta" onClick={() => contestar('no')}><X size={24} aria-hidden="true" /> No</button>
            <button className="respuesta nose" onClick={() => contestar('nose')}><HelpCircle size={20} aria-hidden="true" /> No pude ver</button>
          </div>
        </>
      )}
    </main>
  )
}

const Contesta = ({ children }) => <p className="separador">{children}</p>

function Robo({ auto }) {
  const [abierto, setAbierto] = useState(false)
  const dato = auto.placa || nivDePapeles(auto)
  return (
    <div className="herramienta">
      {dato ? (
        <>
          <ol>
            <li>
              <a
                className="primary big ancho" href={REPUVE} target="_blank" rel="noopener noreferrer"
                onClick={() => navigator.clipboard?.writeText(dato).catch(() => {})}
              >
                Copiar {dato.length > 8 ? 'el NIV' : dato} y abrir REPUVE <ExternalLink size={18} aria-hidden="true" />
              </a>
            </li>
            <li>Pégala, marca «No soy un robot» y toca <strong>Buscar</strong>.</li>
            <li>Vuelve aquí con el resultado:</li>
          </ol>
          <RepuveScreenshotUploader
            plate={auto.placa} vin={nivDePapeles(auto)}
            onResult={({ is_stolen, has_legal_status, raw_status, sello }) =>
              cambiar(auto.id, { repuve: { is_stolen, has_legal_status, raw_status, sello } })}
          />
        </>
      ) : <button className="primary big ancho" onClick={() => setAbierto(true)}>Poner la placa</button>}
      <Contesta>O contesta lo que viste:</Contesta>
      {abierto && <Captura tipo="placa" autoId={auto.id} onListo={() => setAbierto(false)} onClose={() => setAbierto(false)} />}
    </div>
  )
}

function CompararNiv({ auto }) {
  const [abierto, setAbierto] = useState(null)
  const papeles = nivDePapeles(auto)
  return (
    <div className="herramienta">
      <Niv titulo="En los papeles" valor={papeles} onClick={() => setAbierto('niv')} />
      <Niv titulo="En el auto" valor={auto.nivAuto} onClick={() => setAbierto('nivAuto')} />
      <p className="muted small">Con los dos, los comparamos por ti.</p>
      <Contesta>O compáralos tú y contesta:</Contesta>
      {abierto && <Captura tipo={abierto} autoId={auto.id} onListo={() => setAbierto(null)} onClose={() => setAbierto(null)} />}
    </div>
  )
}

function Niv({ titulo, valor, onClick }) {
  return (
    <div className="niv">
      <span className="fila-texto"><small>{titulo}</small><code>{valor || 'Falta'}</code></span>
      <button type="button" className={valor ? 'secondary' : 'primary'} onClick={onClick} aria-label={`${valor ? 'Cambiar' : 'Escanear'} el NIV: ${titulo.toLowerCase()}`}>
        {valor ? 'Cambiar' : 'Escanear'}
      </button>
    </div>
  )
}

function Factura({ auto }) {
  const [abierto, setAbierto] = useState(null)
  const f = auto.factura
  const cerrar = () => setAbierto(null)
  return (
    <div className="herramienta">
      {facturaCompleta(f) ? (
        <>
          <p>Ya leímos la factura. Falta preguntarle al SAT:</p>
          <button className="primary big ancho" onClick={() => setAbierto(sePuedePedir(auto) ? 'pago' : 'placa')}>Que Verificarro le pregunte · $49</button>
          <a
            className="secondary big ancho" target="_blank" rel="noopener noreferrer"
            href={`${SAT}?${new URLSearchParams({ id: f.folio_fiscal_uuid, re: f.rfc_emisor, rr: f.rfc_receptor, tt: f.total })}`}
          >
            Preguntarle yo, gratis <ExternalLink size={18} aria-hidden="true" />
          </a>
        </>
      ) : (
        <>
          {f && <p>De la foto no salieron todos los datos. Con el código QR sí salen.</p>}
          <button className="primary big ancho" onClick={() => setAbierto('factura')}>Escanear el QR de la factura</button>
        </>
      )}
      <Contesta>Si ya le preguntaste al SAT:</Contesta>
      {abierto === 'pago' && <PaywallModal auto={auto} onClose={cerrar} />}
      {(abierto === 'factura' || abierto === 'placa') && (
        <Captura tipo={abierto} autoId={auto.id} onListo={() => setAbierto(abierto === 'placa' ? 'pago' : null)} onClose={cerrar} />
      )}
    </div>
  )
}
