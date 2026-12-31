import { loQueTrae } from '../lib/reporte.js'

/** Lo que el reporte de este auto trae con lo que ya se juntó, y qué agregar para lo demás. */
export default function LoQueTrae({ auto }) {
  return (
    <ul className="lista-trae">
      {loQueTrae(auto).map(({ id, texto, listo, falta }) => (
        <li key={id} className={listo ? '' : 'sin-dato'}>
          <i role="img" aria-label={listo ? 'Incluido' : 'Todavía no'} />
          <span>{texto}{!listo && <small>Para tenerlo, {falta}.</small>}</span>
        </li>
      ))}
    </ul>
  )
}
