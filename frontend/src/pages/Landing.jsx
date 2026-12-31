import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import Carro from '../carro/Carro.jsx'
import { piezasDe } from '../carro/piezas.js'
import Captura from '../components/Captura.jsx'
import ElegirAuto from '../components/ElegirAuto.jsx'
import { FilaAuto } from '../components/FilaAuto.jsx'
import InstalarApp from '../components/InstalarApp.jsx'
import Pantalla from '../components/Pantalla.jsx'
import { crear, useAutos } from '../lib/expediente.js'
import { precio } from '../lib/pesos.js'
import { registrar } from '../lib/seguimiento.js'

const OPCIONES = [
  { id: 'anuncio', titulo: 'El anuncio', texto: '¿Trae algo raro?', color: 'en-celeste' },
  { id: 'placa', titulo: 'La placa', texto: '¿Es robado?', color: 'en-crema' },
  { id: 'factura', titulo: 'La factura', texto: '¿Es de verdad?', color: 'en-lila' },
  { id: 'enfrente', titulo: 'Estoy frente al auto', texto: 'Te digo qué ver', color: 'en-noche' },
]

const PUERTA = { puertaDelIzq: '#16a394' } // la puerta de otro color
const ESCENAS = [
  { fondo: 'rojo', vista: 'placaTrasera', titulo: '¿Es robado?', texto: 'Con la placa. Te llevamos a REPUVE y leemos lo que contesta.' },
  { fondo: 'lila', vista: 'parabrisas', titulo: '¿Es el de los papeles?', texto: 'Comparamos el NIV del parabrisas con el de la factura, letra por letra.' },
  { fondo: 'celeste', vista: 'arriba', titulo: '¿La factura es real?', texto: 'Leemos su código QR y el SAT dice si la reconoce.' },
  { fondo: 'amarillo', vista: 'puerta', piezas: PUERTA, titulo: '¿Qué te esconden?', texto: '12 puntos, uno por pantalla. Cada uno que está bien pinta una pieza de tu carro.' },
]

const PREGUNTAS = [
  ['¿Qué es gratis y qué se paga?', 'Es gratis guardar tus autos, revisar el anuncio, saber si tiene reporte de robo y la guía completa. El reporte de $49 le pregunta al SAT por la factura, compara el precio con autos iguales, revisa las fotos y te lo junta en un PDF. Si algo ya salió mal, te lo decimos sin cobrar.'],
  ['¿Necesito registrarme?', 'No. Tus autos se guardan en este teléfono. Sólo te pedimos el correo si compras un reporte, para mandártelo.'],
  ['¿Por qué tengo que entrar yo a REPUVE?', 'Porque su página sólo atiende a personas. Te la abrimos con la placa copiada, tocas «Buscar» y nos subes el resultado. Toma medio minuto.'],
  ['¿Sustituye al mecánico?', 'No. Esto revisa papeles, identidad y señales de alerta. Del motor y la carrocería te dice tu mecánico.'],
]

/** Inicio: todo lo que se puede hacer cabe en la primera pantalla. Al bajar, el mismo carro cuenta para qué sirve. */
export default function Landing() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const autos = useAutos()
  // El acceso directo «Escanear» de la app instalada abre `/?escanear=1`.
  const [abierto, setAbierto] = useState(params.get('escanear') === '1' ? 'factura' : null)
  const [hallada, setHallada] = useState(null)
  const [pelicula, escena] = useEscena()
  const frenteA = (id) => navigate(`/auto/${id}/revisar`)
  const mio = autos[0]

  function elegir(id) {
    registrar('inicio', { con: id })
    if (id === 'anuncio') navigate('/anuncio')
    else if (id === 'enfrente' && !autos.length) frenteA(crear())
    else setAbierto(id)
  }

  return (
    <Pantalla fondo={escena < 0 ? 'rosa' : ESCENAS[escena].fondo}>
      <section className={`portada ${mio ? 'con-auto' : ''}`}>
        <h1>Checa tu auto antes de soltar el cash</h1>
        <div className="escenario">
          {mio ? (
            <Carro
              piezas={piezasDe(mio)} placa={mio.placa} vidrio={mio.anuncio?.precio ? precio(mio.anuncio.precio) : ''}
              onPieza={() => navigate(`/auto/${mio.id}`)}
            />
          ) : (
            <Carro piezas={PUERTA} placa="TU PLACA" vidrio="SE VENDE" onPieza={(p) => setHallada(p === 'puertaDelIzq' ? 'si' : 'no')} />
          )}
        </div>
        {mio ? <FilaAuto auto={mio} antes="Sigue donde te quedaste" /> : (
          <p className="pista" role="status">
            {hallada === 'si' ? 'Eso: esa puerta es de otro carro. Lo que no se ve, lo buscamos contigo.'
              : hallada === 'no' ? 'Ahí todo bien. Gíralo y busca otra vez.' : 'Este carro trae algo raro. Tócalo.'}
          </p>
        )}
        <h2 className="que-tienes" id="que-tienes">¿Qué tienes a la mano?</h2>
        <ul className="opciones" aria-labelledby="que-tienes">
          {OPCIONES.map(({ id, titulo, texto, color }) => (
            <li key={id} className={color}>
              <button type="button" onClick={() => elegir(id)}><strong>{titulo}</strong><small>{texto}</small></button>
            </li>
          ))}
        </ul>
      </section>

      <section className="pelicula" ref={pelicula}>
        <div className="escenario">
          <Carro
            vista={ESCENAS[Math.max(0, escena)].vista} piezas={ESCENAS[Math.max(0, escena)].piezas} placa="ABC-123-D" vidrio="SE VENDE"
          />
        </div>
        {ESCENAS.map(({ titulo, texto }, n) => (
          <article key={titulo} className={`escena ${n === escena ? 'aqui' : ''}`}><div><h2>{titulo}</h2><p>{texto}</p></div></article>
        ))}
      </section>

      <section className="franja en-noche">
        <p className="precio-gigante">$49 <small>por auto,<br />un solo pago</small></p>
        <p className="nota">Desbloquea el reporte completo desde $49 MXN: le pregunta al SAT por la factura y compara el precio. Todo lo demás es gratis y sin registrarte.</p>
        <Link to="/precios" className="secondary">Ver qué incluye</Link>
      </section>

      <section className="franja en-crema preguntas">
        <h2>Preguntas</h2>
        {PREGUNTAS.map(([pregunta, respuesta]) => (
          <details key={pregunta}><summary>{pregunta}</summary><p>{respuesta}</p></details>
        ))}
        <div className="instalar"><InstalarApp /></div>
        <footer className="footer">
          <p>Hecho en México. Informa; no sustituye la revisión de tu mecánico.</p>
          <p className="footer-links"><Link to="/privacidad">Aviso de Privacidad</Link><Link to="/terminos">Términos y Condiciones</Link></p>
        </footer>
      </section>

      {(abierto === 'placa' || abierto === 'factura') && (
        <Captura tipo={abierto} onListo={(id) => navigate(`/auto/${id}`)} onClose={() => setAbierto(null)} />
      )}
      {abierto === 'enfrente' && (
        <ElegirAuto autos={autos} onElegir={frenteA} onNuevo={() => frenteA(crear())} onClose={() => setAbierto(null)} />
      )}
    </Pantalla>
  )
}

/** Qué escena va pasando: -1 antes de llegar a la primera. */
function useEscena() {
  const caja = useRef(null)
  const [escena, setEscena] = useState(-1)
  useEffect(() => {
    const medir = () => {
      if (!caja.current) return // al cambiar de pantalla todavía llega un último aviso de que se movió
      const alto = window.innerHeight, escenas = [...caja.current.querySelectorAll('.escena')]
      const pasadas = escenas.filter((e) => e.getBoundingClientRect().bottom < alto * 0.98).length
      setEscena(caja.current.getBoundingClientRect().top > alto * 0.45 ? -1 : Math.min(escenas.length - 1, pasadas))
    }
    medir()
    window.addEventListener('scroll', medir, { passive: true })
    window.addEventListener('resize', medir)
    return () => { window.removeEventListener('scroll', medir); window.removeEventListener('resize', medir) }
  }, [])
  return [caja, escena]
}
