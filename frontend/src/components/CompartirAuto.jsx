import { useState } from 'react'
import { Share2 } from 'lucide-react'
import { nombreDe } from '../lib/expediente.js'

/** Texto para mandarle a alguien de confianza. Nunca lleva RFC, nombres, placa ni NIV completos. */
export function resumen(auto, { titulo, hallazgos, pendientes, bien }) {
  const lista = (cosas) => cosas.map((c) => `• ${c}`).join('\n')
  const nombre = nombreDe(auto).replace(/^(Placa|NIV).*/, 'Un auto usado')
  return [
    `Estoy checando: ${nombre}`, titulo,
    hallazgos.length && `Por aclarar:\n${lista(hallazgos.map((h) => h.texto))}`,
    bien.length && `Ya revisado:\n${lista(bien.map((b) => b.paso.bien))}`,
    pendientes.length && `Falta: ${pendientes.map((p) => p.paso.corto.toLowerCase()).join(', ')}`,
    'https://verificarro.mx',
  ].filter(Boolean).join('\n\n')
}

export default function CompartirAuto({ auto, resultado }) {
  const [copiado, setCopiado] = useState(false)
  async function compartir() {
    const texto = resumen(auto, resultado)
    try {
      if (navigator.share) return await navigator.share({ text: texto })
      await navigator.clipboard.writeText(texto)
      setCopiado(true)
    } catch { /* cerró la ventana de compartir */ }
    return undefined
  }
  return (
    <button type="button" className="secondary ancho" onClick={compartir}>
      <Share2 size={18} /> {copiado ? 'Copiado: pégalo donde quieras' : 'Pedir opinión a alguien'}
    </button>
  )
}
