import { useState } from 'react'
import { api } from '../lib/api.js'
import { cambiar } from '../lib/expediente.js'
import { cuerpoDelReporte, tituloDelCobro } from '../lib/reporte.js'
import { registrar, visitante } from '../lib/seguimiento.js'
import LoQueTrae from './LoQueTrae.jsx'
import Ventana from './Ventana.jsx'
import WhatsAppButton from './WhatsAppButton.jsx'

const PLANES = [
  { id: 'basic', nombre: 'Básico', precio: 49, texto: 'El reporte y su PDF' },
  { id: 'premium', nombre: 'Premium', precio: 99, texto: 'Y te ayudamos a leerlo' },
]

/**
 * Pide el correo y abre Mercado Pago. Antes de cobrar manda todo lo que se juntó del auto (`cuerpoDelReporte`), porque
 * el pago sólo lleva el id de ese registro: lo que no vaya ahí no sale en el reporte.
 */
export default function PaywallModal({ auto, onClose }) {
  const [email, setEmail] = useState('')
  const [tier, setTier] = useState('basic')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  async function handleUnlock(e) {
    e.preventDefault()
    setError(null)
    if (!email || !email.includes('@')) {
      setError('Escribe tu correo: ahí te mandamos el reporte.')
      return
    }
    setLoading(true)
    const previo = await api.post('/api/scan/plate', cuerpoDelReporte(auto))
    const res = previo.ok ? await api.post('/api/payments/checkout', {
      report_id: previo.data.report_id,
      payer_email: email,
      listing_url: auto.anuncio?.liga || null,
      tier,
      title_hint: tituloDelCobro(auto),
      visitante: visitante(),
    }) : previo
    setLoading(false)
    if (!res.ok) {
      setError(res.error || 'No pudimos iniciar el pago. Intenta de nuevo.')
      return
    }
    // Guardamos el polling_token (MOD-005) en localStorage antes del
    // redirect a MP. Cuando MP devuelva al user a /checkout/success
    // con ?external_reference=X, el polling lee el token desde localStorage.
    try {
      localStorage.setItem(
        `verificarro_polling_${res.data.external_reference}`,
        res.data.polling_token,
      )
    } catch { /* localStorage en modo privado puede fallar — ignorable */ }
    cambiar(auto.id, { pagos: [...auto.pagos, res.data.external_reference] })
    registrar('pago_iniciado', { monto: res.data.amount_mxn, moneda: 'MXN', plan: tier })
    window.location.href = res.data.init_point
  }

  return (
    <Ventana titulo="Reporte completo" className="de-pago" onClose={onClose}>
      <form onSubmit={handleUnlock} className="paywall-form">
        <div className="tier-select">
          {PLANES.map(({ id, nombre, precio, texto }) => (
            <label key={id} className={`tier ${tier === id ? 'active' : ''}`}>
              <input type="radio" name="tier" value={id} checked={tier === id} onChange={() => setTier(id)} />
              <strong>{nombre}</strong>
              <b>${precio}</b>
              <small>{texto}</small>
            </label>
          ))}
        </div>
        <LoQueTrae auto={auto} />
        <label>
          Tu correo (ahí te llega el reporte)
          <input type="email" required placeholder="tu@email.com" value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button type="submit" className="primary" disabled={loading}>
          {loading ? 'Abriendo Mercado Pago…' : `Pagar $${PLANES.find((p) => p.id === tier).precio}`}
        </button>
        <p className="micro-trust">Pagas en Mercado Pago: tarjeta, OXXO o SPEI</p>
        {tier === 'premium' && <WhatsAppButton variant="inline" label="Ver por dónde te ayudamos" />}
      </form>
    </Ventana>
  )
}
