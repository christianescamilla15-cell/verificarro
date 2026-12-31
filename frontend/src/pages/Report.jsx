import { useState } from 'react'
import { downloadPdf } from '../lib/api.js'
import { facturaCompleta, nombreDe } from '../lib/expediente.js'
import { pesos, precio } from '../lib/pesos.js'
import FindingList from '../components/FindingList.jsx'
import KVTable from '../components/KVTable.jsx'
import OtraVezAlSat from '../components/OtraVezAlSat.jsx'
import Pantalla from '../components/Pantalla.jsx'
import Retro from '../components/Retro.jsx'
import ScoreChip from '../components/ScoreChip.jsx'
import Volver from '../components/Volver.jsx'
import VinScanner from '../components/VinScanner.jsx'

const RESPUESTA_SAT = {
  vigente: 'Vigente: el SAT la tiene con estos mismos datos',
  cancelado: 'Cancelada: no respalda la venta',
  no_coincide: 'No coincide: el folio existe, pero con otro RFC u otro total',
  no_encontrado: 'No encontrada: el SAT no tiene ese folio',
}
const SIN_RESPUESTA_SAT = 'Sin revisar. Consúltala tú, gratis, en verificacfdi.facturaelectronica.sat.gob.mx'

const juntar = (...partes) => partes.filter(Boolean).join(' ')
/** Sólo los renglones que traen algo: un «—» no le sirve a nadie. */
const conDato = (filas) => filas.filter(([, valor]) => valor)

const Seccion = ({ titulo, children }) => <section className="report-section"><h2>{titulo}</h2>{children}</section>

/** `pago` = { externalRef, token }: con eso el servidor sabe de qué reporte armar el PDF. */
export default function ReportView({ reportData: r, pago, auto, onReporte }) {
  const [vinScannerOpen, setVinScannerOpen] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const [error, setError] = useState(null)
  const [vinResult, setVinResult] = useState(r.vin_check || null)
  const { listing: anuncio, repuve, price, invoice: factura } = r
  // «No se revisó» nunca se escribe como «está limpio»: el servidor dice qué parte falto y por qué.
  const falto = r.sin_revisar ?? {}
  const verTexto = Boolean(anuncio.description), verFotos = anuncio.photo_urls?.length > 0
  const verVendedor = Boolean(anuncio.seller_name) || r.seller_findings.length > 0
  const sinSeccion = [[factura, falto.factura], [verTexto, falto.anuncio], [verFotos, falto.fotos], [verVendedor, falto.vendedor]]
    .filter(([seVe, porQue]) => !seVe && porQue).map(([, porQue]) => porQue)

  async function handleDownload() {
    setDownloading(true)
    setError(null)
    try {
      const url = URL.createObjectURL(await downloadPdf(pago))
      const a = document.createElement('a')
      a.href = url
      a.download = `verificarro-${anuncio.year || 'reporte'}-${r.score}.pdf`
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
    } catch {
      setError('No pudimos descargar el PDF. Intenta otra vez; también te llegó por correo.')
    }
    setDownloading(false)
  }

  return (
    <Pantalla fondo={{ green: 'verde', yellow: 'amarillo' }[r.risk_level] ?? 'rojo'} className="report-view">
      {auto && <Volver a={`/auto/${auto.id}`}>{nombreDe(auto)}</Volver>}
      <ScoreChip score={r.score} risk={r.risk_level} />
      <p className="report-summary">{r.summary}</p>
      <button onClick={handleDownload} disabled={downloading} className="primary ancho">
        {downloading ? 'Preparando…' : 'Descargar PDF'}
      </button>
      {error && <p className="error" role="alert">{error}</p>}

      <div className="hoja">
        {factura && (
          <Seccion titulo="La factura ante el SAT">
            <KVTable rows={conDato([
              ['Qué contestó el SAT', RESPUESTA_SAT[factura.sat_status] || SIN_RESPUESTA_SAT],
              ['Folio fiscal', factura.folio_fiscal_uuid],
              ['Folio que escribiste', factura.invoice_number !== factura.folio_fiscal_uuid && factura.invoice_number],
              ['RFC de quien facturó', factura.rfc_emisor],
              ['RFC a quien se facturó', factura.rfc_receptor],
              ['Total', factura.total_mxn && pesos(factura.total_mxn)],
              ['Auto en la factura', juntar(factura.marca, factura.modelo, factura.ano)],
              ['NIV en la factura', factura.niv],
            ])} />
            {factura.notes && <p className="invoice-notes">{factura.notes}</p>}
            {!factura.sat_status && facturaCompleta({ ...factura, total: factura.total_mxn }) && pago?.token
              && <OtraVezAlSat referencia={pago.externalRef} onReporte={onReporte} />}
          </Seccion>
        )}

        <Seccion titulo="Reporte de robo (REPUVE)">
          <KVTable rows={conDato([
            ['Resultado', repuve.is_stolen === true ? 'Tiene reporte de robo'
              : repuve.is_stolen === false ? 'Sin reporte de robo'
              : `Sin consultar. ${repuve.error || falto.robo || 'Consúltalo gratis en repuve.gob.mx'}`],
            ['Situación legal', repuve.has_legal_status === true ? 'Regular' : repuve.has_legal_status === false && 'Irregular'],
            ['De dónde salió', repuve.source === 'captura' && 'De la captura que subiste'],
            ['Placa', repuve.plate], ['NIV', repuve.vin],
          ])} />
        </Seccion>

        <Seccion titulo="Lo que dice el NIV">
          {vinResult ? (
            <>
              <KVTable rows={conDato([
                ['En los papeles', r.niv_auto && vinResult.decoded.vin], ['En el auto', r.niv_auto],
                ['Marca', vinResult.decoded.nhtsa_make || vinResult.decoded.manufacturer],
                ['Modelo', vinResult.decoded.nhtsa_model],
                ['Año', vinResult.decoded.nhtsa_model_year || vinResult.decoded.year],
                ['¿Es el del anuncio?', vinResult.matches_listing ? 'Sí coincide' : 'No coincide'],
              ])} />
              {vinResult.alerts.length > 0 && <FindingList title="Por aclarar" findings={vinResult.alerts} getText={(a) => a.message} />}
              <FichaTecnica decoded={vinResult.decoded} />
            </>
          ) : <p className="muted">Todavía no comparas el NIV. Está abajo del parabrisas y en la puerta del conductor.</p>}
          <button onClick={() => setVinScannerOpen(true)} className="secondary ancho">
            {vinResult ? 'Comparar con el NIV del auto' : 'Escanear el NIV del auto'}
          </button>
        </Seccion>

        <Seccion titulo="Precio">
          {price.fair_price_mxn ? (
            <KVTable rows={conDato([
              ['Lo normal', precio(price.fair_price_mxn)],
              ['La mayoría está entre', price.range_low_mxn && price.range_high_mxn
                && `${precio(price.range_low_mxn)} y ${precio(price.range_high_mxn)}`],
              ['Éste está', price.delta_pct != null && (Math.abs(price.delta_pct) < 1 ? 'en lo normal'
                : `${Math.abs(price.delta_pct).toFixed(0)} % ${price.delta_pct > 0 ? 'más caro' : 'más barato'}`)],
              ['Autos comparados', price.comparables_count],
            ])} />
          ) : <p className="muted">{falto.precio ?? 'No encontramos suficientes autos iguales para comparar.'}</p>}
        </Seccion>

        {verTexto && (
          <FindingList
            title="El texto del anuncio" findings={r.description_findings} getText={(f) => f.excerpt}
            emptyText="Sin señales de alerta."
          />
        )}
        {!verTexto && r.description_findings.length > 0 && (
          <FindingList title="Por aclarar" findings={r.description_findings} getText={(f) => f.excerpt} />
        )}
        {verFotos && (
          <FindingList
            title="Las fotos del anuncio" getText={(f) => `Foto ${f.photo_index + 1}: ${f.note}`}
            findings={[...r.photo_findings, ...(r.exif_findings ?? [])]} emptyText={falto.fotos ?? 'No notamos nada raro en las fotos.'}
          />
        )}
        {verVendedor && (
          <FindingList title="Quien vende" findings={r.seller_findings} getText={(f) => f.note} emptyText={falto.vendedor ?? 'Sin señales de alerta en su perfil.'} />
        )}
        {sinSeccion.length > 0 && (
          <Seccion titulo="Quedó sin revisar">
            <ul className="sin-revisar">{sinSeccion.map((porQue) => <li key={porQue}>{porQue}</li>)}</ul>
          </Seccion>
        )}

        {r.questions_for_seller.length > 0 && (
          <Seccion titulo="Pregúntale a quien vende">
            <ol className="questions">{r.questions_for_seller.map((q) => <li key={q}>{q}</li>)}</ol>
          </Seccion>
        )}

        {r.cross_listings?.length > 0 && (
          <details className="plegado">
            <summary>Autos parecidos en otras páginas ({r.cross_listings.length})</summary>
            <Ligas ligas={r.cross_listings.map((c) => ({
              url: c.url, titulo: c.title, detalle: juntar(c.price_mxn && precio(c.price_mxn), c.location && `· ${c.location}`),
            }))} />
          </details>
        )}
        {r.consultation_links?.length > 0 && (
          <details className="plegado">
            <summary>Páginas oficiales para consultar ({r.consultation_links.length})</summary>
            <Ligas ligas={r.consultation_links.map((l) => ({ url: l.url, titulo: l.name, detalle: l.description }))} />
          </details>
        )}
        <details className="plegado">
          <summary>Datos del anuncio</summary>
          <KVTable rows={conDato([
            ['Título', anuncio.title], ['Precio', anuncio.price_mxn && precio(anuncio.price_mxn)],
            ['Marca y modelo', juntar(anuncio.make, anuncio.model)], ['Año', anuncio.year],
            ['Kilómetros', anuncio.kilometers && anuncio.kilometers.toLocaleString('es-MX')],
            ['Ubicación', anuncio.location], ['Vendedor', anuncio.seller_name],
          ])} />
        </details>

        <aside className="report-disclaimer" role="note">
          Este reporte junta información de REPUVE, el SAT, el fabricante y el anuncio. Puede estar atrasada o incompleta, y no
          sustituye ver el auto ni la revisión de tu mecánico. La decisión de compra es tuya.{' '}
          <a href="/terminos" target="_blank" rel="noreferrer">Términos y Condiciones</a>
        </aside>

        <Retro />
      </div>

      {vinScannerOpen && (
        <VinScanner listing={anuncio} repuve={repuve} onResult={setVinResult} onClose={() => setVinScannerOpen(false)} />
      )}
    </Pantalla>
  )
}

const Ligas = ({ ligas }) => (
  <ul className="pendientes">
    {ligas.map(({ url, titulo, detalle }) => (
      <li key={url}>
        <a href={url} target="_blank" rel="noopener noreferrer"><span className="fila-texto"><strong>{titulo}</strong><small>{detalle}</small></span></a>
      </li>
    ))}
  </ul>
)

function FichaTecnica({ decoded: d }) {
  const filas = conDato([
    ['Versión', d.nhtsa_trim], ['Carrocería', d.nhtsa_body_class], ['Puertas', d.nhtsa_doors],
    ['Motor', juntar(d.nhtsa_engine_cylinders && `${d.nhtsa_engine_cylinders} cilindros`, d.nhtsa_engine_displacement_l && `${d.nhtsa_engine_displacement_l} L`)],
    ['Combustible', d.nhtsa_fuel_type], ['Transmisión', d.nhtsa_transmission], ['Tracción', d.nhtsa_drive_type],
    ['Se armó en', juntar(d.nhtsa_plant_city, d.nhtsa_plant_country) || d.country],
  ])
  if (!filas.length) return null
  return (
    <details className="plegado">
      <summary>Ficha del fabricante</summary>
      <p className="muted small">Compárala con el auto: versión, puertas y motor deben ser iguales.</p>
      <KVTable rows={filas} />
    </details>
  )
}
