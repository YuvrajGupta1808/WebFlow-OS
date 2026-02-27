import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  base: '/',
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
  server: {
    port: 5173,
    proxy: {
      '/ws': { target: 'http://localhost:8000', ws: true },
      '/assets': 'http://localhost:8000',
      '/js': 'http://localhost:8000',
      '/yutori': 'http://localhost:8000',
      '/tools': 'http://localhost:8000',
    },
  },
})
