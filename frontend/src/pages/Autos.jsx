import { Link } from 'react-router-dom'
import { Car, Plus } from 'lucide-react'
import { FilaAuto } from '../components/FilaAuto.jsx'
import { useAutos } from '../lib/expediente.js'

export default function Autos() {
  const autos = useAutos()
  return (
    <main className="pagina">
      <h1>Mis autos</h1>
      {autos.length ? (
        <>
          <ul className="lista-autos">{autos.map((auto) => <li key={auto.id}><FilaAuto auto={auto} /></li>)}</ul>
          <Link to="/" className="secondary big ancho"><Plus size={18} /> Agregar otro auto</Link>
          <p className="muted small">Se guardan en este teléfono. Si borras los datos del navegador, se pierden.</p>
        </>
      ) : (
        <div className="vacio">
          <Car size={40} strokeWidth={1.6} aria-hidden="true" />
          <p>Aquí vas a ver los autos que estés revisando, para compararlos.</p>
          <Link to="/" className="primary big ancho">Checar mi primer auto</Link>
        </div>
      )}
    </main>
  )
}
