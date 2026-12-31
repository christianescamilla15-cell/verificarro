/**
 * El semáforo de un auto. Función pura: mismos datos, misma respuesta, sin red.
 *
 * Manda lo peor que se encontró: rojo > amarillo > gris > verde. Gris es «todavía no se sabe» y nunca se disfraza de
 * verde. Una alerta comprobada (captura de REPUVE, respuesta del SAT, NIV comparado) no se quita contestando «sí»; en
 * cambio, si la persona ve un problema donde la prueba salió bien, se le cree a ella.
 */
import { PASOS } from './guia.js'
import { facturaCompleta, nivDePapeles } from './expediente.js'
import { diferencias, limpiar } from './niv.js'

export const TITULO = {
  rojo: 'No pagues todavía',
  amarillo: 'Aclara esto antes de pagar',
  gris: 'Te falta revisar',
  verde: 'Sin alertas en lo que revisaste',
}

const hallazgo = (color, texto, accion) => ({ estado: color, texto, accion })
const BIEN = { estado: 'bien' }

const SAT = {
  vigente: () => BIEN,
  cancelado: () => hallazgo('rojo', 'El SAT dice que la factura está cancelada', 'No pagues: una factura cancelada no ampara el auto. Pide la vigente.'),
  no_coincide: (qr) => qr
    ? hallazgo('rojo', 'El folio existe en el SAT, pero con otros datos', 'No pagues con esa factura. Pide el archivo original (XML).')
    : hallazgo('amarillo', 'El SAT no encontró la factura con los datos que leímos de la foto', 'Escanea su código QR para salir de dudas.'),
  no_encontrado: (qr) => qr
    ? hallazgo('rojo', 'El SAT no tiene esa factura', 'No pagues con esa factura. Pide el archivo original (XML).')
    : hallazgo('amarillo', 'El SAT no encontró la factura con los datos que leímos de la foto', 'Escanea su código QR para salir de dudas.'),
}

/** Lo que se puede saber sin preguntarle a la persona. `null` = no hay con qué. */
const COMPROBAR = {
  robo({ repuve }) {
    if (!repuve) return null
    if (repuve.is_stolen === true) return hallazgo('rojo', PASOS[0].no.texto, PASOS[0].no.accion)
    if (repuve.is_stolen === false && repuve.has_legal_status === false) {
      return hallazgo('amarillo', 'REPUVE marca una situación legal irregular', 'Pide que te lo aclaren en REPUVE antes de pagar.')
    }
    if (repuve.is_stolen === false) return BIEN
    return { estado: 'gris', texto: 'REPUVE no tiene registro de esa placa', accion: 'Consulta otra vez con el NIV.' }
  },
  niv(auto) {
    const papeles = nivDePapeles(auto)
    if (!auto.nivAuto || !papeles) return null
    if (auto.nivAuto === papeles) return BIEN
    // Una foto puede confundir un carácter: con uno o dos se pide comparar, no se da por hecho.
    return auto.nivAuto.length === papeles.length && diferencias(auto.nivAuto, papeles) <= 2
      ? hallazgo('amarillo', 'El NIV del auto y el de los papeles casi son iguales', 'Compáralos letra por letra: si de verdad cambia una, no pagues.')
      : hallazgo('rojo', 'El NIV del auto no es el de los papeles', PASOS[1].no.accion)
  },
  // Lo que contestó el SAT vale para la factura por la que se preguntó, no para la que se puso después.
  factura: (auto) => (esDeEstaFactura(auto) ? SAT[auto.informe.sat]?.(auto.factura.leido_de === 'qr') ?? null : null),
}

const mismoFolio = (a, b) => limpiar(a) === limpiar(b)
/** ¿El reporte pagado preguntó por la factura que hoy tiene el auto? */
export const esDeEstaFactura = ({ informe, factura }) => Boolean(informe?.folio) && mismoFolio(informe.folio, factura?.folio_fiscal_uuid)

const parecido = (a, b) => {
  const [x, y] = [a, b].map((t) => limpiar(String(t ?? '').normalize('NFD')))
  return !x || !y || x.includes(y) || y.includes(x)
}

/** Lo que se nota al juntar los papeles con el anuncio. */
function cruces(auto) {
  const { factura: f, anuncio: a, niv, informe } = auto
  const vistos = []
  // Si el NIV del auto ya es el de los papeles, esos papeles son de este auto y el anuncio era el equivocado.
  const cruce = (id, texto, accion, seAclaraCon = 'niv') => vistos.push({ id, seAclaraCon, ...hallazgo('amarillo', texto, accion) })
  if (f && a) {
    const otroAuto = !parecido(f.marca, a.marca) ? [f.marca, a.marca] : !parecido(f.modelo, a.modelo) ? [f.modelo, a.modelo] : null
    if (otroAuto) cruce('cruce-auto', `La factura dice ${otroAuto[0]} y el anuncio ${otroAuto[1]}`, 'Pregunta por qué, y compara la factura con el auto.')
    if (Number(f.ano) && Number(a.ano) && Math.abs(f.ano - a.ano) > 1) {
      cruce('cruce-ano', `La factura es de un ${f.ano} y el anuncio de un ${a.ano}`, 'El año cambia mucho el precio: aclara cuál es.')
    }
  }
  const papeles = nivDePapeles(auto)
  if (a?.niv && [papeles, auto.nivAuto].some((otro) => otro && otro !== a.niv)) {
    cruce('cruce-niv-anuncio', 'El NIV del anuncio no es el de este auto', 'Puede ser el anuncio de otro auto. Pregunta por qué.')
  }
  // Lo del SAT ya se dice aparte; y si después se cambió la factura, ese reporte era de otros papeles.
  const deEstosPapeles = !informe?.folio || mismoFolio(informe.folio, f?.folio_fiscal_uuid)
  if (informe?.nivel === 'red' && deEstosPapeles && (informe.sat ?? 'vigente') === 'vigente') {
    vistos.push({ id: 'informe', ...hallazgo('rojo', 'Tu reporte completo salió en rojo', 'Ábrelo: ahí dice qué encontró y qué hacer.') })
  }
  if (niv && f?.niv && limpiar(f.niv) !== niv) {
    cruce('cruce-niv', 'El NIV que escribiste no es el que leímos en la factura', 'Compáralos letra por letra.', null)
  }
  return vistos
}

const COLOR_ALERTA = { high: 'rojo', medium: 'amarillo' }
const ACCION_ALERTA = { high: 'No deposites nada por adelantado y pide ver el auto con sus papeles.', medium: 'Pregúntalo antes de ir a verlo.' }

/** Lo que decía el anuncio deja de contar cuando se confirma en persona: con qué paso, según el tipo de alerta. */
const SE_ACLARA_CON = {
  advance_payment_request: 'sinPrisa', urgency: 'sinPrisa', no_inspection_allowed: 'mecanico', seller_abroad: 'dueno',
  vague_history: 'original', other: 'robo',
}

/** El servidor manda «pide depósito o anticipo: '…el pedazo del anuncio…'». */
const delAnuncio = (anuncio, bien) => (anuncio?.alertas ?? [])
  .filter((a) => COLOR_ALERTA[a.severity] && !bien.has(SE_ACLARA_CON[a.flag])).map((a, n) => {
  const [, que, cita] = String(a.excerpt).match(/^(.*?): '(.*)'$/s) ?? [null, String(a.excerpt)]
  return { id: `anuncio-${n}`, ...hallazgo(COLOR_ALERTA[a.severity], `El anuncio: ${que}`, ACCION_ALERTA[a.severity]), cita, seAclaraCon: SE_ACLARA_CON[a.flag] }
})

/** Un paso de la guía: bien | rojo | amarillo | gris (se intentó y no se sabe) | falta. */
export function estadoDePaso(paso, auto) {
  const comprobado = COMPROBAR[paso.id]?.(auto)
  const respuesta = auto.respuestas[paso.id]
  const cede = (comprobado?.estado === 'gris' && respuesta) || (comprobado?.estado === 'bien' && respuesta === 'no')
  if (comprobado && !cede) return { ...comprobado, fuente: 'comprobado' }
  if (respuesta === 'si') return { ...BIEN, fuente: 'tu' }
  if (respuesta === 'no') return { ...hallazgo(paso.no.color, paso.no.texto, paso.no.accion), fuente: 'tu' }
  if (respuesta === 'nose') return { estado: 'gris', texto: 'No lo pudiste ver', accion: paso.como, fuente: 'tu' }
  return { estado: 'falta' }
}

export function evaluar(auto) {
  const pasos = PASOS.map((paso) => ({ id: paso.id, paso, ...estadoDePaso(paso, auto) }))
  const bien = pasos.filter((p) => p.estado === 'bien')
  const yaBien = new Set(bien.map((b) => b.id))
  const alertas = [...pasos, ...cruces(auto).filter((c) => !yaBien.has(c.seAclaraCon)), ...delAnuncio(auto.anuncio, yaBien)]
  const hallazgos = ['rojo', 'amarillo'].flatMap((color) => alertas.filter((h) => h.estado === color))
  const pendientes = pasos.filter((p) => p.estado === 'falta' || p.estado === 'gris')
  const hechas = bien.filter((p) => p.paso.esencial).length
  const total = PASOS.filter((p) => p.esencial).length
  const color = hallazgos[0]?.estado ?? (hechas < total ? 'gris' : 'verde')
  return { color, titulo: TITULO[color], hallazgos, bien, pendientes, esenciales: { hechas, total }, siguiente: siguiente(auto, pendientes) }
}

/** Lo más útil que puede hacer ahora, o null si ya no falta nada. */
function siguiente(auto, pendientes) {
  const paso = pendientes.find((p) => p.estado === 'falta') ?? pendientes[0]
  if (!paso) return null
  if (paso.id === 'robo' && !auto.placa && !nivDePapeles(auto)) return { paso: 'robo', texto: 'Pon la placa' }
  if (paso.id === 'robo') return { paso: 'robo', texto: 'Revisar si tiene reporte de robo' }
  if (paso.id === 'niv') return { paso: 'niv', texto: 'Comparar el NIV' }
  if (paso.id === 'factura') return { paso: 'factura', texto: facturaCompleta(auto.factura) ? 'Preguntarle al SAT por la factura' : 'Escanear la factura' }
  if (paso.id === 'dueno') return { paso: 'dueno', texto: 'Comparar quién vende' }
  return { paso: paso.id, texto: `Revisar: ${paso.paso.corto.toLowerCase()}` }
}
