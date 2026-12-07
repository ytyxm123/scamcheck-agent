import { fileURLToPath, URL } from 'node:url'

import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  server: { host: '127.0.0.1', port: 5176, strictPort: true, proxy: {
    '/api': 'http://127.0.0.1:8006', '/media': 'http://127.0.0.1:8006',
  } },
  plugins: [
    vue(),
    tailwindcss(),
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  build: {
    outDir: fileURLToPath(new URL('../backend/static/frontend', import.meta.url)),
    emptyOutDir: true,
  },
})
