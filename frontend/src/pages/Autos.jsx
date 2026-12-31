import { Link } from 'react-router-dom'
import Carro from '../carro/Carro.jsx'
import { FilaAuto } from '../components/FilaAuto.jsx'
import Pantalla from '../components/Pantalla.jsx'
import { useAutos } from '../lib/expediente.js'
import { precio } from '../lib/pesos.js'

export default function Autos() {
  const autos = useAutos()
  const [ultimo] = autos
  return (
    <Pantalla fondo="noche" className="con-carro">
      <h1>Mis autos</h1>
      <div className="escenario"><Carro placa={ultimo?.placa} vidrio={ultimo?.anuncio?.precio ? precio(ultimo.anuncio.precio) : 'SE VENDE'} /></div>
      {autos.length ? (
        <>
          <ul className="lista-autos">{autos.map((auto) => <li key={auto.id}><FilaAuto auto={auto} /></li>)}</ul>
          <div className="final">
            <Link to="/" className="primary ancho">Agregar otro auto</Link>
            <p>Se guardan en este teléfono. Si borras los datos del navegador, se pierden.</p>
          </div>
        </>
      ) : (
        <div className="final">
          <p>Aquí vas a ver los autos que estés revisando, para compararlos.</p>
          <Link to="/" className="primary ancho">Checar mi primer auto</Link>
        </div>
      )}
    </Pantalla>
  )
}
