import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Preserve the browser's Host header for the API's same-origin write check.
const api = { target: 'http://127.0.0.1:8000', changeOrigin: false }
export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': api, '/docs': api, '/openapi.json': api } },
})
