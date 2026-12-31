const FRASE = {
  rojo: 'Hay algo que puede costarte el auto o el dinero.',
  amarillo: 'Puede tener explicación. Pídela antes de soltar el dinero.',
  gris: 'Todavía no hay alertas, pero falta lo más importante.',
  verde: 'Llévalo con tu mecánico antes de cerrar el trato.',
}

/** El resultado: el color ya llena la pantalla; aquí va en palabras. */
export default function Semaforo({ resultado: { color, titulo, esenciales: { hechas, total } } }) {
  return (
    <section className="semaforo" aria-live="polite">
      <h2 key={color}>{titulo}</h2>
      <p>{FRASE[color]}</p>
      <div className="avance" role="img" aria-label={`${hechas} de ${total} esenciales`}>
        {Array.from({ length: total }, (_, n) => <i key={n} className={n < hechas ? 'hecha' : ''} />)}
        <span>{hechas} de {total} esenciales</span>
      </div>
    </section>
  )
}
