import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vitest/config'

export default defineConfig(({ mode }) => ({
  define: { __PUBLIC_DEMO__: JSON.stringify(mode === 'demo') },
  publicDir: mode === 'demo' ? 'demo-public' : false,
  server: mode === 'demo' ? { fs: { allow: ['.', '../examples/demo_media'] } } : undefined,
  build: { outDir: mode === 'demo' ? 'dist-demo' : 'dist', emptyOutDir: true, modulePreload: mode === 'demo' ? { polyfill: false } : undefined },
  plugins: [react(), tailwindcss()],
  test: { environment: 'jsdom', setupFiles: ['./src/test-setup.ts'] },
}))
