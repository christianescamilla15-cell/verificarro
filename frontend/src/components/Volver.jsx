import { Link } from 'react-router-dom'

export default function Volver({ a, children = 'Volver' }) {
  return <Link to={a} className="volver">{children}</Link>
}
