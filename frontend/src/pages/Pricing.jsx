import { Link } from 'react-router-dom'
import {
  CheckCircle2, ScanLine, ShieldCheck, Zap,
  ArrowRight, MessageCircle,
} from 'lucide-react'

/**
 * Página /precios — los 2 tiers de pago único (basic / premium).
 *
 * Los planes mensuales (`search` y `dealer`) se retiraron de la venta el
 * 30-dic-2026: el pago sólo activaba un aviso en el tablero y no entregaba
 * los reportes, la API, las cuentas ni las alertas que se anunciaban. No
 * volver a publicarlos sin esas funciones y sus pruebas.
 */
export default function Pricing() {
  return (
    <main>
      <section className="hero" style={{ paddingTop: 'var(--space-12)', paddingBottom: 'var(--space-8)' }}>
        <span className="hero-eyebrow">
          <ShieldCheck size={14} strokeWidth={2.5} />
          Precios transparentes · Sin suscripción
        </span>
        <h1>
          Paga sólo cuando <span className="accent">desbloqueas el reporte</span>
        </h1>
        <p className="tagline">
          Preview siempre gratis. Pago único por reporte, sin cargos
          mensuales.
        </p>
      </section>

      <section className="pricing-grid">
        {/* Basic */}
        <article className="pricing-tier">
          <div className="pricing-icon"><ScanLine size={28} /></div>
          <h3>Básico</h3>
          <div className="pricing-price">
            <span className="amount">$49</span>
            <span className="period">MXN / reporte</span>
          </div>
          <p className="pricing-tagline">Para revisar 1 auto antes de comprarlo.</p>
          <ul className="pricing-features">
            <li><CheckCircle2 size={16} /> Score de riesgo + REPUVE básico</li>
            <li><CheckCircle2 size={16} /> Análisis del anuncio con IA (~50 comparables, fotos, descripción)</li>
            <li><CheckCircle2 size={16} /> Escaneo de VIN físico cuando veas el auto</li>
            <li><CheckCircle2 size={16} /> Reporte PDF descargable</li>
            <li><CheckCircle2 size={16} /> 6 links gob.mx pre-llenados</li>
          </ul>
          <Link to="/" className="primary big tier-cta">
            Empezar con un reporte <ArrowRight size={18} />
          </Link>
        </article>

        {/* Premium */}
        <article className="pricing-tier">
          <div className="pricing-icon"><Zap size={28} /></div>
          <h3>Premium</h3>
          <div className="pricing-price">
            <span className="amount">$99</span>
            <span className="period">MXN / reporte</span>
          </div>
          <p className="pricing-tagline">Lo del Básico + asesoría personal.</p>
          <ul className="pricing-features">
            <li><CheckCircle2 size={16} /> Todo lo de Básico</li>
            <li><CheckCircle2 size={16} /> Soporte por <strong>WhatsApp directo</strong> con Christian (24h SLA)</li>
            <li><CheckCircle2 size={16} /> Te ayudamos a interpretar el reporte si tienes dudas</li>
            <li><CheckCircle2 size={16} /> Lista personalizada de preguntas para el vendedor</li>
          </ul>
          <Link to="/" className="primary big tier-cta">
            Empezar Premium <ArrowRight size={18} />
          </Link>
        </article>

      </section>

      <section className="section">
        <span className="section-eyebrow">Comparativa rápida</span>
        <h2 className="section-title">¿Cuál tier me sirve?</h2>

        <div className="pricing-compare">
          <div className="compare-row compare-head">
            <div></div>
            <div>Básico</div>
            <div>Premium</div>
          </div>
          <div className="compare-row">
            <div>Reportes</div>
            <div>1</div>
            <div>1</div>
          </div>
          <div className="compare-row">
            <div>Costo unitario efectivo</div>
            <div>$49</div>
            <div>$99</div>
          </div>
          <div className="compare-row">
            <div>WhatsApp directo</div>
            <div>—</div>
            <div>✓</div>
          </div>
        </div>
      </section>

      <section className="final-cta">
        <h2>Empieza con el preview gratis</h2>
        <p>
          Escanea cualquier placa, recibe el score y los datos REPUVE
          básicos. Sin tarjeta, sin email. Decides después si pagas.
        </p>
        <Link to="/" className="primary big">
          <ScanLine size={20} strokeWidth={2.4} />
          Escanear placa ahora
        </Link>
      </section>

      <section className="section faq">
        <h2 className="section-title">Dudas comunes sobre los planes</h2>
        <div className="faq-list">
          <details>
            <summary>¿Sustituye el reporte una revisión mecánica profesional?</summary>
            <p>
              No. Verificarro detecta fraudes documentales, fotos manipuladas,
              precios fuera de mercado y placa clonada. Una revisión mecánica
              sigue siendo necesaria — pero ya no vas a perder el tiempo
              llevando al taller un auto que viene mal de origen.
            </p>
          </details>
        </div>
      </section>

      <footer className="footer">
        <p>
          <CheckCircle2 size={12} style={{ display: 'inline', verticalAlign: '-2px' }} />
          {' '}Verificarro · Hecho en México 🇲🇽 · Pagos vía Mercado Pago.
        </p>
        <p className="muted small">
          ¿Dudas?{' '}
          <a href="mailto:hola@verificarro.mx">
            <MessageCircle size={12} style={{ verticalAlign: '-2px' }} /> hola@verificarro.mx
          </a>
        </p>
      </footer>
    </main>
  )
}
