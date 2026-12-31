import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Car, ChevronRight, FileText, Megaphone, ScanLine } from 'lucide-react'
import Captura from '../components/Captura.jsx'
import ElegirAuto from '../components/ElegirAuto.jsx'
import { FilaAuto } from '../components/FilaAuto.jsx'
import InstalarApp from '../components/InstalarApp.jsx'
import { crear, useAutos } from '../lib/expediente.js'
import { registrar } from '../lib/seguimiento.js'

const OPCIONES = [
  { id: 'anuncio', Icono: Megaphone, titulo: 'El anuncio', texto: 'Pega el texto y ve si trae señales de alerta' },
  { id: 'placa', Icono: ScanLine, titulo: 'La placa', texto: 'Ve si tiene reporte de robo' },
  { id: 'factura', Icono: FileText, titulo: 'La factura', texto: 'Escanea su código QR' },
  { id: 'enfrente', Icono: Car, titulo: 'Estoy frente al auto', texto: 'Te digo qué revisar, paso a paso' },
]

const PREGUNTAS = [
  ['¿Qué es gratis y qué se paga?', 'Es gratis guardar tus autos, revisar el anuncio, saber si tiene reporte de robo y la guía completa. El reporte de $49 le pregunta al SAT por la factura, compara el precio con autos iguales, revisa las fotos y te lo junta en un PDF. Si algo ya salió mal, te lo decimos sin cobrar.'],
  ['¿Necesito registrarme?', 'No. Tus autos se guardan en este teléfono. Sólo te pedimos el correo si compras un reporte, para mandártelo.'],
  ['¿Por qué tengo que entrar yo a REPUVE?', 'Porque su página sólo atiende a personas. Te la abrimos con la placa copiada, tocas «Buscar» y nos subes el resultado. Toma medio minuto.'],
  ['¿Sustituye al mecánico?', 'No. Esto revisa papeles, identidad y señales de alerta. Del motor y la carrocería te dice tu mecánico.'],
]

/** Inicio: una sola pregunta. Todo lo demás de la página está debajo. */
export default function Landing() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const autos = useAutos()
  // El acceso directo «Escanear» de la app instalada abre `/?escanear=1`.
  const [abierto, setAbierto] = useState(params.get('escanear') === '1' ? 'factura' : null)
  const frenteA = (id) => navigate(`/auto/${id}/revisar`)

  function elegir(id) {
    registrar('inicio', { con: id })
    if (id === 'anuncio') navigate('/anuncio')
    else if (id === 'enfrente' && !autos.length) frenteA(crear())
    else setAbierto(id)
  }

  return (
    <main className="pagina">
      <section className="inicio">
        <h1>Checa tu auto antes de <span className="accent">soltar el cash</span></h1>
        <p className="tagline">Gratis, sin registrarte y desde tu celular.</p>
        {autos[0] && (
          <div className="seguir">
            <h2>Sigue donde te quedaste</h2>
            <FilaAuto auto={autos[0]} />
          </div>
        )}
        <h2 id="que-tienes">¿Qué tienes a la mano?</h2>
        <ul className="opciones" aria-labelledby="que-tienes">
          {OPCIONES.map(({ id, Icono, titulo, texto }) => (
            <li key={id}>
              <button type="button" onClick={() => elegir(id)}>
                <span className="opcion-icono"><Icono size={26} strokeWidth={2.2} aria-hidden="true" /></span>
                <span className="fila-texto"><strong>{titulo}</strong><small>{texto}</small></span>
                <ChevronRight size={20} aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
        <InstalarApp />
      </section>

      <section className="bloque">
        <h2>Cómo te cuida</h2>
        <ol className="como">
          <li><strong>Junta los datos.</strong> El anuncio, la placa, la factura: lo que tengas, en el orden que sea.</li>
          <li><strong>Te dice qué está mal y qué te falta.</strong> En palabras claras, con qué hacer en cada caso.</li>
          <li><strong>Te acompaña a ver el auto.</strong> 12 puntos, uno por pantalla. Los 4 primeros evitan los peores problemas.</li>
        </ol>
        <p className="muted">
          Desbloquea el reporte completo desde $49 MXN: le pregunta al SAT por la factura y compara el precio.{' '}
          <Link to="/precios">Ver qué incluye</Link>
        </p>
      </section>

      <section className="bloque faq">
        <h2>Preguntas frecuentes</h2>
        {PREGUNTAS.map(([pregunta, respuesta]) => (
          <details key={pregunta}><summary>{pregunta}</summary><p>{respuesta}</p></details>
        ))}
      </section>

      <footer className="footer">
        <p>Verificarro · Hecho en México. Informa; no sustituye la revisión de tu mecánico.</p>
        <p className="footer-links">
          <Link to="/privacidad">Aviso de Privacidad</Link>{' · '}<Link to="/terminos">Términos y Condiciones</Link>
        </p>
      </footer>

      {(abierto === 'placa' || abierto === 'factura') && (
        <Captura tipo={abierto} onListo={(id) => navigate(`/auto/${id}`)} onClose={() => setAbierto(null)} />
      )}
      {abierto === 'enfrente' && (
        <ElegirAuto autos={autos} onElegir={frenteA} onNuevo={() => frenteA(crear())} onClose={() => setAbierto(null)} />
      )}
    </main>
  )
}
