import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import ElegirAuto from '../components/ElegirAuto.jsx'
import Volver from '../components/Volver.jsx'
import { api } from '../lib/api.js'
import { cambiar, crear, useAuto, useAutos } from '../lib/expediente.js'
import { leerAnuncio, soloEsLiga } from '../lib/leerAnuncio.js'

const CAMPOS = [
  { id: 'marca', texto: 'Marca', ejemplo: 'Honda' }, { id: 'modelo', texto: 'Modelo', ejemplo: 'Civic' },
  { id: 'ano', texto: 'Año', ejemplo: '2018', numero: true }, { id: 'precio', texto: 'Precio', ejemplo: '230000', numero: true },
]

/** Pega el texto de un anuncio, de donde sea. Los datos del auto se llenan solos y se pueden corregir. */
export default function Anuncio() {
  const { id } = useParams()
  const auto = useAuto(id)
  const autos = useAutos()
  const navigate = useNavigate()
  const [texto, setTexto] = useState(auto?.anuncio?.texto ?? '')
  const [corregido, setCorregido] = useState(() => {
    const { marca, modelo, ano, precio } = auto?.anuncio ?? {}
    return Object.fromEntries(Object.entries({ marca, modelo, ano, precio }).filter(([, v]) => v))
  })
  const [estado, setEstado] = useState('listo') // listo | revisando
  const [error, setError] = useState(null)
  const [duda, setDuda] = useState(null)

  const leido = leerAnuncio(texto)
  const valor = (campo) => corregido[campo] ?? leido[campo] ?? ''
  const abrir = (cual) => navigate(`/auto/${cual}`, { replace: Boolean(id) })

  async function revisar(e) {
    e.preventDefault()
    if (soloEsLiga(texto) && !leido.liga) {
      setError('No podemos abrir esa liga: Facebook y WhatsApp no lo permiten. Copia el texto del anuncio y pégalo aquí.')
      return
    }
    setEstado('revisando')
    setError(null)
    const res = await api.post('/api/anuncio/revisar', { texto: texto.slice(0, 6000) })
    setEstado('listo')
    if (!res.ok) {
      setError(res.status === 422 ? 'Pega el texto del anuncio.' : `No se pudo revisar. ${res.error}`)
      return
    }
    const datos = {
      anuncio: {
        texto, liga: leido.liga ?? null, alertas: res.data.alertas, marca: String(valor('marca')).trim(),
        modelo: String(valor('modelo')).trim(), ano: Number(valor('ano')) || null, precio: Number(valor('precio')) || null,
      },
      ...(leido.niv && !auto?.niv && { niv: leido.niv }),
    }
    if (id) { cambiar(id, datos); return abrir(id) }
    const candidatos = autos.filter((a) => !a.anuncio)
    if (candidatos.length) return setDuda({ datos, candidatos })
    return abrir(crear(datos))
  }

  return (
    <main className="pagina">
      <Volver a={id ? `/auto/${id}` : '/'} />
      <h1>El anuncio</h1>
      <p className="muted">Copia todo el texto del anuncio y pégalo. Sirve de Facebook, WhatsApp, Mercado Libre o donde sea.</p>
      <form onSubmit={revisar} className="forma" noValidate>
        <label>
          Texto del anuncio
          <textarea
            rows={7} value={texto} maxLength={20000} required
            onChange={(e) => { setTexto(e.target.value); setError(null) }}
            placeholder="Honda Civic 2018, único dueño, $230,000…"
          />
        </label>
        <fieldset>
          <legend>Datos del auto <span className="muted">(se llenan solos; corrige si hace falta)</span></legend>
          <div className="dos">
            {CAMPOS.map((c) => (
              <label key={c.id}>
                {c.texto}
                <input
                  type="text" inputMode={c.numero ? 'numeric' : 'text'} maxLength={40} value={valor(c.id)} placeholder={c.ejemplo}
                  onChange={(e) => setCorregido({ ...corregido, [c.id]: c.numero ? e.target.value.replace(/\D/g, '') : e.target.value })}
                />
              </label>
            ))}
          </div>
        </fieldset>
        {leido.liga && <p className="muted small">Leímos la liga de Mercado Libre: con ella el reporte también revisa las fotos.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <button type="submit" className="primary big ancho" disabled={estado === 'revisando' || !texto.trim()}>
          {estado === 'revisando' ? 'Revisando…' : 'Revisar el anuncio'}
        </button>
      </form>
      {duda && (
        <ElegirAuto
          autos={duda.candidatos} onElegir={(cual) => { cambiar(cual, duda.datos); abrir(cual) }}
          onNuevo={() => abrir(crear(duda.datos))} onClose={() => setDuda(null)}
        />
      )}
    </main>
  )
}
