import { afterEach, expect, it, vi } from 'vitest'
import { api } from '../api.js'

afterEach(() => vi.unstubAllGlobals())

it.each([
  [{ detail: 'No pude reconocer la placa.' }, 400, 'No pude reconocer la placa.'],
  [{ detail: [{ loc: ['body', 'ano'], msg: 'Input should be a valid integer' }] }, 422, 'Un dato no se entendió. Revísalo e intenta otra vez.'],
  [{ error: 'Rate limit exceeded: 3 per 1 minute' }, 429, 'Van muchos intentos seguidos. Espera unos minutos.'],
  [{}, 500, 'Error 500'],
])('el error siempre es un texto que se puede enseñar: %j', async (cuerpo, estado, texto) => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify(cuerpo), { status: estado, headers: { 'content-type': 'application/json' } })))
  expect((await api.get('/x')).error).toBe(texto)
})
