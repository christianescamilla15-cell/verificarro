import { FilaAuto } from './FilaAuto.jsx'
import Ventana from './Ventana.jsx'

/** «¿De cuál auto es?», cuando ya hay autos guardados y no se puede adivinar. */
export default function ElegirAuto({ autos, onElegir, onNuevo, onClose, titulo = '¿De cuál auto es?' }) {
  return (
    <Ventana titulo={titulo} onClose={onClose}>
      <ul className="lista-autos">
        {autos.map((auto) => <li key={auto.id}><FilaAuto auto={auto} onClick={() => onElegir(auto.id)} /></li>)}
      </ul>
      <button className="secondary ancho" onClick={onNuevo}>Es otro auto</button>
    </Ventana>
  )
}
