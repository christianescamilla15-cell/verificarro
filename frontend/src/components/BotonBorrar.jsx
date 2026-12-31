import { useState } from 'react'
import { Trash2 } from 'lucide-react'

/** Borrar en dos toques: el primero sólo pregunta. */
export default function BotonBorrar({ texto, aviso, onBorrar }) {
  const [seguro, setSeguro] = useState(false)
  if (!seguro) {
    return <button type="button" className="link-button peligro" onClick={() => setSeguro(true)}><Trash2 size={16} /> {texto}</button>
  }
  return (
    <div className="confirmar" role="alertdialog" aria-label={texto}>
      <p>{aviso}</p>
      <div className="actions">
        <button type="button" className="secondary" onClick={() => setSeguro(false)}>No, dejarlo</button>
        <button type="button" className="secondary peligro" onClick={onBorrar}>Sí, borrar</button>
      </div>
    </div>
  )
}
