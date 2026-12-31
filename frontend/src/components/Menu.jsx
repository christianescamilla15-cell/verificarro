import { NavLink } from 'react-router-dom'
import { BookOpen, Car, Home, User } from 'lucide-react'

const OPCIONES = [
  { a: '/', texto: 'Inicio', Icono: Home, end: true },
  { a: '/autos', texto: 'Mis autos', Icono: Car },
  { a: '/guia', texto: 'Guía', Icono: BookOpen },
  { a: '/cuenta', texto: 'Cuenta', Icono: User },
]

/** Las cuatro secciones. En el celular va fijo abajo; en pantallas grandes, en el encabezado. */
export default function Menu({ lugar }) {
  return (
    <nav className={`menu menu-${lugar}`} aria-label="Secciones">
      {OPCIONES.map(({ a, texto, Icono, end }) => (
        <NavLink key={a} to={a} end={end}><Icono size={22} strokeWidth={2.2} aria-hidden="true" />{texto}</NavLink>
      ))}
    </nav>
  )
}
