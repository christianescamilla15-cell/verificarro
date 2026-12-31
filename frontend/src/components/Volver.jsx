import { Link } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'

export default function Volver({ a, children = 'Volver' }) {
  return <Link to={a} className="volver"><ArrowLeft size={18} aria-hidden="true" /> {children}</Link>
}
