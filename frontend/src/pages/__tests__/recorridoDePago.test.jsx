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
import { cambiar, crear, listar } from '../../lib/expediente.js'
import App from '../../App.jsx'
import AuthProvider from '../../providers/AuthProvider.jsx'

vi.mock('@vercel/analytics/react', () => ({ Analytics: () => null }))
vi.mock('@vercel/speed-insights/react', () => ({ SpeedInsights: () => null }))

const REPORTE = {
  score: 80, risk_level: 'green', summary: 'ok', listing: { title: 'Civic', make: 'Honda', model: 'Civic', year: 2018 },
  repuve: {}, invoice: { folio_fiscal_uuid: 'F-1', sat_status: 'vigente' }, price: {}, description_findings: [], photo_findings: [], seller_findings: [], questions_for_seller: [],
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
  // Con un segundo intento de pago abierto, el reporte del primero sigue encontrando su auto.
  crear({ placa: 'ABC123D', pagos: ['ref-1', 'ref-sin-pagar'] })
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
  expect(listar()[0].informe).toEqual({ ref: 'ref-1', folio: 'F-1', sat: 'vigente', nivel: 'green', score: 80 })
  primera.unmount()
  pagina()
  expect(await screen.findByRole('button', { name: /descargar pdf/i })).toBeInTheDocument()
})

const FACTURA = { folio_fiscal_uuid: 'F-1', rfc_emisor: 'AAA010101AAA', rfc_receptor: 'BBB010101BBB', total: 230000, leido_de: 'qr' }
const SIN_SAT = {
  ...REPORTE, risk_level: 'yellow', score: 69, invoice: { ...FACTURA, total_mxn: 230000, sat_status: null },
  sin_revisar: { factura: 'El SAT no contestó.', precio: 'Para saber si el precio es justo falta: el precio.', fotos: 'Las fotos sólo con la liga.' },
}

it('si el SAT no contestó cuando pagó, se le vuelve a preguntar sin otro cobro y el reporte cambia ahí mismo', async () => {
  localStorage.setItem('verificarro_polling_ref-3', 'token 3')
  crear({ placa: 'ABC123D', pagos: ['ref-3'], factura: FACTURA })
  api.get.mockResolvedValue({ ok: true, data: { status: 'paid', report_status: 'unlocked', report_json: SIN_SAT } })
  render(<MemoryRouter initialEntries={['/checkout/success?external_reference=ref-3']}><CheckoutSuccess /></MemoryRouter>)
  api.post.mockResolvedValueOnce({ ok: false, status: 503, error: 'El SAT no contestó. Intenta otra vez en unos minutos; no te cuesta.' })
  const otraVez = await screen.findByRole('button', { name: /otra vez al SAT, sin costo/i })
  // Lo que no se revisó se dice con su motivo; nunca como «sin señales».
  expect(screen.getByText('Para saber si el precio es justo falta: el precio.')).toBeInTheDocument()
  expect(screen.getByText('Las fotos sólo con la liga.')).toBeInTheDocument()
  await userEvent.click(otraVez)
  expect(await screen.findByRole('alert')).toHaveTextContent('no te cuesta')
  api.post.mockResolvedValueOnce({ ok: true, data: { report_json: { ...SIN_SAT, risk_level: 'red', score: 39, invoice: { ...SIN_SAT.invoice, sat_status: 'cancelado' } } } })
  await userEvent.click(otraVez)
  expect(await screen.findByText(/^Cancelada/)).toBeInTheDocument()
  expect(api.post).toHaveBeenLastCalledWith('/api/payments/ref-3/sat?token=token%203')
  expect(screen.queryByRole('button', { name: /otra vez al SAT/i })).not.toBeInTheDocument()
  expect(listar()[0].informe).toMatchObject({ sat: 'cancelado', nivel: 'red', score: 39 })
})

it('en la guía, a quien ya pagó por esa factura no se le vuelve a cobrar; por otra factura sí', async () => {
  const informe = { ref: 'ref-4', folio: 'F-1', sat: null, nivel: 'yellow', score: 69 }
  const id = crear({ placa: 'ABC123D', pagos: ['ref-4'], factura: FACTURA, informe })
  const guia = () => render(<MemoryRouter initialEntries={[`/auto/${id}/revisar?paso=factura`]}><AuthProvider><App /></AuthProvider></MemoryRouter>)
  const primera = guia()
  expect(await screen.findByRole('button', { name: /otra vez al SAT, sin costo/i })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /\$49/ })).not.toBeInTheDocument()
  primera.unmount()
  cambiar(id, { factura: { ...FACTURA, folio_fiscal_uuid: 'F-2' } })
  guia()
  expect(await screen.findByRole('button', { name: /\$49/ })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /sin costo/i })).not.toBeInTheDocument()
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
