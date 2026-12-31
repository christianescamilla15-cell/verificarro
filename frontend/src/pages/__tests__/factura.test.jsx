import { beforeEach, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

vi.mock('../../lib/api.js', () => ({
  api: { get: vi.fn(), post: vi.fn() }, downloadPdf: vi.fn(), getToken: vi.fn(), warmupBackend: vi.fn(),
}))

import { api } from '../../lib/api.js'
import { crear, listar } from '../../lib/expediente.js'
import { tituloDelCobro } from '../../lib/reporte.js'
import LoQueTrae from '../../components/LoQueTrae.jsx'
import PaywallModal from '../../components/PaywallModal.jsx'
import PlateScanner from '../../components/PlateScanner.jsx'
import ReportView from '../Report.jsx'

const FACTURA = {
  folio_fiscal_uuid: 'ABCD1234-EF56-7890-ABCD-EF1234567890', rfc_emisor: 'AAA010101AAA', rfc_receptor: 'BBB020202BB1',
  total: 250000.5, marca: 'Honda', modelo: 'Civic', ano: '2018', leido_de: 'qr',
}
const nada = () => {}
const autoCon = (datos) => { const id = crear(datos); return listar().find((a) => a.id === id) }

beforeEach(() => api.post.mockReset())

async function subirFactura(factura, onFactura = nada) {
  api.post.mockResolvedValueOnce({ ok: true, data: { detected_type: 'invoice', report_id: '', invoice_extra: factura } })
  render(<PlateScanner modo="factura" onFactura={onFactura} onResult={nada} onClose={nada} />)
  await userEvent.upload(screen.getByLabelText('Foto de la factura'), new File(['foto'], 'factura.jpg', { type: 'image/jpeg' }))
  await screen.findByText(/leímos la factura/i)
}

it('la factura del QR se enseña y se guarda tal cual', async () => {
  const onFactura = vi.fn()
  await subirFactura(FACTURA, onFactura)
  expect(screen.getByText('Honda Civic 2018')).toBeInTheDocument()
  expect(screen.getByText('$250,000.50 MXN')).toBeInTheDocument()
  expect(screen.getByText(/datos exactos/i)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /QR de la factura/i })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /guardar y seguir/i }))
  expect(onFactura).toHaveBeenCalledWith(FACTURA)
})

it('si salió de una foto pide revisar los datos y ofrece el QR', async () => {
  await subirFactura({ ...FACTURA, leido_de: 'foto', total: undefined })
  expect(screen.getByText(/revisa que sean iguales/i)).toBeInTheDocument()
  expect(screen.getByText(/hacen falta el folio/i)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /QR de la factura/i })).toBeInTheDocument()
})

it('la placa escrita se guarda sin preguntarle al servidor, y una mala se explica', async () => {
  const onResult = vi.fn()
  render(<PlateScanner onResult={onResult} onFactura={nada} onClose={nada} />)
  await userEvent.type(screen.getByLabelText(/escribe la placa/i), 'ab')
  await userEvent.click(screen.getByRole('button', { name: 'Seguir' }))
  expect(screen.getByRole('alert')).toHaveTextContent(/de 5 a 7 letras y números/)
  await userEvent.type(screen.getByLabelText(/escribe la placa/i), 'c-123-d')
  await userEvent.click(screen.getByRole('button', { name: 'Seguir' }))
  expect(onResult).toHaveBeenCalledWith({ plate: 'ABC123D' })
  await userEvent.click(screen.getByRole('button', { name: /tengo el NIV/i }))
  await userEvent.type(screen.getByLabelText(/^NIV de los papeles/), '19xfc2f58je000001')
  await userEvent.click(screen.getByRole('button', { name: 'Seguir' }))
  expect(onResult).toHaveBeenLastCalledWith({ vin: '19XFC2F58JE000001', delAuto: false })
  expect(api.post).not.toHaveBeenCalled()
})

it('la placa leída de una foto se enseña para corregirla antes de guardarla', async () => {
  const onResult = vi.fn()
  api.post.mockResolvedValueOnce({ ok: true, data: { plate: 'A8C1' } })
  render(<PlateScanner onResult={onResult} onFactura={nada} onClose={nada} />)
  await userEvent.upload(screen.getByLabelText('Foto de la placa'), new File(['x'], 'p.png', { type: 'image/png' }))
  const campo = await screen.findByLabelText(/esto leímos/i)
  expect(campo).toHaveValue('A8C1')
  expect(onResult).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Seguir' }))
  expect(screen.getByRole('alert')).toBeInTheDocument()
  await userEvent.clear(campo)
  await userEvent.type(campo, 'ABC123D')
  await userEvent.click(screen.getByRole('button', { name: 'Seguir' }))
  expect(onResult).toHaveBeenCalledWith({ plate: 'ABC123D' })
})

it('una foto que no se pudo leer da la razón y deja intentar otra vez', async () => {
  api.post.mockResolvedValueOnce({ ok: false, status: 400, error: 'No pude reconocer la placa.' })
  render(<PlateScanner onResult={nada} onFactura={nada} onClose={nada} />)
  await userEvent.upload(screen.getByLabelText('Foto de la placa'), new File(['x'], 'p.png', { type: 'image/png' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('No pude reconocer la placa.')
  await userEvent.click(screen.getByRole('button', { name: /intentar otra vez/i }))
  expect(screen.getByLabelText(/escribe la placa/i)).toBeInTheDocument()
})

it('antes de cobrar manda todo lo que se juntó, y guarda de qué pago es', async () => {
  const auto = autoCon({
    placa: 'ABC123D', niv: '19XFC2F58JE000001', factura: FACTURA, repuve: { is_stolen: false, sello: 'sello-1' },
    anuncio: { texto: 'Único dueño', marca: 'Honda', modelo: 'Civic', ano: 2018, precio: 230000, liga: 'https://auto.mercadolibre.com.mx/MLM-1', alertas: [] },
  })
  api.post.mockResolvedValueOnce({ ok: true, data: { report_id: 'rep-1' } })
    .mockResolvedValueOnce({ ok: true, data: { external_reference: 'ref-1', polling_token: 't', init_point: '#mp', amount_mxn: 49 } })
  render(<PaywallModal auto={auto} onClose={nada} />)
  await userEvent.type(screen.getByLabelText(/tu correo/i), 'comprador@ejemplo.mx')
  await userEvent.click(screen.getByRole('button', { name: /pagar \$49/i }))
  await waitFor(() => expect(listar()[0].pagos).toEqual(['ref-1']))
  expect(api.post.mock.calls[0]).toEqual(['/api/scan/plate', {
    manual_plate: 'ABC123D', manual_vin: '19XFC2F58JE000001', invoice_extra: FACTURA, repuve_sello: 'sello-1',
    anuncio: { marca: 'Honda', modelo: 'Civic', ano: 2018, precio: 230000, texto: 'Único dueño' },
  }])
  expect(api.post.mock.calls[1]).toMatchObject(['/api/payments/checkout', {
    report_id: 'rep-1', listing_url: 'https://auto.mercadolibre.com.mx/MLM-1', tier: 'basic', title_hint: 'Honda Civic 2018',
  }])
  expect(localStorage.getItem('verificarro_polling_ref-1')).toBe('t')
})

it('si no se pudo juntar el reporte, no se cobra', async () => {
  api.post.mockResolvedValueOnce({ ok: false, status: 0, error: 'Sin conexión al servidor' })
  render(<PaywallModal auto={autoCon({ placa: 'ABC123D' })} onClose={nada} />)
  await userEvent.type(screen.getByLabelText(/tu correo/i), 'comprador@ejemplo.mx')
  await userEvent.click(screen.getByRole('button', { name: /pagar/i }))
  expect(await screen.findByText(/sin conexión/i)).toBeInTheDocument()
  expect(api.post).toHaveBeenCalledTimes(1)
  expect(listar()[0].pagos).toEqual([])
})

it.each([
  [{ placa: 'ABC123D' }, ['pdf']],
  [{ factura: FACTURA }, ['sat', 'pdf']],
  [{ factura: { folio_fiscal_uuid: 'x' } }, ['pdf']],
  [{ anuncio: { liga: 'https://auto.mercadolibre.com.mx/MLM-1' } }, ['precio', 'fotos', 'pdf']],
  [{ repuve: { sello: 's' }, anuncio: { marca: 'Kia', modelo: 'Rio' } }, ['robo', 'pdf']],
  [{ anuncio: { marca: 'Kia', modelo: 'Rio', ano: 2019, precio: 200000 } }, ['precio', 'pdf']],
])('dice qué trae el reporte con lo que ya hay, y qué falta: %j', (datos, incluidos) => {
  render(<LoQueTrae auto={autoCon(datos)} />)
  const filas = screen.getAllByRole('listitem')
  expect(filas).toHaveLength(5)
  expect(filas.filter((f) => within(f).queryByLabelText('Incluido'))).toHaveLength(incluidos.length)
  expect(filas.filter((f) => within(f).queryByText(/para tenerlo/i))).toHaveLength(5 - incluidos.length)
})

it('al recibo de Mercado Pago nunca llega la placa ni el NIV', () => {
  expect(tituloDelCobro(autoCon({ placa: 'ABC123D', niv: '19XFC2F58JE000001' }))).toBe('Auto usado')
  expect(tituloDelCobro(autoCon({ placa: 'ABC123D', factura: FACTURA }))).toBe('Honda Civic 2018')
})

const REPORTE = {
  score: 80, risk_level: 'green', summary: 'ok', listing: {}, repuve: {}, price: {}, description_findings: [],
  photo_findings: [], seller_findings: [], questions_for_seller: [],
}

it.each([
  ['vigente', /Vigente: el SAT la tiene/],
  ['cancelado', /Cancelada: no respalda/],
  ['no_coincide', /No coincide: el folio existe/],
  ['no_encontrado', /No encontrada: el SAT no tiene/],
  [null, /Sin revisar\. Consúltala tú/],
])('el reporte dice qué contestó el SAT: %s', (estado, texto) => {
  render(<ReportView pago={{}} reportData={{ ...REPORTE, invoice: { folio_fiscal_uuid: FACTURA.folio_fiscal_uuid, sat_status: estado } }} />)
  expect(screen.getByText(texto)).toBeInTheDocument()
})

it('el reporte no presume lo que no revisó', () => {
  render(<ReportView pago={{}} reportData={REPORTE} />)
  expect(screen.getByText(/Sin consultar/)).toBeInTheDocument()
  expect(screen.queryByText(/fotos/i)).not.toBeInTheDocument()
  expect(screen.queryByText(/señales de alerta/i)).not.toBeInTheDocument()
  expect(screen.queryByText(/decoded|NHTSA|listing|p10/i)).not.toBeInTheDocument()
})
