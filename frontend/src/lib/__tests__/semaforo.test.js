import { describe, expect, it } from 'vitest'
import { ESENCIALES, PASOS } from '../guia.js'
import { evaluar, estadoDePaso } from '../semaforo.js'

const NIV = '19XFC2F58JE000001'
const base = { placa: 'ABC123D', niv: '', nivAuto: '', anuncio: null, factura: null, repuve: null, respuestas: {}, pagos: [], informe: null }
const con = (datos) => ({ ...base, ...datos })
const limpio = { is_stolen: false, has_legal_status: true }
const respuestas = (ids, valor = 'si') => Object.fromEntries(ids.map((id) => [id, valor]))
const TODAS = PASOS.map((p) => p.id)
const FUNDAMENTALES = ESENCIALES.map((p) => p.id)

describe('la guía', () => {
  it('son 12 pasos, primero los 4 esenciales, y cada «no» termina en algo que hacer', () => {
    expect(PASOS).toHaveLength(12)
    expect(new Set(TODAS).size).toBe(12)
    expect(PASOS.slice(0, 4)).toEqual(ESENCIALES)
    for (const p of PASOS) {
      expect(['rojo', 'amarillo']).toContain(p.no.color)
      expect(p.no.accion.length).toBeGreaterThan(20)
      expect(`${p.no.texto} ${p.no.accion}`).not.toMatch(/estafa|fraude|ladr[oó]n|delincuente|robad[oa]s? por/i)
    }
  })
})

describe('colores', () => {
  it.each([
    ['nada revisado', con({}), 'gris'],
    ['sólo las 4 esenciales', con({ respuestas: respuestas(FUNDAMENTALES) }), 'verde'],
    ['todo bien', con({ respuestas: respuestas(TODAS) }), 'verde'],
    ['robado aunque todo lo demás esté bien', con({ repuve: { is_stolen: true }, respuestas: respuestas(TODAS) }), 'rojo'],
    ['situación legal irregular', con({ repuve: { is_stolen: false, has_legal_status: false } }), 'amarillo'],
    ['REPUVE sin registro', con({ repuve: { is_stolen: null }, respuestas: respuestas(TODAS.slice(1)) }), 'gris'],
    ['REPUVE sin registro, pero lo consultó por NIV', con({ repuve: { is_stolen: null }, respuestas: respuestas(TODAS) }), 'verde'],
    ['NIV igual', con({ niv: NIV, nivAuto: NIV, respuestas: respuestas(['robo', 'factura', 'dueno']) }), 'verde'],
    ['NIV de la factura contra el del auto', con({ factura: { niv: NIV }, nivAuto: '3VWFE21C04M000001' }), 'rojo'],
    ['NIV con un carácter distinto', con({ niv: NIV, nivAuto: NIV.replace(/1$/, '7') }), 'amarillo'],
    ['factura cancelada', con({ informe: { folio: 'A-1', sat: 'cancelado' }, factura: { folio_fiscal_uuid: 'a-1', leido_de: 'foto' } }), 'rojo'],
    ['factura inexistente leída del QR', con({ informe: { folio: 'A', sat: 'no_encontrado' }, factura: { folio_fiscal_uuid: 'A', leido_de: 'qr' } }), 'rojo'],
    ['factura inexistente leída de una foto', con({ informe: { folio: 'A', sat: 'no_encontrado' }, factura: { folio_fiscal_uuid: 'A', leido_de: 'foto' } }), 'amarillo'],
    ['vigente, pero de otra factura', con({ informe: { folio: 'A', sat: 'vigente' }, factura: { folio_fiscal_uuid: 'B' }, respuestas: respuestas(['robo', 'niv', 'dueno']) }), 'gris'],
    ['el reporte pagado salió en rojo', con({ informe: { sat: null, nivel: 'red' }, respuestas: respuestas(TODAS) }), 'rojo'],
    ['el reporte en rojo era de otra factura', con({ informe: { folio: 'A', sat: 'vigente', nivel: 'red' }, factura: { folio_fiscal_uuid: 'B' }, respuestas: respuestas(TODAS) }), 'verde'],
    ['el NIV del anuncio no cuenta como papel', con({ anuncio: { niv: NIV, alertas: [] }, nivAuto: NIV, respuestas: respuestas(['robo', 'factura', 'dueno']) }), 'gris'],
    ['el NIV del anuncio es de otro auto', con({ anuncio: { niv: NIV, alertas: [] }, nivAuto: '3VWFE21C04M000001' }), 'amarillo'],
    ['mismo modelo con y sin acento', con({ factura: { marca: 'SEAT', modelo: 'LEON' }, anuncio: { marca: 'SEAT', modelo: 'León', alertas: [] }, respuestas: respuestas(TODAS) }), 'verde'],
    ['otro modelo en la factura, pero el NIV ya cuadró', con({ factura: { modelo: 'Pop' }, anuncio: { modelo: 'Chevy', alertas: [] }, respuestas: respuestas(TODAS) }), 'verde'],
    ['SAT sin contestar', con({ informe: { sat: null }, respuestas: respuestas(['robo', 'niv', 'dueno']) }), 'gris'],
    ['anuncio que pide anticipo', con({ anuncio: { alertas: [{ severity: 'high', excerpt: "pide anticipo: 'x'" }] } }), 'rojo'],
    ['anuncio con prisa', con({ anuncio: { alertas: [{ severity: 'medium', excerpt: 'x' }] } }), 'amarillo'],
    ['anuncio con algo menor', con({ anuncio: { alertas: [{ severity: 'low', excerpt: 'x' }] }, respuestas: respuestas(TODAS) }), 'verde'],
    ['otra marca en la factura', con({ factura: { marca: 'Nissan' }, anuncio: { marca: 'Honda', alertas: [] } }), 'amarillo'],
    ['misma marca escrita distinto', con({ factura: { marca: 'HONDA DE MEXICO', modelo: 'CIVIC EX' }, anuncio: { marca: 'Honda', modelo: 'Civic', alertas: [] }, respuestas: respuestas(TODAS) }), 'verde'],
    ['dos años de diferencia', con({ factura: { ano: '2016' }, anuncio: { ano: 2018, alertas: [] } }), 'amarillo'],
    ['un año: modelo contra fabricación', con({ factura: { ano: '2017' }, anuncio: { ano: 2018, alertas: [] }, respuestas: respuestas(TODAS) }), 'verde'],
  ])('%s', (_, auto, color) => expect(evaluar(auto).color).toBe(color))

  it('cada paso contestado con «no» da su propio color aunque lo demás esté bien', () => {
    for (const paso of PASOS) {
      const r = evaluar(con({ respuestas: { ...respuestas(TODAS), [paso.id]: 'no' } }))
      expect([paso.id, r.color]).toEqual([paso.id, paso.no.color])
      expect(r.hallazgos).toHaveLength(1)
    }
  })

  it('las 256 combinaciones de las esenciales: manda lo peor, y verde sólo con las cuatro bien', () => {
    const valores = ['si', 'no', 'nose', undefined]
    for (let n = 0; n < 4 ** 4; n += 1) {
      const elegidas = FUNDAMENTALES.map((_, i) => valores[Math.floor(n / 4 ** i) % 4])
      const r = evaluar(con({ respuestas: Object.fromEntries(FUNDAMENTALES.map((id, i) => [id, elegidas[i]])) }))
      const malos = ESENCIALES.filter((_, i) => elegidas[i] === 'no').map((p) => p.no.color)
      const esperado = malos.includes('rojo') ? 'rojo' : malos.length ? 'amarillo' : elegidas.every((v) => v === 'si') ? 'verde' : 'gris'
      expect([elegidas, r.color]).toEqual([elegidas, esperado])
      expect(r.esenciales).toEqual({ hechas: elegidas.filter((v) => v === 'si').length, total: 4 })
      expect(r.siguiente).not.toBeNull() // faltan los otros ocho
      expect(r.bien.length + r.pendientes.length + r.hallazgos.length).toBe(12)
    }
  })
})

it('una alerta comprobada no se quita contestando «sí»; un problema que ve la persona sí cuenta', () => {
  const robo = PASOS[0]
  expect(estadoDePaso(robo, con({ repuve: { is_stolen: true }, respuestas: { robo: 'si' } }))).toMatchObject({ estado: 'rojo', fuente: 'comprobado' })
  expect(estadoDePaso(robo, con({ repuve: limpio, respuestas: { robo: 'no' } }))).toMatchObject({ estado: 'rojo', fuente: 'tu' })
  expect(estadoDePaso(robo, con({ repuve: limpio, respuestas: { robo: 'si' } }))).toMatchObject({ estado: 'bien', fuente: 'comprobado' })
  expect(estadoDePaso(robo, con({ respuestas: { robo: 'si' } }))).toMatchObject({ estado: 'bien', fuente: 'tu' })
})

it('lo que decía el anuncio deja de contar cuando se confirma en persona, y sólo entonces', () => {
  const anuncio = { alertas: [
    { flag: 'advance_payment_request', severity: 'high', excerpt: 'a' }, { flag: 'urgency', severity: 'medium', excerpt: 'b' },
    { flag: 'no_inspection_allowed', severity: 'high', excerpt: 'c' }, { flag: 'seller_abroad', severity: 'high', excerpt: 'd' },
    { flag: 'vague_history', severity: 'medium', excerpt: 'e' }, { flag: 'other', severity: 'medium', excerpt: 'f' },
  ] }
  expect(evaluar(con({ anuncio })).hallazgos).toHaveLength(6)
  expect(evaluar(con({ anuncio, respuestas: { sinPrisa: 'si' } })).hallazgos).toHaveLength(4)
  expect(evaluar(con({ anuncio, respuestas: { sinPrisa: 'nose' } })).hallazgos).toHaveLength(6)
  expect(evaluar(con({ anuncio, respuestas: respuestas(TODAS) })).color).toBe('verde')
  for (const h of evaluar(con({ anuncio })).hallazgos) expect(TODAS).toContain(h.seAclaraCon)
})

it('siempre dice qué sigue, en orden, y se calla cuando ya no falta nada', () => {
  const sigue = (datos) => evaluar(con(datos)).siguiente
  expect(sigue({ placa: '' }).texto).toBe('Pon la placa')
  expect(sigue({}).texto).toBe('Revisar si tiene reporte de robo')
  expect(sigue({ repuve: limpio }).paso).toBe('niv')
  expect(sigue({ repuve: limpio, respuestas: { niv: 'nose' } }).texto).toBe('Escanear la factura')
  expect(sigue({ repuve: limpio, respuestas: { niv: 'si' }, factura: { folio_fiscal_uuid: 'a', rfc_emisor: 'b', rfc_receptor: 'c', total: 1 } }).texto)
    .toBe('Preguntarle al SAT por la factura')
  expect(sigue({ respuestas: { ...respuestas(TODAS), motor: 'nose' } }).paso).toBe('motor') // lo que no se pudo ver queda al final
  expect(sigue({ respuestas: respuestas(TODAS) })).toBeNull()
})

it('la frase del anuncio se separa de lo que significa', () => {
  const [h] = evaluar(con({ anuncio: { alertas: [{ severity: 'high', excerpt: "pide depósito o anticipo: '…manda anticipo de $5,000 y…'" }] } })).hallazgos
  expect(h).toMatchObject({ texto: 'El anuncio: pide depósito o anticipo', cita: '…manda anticipo de $5,000 y…' })
})
