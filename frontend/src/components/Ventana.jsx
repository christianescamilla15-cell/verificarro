import { useId, useRef } from 'react'
import { useModalA11y } from '../hooks/useModalA11y.js'

/** Hoja encima de la página: se cierra con Escape, con la X o tocando afuera. */
export default function Ventana({ titulo, onClose, className = '', children }) {
  const id = useId()
  const caja = useRef(null)
  useModalA11y(caja, onClose)
  return (
    <div className="vin-scanner-overlay" role="dialog" aria-modal="true" aria-labelledby={id} onClick={onClose}>
      <div className={`vin-scanner ${className}`} ref={caja} onClick={(e) => e.stopPropagation()}>
        <div className="vin-scanner-header">
          <h2 id={id}>{titulo}</h2>
          <button type="button" onClick={onClose} className="close-btn" aria-label="Cerrar" />
        </div>
        {children}
      </div>
    </div>
  )
}
