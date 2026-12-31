import { Link } from 'react-router-dom'
import Pantalla from '../components/Pantalla.jsx'

const GRATIS = [
  'Guardar y comparar los autos que quieras', 'Señales de alerta en el texto del anuncio',
  'Reporte de robo: te llevamos a REPUVE y leemos el resultado', 'Leer la factura y compararla con el NIV y el anuncio',
  'La guía de 12 puntos frente al auto',
]
const PLANES = [
  { nombre: 'Básico', color: 'en-lila', precio: '$49', para: 'Para un auto. Pago único.', trae: [
    'Qué contesta el SAT de la factura', 'Si el precio es justo, contra autos iguales',
    'Qué se nota en las fotos del anuncio de Mercado Libre', 'Todo junto en un PDF, en tu correo',
  ] },
  { nombre: 'Premium', color: 'en-noche', precio: '$99', para: 'El mismo reporte, con ayuda.', trae: [
    'Todo lo del Básico', 'Te ayudamos a leerlo y a decidir qué preguntar',
  ] },
]

const Lista = ({ de }) => (
  <ul className="lista-trae">
    {de.map((texto) => <li key={texto}><i /><span>{texto}</span></li>)}
  </ul>
)

/**
 * Precios: los dos reportes de pago único y todo lo que es gratis.
 *
 * Los planes mensuales (`search` y `dealer`) se retiraron de la venta el 30-dic-2026: el pago sólo activaba un aviso en
 * el tablero y no entregaba lo que se anunciaba. No volver a publicarlos sin esas funciones y sus pruebas.
 */
export default function Pricing() {
  return (
    <Pantalla fondo="rosa">
      <h1>Precios</h1>
      <p className="nota">Sin mensualidades. Antes de pagar te decimos qué va a traer el reporte de tu auto.</p>
      {PLANES.map(({ nombre, precio, para, trae, color }) => (
        <section key={nombre} className={`franja ${color}`}>
          <h2>{nombre}</h2>
          <p className="precio-gigante"><span className="amount">{precio}</span> <small>MXN<br />por auto</small></p>
          <p className="nota">{para}</p>
          <Lista de={trae} />
        </section>
      ))}
      <section className="franja en-crema">
        <h2>Gratis, sin registrarte</h2>
        <Lista de={GRATIS} />
        <Link to="/" className="primary ancho">Empezar gratis</Link>
        <p className="nota">El reporte se pide desde la pantalla de tu auto. Se paga con Mercado Pago: tarjeta, OXXO o SPEI.</p>
        <p>¿Dudas? <a href="mailto:hola@verificarro.mx">hola@verificarro.mx</a></p>
      </section>
    </Pantalla>
  )
}
