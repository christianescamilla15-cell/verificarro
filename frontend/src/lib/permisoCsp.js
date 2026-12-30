/**
 * Falla el build si VITE_MAQUINA_URL no está permitida en `connect-src` de vercel.json (o no usa https).
 * Es preferible un despliegue detenido —queda la versión anterior— a uno que mide cero sin avisar.
 */
export function exigirPermisoCsp(maquinaUrl, vercel) {
  const url = (maquinaUrl || '').trim()
  if (!url) return
  const origen = new URL(url).origin
  if (!origen.startsWith('https://')) throw new Error(`VITE_MAQUINA_URL debe usar https: ${origen}`)
  const csp = vercel.headers.flatMap((h) => h.headers).find((h) => h.key === 'Content-Security-Policy')?.value || ''
  const conecta = csp.split(';').map((d) => d.trim()).find((d) => d.startsWith('connect-src ')) || ''
  if (!conecta.split(/\s+/).includes(origen)) {
    throw new Error(`Agrega ${origen} a connect-src en frontend/vercel.json: el navegador bloquearía el seguimiento.`)
  }
}
