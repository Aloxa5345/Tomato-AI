import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/v1':     'http://localhost:8000',
      '/api':    'http://localhost:8000',
      '/orders': 'http://localhost:8002',
      '/resolve':'http://localhost:8002',
      '/health': 'http://localhost:8000',
    },
  },
})
