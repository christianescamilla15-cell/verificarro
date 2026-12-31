import { useContext, useEffect, useRef, useState } from 'react'
import { Fondo } from '../components/Pantalla.jsx'
import { Carro as Motor } from './motor.js'

/**
 * Hay un solo carro para toda la página: se muda al hueco que esté a la vista y conserva su pose, así que al cambiar de
 * pantalla se ve el mismo carro girando hacia lo que sigue.
 */
const huecos = new Map() // elemento -> { pide, seVe: cuántos pixeles se ven }
let lienzo, motor, cargando

function preparar() {
  cargando ??= (async () => {
    if (!window.WebGL2RenderingContext) throw new Error('sin webgl')
    lienzo = document.createElement('canvas')
    lienzo.setAttribute('aria-hidden', 'true')
    ;[motor] = await Promise.all([
      Motor.crear(lienzo),
      Promise.race([
        Promise.all([document.fonts?.load('800 60px Saira'), document.fonts?.load('60px Plumon')]),
        new Promise((r) => setTimeout(r, 2500)),
      ]).catch(() => {}),
    ])
    motor.quieto = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    window.addEventListener('resize', () => motor.pedir())
    conElDedo()
  })()
  return cargando
}

function acomodar() {
  if (!motor) return
  const [lugar, { pide } = {}] = [...huecos].filter(([, h]) => h.seVe > 0).sort((a, b) => b[1].seVe - a[1].seVe)[0] ?? []
  motor.vivo = Boolean(lugar)
  if (!lugar) return
  const seMuda = lienzo.parentElement !== lugar
  if (seMuda) lugar.append(lienzo)
  const nuevo = !motor.color
  motor.fondo(pide.fondo)
  motor.piezas(pide.piezas ?? {})
  const escrito = `${pide.placa}|${pide.vidrio}`
  if (escrito !== motor.escrito) { motor.escrito = escrito; motor.texto(pide) }
  if (nuevo || pide.vista !== motor.vista) { motor.vista = pide.vista; motor.ver(pide.vista, nuevo) }
  motor.pedir()
}

/** De lado a lado lo gira; de arriba abajo la página se desplaza como siempre. Un toque dice qué pieza fue. */
function conElDedo() {
  let desde = null
  lienzo.addEventListener('pointerdown', (e) => { desde = { x: e.clientX, y: e.clientY, recorrido: 0 }; motor.suelto = false })
  window.addEventListener('pointermove', (e) => {
    if (!desde) return
    const dx = e.clientX - desde.x, dy = e.clientY - desde.y
    desde = { x: e.clientX, y: e.clientY, recorrido: desde.recorrido + Math.abs(dx) + Math.abs(dy) }
    if (desde.recorrido > 6) motor.girar(dx, e.pointerType === 'mouse' ? dy : 0)
  })
  const soltar = (e) => {
    const toque = desde && desde.recorrido <= 6 && e.type === 'pointerup' && e.target === lienzo
    desde = null
    if (!toque) return
    const { left, top } = lienzo.getBoundingClientRect()
    const pieza = motor.tocada(e.clientX - left, e.clientY - top)
    if (pieza) huecos.get(lienzo.parentElement)?.pide.onPieza?.(pieza)
  }
  window.addEventListener('pointerup', soltar)
  window.addEventListener('pointercancel', soltar)
}

/** `vista`: nombre en VISTAS · `piezas`: `{ cofre: 'falta' | '#color' }` · `onPieza(pieza)`: al tocarlo. */
export default function Carro({ vista = 'inicio', piezas, placa = '', vidrio = '', onPieza }) {
  const lugar = useRef(null)
  const { fondo, letra } = useContext(Fondo)
  const [sinCarro, setSinCarro] = useState(false)
  const pide = { vista, piezas, placa, vidrio, onPieza, fondo, letra }
  const ultimo = useRef(pide)
  ultimo.current = pide

  useEffect(() => {
    const aqui = lugar.current, hueco = { pide: ultimo.current, seVe: aqui.getBoundingClientRect().top < window.innerHeight * 0.8 ? 1 : 0 }
    huecos.set(aqui, hueco)
    const mirar = window.IntersectionObserver && new IntersectionObserver((vistos) => {
      hueco.seVe = vistos.at(-1).intersectionRect.height
      acomodar()
    }, { threshold: [0, 0.25, 0.5, 0.75, 1] })
    mirar?.observe(aqui)
    preparar().then(acomodar, () => setSinCarro(true))
    return () => { mirar?.disconnect(); huecos.delete(aqui); acomodar() }
  }, [])

  const llave = JSON.stringify([vista, piezas, placa, vidrio, fondo, letra])
  useEffect(() => {
    const hueco = huecos.get(lugar.current)
    if (hueco) { hueco.pide = ultimo.current; acomodar() }
  }, [llave])

  return <div className="carro" ref={lugar}>{sinCarro && <img src="/carro.webp" alt="" />}</div>
}
