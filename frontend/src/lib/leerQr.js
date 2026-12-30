/**
 * Lee el código QR de una factura directo de la cámara, dentro del teléfono: es instantáneo y no gasta IA.
 *
 * Android trae su propio lector (BarcodeDetector); en iPhone y Firefox se carga jsQR, sólo cuando hace falta.
 * Aquí sólo se decide si parece del SAT; quien lo interpreta y valida es el servidor (`invoice_qr.py`).
 */

const ES_DEL_SAT = /^https:\/\/verificacfdi\.facturaelectronica\.sat\.gob\.mx\/|^\?(?=.*re=)(?=.*rr=)(?=.*tt=)(?=.*id=)/i

export const esQrDeFactura = (texto) => typeof texto === 'string' && texto.length <= 600 && ES_DEL_SAT.test(texto.trim())

let lector = null

async function crearLector() {
  try {
    if ((await window.BarcodeDetector?.getSupportedFormats())?.includes('qr_code')) {
      const nativo = new window.BarcodeDetector({ formats: ['qr_code'] })
      return async (lienzo) => (await nativo.detect(lienzo)).map((c) => c.rawValue)
    }
  } catch { /* el del navegador no sirve: seguimos con jsQR */ }
  const { default: jsQR } = await import('jsqr')
  return async (lienzo) => {
    const { data, width, height } = lienzo.getContext('2d').getImageData(0, 0, lienzo.width, lienzo.height)
    const codigo = jsQR(data, width, height, { inversionAttempts: 'dontInvert' })
    return codigo ? [codigo.data] : []
  }
}

/** Texto del QR de una factura en ese lienzo, o null. Nunca lanza. */
export async function leerQrDeFactura(lienzo) {
  try {
    lector ??= crearLector()
    return (await (await lector)(lienzo)).find(esQrDeFactura)?.trim() ?? null
  } catch {
    lector = null
    return null
  }
}
