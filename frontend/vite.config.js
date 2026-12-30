import { readFileSync } from 'node:fs'
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import { exigirPermisoCsp } from './src/lib/permisoCsp.js'

// API a la que el proxy local manda /api (dev y `vite preview`, que hereda `server.proxy`). El E2E la cambia
// con VITE_PROXY_API para levantar su propio backend sembrado sin chocar con uno que ya corra en 3009.
const API_LOCAL = process.env.VITE_PROXY_API || 'http://localhost:3009'

const config = {
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': API_LOCAL,
      '/health': API_LOCAL,
    },
  },
  build: {
    // Vite 8 empaqueta con Rolldown: `rollupOptions` pasó a `rolldownOptions` y la forma de objeto de
    // `manualChunks` ya no existe; su equivalente son los grupos de `codeSplitting`.
    rolldownOptions: {
      output: {
        // MOD-023: separar vendor libs en chunks dedicados.
        // Razón: cuando Christian deploya un cambio de código (que pasa
        // todos los días), `index-{hash}.js` se invalida pero los
        // vendor chunks NO. Browser sirve react/react-dom/router desde
        // cache → segunda visita carga ~70% más rápido.
        codeSplitting: {
          groups: [
            // react-vendor primero (mayor prioridad): react también es dependencia del router.
            { name: 'react-vendor', test: /[\\/]node_modules[\\/](react|react-dom|scheduler)[\\/]/, priority: 2 },
            { name: 'router', test: /[\\/]node_modules[\\/](react-router|react-router-dom)[\\/]/, priority: 1 },
          ],
          // lucide-react se queda con el resto del app code porque
          // tree-shaking ya splittea iconos por chunk de page; sacarlo
          // a su propio chunk duplicaría algunos iconos.
        },
      },
    },
  },
}

export default defineConfig(({ command, mode }) => {
  if (command === 'build') {
    // El CSP de vercel.json es fijo: si no deja pasar a la base común, el navegador tira cada aviso en silencio.
    exigirPermisoCsp(
      loadEnv(mode, process.cwd(), 'VITE_').VITE_MAQUINA_URL,
      JSON.parse(readFileSync(new URL('./vercel.json', import.meta.url), 'utf8')),
    )
  }
  return config
})
