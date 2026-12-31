import { useEffect, useState } from 'react'
import { Smartphone } from 'lucide-react'

const yaInstalada = () => window.matchMedia?.('(display-mode: standalone)').matches || navigator.standalone === true
const esIphone = () => /iPhone|iPad|iPod/.test(navigator.userAgent)

/** Botón «Instalar» en Android; en iPhone, donde sólo se puede a mano, los pasos. En otro caso, nada. */
export default function InstalarApp() {
  const [aviso, setAviso] = useState(() => window.__instalar ?? null)
  const [instalada, setInstalada] = useState(yaInstalada)

  useEffect(() => {
    const ofrecer = (e) => { e.preventDefault(); setAviso(e) }
    const lista = () => { window.__instalar = null; setInstalada(true) }
    window.addEventListener('beforeinstallprompt', ofrecer)
    window.addEventListener('appinstalled', lista)
    return () => {
      window.removeEventListener('beforeinstallprompt', ofrecer)
      window.removeEventListener('appinstalled', lista)
    }
  }, [])

  if (instalada) return null
  if (aviso) {
    return (
      <button className="secondary" onClick={async () => {
        await aviso.prompt()
        window.__instalar = null
        setAviso(null) // cada aviso del navegador sirve una sola vez
      }}>
        <Smartphone size={18} /> Instalar en mi celular
      </button>
    )
  }
  if (!esIphone()) return null
  return (
    <p className="muted small">
      Para tenerla como app: abre el menú <strong>Compartir</strong> de Safari y elige <strong>Agregar a inicio</strong>.
    </p>
  )
}
