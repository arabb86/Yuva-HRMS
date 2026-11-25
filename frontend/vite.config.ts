/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vitest/config'

// In development the API is proxied, so the browser sees one origin and the
// refresh cookie (SameSite=Strict, path /api/v1/auth) works without CORS.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  // Frontend tests (npm test): files named *.test.ts or *.test.tsx next to the code they check.
  test: { include: ['src/**/*.test.{ts,tsx}'], setupFiles: ['src/test/setup.ts'] },
  server: {
    port: 5173,
    // Docker on Windows/macOS doesn't pass file-change events into the container, so
    // the dev server there checks for changes itself (VITE_POLL is set in docker-compose).
    watch: process.env.VITE_POLL ? { usePolling: true, interval: 500 } : undefined,
    proxy: {
      '/api': { target: process.env.VITE_PROXY_TARGET ?? 'http://localhost:8000', changeOrigin: false },
    },
  },
  test: {
    globals: true,
    environment: 'happy-dom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.{test,spec}.{ts,tsx}'],
  },
})
