import { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom'
import { ChevronRight, FileText, Lock } from 'lucide-react'
import BotonBorrar from '../components/BotonBorrar.jsx'
import Captura from '../components/Captura.jsx'
import CompartirAuto from '../components/CompartirAuto.jsx'
import LoQueTrae from '../components/LoQueTrae.jsx'
import PaywallModal from '../components/PaywallModal.jsx'
import Retro from '../components/Retro.jsx'
import Semaforo, { IconoColor } from '../components/Semaforo.jsx'
import Volver from '../components/Volver.jsx'
import { borrar, facturaCompleta, nivDePapeles, nombreDe, soloEnMemoria, useAuto } from '../lib/expediente.js'
import { pesos, precio } from '../lib/pesos.js'
import { sePuedePedir } from '../lib/reporte.js'
import { registrar } from '../lib/seguimiento.js'
import { evaluar } from '../lib/semaforo.js'

/** Un auto: primero la respuesta, luego qué hacer, luego lo que falta. Lo que está bien va plegado. */
export default function Auto() {
  const { id } = useParams()
  const auto = useAuto(id)
  const navigate = useNavigate()
  const [captura, setCaptura] = useState(null)
  const [pagando, setPagando] = useState(false)

  const color = auto && evaluar(auto).color
  useEffect(() => {
    if (color) registrar('resultado', { nivel: color })
  }, [id, color])

  if (!auto) return <Navigate to="/autos" replace />
  const resultado = evaluar(auto)
  const { hallazgos, pendientes, bien, siguiente } = resultado
  const otros = pendientes.filter((p) => !p.paso.esencial)
  const paso = (cual) => `/auto/${id}/revisar?paso=${cual}`
  const seguir = () => (siguiente.paso === 'robo' && !sePuedePedir(auto) ? setCaptura('placa')
    : siguiente.paso === 'factura' && !auto.factura ? setCaptura('factura') : navigate(paso(siguiente.paso)))

  return (
    <main className="pagina">
      <Volver a="/autos">Mis autos</Volver>
      <h1>{nombreDe(auto)}</h1>
      {soloEnMemoria() && <p className="error" role="alert">Tu navegador no deja guardar. No cierres esta página o se pierde lo que llevas.</p>}
      <Semaforo resultado={resultado} />

      {hallazgos.length > 0 && (
        <ul className="hallazgos" aria-label="Por aclarar">
          {hallazgos.map((h) => (
            <li key={h.id} className={`es-${h.estado}`}>
              <IconoColor color={h.estado} size={20} />
              <div>
                <strong>{h.texto}</strong>
                {h.cita && <q>{h.cita}</q>}
                <p>{h.accion}</p>
                {h.paso && <Link to={paso(h.id)}>Revisar otra vez</Link>}
                {h.seAclaraCon && <Link to={paso(h.seAclaraCon)}>Ya lo aclaré</Link>}
              </div>
            </li>
          ))}
        </ul>
      )}

      {siguiente && <button className="primary big ancho" onClick={seguir}>{siguiente.texto} <ChevronRight size={20} /></button>}

      {pendientes.length > 0 && (
        <section className="bloque">
          <h2>Te falta revisar</h2>
          <Pendientes de={pendientes.filter((p) => p.paso.esencial)} paso={paso} />
          {otros.length > 0 && (otros.length === pendientes.length ? <Pendientes de={otros} paso={paso} /> : (
            <details className="plegado">
              <summary>Y {otros.length} {otros.length === 1 ? 'punto' : 'puntos'} más</summary>
              <Pendientes de={otros} paso={paso} />
            </details>
          ))}
        </section>
      )}

      {bien.length > 0 && (
        <details className="bloque plegado">
          <summary>Lo que está bien ({bien.length})</summary>
          <ul className="bien">
            {bien.map((b) => (
              <li key={b.id}>
                <IconoColor color="verde" size={18} />
                <span className="fila-texto"><strong>{b.paso.bien}</strong><small>{b.fuente === 'comprobado' ? 'Comprobado' : 'Lo revisaste tú'}</small></span>
                <Link to={paso(b.id)}>Cambiar</Link>
              </li>
            ))}
          </ul>
        </details>
      )}

      <section className="bloque">
        <h2>Datos del auto</h2>
        <ul className="datos">
          <Dato nombre="Placa" valor={auto.placa} onClick={() => setCaptura('placa')} />
          <Dato nombre="NIV en los papeles" valor={nivDePapeles(auto)} onClick={() => setCaptura('niv')} />
          <Dato
            nombre="Factura" onClick={() => setCaptura('factura')}
            valor={auto.factura && (auto.factura.total ? pesos(auto.factura.total) : 'Leída, le faltan datos')}
          />
          <Dato
            nombre="Anuncio" valor={auto.anuncio && (auto.anuncio.precio ? precio(auto.anuncio.precio) : 'Revisado')}
            onClick={() => navigate(`/auto/${id}/anuncio`)}
          />
        </ul>
      </section>

      <section className="bloque reporte">
        <h2><FileText size={20} aria-hidden="true" /> Reporte completo</h2>
        {auto.informe ? (
          <Link className="primary big ancho" to={`/checkout/success?external_reference=${auto.pago.ref}`}>Abrir mi reporte</Link>
        ) : (
          <>
            <p>{facturaCompleta(auto.factura) ? 'Ya tienes la factura. Falta lo que contesta el SAT.' : 'Esto traería con lo que llevas:'}</p>
            <LoQueTrae auto={auto} />
            <button className="primary big ancho" disabled={!sePuedePedir(auto)} onClick={() => setPagando(true)}>
              <Lock size={18} /> Pedirlo por $49 MXN
            </button>
            {!sePuedePedir(auto) && <p className="muted small">Primero pon la placa o el NIV.</p>}
            {auto.pago && (
              <p className="small">¿Ya lo pagaste? <Link to={`/checkout/success?external_reference=${auto.pago.ref}`}>Ver si ya está listo</Link></p>
            )}
          </>
        )}
      </section>

      <CompartirAuto auto={auto} resultado={resultado} />
      <Retro />
      <BotonBorrar
        texto="Borrar este auto" onBorrar={() => { borrar(id); navigate('/autos', { replace: true }) }}
        aviso={`Se borra de este teléfono todo lo que juntaste.${auto.informe ? ' El reporte que pagaste sigue en tu correo.' : ''}`}
      />

      {captura && <Captura tipo={captura} autoId={id} onListo={() => setCaptura(null)} onClose={() => setCaptura(null)} />}
      {pagando && <PaywallModal auto={auto} onClose={() => setPagando(false)} />}
    </main>
  )
}

const Pendientes = ({ de, paso }) => (
  <ul className="pendientes">
    {de.map((p) => (
      <li key={p.id}>
        <Link className="fila" to={paso(p.id)}>
          <span className="fila-texto">
            <strong>{p.paso.corto}{p.paso.esencial && <em>Esencial</em>}</strong>
            {p.texto && <small>{p.texto}</small>}
          </span>
          <ChevronRight size={18} aria-hidden="true" />
        </Link>
      </li>
    ))}
  </ul>
)

function Dato({ nombre, valor, onClick }) {
  return (
    <li>
      <span className="fila-texto"><small>{nombre}</small><strong>{valor || 'Falta'}</strong></span>
      <button type="button" className="secondary" onClick={onClick} aria-label={`${valor ? 'Cambiar' : 'Agregar'}: ${nombre}`}>
        {valor ? 'Cambiar' : 'Agregar'}
      </button>
    </li>
  )
}
