import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import Carro from '../carro/Carro.jsx'
import ElegirAuto from '../components/ElegirAuto.jsx'
import Pantalla from '../components/Pantalla.jsx'
import Volver from '../components/Volver.jsx'
import { api } from '../lib/api.js'
import { cambiar, crear, useAuto, useAutos } from '../lib/expediente.js'
import { leerAnuncio, soloEsLiga } from '../lib/leerAnuncio.js'
import { precio } from '../lib/pesos.js'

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
    // Sólo lo que la persona corrigió a mano: lo demás se vuelve a leer del texto.
    const guardado = auto?.anuncio, deAntes = leerAnuncio(guardado?.texto)
    return Object.fromEntries(CAMPOS.map((c) => [c.id, guardado?.[c.id]]).filter(([campo, v]) => v && v !== deAntes[campo]))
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
        niv: leido.niv ?? null,
      },
    }
    if (id) { cambiar(id, datos); return abrir(id) }
    const candidatos = autos.filter((a) => !a.anuncio)
    if (candidatos.length) return setDuda({ datos, candidatos })
    return abrir(crear(datos))
  }

  return (
    <Pantalla fondo="celeste" className="con-carro">
      <Volver a={id ? `/auto/${id}` : '/'} />
      <h1>El anuncio</h1>
      <div className="escenario">
        <Carro vista="frente" placa={auto?.placa} vidrio={Number(valor('precio')) ? precio(Number(valor('precio'))) : 'SE VENDE'} />
      </div>
      <form onSubmit={revisar} className="forma" noValidate>
        <label>
          Texto del anuncio
          <textarea
            rows={5} value={texto} maxLength={20000} required
            onChange={(e) => { setTexto(e.target.value); setCorregido({}); setError(null) }}
            placeholder="Cópialo completo y pégalo aquí. De Facebook, WhatsApp, Mercado Libre o donde sea."
          />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <fieldset>
          <legend>Se llenan solos. Corrige si hace falta</legend>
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
        {leido.liga && <p>Leímos la liga de Mercado Libre: con ella el reporte también revisa las fotos.</p>}
        <button type="submit" className="primary ancho" disabled={estado === 'revisando' || !texto.trim()}>
          {estado === 'revisando' ? 'Revisando…' : 'Revisar el anuncio'}
        </button>
      </form>
      {duda && (
        <ElegirAuto
          autos={duda.candidatos} onElegir={(cual) => { cambiar(cual, duda.datos); abrir(cual) }}
          onNuevo={() => abrir(crear(duda.datos))} onClose={() => setDuda(null)}
        />
      )}
    </Pantalla>
  )
}
