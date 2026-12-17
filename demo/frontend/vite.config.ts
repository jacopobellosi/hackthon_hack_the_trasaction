import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, './src') },
  },
  server: {
    port: 5173,
    proxy: {
      // SSE-friendly: the backend streams /api/scan, the proxy must not buffer it.
      '/api': { target: process.env.KYM_API_TARGET ?? 'http://localhost:8000', changeOrigin: true },
      // Agent API + discovery files (backend app/agent.py). xfwd: llms.txt links use this host.
      '/agent': { target: process.env.KYM_API_TARGET ?? 'http://localhost:8000', changeOrigin: true, xfwd: true },
      '/robots.txt': { target: process.env.KYM_API_TARGET ?? 'http://localhost:8000', changeOrigin: true, xfwd: true },
      // Fictional shop pages for live demos (backend app/data/demo_shops).
      '/demo-shops': { target: process.env.KYM_API_TARGET ?? 'http://localhost:8000', changeOrigin: true },
      '/llms.txt': { target: process.env.KYM_API_TARGET ?? 'http://localhost:8000', changeOrigin: true, xfwd: true },
    },
  },
})
