import { createContext, useEffect } from 'react'

const TINTA = '#17060f', CREMA = '#fff3df'

/** El color de cada pantalla. Rojo, amarillo, verde y gris se guardan para lo que ya se sabe del auto. */
export const FONDOS = {
  rosa: { fondo: '#ff8ac4', letra: TINTA, otra: '#0a7f75' },
  celeste: { fondo: '#7cc8ff', letra: TINTA, otra: '#c4124f' },
  lila: { fondo: '#bba4ff', letra: TINTA, otra: '#b3123f' },
  crema: { fondo: CREMA, letra: TINTA, otra: '#d1175b' },
  noche: { fondo: '#210c1b', letra: CREMA, otra: '#ff8ac4', activa: CREMA },
  gris: { fondo: '#d9d2c6', letra: TINTA, otra: '#c4124f' },
  rojo: { fondo: '#ff4b33', letra: TINTA, otra: CREMA },
  amarillo: { fondo: '#ffc62e', letra: TINTA, otra: '#b3123f' },
  verde: { fondo: '#1fce86', letra: TINTA, otra: '#8f0f52' },
}

export const Fondo = createContext(FONDOS.rosa)

/** Una pantalla de un solo color. Con `sola` se quitan el encabezado y el menú: queda nada más lo que hay que hacer. */
export default function Pantalla({ fondo = 'rosa', sola = false, className = '', children }) {
  const colores = FONDOS[fondo]
  useEffect(() => {
    const raiz = document.documentElement
    for (const [nombre, valor] of Object.entries({ activa: colores.fondo, ...colores })) raiz.style.setProperty(`--${nombre}`, valor)
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', colores.fondo)
  }, [colores])
  useEffect(() => {
    document.documentElement.toggleAttribute('data-sola', sola)
    return () => document.documentElement.removeAttribute('data-sola')
  }, [sola])
  return <Fondo.Provider value={colores}><main className={`pantalla ${className}`}>{children}</main></Fondo.Provider>
}

/** El color de la respuesta se derrama desde el dedo hacia toda la pantalla y se va. */
export function derramar(color, { clientX, clientY }) {
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
  const mancha = document.createElement('div')
  if (!mancha.animate) return
  mancha.className = 'mancha'
  mancha.style.background = FONDOS[color].fondo
  document.body.append(mancha)
  const x = clientX || window.innerWidth / 2, y = clientY || window.innerHeight
  const r = Math.hypot(window.innerWidth, window.innerHeight)
  mancha.animate([
    { clipPath: `circle(0px at ${x}px ${y}px)`, opacity: 1 }, { clipPath: `circle(${r}px at ${x}px ${y}px)`, opacity: 1, offset: 0.45 },
    { clipPath: `circle(${r}px at ${x}px ${y}px)`, opacity: 0 },
  ], { duration: 720, easing: 'cubic-bezier(.3,.7,.3,1)' }).onfinish = () => mancha.remove()
}
