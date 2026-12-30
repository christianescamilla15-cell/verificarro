import { afterEach, expect, it, vi } from 'vitest'

const URL_SAT = 'https://verificacfdi.facturaelectronica.sat.gob.mx/default.aspx?id=ABC&re=R1&rr=R2&tt=1.00&fe=x=='
const jsqr = vi.fn()
vi.mock('jsqr', () => ({ default: (...a) => jsqr(...a) }))

const lienzo = { width: 2, height: 2, getContext: () => ({ getImageData: () => ({ data: [], width: 2, height: 2 }) }) }

async function cargar() {
  vi.resetModules()
  return import('../leerQr.js')
}
afterEach(() => { vi.unstubAllGlobals(); jsqr.mockReset() })

it('distingue el QR de una factura de cualquier otro', async () => {
  const { esQrDeFactura } = await cargar()
  expect(esQrDeFactura(URL_SAT)).toBe(true)
  expect(esQrDeFactura('?re=R1&rr=R2&tt=0000001.000000&id=ABC')).toBe(true)
  expect(esQrDeFactura('https://verificacfdi.facturaelectronica.sat.gob.mx.ejemplo.com/?id=1&re=2&rr=3&tt=4')).toBe(false)
  expect(esQrDeFactura('https://wa.me/5215500000000')).toBe(false)
  expect(esQrDeFactura(URL_SAT + 'x'.repeat(600))).toBe(false)
  expect(esQrDeFactura(null)).toBe(false)
})

it('usa el lector del teléfono si lo trae', async () => {
  class Nativo {
    static getSupportedFormats = async () => ['qr_code']
    detect = async () => [{ rawValue: 'otra cosa' }, { rawValue: URL_SAT }]
  }
  vi.stubGlobal('BarcodeDetector', Nativo)
  const { leerQrDeFactura } = await cargar()
  expect(await leerQrDeFactura(lienzo)).toBe(URL_SAT)
  expect(jsqr).not.toHaveBeenCalled()
})

it('sin lector propio usa jsQR, y una falla no truena la cámara', async () => {
  vi.stubGlobal('BarcodeDetector', undefined)
  const { leerQrDeFactura } = await cargar()
  jsqr.mockReturnValueOnce(null).mockReturnValueOnce({ data: URL_SAT }).mockImplementationOnce(() => { throw new Error('x') })
  expect(await leerQrDeFactura(lienzo)).toBeNull()
  expect(await leerQrDeFactura(lienzo)).toBe(URL_SAT)
  expect(await leerQrDeFactura(lienzo)).toBeNull()
})
