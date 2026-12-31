import { NavLink } from 'react-router-dom'

const OPCIONES = [['/', 'Inicio'], ['/autos', 'Mis autos'], ['/guia', 'Guía'], ['/cuenta', 'Cuenta']]

/** Las cuatro secciones. En el celular va fijo abajo; en pantallas grandes, en el encabezado. */
export default function Menu({ lugar }) {
  return (
    <nav className={`menu menu-${lugar}`} aria-label="Secciones">
      {OPCIONES.map(([a, texto]) => <NavLink key={a} to={a} end={a === '/'}>{texto}</NavLink>)}
    </nav>
  )
}
