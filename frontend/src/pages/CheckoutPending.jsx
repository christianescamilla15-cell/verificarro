import Carro from '../carro/Carro.jsx'
import Pantalla from '../components/Pantalla.jsx'
import Retro from '../components/Retro.jsx'

export default function CheckoutPending() {
  return (
    <Pantalla fondo="lila" className="auth-card">
      <div className="escenario"><Carro vista="lado" vidrio="" /></div>
      <h1>Pago pendiente</h1>
      <p>Con OXXO tarda como media hora; con SPEI, casi nada. Cuando llegue te mandamos el reporte a tu correo.</p>
      <a href="/autos" className="primary">Volver a mis autos</a>
      <Retro />
    </Pantalla>
  )
}
