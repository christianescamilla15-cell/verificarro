import { beforeEach, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'

vi.mock('../../lib/api.js', () => ({
  api: { get: vi.fn(), post: vi.fn() }, downloadPdf: vi.fn(), getToken: vi.fn(), warmupBackend: vi.fn(),
}))
vi.mock('@vercel/analytics/react', () => ({ Analytics: () => null }))
vi.mock('@vercel/speed-insights/react', () => ({ SpeedInsights: () => null }))

import App from '../../App.jsx'
import { PIEZAS, VISTAS } from '../../carro/motor.js'
import { piezasDe, POR_PASO } from '../../carro/piezas.js'
import { resumen } from '../../components/CompartirAuto.jsx'
import { api } from '../../lib/api.js'
import { crear, listar } from '../../lib/expediente.js'
import { PASOS } from '../../lib/guia.js'
import { evaluar } from '../../lib/semaforo.js'
import AuthProvider from '../../providers/AuthProvider.jsx'

beforeEach(() => {
  api.post.mockReset()
  api.get.mockResolvedValue({ ok: false, status: 0 })
})

const abrir = (ruta) => render(<MemoryRouter initialEntries={[ruta]}><AuthProvider><App /></AuthProvider></MemoryRouter>)
const boton = (nombre) => screen.findByRole('button', { name: nombre })
const toca = async (nombre) => userEvent.click(await boton(nombre))
const todasSi = Object.fromEntries(PASOS.map((p) => [p.id, 'si']))

it('el menú lleva a las cuatro secciones', async () => {
  abrir('/')
  const menu = screen.getAllByRole('navigation', { name: 'Secciones' })[0]
  for (const [liga, titulo] of [['Mis autos', 'Mis autos'], ['Guía', 'Qué revisar antes de pagar'], ['Cuenta', 'Cuenta'], ['Inicio', /soltar el cash/]]) {
    await userEvent.click(within(menu).getByRole('link', { name: liga }))
    expect(await screen.findByRole('heading', { level: 1, name: titulo })).toBeInTheDocument()
  }
})

it('la guía avanza sola con «sí», explica el «no» y termina en el resultado', async () => {
  const id = crear({ respuestas: { ...todasSi, dueno: undefined, motor: undefined, cuenta: undefined } })
  abrir(`/auto/${id}/revisar`)
  expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent('nombre de su INE')
  await toca('Sí')
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Arranca en frío')
  await toca('No')
  expect(screen.getByText('El motor necesita revisión')).toBeInTheDocument()
  await toca('Seguir')
  await toca('No pude ver')
  expect(await screen.findByRole('heading', { name: 'Aclara esto antes de pagar' })).toBeInTheDocument()
  expect(listar()[0].respuestas).toMatchObject({ dueno: 'si', motor: 'no', cuenta: 'nose' })
})

it('se puede cambiar una respuesta', async () => {
  const id = crear({ respuestas: { ...todasSi, motor: 'no' } })
  abrir(`/auto/${id}/revisar?paso=motor`)
  await toca('Cambiar mi respuesta')
  await toca('Sí')
  expect(await screen.findByRole('heading', { name: 'Sin alertas en lo que revisaste' })).toBeInTheDocument()
})

it('el anuncio llena los datos solo, respeta lo corregido y las alertas llegan al semáforo', async () => {
  api.post.mockResolvedValue({ ok: true, data: { alertas: [{ flag: 'seller_abroad', severity: 'high', excerpt: "dice que está en el extranjero: 'estoy en el extranjero'" }] } })
  abrir('/anuncio')
  await userEvent.type(await screen.findByLabelText('Texto del anuncio'), 'Kia Rio 2019, estoy en el extranjero')
  expect(screen.getByLabelText('Marca')).toHaveValue('Kia')
  await userEvent.type(screen.getByLabelText('Precio'), '150,000')
  await toca('Revisar el anuncio')
  expect(await screen.findByRole('heading', { name: 'No pagues todavía' })).toBeInTheDocument()
  expect(screen.getByText('estoy en el extranjero')).toBeInTheDocument()
  expect(listar()[0].anuncio).toMatchObject({ marca: 'Kia', modelo: 'Rio', ano: 2019, precio: 150000 })
})

it('una liga de Facebook se explica en vez de fallar', async () => {
  abrir('/anuncio')
  await userEvent.type(await screen.findByLabelText('Texto del anuncio'), 'https://www.facebook.com/marketplace/item/1')
  await toca('Revisar el anuncio')
  expect(screen.getByRole('alert')).toHaveTextContent(/copia el texto del anuncio/i)
  expect(api.post).not.toHaveBeenCalled()
})

it('la misma placa abre el auto que ya existe; otra pregunta de cuál es', async () => {
  crear({ placa: 'ABC123D' })
  crear({ anuncio: { marca: 'Kia', alertas: [] } })
  const pagina = abrir('/')
  await toca(/la placa/i)
  await userEvent.type(screen.getByLabelText(/escribe la placa/i), 'abc123d')
  await toca('Seguir')
  expect(await screen.findByRole('heading', { level: 1, name: 'Placa ABC123D' })).toBeInTheDocument()
  expect(listar()).toHaveLength(2)
  pagina.unmount()

  abrir('/')
  await toca(/la placa/i)
  await userEvent.type(screen.getByLabelText(/escribe la placa/i), 'XYZ789Q')
  await toca('Seguir')
  const ventana = screen.getByRole('dialog', { name: '¿De cuál auto es?' })
  await userEvent.click(within(ventana).getByRole('button', { name: /Kia/ }))
  expect(listar()).toHaveLength(2)
  expect(listar()[0]).toMatchObject({ placa: 'XYZ789Q', anuncio: { marca: 'Kia' } })
})

it('sin placa ni NIV no se puede pedir el reporte, y se dice por qué', async () => {
  abrir(`/auto/${crear({})}`)
  expect(await boton(/pedirlo por/i)).toBeDisabled()
  expect(screen.getByText(/primero pon la placa/i)).toBeInTheDocument()
})

it('borrar pide confirmar', async () => {
  abrir(`/auto/${crear({ placa: 'ABC123D' })}`)
  await toca('Borrar este auto')
  await toca('No, dejarlo')
  expect(listar()).toHaveLength(1)
  await toca('Borrar este auto')
  await toca('Sí, borrar')
  expect(await screen.findByText(/aquí vas a ver los autos/i)).toBeInTheDocument()
  expect(listar()).toHaveLength(0)
})

it.each(['/auto/999', '/auto/999/revisar', '/preview/abc', '/no-existe'])('una liga vieja no deja la pantalla vacía: %s', async (ruta) => {
  abrir(ruta)
  expect(await screen.findByRole('heading', { level: 1 })).toBeInTheDocument()
})

it('lo que se comparte no lleva placa, NIV ni RFC', () => {
  const datos = { placa: 'ABC123D', niv: '19XFC2F58JE000001', factura: { rfc_emisor: 'AAA010101AAA', niv: '19XFC2F58JE000001' }, respuestas: { motor: 'no', dueno: 'si' } }
  crear(datos)
  const [auto] = listar()
  const texto = resumen(auto, evaluar(auto))
  expect(texto).not.toMatch(/ABC123D|19XFC|AAA0101|000001/)
  expect(texto).toMatch(/El motor necesita revisión/)
  expect(texto).toMatch(/verificarro\.mx/)
})

it('la guía pregunta cuál auto se va a revisar: no le contesta al último por adivinar', async () => {
  crear({ anuncio: { marca: 'Kia', alertas: [] } })
  abrir('/guia')
  await toca('Revisar un auto paso a paso')
  await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: /es otro auto/i }))
  await toca('Sí')
  expect(listar()).toHaveLength(2)
  expect(listar().find((a) => a.anuncio).respuestas).toEqual({})
})

it('al pegar otro anuncio no se quedan los datos del anterior', async () => {
  api.post.mockResolvedValue({ ok: true, data: { alertas: [] } })
  const id = crear({ anuncio: { texto: 'Honda Civic 2018 $230,000', marca: 'Honda', modelo: 'Civic', ano: 2018, precio: 230000, alertas: [] } })
  abrir(`/auto/${id}/anuncio`)
  const texto = await screen.findByLabelText('Texto del anuncio')
  await userEvent.clear(texto)
  await userEvent.type(texto, 'Nissan Versa 2020 $180,000')
  await toca('Revisar el anuncio')
  await screen.findByRole('heading', { level: 1, name: 'Nissan Versa 2020' })
  expect(listar()[0].anuncio).toMatchObject({ marca: 'Nissan', modelo: 'Versa', ano: 2020, precio: 180000 })
})

it('si una pantalla truena, lo dice y deja reintentar', async () => {
  vi.spyOn(console, 'error').mockImplementation(() => {})
  api.get.mockImplementation(() => { throw new Error('x') })
  crear({ respuestas: null })
  vi.spyOn(Date.prototype, 'toLocaleDateString').mockImplementation(() => { throw new Error('truena') })
  abrir('/autos')
  expect(await screen.findByRole('button', { name: 'Reintentar' })).toBeInTheDocument()
  vi.restoreAllMocks()
})

it('cada paso pinta su pieza, y ninguna pieza es de dos pasos', () => {
  expect(Object.keys(POR_PASO)).toEqual(PASOS.map((p) => p.id))
  const piezas = Object.values(POR_PASO).flatMap((p) => p.piezas)
  expect(new Set(piezas).size).toBe(piezas.length)
  for (const p of piezas) expect(PIEZAS).toContain(p)
  for (const { vista } of Object.values(POR_PASO)) expect(VISTAS).toHaveProperty(vista)
  crear({ respuestas: { robo: 'si', niv: 'no', motor: 'nose' } })
  const pintadas = piezasDe(listar()[0])
  expect(pintadas).toMatchObject({ puertaDelIzq: '#6d0b22', cofre: 'falta', techo: 'falta' })
  expect(pintadas).not.toHaveProperty('cajuela')
})
