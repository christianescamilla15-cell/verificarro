import { Link } from 'react-router-dom'
import { nombreDe } from '../lib/expediente.js'
import { evaluar } from '../lib/semaforo.js'

/** Un auto en una lista: del color de su resultado, con su nombre, cómo va y su placa. Con `onClick` es botón; si no, lo abre. */
export function FilaAuto({ auto, onClick, antes }) {
  const { color, titulo, esenciales } = evaluar(auto)
  const nombre = nombreDe(auto)
  const contenido = (
    <>
      <span className="fila-texto">
        {antes && <small>{antes}</small>}
        <strong>{nombre}</strong>
        <small>{titulo} · {esenciales.hechas} de {esenciales.total} esenciales</small>
      </span>
      {auto.placa && !nombre.startsWith('Placa') && <span className="placa">{auto.placa}</span>}
    </>
  )
  return onClick
    ? <button type="button" className={`fila es-${color}`} onClick={onClick}>{contenido}</button>
    : <Link className={`fila es-${color}`} to={`/auto/${auto.id}`}>{contenido}</Link>
}
