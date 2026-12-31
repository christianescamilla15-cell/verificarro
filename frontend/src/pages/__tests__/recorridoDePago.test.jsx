import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'

vi.mock('../../lib/api.js', () => ({
  api: { get: vi.fn(), post: vi.fn() }, downloadPdf: vi.fn(), getToken: vi.fn(), warmupBackend: vi.fn(),
}))

import { api, downloadPdf } from '../../lib/api.js'
import CheckoutSuccess from '../CheckoutSuccess.jsx'
import PaywallModal from '../../components/PaywallModal.jsx'
import { crear, listar } from '../../lib/expediente.js'
import App from '../../App.jsx'
import AuthProvider from '../../providers/AuthProvider.jsx'

vi.mock('@vercel/analytics/react', () => ({ Analytics: () => null }))
vi.mock('@vercel/speed-insights/react', () => ({ SpeedInsights: () => null }))

const REPORTE = {
  score: 80, risk_level: 'green', summary: 'ok', listing: { title: 'Civic', make: 'Honda', model: 'Civic', year: 2018 },
  repuve: {}, invoice: { sat_status: 'vigente' }, price: {}, description_findings: [], photo_findings: [], seller_findings: [], questions_for_seller: [],
}

beforeEach(() => {
  sessionStorage.clear()
  vi.stubEnv('VITE_MAQUINA_URL', 'https://maquina.ejemplo')
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, status: 202 }))
  api.get.mockResolvedValue({ ok: false, status: 0 })
})
afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

it('el reporte pagado sobrevive a recargar la página y el PDF se pide con el pago', async () => {
  localStorage.setItem('verificarro_polling_ref-1', 'token-1')
  crear({ placa: 'ABC123D', pago: { ref: 'ref-1' } })
  api.get.mockResolvedValue({ ok: true, data: { status: 'paid', report_status: 'unlocked', report_json: REPORTE } })
  URL.createObjectURL = vi.fn(() => 'blob:x')
  URL.revokeObjectURL = vi.fn()
  downloadPdf.mockResolvedValue(new Blob())
  const pagina = () => render(
    <MemoryRouter initialEntries={['/checkout/success?external_reference=ref-1']}><CheckoutSuccess /></MemoryRouter>,
  )
  const primera = pagina()
  await userEvent.click(await screen.findByRole('button', { name: /descargar pdf/i }))
  expect(downloadPdf).toHaveBeenCalledWith({ externalRef: 'ref-1', token: 'token-1' })
  expect(listar()[0].informe).toEqual({ sat: 'vigente', score: 80 }) // lo que contestó el SAT llega al semáforo
  primera.unmount()
  pagina()
  expect(await screen.findByRole('button', { name: /descargar pdf/i })).toBeInTheDocument()
})

it('al pagar manda el id de la visita y registra pago_iniciado sin datos del comprador', async () => {
  api.post.mockResolvedValue({ ok: true, data: {
    report_id: 'rep-1', external_reference: 'ref-2', polling_token: 't', init_point: '#mp', amount_mxn: 49,
  } })
  crear({ placa: 'ABC123D' })
  render(<PaywallModal auto={listar()[0]} onClose={() => {}} />)
  await userEvent.type(screen.getByLabelText(/tu correo/i), 'comprador@ejemplo.mx')
  await userEvent.click(screen.getByRole('button', { name: /pagar/i }))
  await waitFor(() => expect(fetch).toHaveBeenCalled())
  const aviso = JSON.parse(fetch.mock.calls[0][1].body)
  expect(aviso).toMatchObject({ tipo: 'pago_iniciado', datos: { monto: 49, moneda: 'MXN', plan: 'basic' } })
  expect(JSON.stringify(aviso)).not.toMatch(/comprador|ref-2|rep-1|ABC123D/)
  expect(api.post.mock.calls[1][1].visitante).toBe(aviso.visitante)
})

it('registra la visita y el inicio del escaneo', async () => {
  render(<MemoryRouter><AuthProvider><App /></AuthProvider></MemoryRouter>)
  await userEvent.click(screen.getAllByRole('button', { name: /la placa/i })[0])
  const tipos = fetch.mock.calls.filter(([u]) => u.endsWith('/api/eventos')).map(([, o]) => JSON.parse(o.body).tipo)
  expect(tipos).toEqual(['visita', 'inicio'])
})
