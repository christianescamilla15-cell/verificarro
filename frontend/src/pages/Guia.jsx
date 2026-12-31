import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Carro from '../carro/Carro.jsx'
import { pasoDePieza, POR_PASO } from '../carro/piezas.js'
import ElegirAuto from '../components/ElegirAuto.jsx'
import Pantalla from '../components/Pantalla.jsx'
import { crear, useAutos } from '../lib/expediente.js'
import { PASOS } from '../lib/guia.js'

const OFICIALES = [
  ['REPUVE', 'Reporte de robo por placa o NIV', 'https://www2.repuve.gob.mx:8443/ciudadania/'],
  ['Verificador del SAT', 'Si una factura electrónica es válida', 'https://verificacfdi.facturaelectronica.sat.gob.mx/'],
  ['Compra Segura, Fiscalía CDMX', 'Un perito revisa el auto antes de que lo compres', 'https://www.fgjcdmx.gob.mx/nuestros-servicios/servicios-la-ciudadania/Compra_Segura'],
]

/** La guía para leer, sin tener un auto enfrente. Al abrir un punto, el carro voltea y lo señala. */
export default function Guia() {
  const navigate = useNavigate()
  const autos = useAutos()
  const [abierto, setAbierto] = useState(null)
  const [eligiendo, setEligiendo] = useState(false)
  const abrir = (id) => navigate(`/auto/${id}/revisar`)
  const senalada = abierto && Object.fromEntries(POR_PASO[abierto].piezas.map((p) => [p, '#ff4b33']))

  return (
    <Pantalla fondo="lila" className="con-carro preguntas">
      <h1>Qué revisar antes de pagar</h1>
      <div className="escenario">
        <Carro vista={abierto ? POR_PASO[abierto].vista : 'lado'} piezas={senalada ?? {}} vidrio="SE VENDE" onPieza={(p) => setAbierto(pasoDePieza(p) ?? null)} />
      </div>
      <button className="primary ancho" onClick={() => (autos.length ? setEligiendo(true) : abrir(crear()))}>Revisar un auto paso a paso</button>
      <p className="nota">Son 12 puntos. Los 4 primeros evitan los peores problemas.</p>
      <div>
        {PASOS.map((p, n) => (
          <details key={p.id} open={abierto === p.id}>
            <summary onClick={(e) => { e.preventDefault(); setAbierto(abierto === p.id ? null : p.id) }}>
              <b className="numero" aria-hidden="true">{n + 1}</b><span>{p.pregunta}</span>
            </summary>
            <p>{p.como}</p>
            <p><strong>Si no:</strong> {p.no.accion}</p>
          </details>
        ))}
      </div>
      <section className="franja en-noche">
        <h2>Páginas oficiales, gratis</h2>
        <ul className="pendientes">
          {OFICIALES.map(([nombre, para, liga]) => (
            <li key={liga}>
              <a href={liga} target="_blank" rel="noopener noreferrer"><span className="fila-texto"><strong>{nombre}</strong><small>{para}</small></span></a>
            </li>
          ))}
        </ul>
      </section>
      {eligiendo && <ElegirAuto titulo="¿Cuál auto vas a revisar?" autos={autos} onElegir={abrir} onNuevo={() => abrir(crear())} onClose={() => setEligiendo(false)} />}
    </Pantalla>
  )
}
