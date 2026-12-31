import { expect, it } from 'vitest'
import { leerAnuncio, soloEsLiga } from '../leerAnuncio.js'
import { digitoCuadra, faltaDelNiv, placaValida } from '../niv.js'

const HOY = new Date('2026-12-30')

it.each([
  ['Honda Civic 2018, único dueño, $230,000 negociable', { marca: 'Honda', modelo: 'Civic', ano: 2018, precio: 230000 }],
  ['VENDO NISSAN VERSA 2020 EN 185 MIL', { marca: 'Nissan', modelo: 'VERSA', ano: 2020, precio: 185000 }],
  ['vw jetta 2015 estándar $ 145 000 pesos', { marca: 'Volkswagen', modelo: 'jetta', ano: 2015, precio: 145000 }],
  ['Mazda 3 2019 $265,000. Enganche de $40,000', { marca: 'Mazda', modelo: '3', ano: 2019, precio: 265000 }],
  ['Mercedes-Benz C200 modelo 2017', { marca: 'Mercedes Benz', modelo: 'C200', ano: 2017 }],
  ['Chevrolet 2016 usado, 95 mil km, 120k', { marca: 'Chevrolet', modelo: '', ano: 2016, precio: 120000 }],
  ['Se vende. Lo compré en 2010. NIV 19XFC2F58JE000001', { ano: 2010, niv: '19XFC2F58JE000001' }],
  ['Mini cooper 2014', { marca: 'Mini', modelo: 'cooper', ano: 2014 }],
  ['mini detalle en la puerta, tel 5512345678', {}], ['RAM 1500 2021', { marca: 'RAM', modelo: '1500', ano: 2021 }],
  ['Kia Rio https://auto.mercadolibre.com.mx/MLM-1234567890-kia-rio-2019-_JM?x=1', { marca: 'Kia', modelo: 'Rio', liga: 'https://auto.mercadolibre.com.mx/MLM-1234567890-kia-rio-2019-_JM?x=1' }],
  ['Mazda 3 2018. Valor factura $389,900, lo dejo en $245,000', { marca: 'Mazda', modelo: '3', ano: 2018, precio: 245000 }],
  ['Nissan March 2015, kilometraje 120 mil, precio 95 mil', { marca: 'Nissan', modelo: 'March', ano: 2015, precio: 95000 }],
  ['Tsuru Nissan blanco 2010', { marca: 'Nissan', ano: 2010 }],
  ['Kia Rio https://www.mercadolibre.com.mx/kia-rio/p/MLM123', { marca: 'Kia', modelo: 'Rio' }],
  ['', {}], ['2035 pesos, tel 55 1234 5678', {}],
])('del texto «%s» saca lo que se puede', (texto, esperado) => {
  const { modelo = '', ...resto } = esperado
  expect(leerAnuncio(texto, HOY)).toEqual({ ...resto, ...(modelo && { modelo }) })
})

it('reconoce cuando sólo pegaron una liga', () => {
  expect(soloEsLiga(' https://www.facebook.com/marketplace/item/1 ')).toBe(true)
  expect(soloEsLiga('mira https://x.com')).toBe(false)
})

it('el dígito del NIV y la placa se revisan sin red', () => {
  // Ejemplos publicados: 1M8GDM9AXKP042788 (49 CFR 565) y uno con un carácter cambiado.
  expect(digitoCuadra('1M8GDM9AXKP042788')).toBe(true)
  expect(digitoCuadra('1M8GDM9AXKP042789')).toBe(false)
  expect(faltaDelNiv('1M8GDM9AXKP042788')).toBeNull()
  expect(faltaDelNiv('1M8GDM9AXKP04278')).toMatch(/hay 16/)
  expect(faltaDelNiv('1M8GDM9AXKPO42788')).toMatch(/I, O ni Q/)
  expect(['ABC123D', 'A12BCD', 'ABCDEF', 'AB1', ''].map(placaValida)).toEqual([true, true, false, false, false])
})
