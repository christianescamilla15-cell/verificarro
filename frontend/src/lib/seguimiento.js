/**
 * Seguimiento en vivo hacia la base común (VITE_MAQUINA_URL). Sin esa variable, todo aquí es un no-op.
 *
 * Lo que se manda: qué paso dio la visita, en qué página y de qué sitio llegó, con un número al azar que vive en
 * sessionStorage y muere al cerrar la pestaña. Lo que NUNCA se manda: correo, placa, VIN, texto del anuncio, ni la
 * dirección completa (los enlaces de pago y de acceso llevan llaves en ella).
 *
 * Reglas: respeta «No rastrear», no espera respuesta, se rinde a los 2 segundos y ningún error sale de aquí.
 */

const APUESTA = 'verificarro'
const LLAVE_VISITA = 'verificarro_visita'
const LLAVE_ORIGEN = 'verificarro_origen'
const TOPE_MS = 2000

const base = () => (import.meta.env.VITE_MAQUINA_URL || '').trim().replace(/\/+$/, '')

/** ¿Hay base común a dónde mandar? El componente de retro se muestra sólo si la hay. */
export const hayMaquina = () => base() !== ''

export function noRastrear() {
  return [navigator.doNotTrack, window.doNotTrack].some((v) => v === '1' || v === 'yes')
    || navigator.globalPrivacyControl === true
}

/** Ruta sin parámetros ni identificadores: `/preview/8f3c…` → `/preview/:id`. */
export function rutaLimpia(ruta) {
  return String(ruta).split(/[?#]/)[0]
    .split('/')
    .map((parte) => (/\d/.test(parte) && parte.length >= 5 ? ':id' : parte))
    .join('/')
    .slice(0, 120) || '/'
}

function azar() {
  if (crypto.randomUUID) return crypto.randomUUID()
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('')
}

function recordar(llave, crear) {
  try {
    let valor = sessionStorage.getItem(llave)
    if (!valor) {
      valor = crear()
      sessionStorage.setItem(llave, valor)
    }
    return valor
  } catch {
    return crear() // modo privado sin almacenamiento: vale para este aviso y ya
  }
}

function calcularOrigen() {
  const utm = new URLSearchParams(window.location.search).get('utm_source')
  if (utm && /^[\w.-]{1,40}$/.test(utm)) return utm.toLowerCase()
  try {
    const sitio = new URL(document.referrer).hostname
    if (sitio && sitio !== window.location.hostname) return sitio
  } catch { /* sin referidor */ }
  return 'directo'
}

/** Id de la visita, o null si el seguimiento está apagado o la persona pidió no ser rastreada. */
export function visitante() {
  if (!hayMaquina() || noRastrear()) return null
  return recordar(LLAVE_VISITA, azar)
}

function mandar(camino, cuerpo) {
  return fetch(`${base()}${camino}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(cuerpo),
    keepalive: true, // que sobreviva al salto a Mercado Pago
    credentials: 'omit',
    signal: AbortSignal.timeout?.(TOPE_MS),
  })
}

/** Registra un paso: visita | inicio | resultado | pago_iniciado | error. No regresa nada y no lanza. */
export function registrar(tipo, datos = {}) {
  try {
    const id = visitante()
    if (!id) return
    mandar('/api/eventos', {
      apuesta: APUESTA,
      tipo,
      visitante: id,
      pagina: rutaLimpia(window.location.pathname),
      origen: recordar(LLAVE_ORIGEN, calcularOrigen),
      datos,
    }).catch(() => {})
  } catch { /* el seguimiento jamás rompe la página */ }
}

/** Manda la opinión que la persona escribió. Devuelve true si llegó. */
export async function enviarRetro({ calificacion, texto, correo }) {
  try {
    const res = await mandar('/api/retro', {
      apuesta: APUESTA,
      // Escribirnos es decisión suya, pero «No rastrear» se respeta: el número es nuevo y no se guarda.
      visitante: visitante() || azar(),
      pagina: rutaLimpia(window.location.pathname),
      calificacion: calificacion || null,
      texto: (texto || '').trim().slice(0, 1000),
      ...(correo?.trim() ? { correo: correo.trim() } : {}),
    })
    return res.ok
  } catch {
    return false
  }
}
