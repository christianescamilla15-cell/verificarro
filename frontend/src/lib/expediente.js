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
  anuncio: null, // { texto, marca, modelo, ano, precio, liga, alertas }
  factura: null, // lo que se leyó del QR o de la foto
  repuve: null, // { is_stolen, has_legal_status, raw_status, sello }
  respuestas: {}, // { paso: 'si' | 'no' | 'nose' }
  pago: null, // { ref, reporteId }
  informe: null, // { sat, score } del reporte ya pagado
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
  for (const campo of ['anuncio', 'factura', 'repuve', 'pago', 'informe']) if (!esObjeto(listo[campo])) listo[campo] = null
  if (!esObjeto(listo.respuestas)) listo.respuestas = {}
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
    const otroAuto = (auto.placa && cambio('placa')) || (auto.niv && cambio('niv'))
    // Lo que contestaron REPUVE o el SAT era de la placa o la factura anterior: no se le hereda a la nueva.
    if (otroAuto && !cambio('repuve')) nuevo.repuve = null
    if (auto.informe && cambio('factura') && !cambio('informe')) nuevo.informe = { ...auto.informe, sat: null }
    // Y una prueba nueva deja sin efecto lo que la persona había contestado antes de tenerla.
    const caducas = {
      robo: otroAuto || cambio('repuve'), niv: cambio('niv') || cambio('nivAuto'), factura: cambio('factura') || cambio('informe'),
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
    || (auto.placa && `Placa ${auto.placa}`) || (auto.niv && `NIV …${auto.niv.slice(-6)}`)
    || `Auto del ${new Date(auto.creado).toLocaleDateString('es-MX', { day: 'numeric', month: 'long' })}`
}

/** El NIV de los papeles: el que se escribió o, si no, el que trae la factura. */
export const nivDePapeles = (auto) => auto.niv || limpiar(auto.factura?.niv)

export const facturaCompleta = (f) => Boolean(f?.folio_fiscal_uuid && f.rfc_emisor && f.rfc_receptor && f.total)
