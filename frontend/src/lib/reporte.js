/** Qué lleva el reporte de $49 de ESTE auto, y cómo se pide. */
import { api } from './api.js'
import { cambiar, facturaCompleta, listar, nivDe, nivDePapeles } from './expediente.js'
import { esDeEstaFactura } from './semaforo.js'

const datosDelAuto = ({ anuncio: a, factura: f }) => ({
  marca: a?.marca || f?.marca, modelo: a?.modelo || f?.modelo, ano: Number(a?.ano || f?.ano) || undefined,
  precio: a?.precio, texto: a?.texto?.slice(0, 6000),
})
const sinVacios = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v))

/** Lo que sí va a traer con lo que ya se juntó, y qué falta para lo demás: nadie paga a ciegas. */
export function loQueTrae(auto) {
  const { marca, modelo, ano, precio } = datosDelAuto(auto)
  const liga = Boolean(auto.anuncio?.liga)
  return [
    { id: 'robo', texto: 'El resultado de REPUVE', listo: Boolean(auto.repuve?.sello), falta: 'consúltalo en la guía, es gratis' },
    { id: 'sat', texto: 'Qué contesta el SAT de la factura', listo: facturaCompleta(auto.factura), falta: 'escanea el QR de la factura' },
    { id: 'precio', texto: 'Si el precio es justo, contra autos iguales', listo: liga || Boolean(marca && modelo && ano && precio), falta: 'agrega marca, modelo, año y precio' },
    { id: 'fotos', texto: 'Qué se nota en las fotos del anuncio', listo: liga, falta: 'pega la liga de Mercado Libre' },
    { id: 'pdf', texto: 'Todo junto en un PDF', listo: true },
  ]
}

export const sePuedePedir = (auto) => Boolean(auto.placa || nivDe(auto).length === 17)

/** Lo que Mercado Pago pone en el recibo: el auto, nunca su placa ni su NIV. */
export function tituloDelCobro(auto) {
  const { marca, modelo, ano } = datosDelAuto(auto)
  return [marca, modelo, ano].filter(Boolean).join(' ').slice(0, 60) || 'Auto usado'
}

/** Cuerpo de `POST /api/scan/plate`: se manda todo junto al pedir el reporte, que caduca en 24 horas. */
export function cuerpoDelReporte(auto) {
  const niv = nivDe(auto)
  const anuncio = sinVacios(datosDelAuto(auto))
  return sinVacios({
    manual_plate: auto.placa,
    manual_vin: niv.length === 17 && niv,
    niv_auto: nivDePapeles(auto) && auto.nivAuto,
    invoice_extra: auto.factura,
    repuve_sello: auto.repuve?.sello,
    anuncio: Object.keys(anuncio).length > 0 && anuncio,
  })
}

/** Cuando llega el reporte pagado, lo que contestó el SAT pasa al semáforo del auto. Regresa el auto, o null. */
export function guardarInforme(ref, reporte) {
  const auto = listar().find((a) => a.pagos.includes(ref))
  if (!auto) return null
  const informe = {
    ref, folio: reporte.invoice?.folio_fiscal_uuid ?? null, sat: reporte.invoice?.sat_status ?? null,
    nivel: reporte.risk_level, score: reporte.score,
  }
  if (JSON.stringify(auto.informe) !== JSON.stringify(informe)) cambiar(auto.id, { informe })
  return auto
}

/** Ya pagó su reporte, pero ese día el SAT no contestó por esta misma factura: no tiene por qué pagar otra vez. */
export const faltaElSat = (auto) => Boolean(auto.informe && !auto.informe.sat && facturaCompleta(auto.factura) && esDeEstaFactura(auto))

/** Le vuelve a preguntar al SAT por un reporte ya pagado. Regresa `{ reporte }` al día, o `{ error }` para mostrarlo. */
export async function preguntarOtraVezAlSat(ref) {
  let llave = null
  try { llave = localStorage.getItem(`verificarro_polling_${ref}`) } catch { /* sin permiso de guardar: contesta 401 */ }
  const res = await api.post(`/api/payments/${ref}/sat?token=${encodeURIComponent(llave ?? '')}`)
  if (!res.ok) return { error: res.status === 401 ? 'Este teléfono ya no tiene la llave de ese pago. Tu reporte está en tu correo.' : res.error }
  guardarInforme(ref, res.data.report_json)
  return { reporte: res.data.report_json }
}
