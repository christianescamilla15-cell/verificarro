import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api, setToken } from '../lib/api.js'
import Pantalla from '../components/Pantalla.jsx'
import Spinner from '../components/Spinner.jsx'

export default function AuthVerify() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [error, setError] = useState(null)

  useEffect(() => {
    const email = params.get('email')
    const token = params.get('token')
    if (!email || !token) {
      setError('A la liga le falta un pedazo')
      return
    }
    let mounted = true
    api.post('/api/auth/verify', { email, token }).then((res) => {
      if (!mounted) return
      if (!res.ok) {
        setError(res.error || 'Esa liga ya no sirve')
        return
      }
      setToken(res.data.access_token)
      // Hard reload para que useAuth re-fetch /me con el token nuevo
      window.location.href = '/'
    })
    return () => { mounted = false }
  }, [params, navigate])

  return (
    <Pantalla fondo={error ? 'amarillo' : 'celeste'} className="auth-card">
      {error ? (
        <>
          <h1>{error}</h1>
          <a href="/login" className="primary">Pedir otra liga</a>
        </>
      ) : <Spinner message="Revisando tu liga…" />}
    </Pantalla>
  )
}
