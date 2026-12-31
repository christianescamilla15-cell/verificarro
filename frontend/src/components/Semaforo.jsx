import { AlertTriangle, CheckCircle2, CircleDashed, OctagonX } from 'lucide-react'

const ICONO = { rojo: OctagonX, amarillo: AlertTriangle, gris: CircleDashed, verde: CheckCircle2 }
const FRASE = {
  rojo: 'Hay algo que puede costarte el auto o el dinero.',
  amarillo: 'Puede tener explicación. Pídela antes de soltar el dinero.',
  gris: 'Todavía no hay alertas, pero falta lo más importante.',
  verde: 'Llévalo con tu mecánico antes de cerrar el trato.',
}

export function IconoColor({ color, size = 24 }) {
  const Icono = ICONO[color]
  return <span className={`icono-color es-${color}`}><Icono size={size} strokeWidth={2.4} aria-hidden="true" /></span>
}

/** El resultado: nunca sólo por color, siempre con icono y palabras. */
export default function Semaforo({ resultado: { color, titulo, esenciales: { hechas, total } } }) {
  return (
    <section className={`semaforo es-${color}`} aria-live="polite">
      <IconoColor color={color} size={34} />
      <div>
        <h2>{titulo}</h2>
        <p>{FRASE[color]}</p>
      </div>
      <div className="avance" role="img" aria-label={`${hechas} de ${total} esenciales`}>
        {Array.from({ length: total }, (_, n) => <i key={n} className={n < hechas ? 'hecha' : ''} />)}
        <span>{hechas} de {total} esenciales</span>
      </div>
    </section>
  )
}
