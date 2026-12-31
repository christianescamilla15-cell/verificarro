import { useState } from 'react'
import { preguntarOtraVezAlSat } from '../lib/reporte.js'

/** Para quien ya pagó y el SAT no contestó: se le vuelve a preguntar, sin otro cobro. */
export default function OtraVezAlSat({ referencia, onReporte }) {
  const [preguntando, setPreguntando] = useState(false)
  const [error, setError] = useState(null)

  async function preguntar() {
    setPreguntando(true)
    setError(null)
    const { reporte, error: motivo } = await preguntarOtraVezAlSat(referencia)
    setPreguntando(false)
    if (motivo) setError(motivo)
    else onReporte?.(reporte)
  }

  return (
    <>
      <button type="button" className="primary ancho" disabled={preguntando} onClick={preguntar}>
        {preguntando ? 'Preguntando…' : 'Preguntarle otra vez al SAT, sin costo'}
      </button>
      {error && <p className="error" role="alert">{error}</p>}
    </>
  )
}
