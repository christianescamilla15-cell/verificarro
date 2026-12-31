import { Link } from 'react-router-dom'
import BotonBorrar from '../components/BotonBorrar.jsx'
import InstalarApp from '../components/InstalarApp.jsx'
import Pantalla from '../components/Pantalla.jsx'
import { useAuth } from '../hooks/useAuth.js'
import { borrarTodo, useAutos } from '../lib/expediente.js'

const Fila = ({ a, texto, detalle }) => (
  <li><Link to={a}><span className="fila-texto"><strong>{texto}</strong>{detalle && <small>{detalle}</small>}</span></Link></li>
)

export default function Cuenta() {
  const { user, loading, logout } = useAuth()
  const autos = useAutos()
  return (
    <Pantalla fondo="crema">
      <h1>Cuenta</h1>
      <p className="nota">
        {user ? user.email : 'No la necesitas para revisar autos. Entra con tu correo sólo si quieres ver los reportes que compraste.'}
      </p>
      <ul className="pendientes">
        {!loading && (user
          ? <Fila a="/dashboard" texto="Mis reportes comprados" />
          : <Fila a="/login" texto="Iniciar sesión" detalle="Sin contraseña: te mandamos una liga" />)}
        <Fila a="/precios" texto="Precios" detalle="Desde $49 por auto, sin mensualidades" />
        <Fila a="/privacidad" texto="Aviso de Privacidad" />
        <Fila a="/terminos" texto="Términos y Condiciones" />
      </ul>
      <div className="final">
        <InstalarApp />
        <p>¿Dudas? Escríbenos a <a href="mailto:hola@verificarro.mx">hola@verificarro.mx</a></p>
        {user && <button className="secondary ancho" onClick={logout}>Cerrar sesión</button>}
        {autos.length > 0 && (
          <BotonBorrar
            texto="Borrar mis autos de este teléfono" onBorrar={borrarTodo}
            aviso={`Se borran ${autos.length === 1 ? 'el auto' : `los ${autos.length} autos`} y todo lo que juntaste. No se puede recuperar.`}
          />
        )}
      </div>
    </Pantalla>
  )
}
