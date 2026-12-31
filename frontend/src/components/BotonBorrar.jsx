import { useState } from 'react'

/** Borrar en dos toques: el primero sólo pregunta. */
export default function BotonBorrar({ texto, aviso, onBorrar }) {
  const [seguro, setSeguro] = useState(false)
  if (!seguro) {
    return <button type="button" className="link-button" onClick={() => setSeguro(true)}>{texto}</button>
  }
  return (
    <div className="confirmar" role="alertdialog" aria-label={texto}>
      <p>{aviso}</p>
      <div className="actions">
        <button type="button" className="secondary" onClick={() => setSeguro(false)}>No, dejarlo</button>
        <button type="button" className="primary" onClick={onBorrar}>Sí, borrar</button>
      </div>
    </div>
  )
}
