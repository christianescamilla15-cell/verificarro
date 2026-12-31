import { Link } from 'react-router-dom'
import { ChevronRight } from 'lucide-react'
import BotonBorrar from '../components/BotonBorrar.jsx'
import InstalarApp from '../components/InstalarApp.jsx'
import { useAuth } from '../hooks/useAuth.js'
import { borrarTodo, useAutos } from '../lib/expediente.js'

const Fila = ({ a, texto, detalle }) => (
  <li>
    <Link className="fila" to={a}>
      <span className="fila-texto"><strong>{texto}</strong>{detalle && <small>{detalle}</small>}</span>
      <ChevronRight size={18} aria-hidden="true" />
    </Link>
  </li>
)

export default function Cuenta() {
  const { user, loading, logout } = useAuth()
  const autos = useAutos()
  return (
    <main className="pagina">
      <h1>Cuenta</h1>
      <p className="muted">
        {user ? user.email : 'No necesitas cuenta para revisar autos. Entra con tu correo sólo si quieres ver los reportes que compraste.'}
      </p>
      <InstalarApp />
      <ul className="pendientes">
        {!loading && (user
          ? <Fila a="/dashboard" texto="Mis reportes comprados" />
          : <Fila a="/login" texto="Iniciar sesión" detalle="Sin contraseña: te mandamos una liga" />)}
        <Fila a="/precios" texto="Precios" detalle="Desde $49 por auto, sin mensualidades" />
        <Fila a="/privacidad" texto="Aviso de Privacidad" />
        <Fila a="/terminos" texto="Términos y Condiciones" />
      </ul>
      <p className="muted small">¿Dudas? Escríbenos a <a href="mailto:hola@verificarro.mx">hola@verificarro.mx</a></p>
      {user && <button className="secondary ancho" onClick={logout}>Cerrar sesión</button>}
      {autos.length > 0 && (
        <BotonBorrar
          texto="Borrar mis autos de este teléfono" onBorrar={borrarTodo}
          aviso={`Se borran ${autos.length === 1 ? 'el auto' : `los ${autos.length} autos`} y todo lo que juntaste. No se puede recuperar.`}
        />
      )}
    </main>
  )
}
