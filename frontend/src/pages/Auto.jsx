import { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom'
import Carro from '../carro/Carro.jsx'
import { pasoDePieza, piezasDe } from '../carro/piezas.js'
import BotonBorrar from '../components/BotonBorrar.jsx'
import Captura from '../components/Captura.jsx'
import CompartirAuto from '../components/CompartirAuto.jsx'
import LoQueTrae from '../components/LoQueTrae.jsx'
import Pantalla from '../components/Pantalla.jsx'
import PaywallModal from '../components/PaywallModal.jsx'
import Retro from '../components/Retro.jsx'
import Semaforo from '../components/Semaforo.jsx'
import Volver from '../components/Volver.jsx'
import { borrar, facturaCompleta, nivDePapeles, nombreDe, soloEnMemoria, useAuto } from '../lib/expediente.js'
import { pesos, precio } from '../lib/pesos.js'
import { sePuedePedir } from '../lib/reporte.js'
import { registrar } from '../lib/seguimiento.js'
import { evaluar } from '../lib/semaforo.js'

const elReporte = (ref) => `/checkout/success?external_reference=${ref}`

/** Un auto: su carro pintado con lo revisado, la respuesta en grande, qué sigue y lo que falta. */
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
  const esenciales = pendientes.filter((p) => p.paso.esencial), otros = pendientes.filter((p) => !p.paso.esencial)
  const paso = (cual) => `/auto/${id}/revisar?paso=${cual}`
  const seguir = () => (siguiente.paso === 'robo' && !sePuedePedir(auto) ? setCaptura('placa')
    : siguiente.paso === 'factura' && !auto.factura ? setCaptura('factura') : navigate(paso(siguiente.paso)))
  const porLlegar = auto.pagos.filter((ref) => ref !== auto.informe?.ref).at(-1)

  return (
    <Pantalla fondo={color} className="auto con-carro">
      <div className="datos-de-arriba">
        <Volver a="/autos">Mis autos</Volver>
        {auto.placa && <span className="placa">{auto.placa}</span>}
      </div>
      <h1>{nombreDe(auto)}</h1>
      <Semaforo resultado={resultado} />
      <div className="escenario">
        <Carro
          piezas={piezasDe(auto)} placa={auto.placa} vidrio={auto.anuncio?.precio ? precio(auto.anuncio.precio) : ''}
          onPieza={(pieza) => { const cual = pasoDePieza(pieza); if (cual) navigate(paso(cual)) }}
        />
      </div>
      <p className="pista">Cada pieza es algo que revisar. Tócala.</p>
      {soloEnMemoria() && <p className="error" role="alert">Tu navegador no deja guardar. No cierres esta página o se pierde lo que llevas.</p>}

      {hallazgos.length > 0 && (
        <ul className="hallazgos" aria-label="Por aclarar">
          {hallazgos.map((h) => (
            <li key={h.id} className={`es-${h.estado}`}>
              <strong>{h.texto}</strong>
              {h.cita && <q>{h.cita}</q>}
              <p>{h.accion}</p>
              {h.paso && <Link to={paso(h.id)}>Revisar otra vez</Link>}
              {h.seAclaraCon && <Link to={paso(h.seAclaraCon)}>Ya lo aclaré</Link>}
            </li>
          ))}
        </ul>
      )}

      {siguiente && <button className="primary ancho" onClick={seguir}>{siguiente.texto}</button>}

      {pendientes.length > 0 && (
        <section className="franja en-noche">
          <h2>Falta</h2>
          <Pendientes de={esenciales.length ? esenciales : otros} paso={paso} />
          {esenciales.length > 0 && otros.length > 0 && (
            <details className="plegado">
              <summary>Y {otros.length} {otros.length === 1 ? 'punto' : 'puntos'} más</summary>
              <Pendientes de={otros} paso={paso} />
            </details>
          )}
        </section>
      )}

      <section className="franja en-lila">
        {auto.informe ? (
          <>
            <h2>Tu reporte completo</h2>
            <Link className="primary ancho" to={elReporte(auto.informe.ref)}>Abrir mi reporte</Link>
          </>
        ) : (
          <>
            <h2>Reporte completo</h2>
            <p>{facturaCompleta(auto.factura) ? 'Ya tienes la factura. Falta lo que contesta el SAT.' : 'Esto traería con lo que llevas:'}</p>
            <LoQueTrae auto={auto} />
            <button className="primary ancho" disabled={!sePuedePedir(auto)} onClick={() => setPagando(true)}>Pedirlo por $49 MXN</button>
            {!sePuedePedir(auto) && <p className="nota">Primero pon la placa o el NIV.</p>}
          </>
        )}
        {porLlegar && <p className="nota">¿Pagaste otro? <Link to={elReporte(porLlegar)}>Ver si ya está listo</Link></p>}
      </section>

      <section className="franja en-crema">
        <div className="tarjeta">
          <h2>Datos del auto</h2>
          <ul>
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
        </div>
        {bien.length > 0 && (
          <details className="plegado">
            <summary>Lo que está bien ({bien.length})</summary>
            <ul className="bien">
              {bien.map((b) => (
                <li key={b.id}>
                  <span className="fila-texto"><strong>{b.paso.bien}</strong><small>{b.fuente === 'comprobado' ? 'Comprobado' : 'Lo revisaste tú'}</small></span>
                  <Link to={paso(b.id)}>Cambiar</Link>
                </li>
              ))}
            </ul>
          </details>
        )}
        <div className="final">
          <CompartirAuto auto={auto} resultado={resultado} />
          <Retro />
          <BotonBorrar
            texto="Borrar este auto" onBorrar={() => { borrar(id); navigate('/autos', { replace: true }) }}
            aviso={`Se borra de este teléfono todo lo que juntaste.${auto.informe ? ' El reporte que pagaste sigue en tu correo.' : ''}`}
          />
        </div>
      </section>

      {captura && <Captura tipo={captura} autoId={id} onListo={() => setCaptura(null)} onClose={() => setCaptura(null)} />}
      {pagando && <PaywallModal auto={auto} onClose={() => setPagando(false)} />}
    </Pantalla>
  )
}

const Pendientes = ({ de, paso }) => (
  <ul className="pendientes">
    {de.map((p) => (
      <li key={p.id}>
        <Link to={paso(p.id)}>
          <span className="fila-texto">
            <strong>{p.paso.corto}{p.paso.esencial && <em>Esencial</em>}</strong>
            {p.texto && <small>{p.texto}</small>}
          </span>
        </Link>
      </li>
    ))}
  </ul>
)

function Dato({ nombre, valor, onClick }) {
  return (
    <li>
      <span className="fila-texto"><small>{nombre}</small><strong className={valor ? '' : 'falta'}>{valor || 'Falta'}</strong></span>
      <button type="button" className="secondary" onClick={onClick} aria-label={`${valor ? 'Cambiar' : 'Agregar'}: ${nombre}`}>
        {valor ? 'Cambiar' : 'Agregar'}
      </button>
    </li>
  )
}
