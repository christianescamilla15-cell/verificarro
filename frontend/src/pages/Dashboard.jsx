import { useEffect, useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import Pantalla from '../components/Pantalla.jsx'
import { api } from '../lib/api.js'
import { useAuth } from '../hooks/useAuth.js'

/** Los reportes de la cuenta, en una sola petición. Sin sesión, a iniciar sesión. */
export default function Dashboard() {
  const { user, loading: authLoading } = useAuth()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (authLoading || !user) return
    let cancelled = false
    ;(async () => {
      const res = await api.get('/api/auth/me/dashboard')
      if (cancelled) return
      if (!res.ok) {
        setError(res.error || 'No pudimos cargar el tablero.')
        setLoading(false)
        return
      }
      setData(res.data)
      setLoading(false)
    })()
    return () => { cancelled = true }
  }, [authLoading, user])

  if (authLoading) return null
  if (!user) return <Navigate to="/login" replace />

  if (loading || error) {
    return (
      <Pantalla fondo="noche">
        <h1>Tablero</h1>
        {error ? <p className="error" role="alert">{error}</p> : <p className="nota">Cargando reportes…</p>}
      </Pantalla>
    )
  }

  const { summary, subscription, reports } = data
  return (
    <Pantalla fondo="noche">
      <h1>Tablero</h1>
      <p className="nota">{user.email}</p>
      {subscription && <SubscriptionCard subscription={subscription} />}
      <section className="stats-grid">
        <StatCard label="Reportes totales" value={summary.total_reports} />
        <StatCard label="Últimos 30 días" value={summary.reports_this_month} />
        <StatCard label="Score promedio" value={summary.avg_score == null ? '—' : Math.round(summary.avg_score)} />
        <StatCard label="Reportes en rojo" value={summary.high_risk_count} />
      </section>
      {reports.length === 0 ? (
        <div className="final">
          <p>Aún no has generado ningún reporte.</p>
          <Link to="/" className="primary ancho">Revisar mi primer auto</Link>
        </div>
      ) : (
        <>
          <ul className="report-rows">{reports.map((r) => <ReportRow key={r.id} report={r} />)}</ul>
          <p className="nota">
            Has gastado <strong>${summary.spent_mxn.toLocaleString('es-MX')} MXN</strong> en{' '}
            {summary.total_reports} {summary.total_reports === 1 ? 'reporte' : 'reportes'}. Cada uno, con su PDF, está en el correo
            que te mandamos al pagarlo.
          </p>
          <Link to="/" className="primary ancho">Revisar otro auto</Link>
        </>
      )}
    </Pantalla>
  )
}

function SubscriptionCard({ subscription: { tier, active, expires_at: vence, monthly_used: usados, monthly_cap: tope } }) {
  return (
    <section className="nota">
      <h3>{tier === 'search' ? 'Búsqueda activa' : 'Dealer / Lotero'}</h3>
      <p>{active ? 'Renueva' : 'Venció'} {vence ? fecha(vence) : '—'}</p>
      <div className="usage-bar"><div className="usage-fill" style={{ width: `${tope > 0 ? Math.min(100, (usados / tope) * 100) : 0}%` }} /></div>
      <p>{usados} / {tope} reportes este periodo</p>
    </section>
  )
}

const StatCard = ({ label, value }) => (
  <div className="stat-card"><div className="stat-label">{label}</div><div className="stat-value">{value}</div></div>
)

const fecha = (cuando) => new Date(cuando).toLocaleDateString('es-MX', { day: 'numeric', month: 'short', year: 'numeric' })
const COLOR = { green: 'verde', yellow: 'amarillo', red: 'rojo' }

function ReportRow({ report: r }) {
  return (
    <li className={`report-row es-${COLOR[r.risk_level] ?? 'gris'}`}>
      <div>
        <div className="report-row-title">{[r.make, r.model, r.year].filter(Boolean).join(' ') || r.plate || r.vin || 'Sin identificar'}</div>
        <div className="report-row-meta">
          {fecha(r.created_at)}{r.plate && <> · placa <strong>{r.plate}</strong></>}{r.status === 'preview' && ' · sin pagar'}
        </div>
      </div>
      <div className="report-row-score">{r.score}</div>
    </li>
  )
}
