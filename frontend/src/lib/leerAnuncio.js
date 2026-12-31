/** Saca del texto de un anuncio lo que se pueda (marca, modelo, año, precio, placa, NIV) para no pedirlo a mano. */
import { nivValido } from './niv.js'

const MARCAS = [
  'Acura', 'Alfa Romeo', 'Audi', 'BAIC', 'BMW', 'BYD', 'Buick', 'Cadillac', 'Changan', 'Chevrolet', 'Chirey', 'Chrysler',
  'Cupra', 'Dodge', 'Fiat', 'Ford', 'GMC', 'Great Wall', 'Honda', 'Hyundai', 'Infiniti', 'JAC', 'Jaguar', 'Jeep', 'Jetour',
  'Kia', 'Land Rover', 'Lexus', 'Lincoln', 'Mazda', 'Mercedes Benz', 'MG', 'Mini', 'Mitsubishi', 'Nissan', 'Omoda',
  'Peugeot', 'Pontiac', 'Porsche', 'RAM', 'Renault', 'SEAT', 'Smart', 'Subaru', 'Suzuki', 'Tesla', 'Toyota', 'Volkswagen',
  'Volvo',
]
// Como la gente las escribe.
const APODOS = { chevy: 'Chevrolet', vw: 'Volkswagen', 'mercedes-benz': 'Mercedes Benz', mercedes: 'Mercedes Benz' }
// También son palabras comunes: sólo cuentan si les sigue uno de sus modelos.
const AMBIGUAS = { mini: /^(cooper|countryman|clubman)/i, ram: /^(\d|promaster|rampage)/i, smart: /^for/i }
const NO_ES_MODELO = /^(de|del|en|con|a[nñ]o|modelo|modificado|usado|usada|seminuevo|autom[aá]tico|est[aá]ndar|muy|en|excelente|impecable|como|único|unico|por|se|vendo|para|y|mexicana|blanc[oa]|negr[oa]|gris|plata|roj[oa]|azul|verde|dorad[oa]|arena|vino|beige)$/i

const escapar = (s) => s.replace(/[-\s]/g, '[-\\s]')
const LISTA = [...MARCAS.map((m) => [m.toLowerCase(), m]), ...Object.entries(APODOS)].sort((a, b) => b[0].length - a[0].length)
const RE_MARCA = new RegExp(`(?<![\\p{L}\\d])(${LISTA.map(([m]) => escapar(m)).join('|')})(?![\\p{L}\\d])(?:\\s+([\\p{L}\\d][\\p{L}\\d-]*))?`, 'giu')

function marcaYModelo(texto) {
  for (const [, escrita, siguiente] of texto.matchAll(RE_MARCA)) {
    const clave = escrita.toLowerCase().replace(/\s+/g, ' ')
    const marca = LISTA.find(([m]) => m === clave || m.replace('-', ' ') === clave.replace('-', ' '))?.[1]
    const modelo = siguiente && !NO_ES_MODELO.test(siguiente) && !esAno(siguiente) ? siguiente : ''
    if (AMBIGUAS[clave] && !AMBIGUAS[clave].test(modelo)) continue
    return { marca, modelo }
  }
  return {}
}

const esAno = (t) => /^(19[5-9]\d|20[0-4]\d)$/.test(t)

function ano(texto, tope) {
  const vistos = [...texto.matchAll(/(?<![\d$,.])(19[5-9]\d|20[0-4]\d)(?!\d|[.,]\d)/g)].map((m) => Number(m[1])).filter((n) => n <= tope)
  return vistos[0]
}

function precio(texto) {
  // «Valor factura $389,900» o «kilometraje 120 mil» no son lo que piden por él.
  const deOtraCosa = (m) => /(factura(do|da)?( (en|por|de))?|kilometraje|kil[oó]metros|km|nuevo cuesta|agencia( en)?)[\s:]*$/i.test(texto.slice(Math.max(0, m.index - 24), m.index))
  const montos = [
    ...[...texto.matchAll(/\$\s*(\d{1,3}(?:[,. ]\d{3})+|\d{4,8})(?!\d)/g)].map((m) => [m, Number(m[1].replace(/\D/g, ''))]),
    ...[...texto.matchAll(/(?<![\d,.$])(\d{2,4})\s*(?:mil|k)(?![\p{L}\d])(?!\s*(?:km|kil[oó]metros))/giu)].map((m) => [m, Number(m[1]) * 1000]),
  ].filter(([m, n]) => n >= 10_000 && n <= 20_000_000 && !deOtraCosa(m)).map(([, n]) => n)
  // Primero suele venir el precio; el enganche o las mensualidades son menores.
  return montos.length ? Math.max(...montos) : undefined
}

export function leerAnuncio(texto, hoy = new Date()) {
  const limpio = String(texto ?? '')
  // Las mismas direcciones que sabe abrir el servidor (`_VALID_HOSTS` en scrapers/mercadolibre.py).
  const liga = limpio.match(/https?:\/\/(?:articulo|carro|auto)\.mercadolibre\.com\.mx\/[^\s]+/i)?.[0]
  const sinLigas = limpio.replace(/https?:\/\/\S+/g, ' ')
  const datos = {
    ...marcaYModelo(sinLigas),
    ano: ano(sinLigas, hoy.getFullYear() + 1),
    precio: precio(sinLigas),
    niv: (sinLigas.toUpperCase().match(/(?<![A-Z0-9])[A-HJ-NPR-Z0-9]{17}(?![A-Z0-9])/g) ?? []).find((n) => nivValido(n) && /\d{4}$/.test(n)),
    liga,
  }
  return Object.fromEntries(Object.entries(datos).filter(([, v]) => v))
}

/** ¿Pegaron sólo una liga? De Facebook o WhatsApp no podemos abrirla: hay que copiar el texto. */
export const soloEsLiga = (texto) => /^\s*https?:\/\/\S+\s*$/.test(String(texto ?? ''))
