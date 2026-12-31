/** Qué lleva el reporte de $49 de ESTE auto, y cómo se pide. */
import { cambiar, facturaCompleta, listar, nivDePapeles } from './expediente.js'

const datosDelAuto = ({ anuncio: a, factura: f }) => ({
  marca: a?.marca || f?.marca, modelo: a?.modelo || f?.modelo, ano: Number(a?.ano || f?.ano) || undefined,
  precio: a?.precio, texto: a?.texto?.slice(0, 6000),
})
const sinVacios = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v))

/** Lo que sí va a traer con lo que ya se juntó, y qué falta para lo demás: nadie paga a ciegas. */
export function loQueTrae(auto) {
  const { marca, modelo } = datosDelAuto(auto)
  const liga = Boolean(auto.anuncio?.liga)
  return [
    { id: 'robo', texto: 'El resultado de REPUVE', listo: Boolean(auto.repuve?.sello), falta: 'consúltalo en la guía, es gratis' },
    { id: 'sat', texto: 'Qué contesta el SAT de la factura', listo: facturaCompleta(auto.factura), falta: 'escanea el QR de la factura' },
    { id: 'precio', texto: 'Si el precio es justo, contra autos iguales', listo: liga || Boolean(marca && modelo), falta: 'agrega la marca y el modelo' },
    { id: 'fotos', texto: 'Qué se nota en las fotos del anuncio', listo: liga, falta: 'pega la liga de Mercado Libre' },
    { id: 'pdf', texto: 'Todo junto en un PDF', listo: true },
  ]
}

export const sePuedePedir = (auto) => Boolean(auto.placa || nivDePapeles(auto).length === 17)

/** Cuerpo de `POST /api/scan/plate`: se manda todo junto al pedir el reporte, que caduca en 24 horas. */
export function cuerpoDelReporte(auto) {
  const niv = nivDePapeles(auto)
  const anuncio = sinVacios(datosDelAuto(auto))
  return sinVacios({
    manual_plate: auto.placa,
    manual_vin: niv.length === 17 && niv,
    invoice_extra: auto.factura,
    repuve_sello: auto.repuve?.sello,
    anuncio: Object.keys(anuncio).length > 0 && anuncio,
  })
}

/** Cuando llega el reporte pagado, lo que contestó el SAT pasa al semáforo del auto. Regresa el auto, o null. */
export function guardarInforme(ref, reporte) {
  const auto = listar().find((a) => a.pago?.ref === ref)
  if (!auto) return null
  const informe = { sat: reporte.invoice?.sat_status ?? null, score: reporte.score }
  if (JSON.stringify(auto.informe) !== JSON.stringify(informe)) cambiar(auto.id, { informe })
  return auto
}
