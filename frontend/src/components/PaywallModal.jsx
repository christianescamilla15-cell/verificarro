import { useRef, useState } from 'react'
import { X, Lock, AlertTriangle, ShieldCheck } from 'lucide-react'
import { api } from '../lib/api.js'
import { cambiar, nombreDe } from '../lib/expediente.js'
import { cuerpoDelReporte } from '../lib/reporte.js'
import { registrar, visitante } from '../lib/seguimiento.js'
import { useModalA11y } from '../hooks/useModalA11y.js'
import LoQueTrae from './LoQueTrae.jsx'
import WhatsAppButton from './WhatsAppButton.jsx'

/**
 * Pide el correo y abre Mercado Pago. Antes de cobrar manda todo lo que se juntó del auto (`cuerpoDelReporte`), porque
 * el pago sólo lleva el id de ese registro: lo que no vaya ahí no sale en el reporte.
 */
export default function PaywallModal({ auto, onClose }) {
  const [email, setEmail] = useState('')
  const [tier, setTier] = useState('basic')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const modalRef = useRef(null)

  // MOD-028: ESC cierra, focus trap intra-modal, restaura focus al
  // elemento que abrió el modal cuando cierra.
  useModalA11y(modalRef, onClose)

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
      title_hint: nombreDe(auto).slice(0, 60),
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
    cambiar(auto.id, { pago: { ref: res.data.external_reference, reporteId: previo.data.report_id } })
    registrar('pago_iniciado', { monto: res.data.amount_mxn, moneda: 'MXN', plan: tier })
    window.location.href = res.data.init_point
  }

  return (
    <div className="vin-scanner-overlay" role="dialog" aria-modal="true" aria-labelledby="paywall-modal-title">
      <div className="vin-scanner paywall-modal" ref={modalRef}>
        <div className="vin-scanner-header">
          <h2 id="paywall-modal-title">
            <Lock size={20} style={{ verticalAlign: '-3px', marginRight: 6, color: 'var(--accent-text)' }} />
            Reporte completo
          </h2>
          <button onClick={onClose} className="close-btn" aria-label="Cerrar">
            <X size={22} />
          </button>
        </div>

        <form onSubmit={handleUnlock} className="paywall-form">
          <label>
            Tu correo (ahí te llega el reporte)
            <input
              type="email" required
              placeholder="tu@email.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>

          <div>
            <p>Con lo que llevas, trae:</p>
            <LoQueTrae auto={auto} />
          </div>

          <div className="tier-select">
            <label className={`tier ${tier === 'basic' ? 'active' : ''}`}>
              <input
                type="radio" name="tier" value="basic"
                checked={tier === 'basic'}
                onChange={() => setTier('basic')}
              />
              <div>
                <strong>Básico — $49 MXN</strong>
                <small>El reporte completo y su PDF</small>
              </div>
            </label>
            <label className={`tier ${tier === 'premium' ? 'active' : ''}`}>
              <input
                type="radio" name="tier" value="premium"
                checked={tier === 'premium'}
                onChange={() => setTier('premium')}
              />
              <div>
                <strong>Premium — $99 MXN</strong>
                <small>Lo mismo, y te ayudamos a leerlo</small>
              </div>
            </label>
          </div>

          <button type="submit" className="primary big" disabled={loading}>
            <Lock size={18} />
            {loading ? 'Abriendo Mercado Pago…' : `Pagar $${tier === 'basic' ? 49 : 99}`}
          </button>

          {error && (
            <div className="error">
              <AlertTriangle size={16} /> {error}
            </div>
          )}
          <p className="micro-trust">
            <ShieldCheck size={12} />
            Pago seguro vía Mercado Pago · Tarjeta, OXXO, SPEI
          </p>

          {tier === 'premium' && (
            <div className="paywall-wa-hint">
              <p className="muted small" style={{ textAlign: 'center', marginBottom: 'var(--space-2)' }}>
                Premium incluye soporte directo:
              </p>
              <div style={{ display: 'flex', justifyContent: 'center' }}>
                <WhatsAppButton variant="inline" label="Vista previa del soporte WA" />
              </div>
            </div>
          )}
        </form>
      </div>
    </div>
  )
}
