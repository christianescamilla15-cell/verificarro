import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enviarRetro, registrar, rutaLimpia, visitante } from '../seguimiento.js'
import { exigirPermisoCsp } from '../permisoCsp.js'
import { api, downloadPdf } from '../api.js'

const poner = (obj, llave, valor) => Object.defineProperty(obj, llave, { value: valor, configurable: true })
const cuerpos = () => fetch.mock.calls.map(([, o]) => JSON.parse(o.body))

beforeEach(() => {
  sessionStorage.clear()
  vi.stubEnv('VITE_MAQUINA_URL', 'https://maquina.ejemplo/')
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, status: 202 }))
  window.history.pushState({}, '', '/')
})

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
  poner(navigator, 'doNotTrack', null)
  poner(navigator, 'globalPrivacyControl', undefined)
  poner(document, 'referrer', '')
})

describe('registrar', () => {
  it('manda el contrato de la base común', () => {
    window.history.pushState({}, '', '/preview/8f3c2b1a-1111-4222-8333-944455556666?utm_source=TikTok')
    registrar('pago_iniciado', { monto: 49 })
    const [url, opciones] = fetch.mock.calls[0]
    expect(url).toBe('https://maquina.ejemplo/api/eventos')
    expect(opciones).toMatchObject({ method: 'POST', keepalive: true, credentials: 'omit' })
    expect(cuerpos()[0]).toEqual({
      apuesta: 'verificarro', tipo: 'pago_iniciado', visitante: expect.stringMatching(/^[A-Za-z0-9-]{8,64}$/),
      pagina: '/preview/:id', origen: 'tiktok', datos: { monto: 49 },
    })
  })

  it('una pestaña = una visita y un origen, sin cookies ni localStorage', () => {
    poner(document, 'referrer', 'https://www.google.com/search?q=placa+ABC123D')
    registrar('visita')
    poner(document, 'referrer', 'https://www.mercadopago.com.mx/checkout?secreto=1')
    registrar('resultado')
    const [a, b] = cuerpos()
    expect(a.origen).toBe('www.google.com')
    expect(b).toMatchObject({ visitante: a.visitante, origen: 'www.google.com' })
    expect(document.cookie).toBe('')
    expect(localStorage.length).toBe(0)
  })

  it('un utm_source que no es un nombre se descarta', () => {
    window.history.pushState({}, '', '/?utm_source=ana%40correo.mx')
    registrar('visita')
    expect(cuerpos()[0].origen).toBe('directo')
  })

  it.each([['doNotTrack', '1'], ['globalPrivacyControl', true]])('respeta «No rastrear» (%s)', (llave, valor) => {
    poner(navigator, llave, valor)
    registrar('visita')
    expect(fetch).not.toHaveBeenCalled()
    expect(visitante()).toBeNull()
    expect(sessionStorage.length).toBe(0)
  })

  it('sin VITE_MAQUINA_URL no hace nada', () => {
    vi.stubEnv('VITE_MAQUINA_URL', '')
    registrar('visita')
    expect(fetch).not.toHaveBeenCalled()
    expect(sessionStorage.length).toBe(0)
  })

  it('la red caída o un navegador hostil no rompen la página', async () => {
    fetch.mockRejectedValue(new Error('red'))
    expect(() => registrar('visita')).not.toThrow()
    fetch.mockImplementation(() => { throw new Error('bloqueado') })
    expect(() => registrar('visita')).not.toThrow()
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('modo privado') })
    expect(() => registrar('visita')).not.toThrow()
    await Promise.resolve()
  })
})

describe('errores de la API', () => {
  const contesta = (status) => fetch.mockResolvedValueOnce({
    ok: false, status, headers: new Headers({ 'content-type': 'application/json' }),
    json: async () => ({ detail: 'La placa ABC123D no existe' }),
  })

  it('sale el número y la ruta sin llaves; nunca el mensaje ni el token', async () => {
    contesta(503)
    await api.get('/api/payments/8f3c2b1a-1111-4222-8333-944455556666?token=secreto')
    const aviso = JSON.parse(fetch.mock.calls[1][1].body)
    expect(aviso).toMatchObject({ tipo: 'error', datos: { donde: '/api/payments/:id', estado: 503 } })
    expect(JSON.stringify(aviso)).not.toMatch(/ABC123D|secreto|8f3c/)
  })

  it('una sesión vencida (401) no es una falla', async () => {
    contesta(401)
    await api.get('/api/auth/me')
    expect(fetch).toHaveBeenCalledTimes(1)
  })
})

it('el PDF se pide por el pago, no mandando el reporte', async () => {
  fetch.mockResolvedValueOnce({ ok: true, blob: async () => 'pdf' })
  expect(await downloadPdf({ externalRef: 'r1', token: 't1' })).toBe('pdf')
  expect(cuerpos()[0]).toEqual({ external_reference: 'r1', token: 't1' })
})

it('la retro con «No rastrear» usa un número nuevo que no se guarda', async () => {
  poner(navigator, 'doNotTrack', '1')
  expect(await enviarRetro({ calificacion: 0, texto: ` ${'x'.repeat(1200)}`, correo: ' ' })).toBe(true)
  const [r] = cuerpos()
  expect(fetch.mock.calls[0][0]).toBe('https://maquina.ejemplo/api/retro')
  expect(r).toMatchObject({ apuesta: 'verificarro', pagina: '/', calificacion: null })
  expect(r.texto).toHaveLength(1000)
  expect(r).not.toHaveProperty('correo')
  expect(sessionStorage.length).toBe(0)
})

it.each([
  ['/', '/'], ['/precios', '/precios'], ['/checkout/success?external_reference=a', '/checkout/success'],
  ['/api/scan/plate', '/api/scan/plate'], ['/preview/abc123def', '/preview/:id'],
])('rutaLimpia %s → %s', (entra, sale) => expect(rutaLimpia(entra)).toBe(sale))

describe('permiso en el CSP', () => {
  const vercel = (conecta) => ({ headers: [{ headers: [
    { key: 'Content-Security-Policy', value: `default-src 'self'; connect-src 'self' ${conecta}; img-src *` },
  ] }] })

  it('detiene el build si el navegador bloquearía el seguimiento', () => {
    expect(() => exigirPermisoCsp('https://m.ejemplo/x', vercel('https://otra.ejemplo'))).toThrow(/connect-src/)
    expect(() => exigirPermisoCsp('http://m.ejemplo', vercel('http://m.ejemplo'))).toThrow(/https/)
  })

  it('pasa si está permitida o si no hay seguimiento', () => {
    expect(() => exigirPermisoCsp('https://m.ejemplo/x', vercel('https://m.ejemplo'))).not.toThrow()
    expect(() => exigirPermisoCsp('', vercel(''))).not.toThrow()
  })
})
