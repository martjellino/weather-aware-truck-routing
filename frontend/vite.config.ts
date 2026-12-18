import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  // maplibre-gl and deck.gl are about 2.2 MB minified (620 KB gzipped) together and
  // are needed on first paint, so splitting them further buys nothing.
  build: { chunkSizeWarningLimit: 2400 },
  server: {
    // In dev, /api goes to Django so the browser sees a single origin.
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
})
