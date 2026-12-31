import { Link } from 'react-router-dom'
import BrandMark from './BrandMark.jsx'
import Menu from './Menu.jsx'
import ThemeToggle from './ThemeToggle.jsx'

export default function Header() {
  return (
    <header className="site-header">
      <Link to="/" className="brand" aria-label="Verificarro inicio">
        <span className="brand-mark" aria-hidden="true">
          <BrandMark size={22} variant="glyph" />
        </span>
        <span>verifica<span className="brand-accent">rro</span></span>
      </Link>
      <div className="header-nav">
        <Menu lugar="arriba" />
        <ThemeToggle />
      </div>
    </header>
  )
}
