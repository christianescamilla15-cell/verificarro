import { Component, lazy, Suspense, useEffect } from 'react'
import { Navigate, Route, Routes, useLocation, useNavigationType } from 'react-router-dom'
import { Analytics } from '@vercel/analytics/react'
import { SpeedInsights } from '@vercel/speed-insights/react'
import Header from './components/Header.jsx'
import Menu from './components/Menu.jsx'
import Pantalla from './components/Pantalla.jsx'
import Spinner from './components/Spinner.jsx'
import WhatsAppButton from './components/WhatsAppButton.jsx'
import { warmupBackend } from './lib/api.js'
import { registrar } from './lib/seguimiento.js'

import Landing from './pages/Landing.jsx'

// Cada pantalla se baja aparte. Las del auto se piden en cuanto abre la página: frente al auto puede no haber señal.
const FRENTE_AL_AUTO = [() => import('./pages/Auto.jsx'), () => import('./pages/Revisar.jsx'), () => import('./pages/Anuncio.jsx'), () => import('./pages/Autos.jsx')]
const [Auto, Revisar, Anuncio, Autos] = FRENTE_AL_AUTO.map(lazy)
const AuthVerify = lazy(() => import('./pages/AuthVerify.jsx'))
const CheckoutFailure = lazy(() => import('./pages/CheckoutFailure.jsx'))
const CheckoutPending = lazy(() => import('./pages/CheckoutPending.jsx'))
const CheckoutSuccess = lazy(() => import('./pages/CheckoutSuccess.jsx'))
const Cuenta = lazy(() => import('./pages/Cuenta.jsx'))
const Dashboard = lazy(() => import('./pages/Dashboard.jsx'))
const Guia = lazy(() => import('./pages/Guia.jsx'))
const Login = lazy(() => import('./pages/Login.jsx'))
const Pricing = lazy(() => import('./pages/Pricing.jsx'))
const Privacidad = lazy(() => import('./pages/Privacidad.jsx'))
const Terminos = lazy(() => import('./pages/Terminos.jsx'))

/** Si una pantalla truena o no se pudo bajar, se dice y se puede reintentar: nunca queda en blanco. */
class SiTruena extends Component {
  state = { fallo: false }
  static getDerivedStateFromError() { return { fallo: true } }
  componentDidCatch() { registrar('error', { donde: 'pantalla' }) }
  componentDidUpdate(antes) { if (this.state.fallo && antes.ruta !== this.props.ruta) this.setState({ fallo: false }) }
  render() {
    if (!this.state.fallo) return this.props.children
    return (
      <Pantalla fondo="amarillo" className="auth-card">
        <h1>Se nos atoró esta pantalla</h1>
        <p>Lo que juntaste de tus autos sigue guardado. Revisa tu señal e intenta otra vez.</p>
        <button className="primary" onClick={() => window.location.reload()}>Reintentar</button>
      </Pantalla>
    )
  }
}

export default function App() {
  // El servidor se duerme si nadie lo usa: se despierta desde aquí para que la primera lectura no tarde un minuto.
  useEffect(() => {
    warmupBackend()
    const bajar = () => FRENTE_AL_AUTO.forEach((pedir) => pedir().catch(() => {}))
    if (window.requestIdleCallback) window.requestIdleCallback(bajar, { timeout: 4000 })
    else setTimeout(bajar, 1500)
  }, [])

  const { pathname } = useLocation()
  const volviendo = useNavigationType() === 'POP'
  useEffect(() => {
    registrar('visita')
    if (!volviendo) window.scrollTo?.(0, 0) // cada pantalla empieza arriba; con «atrás» el navegador recuerda dónde iba
  }, [pathname]) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="app">
      <Header />
      <SiTruena ruta={pathname}>
      <Suspense fallback={<Pantalla><Spinner message="Cargando…" /></Pantalla>}>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/precios" element={<Pricing />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/anuncio" element={<Anuncio />} />
          <Route path="/autos" element={<Autos />} />
          <Route path="/auto/:id" element={<Auto />} />
          <Route path="/auto/:id/anuncio" element={<Anuncio />} />
          <Route path="/auto/:id/revisar" element={<Revisar />} />
          <Route path="/guia" element={<Guia />} />
          <Route path="/cuenta" element={<Cuenta />} />
          {/* La vista previa se retiró (30-dic-2026): sus ligas viejas van a la lista de autos */}
          <Route path="/preview/:reportId" element={<Navigate to="/autos" replace />} />
          <Route path="*" element={<Navigate to="/" replace />} />
          {/* Planes mensuales retirados (30-dic-2026): ligas viejas van a precios */}
          <Route path="/checkout-tier" element={<Navigate to="/precios" replace />} />
          <Route path="/login" element={<Login />} />
          <Route path="/auth/verify" element={<AuthVerify />} />
          <Route path="/checkout/success" element={<CheckoutSuccess />} />
          <Route path="/checkout/failure" element={<CheckoutFailure />} />
          <Route path="/checkout/pending" element={<CheckoutPending />} />
          <Route path="/privacidad" element={<Privacidad />} />
          <Route path="/terminos" element={<Terminos />} />
        </Routes>
      </Suspense>
      </SiTruena>
      <WhatsAppButton variant="floating" />
      <Menu lugar="abajo" />
      <Analytics />
      <SpeedInsights />
    </div>
  )
}
