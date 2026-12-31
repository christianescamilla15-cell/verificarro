import { useState } from 'react'
import Carro from '../carro/Carro.jsx'
import Pantalla from '../components/Pantalla.jsx'
import { api } from '../lib/api.js'

export default function Login() {
  const [email, setEmail] = useState('')
  const [loading, setLoading] = useState(false)
  const [sent, setSent] = useState(false)
  const [error, setError] = useState(null)

  async function submit(e) {
    e.preventDefault()
    setLoading(true)
    setError(null)
    const res = await api.post('/api/auth/request-link', { email })
    setLoading(false)
    if (!res.ok) {
      setError(res.error || 'No pudimos mandar la liga.')
      return
    }
    setSent(true)
  }

  return (
    <Pantalla fondo="celeste" className="auth-card">
      <div className="escenario"><Carro vista="atras" vidrio="" /></div>
      {sent ? (
        <>
          <h1>Revisa tu correo</h1>
          <p>Mandamos una liga a <strong>{email}</strong>. Sirve 15 minutos. Si no llega, busca en correo no deseado.</p>
          <button className="link-button" onClick={() => setSent(false)}>Cambiar el correo</button>
        </>
      ) : (
        <>
          <h1>Iniciar sesión</h1>
          <form onSubmit={submit}>
            <label>
              Tu correo
              <input type="email" required placeholder="tu@email.com" value={email} onChange={(e) => setEmail(e.target.value)} />
            </label>
            {error && <p className="error" role="alert">{error}</p>}
            <button type="submit" className="primary" disabled={loading || !email}>{loading ? 'Mandando…' : 'Mándame la liga'}</button>
          </form>
          <p>Sin contraseña: te llega una liga para entrar.</p>
        </>
      )}
    </Pantalla>
  )
}
