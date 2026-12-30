import { beforeEach, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

vi.mock('../../lib/api.js', () => ({
  api: { get: vi.fn(), post: vi.fn() }, downloadPdf: vi.fn(), getToken: vi.fn(), warmupBackend: vi.fn(),
}))

import { api } from '../../lib/api.js'
import PaywallModal from '../../components/PaywallModal.jsx'
import PlateScanner from '../../components/PlateScanner.jsx'
import ReportView from '../Report.jsx'

const FACTURA = {
  folio_fiscal_uuid: 'ABCD1234-EF56-7890-ABCD-EF1234567890', rfc_emisor: 'AAA010101AAA', rfc_receptor: 'BBB020202BB1',
  total: 250000.5, marca: 'Honda', modelo: 'Civic', ano: '2018', leido_de: 'qr',
}

beforeEach(() => api.post.mockReset())

async function subirFactura(factura, onResult = () => {}) {
  api.post.mockResolvedValueOnce({
    ok: true, data: { detected_type: 'invoice', report_id: '', invoice_extra: factura },
  })
  const { container } = render(<PlateScanner onResult={onResult} onClose={() => {}} />)
  const foto = new File(['foto'], 'factura.jpg', { type: 'image/jpeg' })
  await userEvent.upload(container.querySelector('input[type=file]'), foto)
  await screen.findByText(/detectamos una factura/i)
}

it('la factura leída viaja con la placa que se escribe después', async () => {
  const onResult = vi.fn()
  await subirFactura(FACTURA, onResult)
  expect(screen.getByText('Honda Civic 2018')).toBeInTheDocument()
  expect(screen.getByText(/datos exactos/i)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /QR de la factura/i })).not.toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: /ahora escanea la placa/i }))
  await userEvent.click(screen.getByRole('button', { name: /ingresar placa manualmente/i }))
  await userEvent.type(screen.getByRole('textbox'), 'ABC123D')
  api.post.mockResolvedValueOnce({ ok: true, data: { report_id: 'rep-1' } })
  await userEvent.click(screen.getByRole('button', { name: /consultar|verificar|buscar/i }))
  await waitFor(() => expect(onResult).toHaveBeenCalled())
  expect(api.post.mock.calls[1]).toEqual(['/api/scan/plate', { manual_plate: 'ABC123D', invoice_extra: FACTURA }])
})

it('si salió de una foto pide revisar los datos y ofrece el QR', async () => {
  await subirFactura({ ...FACTURA, leido_de: 'foto', total: undefined })
  expect(screen.getByText(/revisa que sean iguales/i)).toBeInTheDocument()
  expect(screen.getByText(/hacen falta el folio/i)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /QR de la factura/i })).toBeInTheDocument()
})

it('al pagar no pide otra vez el folio si ya tenemos la factura', () => {
  const { rerender } = render(<PaywallModal reportId="r" conFactura onClose={() => {}} />)
  expect(screen.getByText(/ya tenemos tu factura/i)).toBeInTheDocument()
  expect(screen.queryByLabelText(/folio de la factura/i)).not.toBeInTheDocument()
  rerender(<PaywallModal reportId="r" onClose={() => {}} />)
  expect(screen.getByLabelText(/folio de la factura/i)).toBeInTheDocument()
})

it.each([
  ['vigente', /Vigente: el SAT la tiene/],
  ['cancelado', /Cancelada: no respalda/],
  ['no_coincide', /No coincide: el folio existe/],
  ['no_encontrado', /No encontrada: el SAT no tiene/],
  [null, /Sin revisar\. Consúltala tú/],
])('el reporte dice qué contestó el SAT: %s', (estado, texto) => {
  render(<ReportView pago={{}} reportData={{
    score: 80, risk_level: 'green', summary: 'ok', listing: {}, repuve: {}, price: {}, description_findings: [],
    photo_findings: [], seller_findings: [], questions_for_seller: [],
    invoice: { folio_fiscal_uuid: FACTURA.folio_fiscal_uuid, sat_status: estado },
  }} />)
  expect(screen.getByText(texto)).toBeInTheDocument()
  expect(screen.queryByText(/próxima feature|próximamente/i)).not.toBeInTheDocument()
})
