import { useNavigate } from 'react-router-dom'
import { ExternalLink } from 'lucide-react'
import { crear, listar } from '../lib/expediente.js'
import { ESENCIALES, PASOS } from '../lib/guia.js'

const OFICIALES = [
  ['REPUVE', 'Reporte de robo por placa o NIV', 'https://www2.repuve.gob.mx:8443/ciudadania/'],
  ['Verificador del SAT', 'Si una factura electrónica es válida', 'https://verificacfdi.facturaelectronica.sat.gob.mx/'],
  ['Compra Segura, Fiscalía CDMX', 'Un perito revisa el auto antes de que lo compres', 'https://www.fgjcdmx.gob.mx/nuestros-servicios/servicios-la-ciudadania/Compra_Segura'],
]

const Lista = ({ pasos }) => pasos.map((p) => (
  <details key={p.id}>
    <summary>{p.pregunta}</summary>
    <p>{p.como}</p>
    <p><strong>Si no:</strong> {p.no.accion}</p>
  </details>
))

/** La guía para leer, sin tener un auto enfrente. */
export default function Guia() {
  const navigate = useNavigate()
  const empezar = () => navigate(`/auto/${listar()[0]?.id ?? crear()}/revisar`)
  return (
    <main className="pagina faq">
      <h1>Qué revisar antes de pagar</h1>
      <p className="muted">Los 12 puntos, en orden de importancia. Toca uno para ver cómo se revisa.</p>
      <button className="primary big ancho" onClick={empezar}>Revisar un auto paso a paso</button>
      <section className="bloque"><h2>Los 4 esenciales</h2><Lista pasos={ESENCIALES} /></section>
      <section className="bloque"><h2>Los otros 8</h2><Lista pasos={PASOS.filter((p) => !p.esencial)} /></section>
      <section className="bloque">
        <h2>Páginas oficiales, gratis</h2>
        <ul className="pendientes">
          {OFICIALES.map(([nombre, para, liga]) => (
            <li key={liga}>
              <a className="fila" href={liga} target="_blank" rel="noopener noreferrer">
                <span className="fila-texto"><strong>{nombre}</strong><small>{para}</small></span>
                <ExternalLink size={18} aria-hidden="true" />
              </a>
            </li>
          ))}
        </ul>
      </section>
    </main>
  )
}
