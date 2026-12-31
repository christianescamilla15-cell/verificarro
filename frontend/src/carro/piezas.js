/** Qué pieza del carro pinta cada paso de la guía, y desde dónde se ve. */
import { PASOS } from '../lib/guia.js'
import { estadoDePaso } from '../lib/semaforo.js'

export const POR_PASO = {
  robo: { piezas: ['cajuela'], vista: 'placaTrasera' },
  niv: { piezas: ['puertaDelIzq', 'puertaDelDer'], vista: 'puerta' },
  factura: { piezas: ['techo'], vista: 'arriba' },
  dueno: { piezas: ['puertaTraIzq', 'puertaTraDer'], vista: 'puertaTrasera' },
  placas: { piezas: ['frente', 'parrilla'], vista: 'frente' },
  nivIntacto: { piezas: ['parabrisas', 'cristales', 'medallon'], vista: 'parabrisas' },
  original: { piezas: ['costadoIzq', 'costadoDer'], vista: 'costado' },
  adeudos: { piezas: ['calaveras'], vista: 'atras' },
  motor: { piezas: ['cofre'], vista: 'cofre' },
  mecanico: { piezas: ['rin'], vista: 'rueda' },
  sinPrisa: { piezas: ['salpicaderaIzq', 'salpicaderaDer'], vista: 'lado' },
  cuenta: { piezas: ['faros', 'cuartos'], vista: 'frente' },
}

export const pasoDePieza = (pieza) => Object.keys(POR_PASO).find((id) => POR_PASO[id].piezas.includes(pieza))

// Lo que salió mal es la puerta de otro color: tiene que notarse también sobre el fondo rojo y el amarillo.
const COLOR = { rojo: '#6d0b22', amarillo: '#f07a00', gris: 'falta', falta: 'falta' }

/** El carro cuenta cómo va: en gris lo que falta, en su color lo que está bien y de otro color lo que salió mal. */
export function piezasDe(auto, senalado) {
  const pedido = {}
  for (const paso of PASOS) {
    const color = paso.id === senalado ? '#ff8ac4' : COLOR[estadoDePaso(paso, auto).estado]
    if (color) for (const pieza of POR_PASO[paso.id].piezas) pedido[pieza] = color
  }
  return pedido
}
