import { afterEach, expect, it, vi } from 'vitest'
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { readFileSync } from 'node:fs'
import InstalarApp from '../InstalarApp.jsx'

afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); window.__instalar = null })

it('en Android ofrece instalar cuando el navegador lo permite, y una sola vez', async () => {
  render(<InstalarApp />)
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
  const aviso = Object.assign(new Event('beforeinstallprompt'), { prompt: vi.fn().mockResolvedValue({}) })
  act(() => { window.dispatchEvent(aviso) })
  await userEvent.click(screen.getByRole('button', { name: /instalar en mi celular/i }))
  expect(aviso.prompt).toHaveBeenCalledTimes(1)
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
})

it('en iPhone explica los pasos', () => {
  vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X)')
  render(<InstalarApp />)
  expect(screen.getByText(/agregar a inicio/i)).toBeInTheDocument()
})

it('ya instalada no estorba', () => {
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
  window.__instalar = { prompt: vi.fn() }
  const { container } = render(<InstalarApp />)
  expect(container).toBeEmptyDOMElement()
})

it('el manifiesto nombra archivos que existen', () => {
  const m = JSON.parse(readFileSync('public/manifest.webmanifest', 'utf8'))
  for (const { src, sizes } of m.icons) {
    const png = readFileSync(`public${src}`)
    expect(`${png.readUInt32BE(16)}x${png.readUInt32BE(20)}`).toBe(sizes)
  }
  expect(m.icons.some((i) => i.purpose === 'maskable')).toBe(true)
})
