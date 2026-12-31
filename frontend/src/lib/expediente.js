/**
 * Los autos que la persona está revisando. Viven en su teléfono: no hace falta cuenta y nada de esto viaja al servidor
 * hasta que pide el reporte.
 *
 * El formato lleva versión. Si cambia, `interpretar` debe seguir abriendo las copias viejas: hay autos guardados en
 * teléfonos que no controlamos (`__tests__/copia_v1.json` es una de ellas).
 */
import { useSyncExternalStore } from 'react'
import { limpiar } from './niv.js'

const LLAVE = 'verificarro_autos_v1'

const VACIO = {
  placa: '', niv: '', nivAuto: '',
  anuncio: null, // { texto, marca, modelo, ano, precio, liga, niv, alertas }
  factura: null, // lo que se leyó del QR o de la foto
  repuve: null, // { is_stolen, has_legal_status, raw_status, sello }
  respuestas: {}, // { paso: 'si' | 'no' | 'nose' }
  pagos: [], // referencias de cobro, de la más vieja a la más nueva: OXXO puede acreditarse después de otro intento
  informe: null, // { ref, folio, sat, nivel, score } del reporte ya pagado; `sat` vale sólo para la factura de ese folio
}

const oyentes = new Set()
let memoria = null // si el teléfono no deja guardar (modo privado, sin espacio), se trabaja en memoria
let crudo
let autos = []

const esObjeto = (v) => v !== null && typeof v === 'object' && !Array.isArray(v)

function completar(auto) {
  if (!esObjeto(auto) || !auto.id) return null
  const listo = { ...VACIO, creado: 0, tocado: 0, ...auto, id: String(auto.id) }
  for (const campo of ['placa', 'niv', 'nivAuto']) listo[campo] = limpiar(typeof listo[campo] === 'string' ? listo[campo] : '')
  for (const campo of ['anuncio', 'factura', 'repuve', 'informe']) if (!esObjeto(listo[campo])) listo[campo] = null
  if (!esObjeto(listo.respuestas)) listo.respuestas = {}
  // Las copias viejas guardaban un solo `pago` y un informe sin decir de cuál factura era.
  if (!Array.isArray(listo.pagos)) listo.pagos = []
  if (listo.pago?.ref && !listo.pagos.length) listo.pagos = [listo.pago.ref]
  delete listo.pago
  if (listo.informe) listo.informe = { ref: listo.pagos.at(-1), folio: listo.factura?.folio_fiscal_uuid, ...listo.informe }
  if (listo.anuncio && !Array.isArray(listo.anuncio.alertas)) listo.anuncio = { ...listo.anuncio, alertas: [] }
  return listo
}

function interpretar(texto) {
  try {
    const guardado = JSON.parse(texto)
    return (Array.isArray(guardado?.autos) ? guardado.autos : []).map(completar).filter(Boolean)
      .sort((a, b) => b.tocado - a.tocado)
  } catch {
    return [] // un guardado dañado no debe impedir usar la página
  }
}

function leer() {
  let texto = memoria
  if (texto === null) {
    try { texto = localStorage.getItem(LLAVE) } catch { /* bloqueado: se queda en memoria */ }
  }
  if (texto !== crudo) {
    crudo = texto
    autos = texto ? interpretar(texto) : []
  }
  return autos
}

function escribir(nuevos) {
  const texto = JSON.stringify({ v: 1, autos: nuevos })
  try {
    localStorage.setItem(LLAVE, texto)
    memoria = null
  } catch {
    memoria = texto
  }
  leer()
  oyentes.forEach((avisar) => avisar())
}

function suscribir(avisar) {
  oyentes.add(avisar)
  window.addEventListener('storage', avisar) // otra pestaña guardó algo
  return () => {
    oyentes.delete(avisar)
    window.removeEventListener('storage', avisar)
  }
}

export const listar = leer
export const useAutos = () => useSyncExternalStore(suscribir, leer)
export const useAuto = (id) => useAutos().find((a) => a.id === id) ?? null
/** ¿Se pierde todo al cerrar la página? */
export const soloEnMemoria = () => memoria !== null

export function crear(datos = {}) {
  const ahora = Date.now()
  // Con números siempre: así `rutaLimpia` lo reconoce como identificador y no viaja al seguimiento.
  let id = ahora
  while (leer().some((a) => a.id === String(id))) id += 1
  const auto = completar({ id, creado: ahora, tocado: ahora, ...datos })
  escribir([auto, ...leer()])
  return auto.id
}

/** `cambios` es un objeto, o una función que recibe el auto y lo regresa. */
export function cambiar(id, cambios) {
  escribir(leer().map((auto) => {
    if (auto.id !== id) return auto
    const nuevo = { ...auto, ...(typeof cambios === 'function' ? cambios(auto) : cambios), tocado: Date.now() }
    const cambio = (campo) => nuevo[campo] !== auto[campo]
    const otraPlaca = auto.placa && cambio('placa')
    const otroNiv = nivDePapeles(auto) && nivDePapeles(nuevo) !== nivDePapeles(auto)
    const otraFactura = auto.factura && nuevo.factura?.folio_fiscal_uuid !== auto.factura.folio_fiscal_uuid
    // Lo que contestó REPUVE era de la placa (o, sin placa, del NIV) de antes: no se le hereda al dato nuevo.
    const otroRobo = otraPlaca || (!auto.placa && otroNiv)
    if (otroRobo && !cambio('repuve')) nuevo.repuve = null
    // Y un dato nuevo deja sin efecto lo que la persona contestó mirando el anterior.
    const caducas = {
      robo: otroRobo || cambio('repuve'), placas: otraPlaca, adeudos: otraPlaca, niv: cambio('niv') || cambio('nivAuto') || otroNiv || otraFactura,
      factura: cambio('factura') || cambio('informe'), dueno: otraFactura, original: otraFactura,
    }
    nuevo.respuestas = Object.fromEntries(Object.entries(nuevo.respuestas).filter(([paso]) => !caducas[paso]))
    return completar(nuevo)
  }))
}

export const responder = (id, paso, respuesta) =>
  cambiar(id, (auto) => ({ respuestas: { ...auto.respuestas, [paso]: respuesta } }))

export const borrar = (id) => escribir(leer().filter((a) => a.id !== id))
export const borrarTodo = () => escribir([])

const pegar = (...partes) => partes.filter(Boolean).join(' ')

export function nombreDe(auto) {
  const { factura: f, anuncio: a } = auto
  return pegar(f?.marca, f?.modelo, f?.ano) || pegar(a?.marca, a?.modelo, a?.ano)
    || (auto.placa && `Placa ${auto.placa}`) || (nivDe(auto) && `NIV …${nivDe(auto).slice(-6)}`)
    || `Auto del ${new Date(auto.creado).toLocaleDateString('es-MX', { day: 'numeric', month: 'long' })}`
}

/** El NIV de los papeles: manda el de la factura; si no se leyó, el que se escribió. El del anuncio no es un papel. */
export const nivDePapeles = (auto) => limpiar(auto.factura?.niv) || auto.niv
/** Con cuál se consulta: el de los papeles o, si todavía no hay, el que se leyó en el auto. */
export const nivDe = (auto) => nivDePapeles(auto) || auto.nivAuto

export const facturaCompleta = (f) => Boolean(f?.folio_fiscal_uuid && f.rfc_emisor && f.rfc_receptor && f.total)
