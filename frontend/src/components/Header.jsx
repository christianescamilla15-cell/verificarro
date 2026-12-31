import { Link } from 'react-router-dom'
import Menu from './Menu.jsx'

export default function Header() {
  return (
    <header className="site-header">
      <Link to="/" className="brand" aria-label="Verificarro inicio">Verific<i>a</i>rro</Link>
      <Menu lugar="arriba" />
    </header>
  )
}
