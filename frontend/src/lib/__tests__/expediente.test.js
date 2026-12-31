import { afterEach, describe, expect, it, vi } from 'vitest'
import copiaV1 from './copia_v1.json'
import { borrar, borrarTodo, cambiar, crear, listar, nombreDe, responder, soloEnMemoria } from '../expediente.js'

const LLAVE = 'verificarro_autos_v1'
const auto = (id) => listar().find((a) => a.id === id)

afterEach(() => { vi.restoreAllMocks(); localStorage.clear(); borrarTodo() })

it('abre una copia guardada con el primer formato sin perder nada', () => {
  localStorage.setItem(LLAVE, JSON.stringify(copiaV1))
  const [civic, otro] = listar()
  expect(civic).toMatchObject(copiaV1.autos[0])
  // A la que le faltaban campos se le completan: las pantallas no preguntan si existen.
  expect(otro).toMatchObject({ placa: 'XYZ789Q', niv: '', factura: null, respuestas: {} })
})

it('lo que se guarda se vuelve a leer igual', () => {
  const id = crear({ placa: 'abc-123-d' })
  responder(id, 'dueno', 'no')
  const antes = auto(id)
  localStorage.setItem(LLAVE, `${localStorage.getItem(LLAVE)} `) // obliga a leer de nuevo
  expect(auto(id)).toEqual(antes)
  expect(antes).toMatchObject({ placa: 'ABC123D', respuestas: { dueno: 'no' } })
})

it.each([
  ['basura', '{{{'], ['otra cosa', '"hola"'], ['nulo', 'null'], ['lista rota', '{"v":1,"autos":[null,3,{"placa":"X"}]}'],
])('un guardado dañado no tumba la página: %s', (_, texto) => {
  localStorage.setItem(LLAVE, texto)
  expect(listar()).toEqual([])
  expect(auto(crear({ placa: 'ABC123D' })).placa).toBe('ABC123D')
})

it('un auto con campos de otro tipo se repara', () => {
  localStorage.setItem(LLAVE, JSON.stringify({ v: 1, autos: [{ id: 7, placa: 5, factura: 'x', respuestas: [], anuncio: { alertas: 'x' } }] }))
  expect(listar()[0]).toMatchObject({ id: '7', placa: '', factura: null, respuestas: {}, anuncio: { alertas: [] } })
})

it('si el teléfono no deja guardar, se trabaja en memoria y se avisa', () => {
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('QuotaExceededError') })
  const id = crear({ placa: 'ABC123D' })
  responder(id, 'motor', 'si')
  expect(auto(id).respuestas).toEqual({ motor: 'si' })
  expect(soloEnMemoria()).toBe(true)
})

it('dos autos creados en el mismo instante no se enciman', () => {
  vi.spyOn(Date, 'now').mockReturnValue(1767139200000)
  expect(new Set([crear(), crear(), crear()]).size).toBe(3)
})

describe('al cambiar la placa', () => {
  const repuve = { is_stolen: false, sello: 's' }
  it('lo que dijo REPUVE de la anterior no se le hereda a la nueva', () => {
    const id = crear({ placa: 'ABC123D', repuve, respuestas: { robo: 'si', motor: 'si' } })
    cambiar(id, { placa: 'XYZ789Q' })
    expect(auto(id).repuve).toBeNull()
    expect(auto(id).respuestas).toEqual({ motor: 'si' })
  })
  it('ponerla por primera vez no borra nada', () => {
    const id = crear({ niv: '19XFC2F58JE000001', repuve })
    cambiar(id, { placa: 'XYZ789Q' })
    expect(auto(id).repuve).toEqual(repuve)
  })
})

it('una prueba nueva deja sin efecto lo que se había contestado antes de tenerla', () => {
  const id = crear({ placa: 'ABC123D', nivAuto: '19XFC2F58JE000001', respuestas: { robo: 'no', niv: 'no', factura: 'si', motor: 'no' } })
  cambiar(id, { repuve: { is_stolen: false } })
  expect(auto(id).respuestas).toEqual({ niv: 'no', factura: 'si', motor: 'no' })
  cambiar(id, { niv: '19XFC2F58JE000001' })
  cambiar(id, { informe: { sat: 'cancelado', score: 40 } })
  expect(auto(id).respuestas).toEqual({ motor: 'no' })
})

it('con otra factura, lo que el SAT dijo de la anterior ya no cuenta, pero el reporte comprado sigue ahí', () => {
  const id = crear({ factura: { total: 1 }, informe: { sat: 'vigente', score: 90 }, pago: { ref: 'r' } })
  cambiar(id, { factura: { total: 2 } })
  expect(auto(id)).toMatchObject({ informe: { sat: null, score: 90 }, pago: { ref: 'r' } })
})

it('borrar quita sólo ese auto', () => {
  const [a, b] = [crear({ placa: 'ABC123D' }), crear({ placa: 'XYZ789Q' })]
  borrar(a)
  expect(listar().map((x) => x.id)).toEqual([b])
})

it.each([
  [{ factura: { marca: 'Honda', modelo: 'Civic', ano: '2018' }, placa: 'ABC123D' }, 'Honda Civic 2018'],
  [{ factura: { total: 1 }, anuncio: { marca: 'Kia', ano: 2020 } }, 'Kia 2020'],
  [{ placa: 'ABC123D' }, 'Placa ABC123D'], [{ niv: '19XFC2F58JE000001' }, 'NIV …000001'], [{ creado: new Date(2026, 11, 30).getTime() }, 'Auto del 30 de diciembre'],
])('el nombre sale de lo que se sepa: %j', (datos, nombre) => {
  expect(nombreDe(auto(crear(datos)))).toBe(nombre)
})
