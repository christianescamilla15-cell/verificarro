import Carro from '../carro/Carro.jsx'
import Pantalla from '../components/Pantalla.jsx'
import Retro from '../components/Retro.jsx'

export default function CheckoutFailure() {
  return (
    <Pantalla fondo="amarillo" className="auth-card">
      <div className="escenario"><Carro vista="frente" vidrio="" /></div>
      <h1>El pago no se completó</h1>
      <p>No se te cobró nada. Suele ser un dato de la tarjeta, falta de saldo o que el banco lo detuvo por seguridad.</p>
      <a href="/autos" className="primary">Volver a mis autos</a>
      <Retro />
    </Pantalla>
  )
}
