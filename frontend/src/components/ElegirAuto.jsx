import { Plus } from 'lucide-react'
import { FilaAuto } from './FilaAuto.jsx'
import Ventana from './Ventana.jsx'

/** «¿De cuál auto es?», cuando ya hay autos guardados a los que les falta ese dato. */
export default function ElegirAuto({ autos, onElegir, onNuevo, onClose }) {
  return (
    <Ventana titulo="¿De cuál auto es?" onClose={onClose}>
      <ul className="lista-autos">
        {autos.map((auto) => <li key={auto.id}><FilaAuto auto={auto} onClick={() => onElegir(auto.id)} /></li>)}
      </ul>
      <button className="secondary big ancho" onClick={onNuevo}><Plus size={18} /> Es otro auto</button>
    </Ventana>
  )
}
