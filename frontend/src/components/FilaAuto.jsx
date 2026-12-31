import { Link } from 'react-router-dom'
import { ChevronRight } from 'lucide-react'
import { nombreDe } from '../lib/expediente.js'
import { evaluar } from '../lib/semaforo.js'
import { IconoColor } from './Semaforo.jsx'

/** Un auto en una lista: su color, su nombre y cuánto le falta. Con `onClick` es botón; si no, abre el auto. */
export function FilaAuto({ auto, onClick }) {
  const { color, titulo, esenciales } = evaluar(auto)
  const contenido = (
    <>
      <IconoColor color={color} />
      <span className="fila-texto">
        <strong>{nombreDe(auto)}</strong>
        <small>{titulo} · {esenciales.hechas} de {esenciales.total} esenciales</small>
      </span>
      <ChevronRight size={20} aria-hidden="true" />
    </>
  )
  return onClick
    ? <button type="button" className="fila" onClick={onClick}>{contenido}</button>
    : <Link className="fila" to={`/auto/${auto.id}`}>{contenido}</Link>
}
