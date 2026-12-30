import { useId, useState } from 'react'
import { enviarRetro, hayMaquina } from '../lib/seguimiento.js'

/**
 * «¿Qué te faltó o qué no te sirvió?» — la opinión del comprador, en el momento.
 * Sólo se muestra si hay a dónde mandarla (VITE_MAQUINA_URL).
 */
export default function Retro() {
  const id = useId()
  const [calificacion, setCalificacion] = useState(0)
  const [texto, setTexto] = useState('')
  const [correo, setCorreo] = useState('')
  const [estado, setEstado] = useState('listo') // listo | enviando | enviado | fallo

  if (!hayMaquina()) return null
  if (estado === 'enviado') {
    return <p className="retro muted" role="status">Gracias. Lo leemos hoy mismo.</p>
  }

  async function enviar(e) {
    e.preventDefault()
    setEstado('enviando')
    setEstado(await enviarRetro({ calificacion, texto, correo }) ? 'enviado' : 'fallo')
  }

  return (
    <form className="report-section retro" onSubmit={enviar}>
      <h2>¿Qué te faltó o qué no te sirvió?</h2>
      <fieldset className="retro-notas">
        <legend className="muted small">¿Qué tan útil fue? (1 nada, 5 mucho)</legend>
        {[1, 2, 3, 4, 5].map((n) => (
          <label key={n} className={calificacion === n ? 'activa' : ''}>
            <input
              type="radio" name={`${id}-nota`} value={n}
              checked={calificacion === n} onChange={() => setCalificacion(n)}
            />
            {n}
          </label>
        ))}
      </fieldset>
      <label htmlFor={`${id}-texto`} className="small">Cuéntanos (sin placas ni datos de otras personas)</label>
      <textarea
        id={`${id}-texto`} rows={3} maxLength={1000}
        value={texto} onChange={(e) => setTexto(e.target.value)}
      />
      <label htmlFor={`${id}-correo`} className="small">Tu correo, si quieres que te contestemos (opcional)</label>
      <input
        id={`${id}-correo`} type="email" maxLength={254}
        value={correo} onChange={(e) => setCorreo(e.target.value)}
      />
      <button
        type="submit" className="secondary"
        disabled={estado === 'enviando' || (!calificacion && !texto.trim())}
      >
        {estado === 'enviando' ? 'Enviando…' : 'Enviar'}
      </button>
      {estado === 'fallo' && <p className="error" role="alert">No se pudo enviar. Intenta otra vez.</p>}
    </form>
  )
}
