import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import Retro from '../Retro.jsx'
import CheckoutPending from '../../pages/CheckoutPending.jsx'
import CheckoutFailure from '../../pages/CheckoutFailure.jsx'
import CheckoutSuccess from '../../pages/CheckoutSuccess.jsx'

const PREGUNTA = /qué te faltó o qué no te sirvió/i

beforeEach(() => {
  vi.stubEnv('VITE_MAQUINA_URL', 'https://maquina.ejemplo')
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, status: 201 }))
})
afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

it('manda calificación, texto y correo, y da las gracias', async () => {
  const u = userEvent.setup()
  render(<Retro />)
  expect(screen.getByRole('button', { name: 'Enviar' })).toBeDisabled()
  await u.click(screen.getByRole('radio', { name: '2' }))
  await u.type(screen.getByLabelText(/cuéntanos/i), 'No salió el precio')
  await u.type(screen.getByLabelText(/tu correo/i), 'yo@ejemplo.mx')
  await u.click(screen.getByRole('button', { name: 'Enviar' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Gracias')
  expect(JSON.parse(fetch.mock.calls[0][1].body)).toMatchObject({
    apuesta: 'verificarro', calificacion: 2, texto: 'No salió el precio', correo: 'yo@ejemplo.mx',
  })
})

it('si no llega lo dice y conserva lo escrito', async () => {
  fetch.mockResolvedValue({ ok: false, status: 500 })
  const u = userEvent.setup()
  render(<Retro />)
  await u.type(screen.getByLabelText(/cuéntanos/i), 'algo')
  await u.click(screen.getByRole('button', { name: 'Enviar' }))
  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(screen.getByLabelText(/cuéntanos/i)).toHaveValue('algo')
})

it.each([['pendiente', CheckoutPending], ['fallido', CheckoutFailure], ['sin pago', CheckoutSuccess]])(
  'aparece en la página de pago %s sólo si hay base común', (_n, Pagina) => {
    const { unmount } = render(<MemoryRouter><Pagina /></MemoryRouter>)
    expect(screen.getByText(PREGUNTA)).toBeInTheDocument()
    unmount()
    vi.stubEnv('VITE_MAQUINA_URL', '')
    render(<MemoryRouter><Pagina /></MemoryRouter>)
    expect(screen.queryByText(PREGUNTA)).not.toBeInTheDocument()
  },
)
