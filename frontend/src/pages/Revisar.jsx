import { useEffect, useRef, useState } from 'react'
import { Link, Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import Carro from '../carro/Carro.jsx'
import { piezasDe, POR_PASO } from '../carro/piezas.js'
import Captura from '../components/Captura.jsx'
import OtraVezAlSat from '../components/OtraVezAlSat.jsx'
import Pantalla, { derramar } from '../components/Pantalla.jsx'
import PaywallModal from '../components/PaywallModal.jsx'
import RepuveScreenshotUploader from '../components/RepuveScreenshotUploader.jsx'
import { cambiar, facturaCompleta, nivDe, nivDePapeles, responder, useAuto } from '../lib/expediente.js'
import { PASOS, pasoPorId } from '../lib/guia.js'
import { precio } from '../lib/pesos.js'
import { faltaElSat, sePuedePedir } from '../lib/reporte.js'
import { estadoDePaso } from '../lib/semaforo.js'

const REPUVE = 'https://www2.repuve.gob.mx:8443/ciudadania/'
const SAT = 'https://verificacfdi.facturaelectronica.sat.gob.mx/default.aspx'

const EN_CORTO = { verde: 'Bien', rojo: 'Alto', amarillo: 'Aguas', gris: 'Falta' }
const DE_COLOR = { si: () => 'verde', no: (paso) => paso.no.color, nose: () => 'crema' }

/** La guía de un auto: una pregunta por pantalla, y el carro volteado hacia lo que toca ver. */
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
  function contestar(respuesta, toque) {
    derramar(DE_COLOR[respuesta](paso), toque)
    navigator.vibrate?.(12)
    responder(id, actual, respuesta)
    setCambiando(false)
    if (respuesta !== 'no') seguir()
  }

  const salio = estado === 'bien' ? 'verde' : estado
  const conHerramienta = HERRAMIENTAS[actual]

  return (
    <Pantalla fondo={contestado ? salio : 'gris'} sola className="revisar con-carro">
      <div className="arriba">
        <Link to={`/auto/${id}`} className="cerrar" aria-label="Ver cómo va" />
        <span role="img" aria-label={`Paso ${n + 1} de ${PASOS.length}`}>{n + 1} de {PASOS.length}</span>
        <span>{paso.esencial ? 'Esencial' : paso.corto}</span>
      </div>
      <div className="escenario">
        <Carro
          vista={POR_PASO[actual].vista} piezas={piezasDe(auto, contestado ? null : actual)} placa={auto.placa}
          vidrio={auto.anuncio?.precio ? precio(auto.anuncio.precio) : ''}
        />
      </div>

      {contestado ? (
        <>
          <p className="veredicto gigante" aria-hidden="true">{EN_CORTO[salio]}</p>
          <div className="dicho" role="status">
            <strong>{estado === 'bien' ? paso.bien : texto}</strong>
            <p>{estado === 'bien' ? (fuente === 'comprobado' ? 'Comprobado.' : 'Lo revisaste tú.') : estado === 'gris' ? 'Queda pendiente.' : accion}</p>
          </div>
          <h1 ref={titulo} tabIndex={-1} className="sr">{paso.pregunta}</h1>
          <div className="pie">
            <button className="primary ancho" onClick={seguir}>Seguir</button>
            <button className="link-button" onClick={() => setCambiando(true)}>{fuente === 'comprobado' ? 'Revisarlo otra vez' : 'Cambiar mi respuesta'}</button>
          </div>
        </>
      ) : (
        <>
          <h1 ref={titulo} tabIndex={-1}>{paso.pregunta}</h1>
          <p className="como-se-revisa">{paso.como}</p>
          {conHerramienta?.({ auto })}
          <div className="respuestas">
            <button className="respuesta si" onClick={(e) => contestar('si', e)}>Sí</button>
            <button className="respuesta no" onClick={(e) => contestar('no', e)}>No</button>
            <button className="respuesta nose" onClick={(e) => contestar('nose', e)}>No pude ver</button>
          </div>
        </>
      )}
    </Pantalla>
  )
}

const Contesta = ({ children }) => <p className="separador">{children}</p>

function Robo({ auto }) {
  const [abierto, setAbierto] = useState(false)
  // Si con la placa REPUVE no encontró nada, se intenta con el NIV.
  const niv = nivDe(auto), sinRegistro = auto.repuve?.raw_status === 'no_encontrado'
  const dato = (sinRegistro && niv) || auto.placa || niv
  return (
    <div className="herramienta">
      {dato ? (
        <>
          <ol>
            <li>
              <a
                className="primary ancho" href={REPUVE} target="_blank" rel="noopener noreferrer"
                onClick={() => navigator.clipboard?.writeText(dato).catch(() => {})}
              >
                Copiar {dato.length > 8 ? 'el NIV' : dato} y abrir REPUVE
              </a>
            </li>
            <li><span>Pégala, marca «No soy un robot» y toca <strong>Buscar</strong>.</span></li>
            <li>Vuelve aquí con el resultado:</li>
          </ol>
          <RepuveScreenshotUploader
            plate={auto.placa} vin={niv}
            onResult={({ is_stolen, has_legal_status, raw_status, sello }) =>
              cambiar(auto.id, { repuve: { is_stolen, has_legal_status, raw_status, sello } })}
          />
        </>
      ) : <button className="primary ancho" onClick={() => setAbierto(true)}>Poner la placa</button>}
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
          <p>{faltaElSat(auto) ? 'Cuando pagaste tu reporte, el SAT no contestó:' : 'Ya leímos la factura. Falta preguntarle al SAT:'}</p>
          {faltaElSat(auto) ? <OtraVezAlSat referencia={auto.informe.ref} />
            : <button className="primary ancho" onClick={() => setAbierto(sePuedePedir(auto) ? 'pago' : 'placa')}>Que lo haga Verificarro · $49</button>}
          <a
            className="secondary ancho" target="_blank" rel="noopener noreferrer"
            href={`${SAT}?${new URLSearchParams({ id: f.folio_fiscal_uuid, re: f.rfc_emisor, rr: f.rfc_receptor, tt: f.total })}`}
          >
            Preguntarle yo, gratis
          </a>
        </>
      ) : (
        <>
          {f && <p>De la foto no salieron todos los datos. Con el código QR sí salen.</p>}
          <button className="primary ancho" onClick={() => setAbierto('factura')}>Escanear el QR de la factura</button>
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

const HERRAMIENTAS = {
  robo: (p) => <Robo {...p} />, niv: (p) => <CompararNiv {...p} />, factura: (p) => <Factura {...p} />,
}
