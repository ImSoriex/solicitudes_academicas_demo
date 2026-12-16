import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

function demoHarnessPlugin(enabled) {
  return {
    name: 'demo-harness-loader',
    transformIndexHtml() {
      if (!enabled) return undefined
      return [
        {
          tag: 'script',
          attrs: {
            src: '/api/demo-harness/overlay.js',
            defer: true,
          },
          injectTo: 'body',
        },
      ]
    },
  }
}

export default defineConfig(({ mode }) => ({
  plugins: [vue(), demoHarnessPlugin(mode === 'demo')],
  test: {
    environment: 'jsdom',
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
}))
