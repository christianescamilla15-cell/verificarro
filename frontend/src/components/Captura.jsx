import { useState } from 'react'
import { cambiar, crear, listar, nivDePapeles } from '../lib/expediente.js'
import ElegirAuto from './ElegirAuto.jsx'
import PlateScanner from './PlateScanner.jsx'
import VinScanner from './VinScanner.jsx'

const yaEs = (datos) => (auto) => (datos.placa && auto.placa === datos.placa)
  || (datos.niv && nivDePapeles(auto) === datos.niv) || (datos.nivAuto && auto.nivAuto === datos.nivAuto)
  || (datos.factura?.folio_fiscal_uuid && auto.factura?.folio_fiscal_uuid === datos.factura.folio_fiscal_uuid)

/**
 * Captura un dato (`tipo`: placa | factura | niv | nivAuto) y lo guarda en el auto que toca.
 *
 * Sin `autoId` decide solo: si ya hay un auto con ese dato, es ése; si hay autos a los que les falta, pregunta; si no,
 * crea uno.
 */
export default function Captura({ tipo, autoId, onListo, onClose }) {
  const [duda, setDuda] = useState(null)

  function guardar(datos) {
    const ponerEn = (id) => { cambiar(id, datos); onListo(id) }
    if (autoId) return ponerEn(autoId)
    const mismo = listar().find(yaEs(datos))
    if (mismo) return ponerEn(mismo.id)
    const [campo] = Object.keys(datos)
    const candidatos = listar().filter((a) => !a[campo])
    if (candidatos.length) return setDuda({ datos, candidatos, ponerEn })
    return onListo(crear(datos))
  }

  if (duda) {
    return (
      <ElegirAuto
        autos={duda.candidatos} onElegir={duda.ponerEn} onNuevo={() => onListo(crear(duda.datos))} onClose={onClose}
      />
    )
  }
  if (tipo === 'niv' || tipo === 'nivAuto') return <VinScanner onNiv={(niv) => guardar({ [tipo]: niv })} onClose={onClose} />
  return (
    <PlateScanner
      modo={tipo} onClose={onClose} onFactura={(factura) => guardar({ factura })}
      onResult={({ plate, vin, delAuto }) => guardar(plate ? { placa: plate } : { [delAuto ? 'nivAuto' : 'niv']: vin })}
    />
  )
}
