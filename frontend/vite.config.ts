import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

const BACKEND_ORIGIN = process.env.VITE_BACKEND_ORIGIN ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    // 默认监听所有网卡，便于局域网内用 http://<本机IP>:5190 访问；
    // 如需仅本机访问，设置环境变量 VITE_HOST=127.0.0.1。
    host: process.env.VITE_HOST ?? '0.0.0.0',
    port: 5173,
    strictPort: false,
    // Windows 下临时文件与编辑器残留会导致 watch 抖动/EBUSY，必须排除
    watch: {
      ignored: [
        '**/*.tmpdir*/**',
        '**/*.tmp',
        '**/.git/**',
        '**/node_modules/**',
        '**/dist/**',
      ],
    },
    proxy: {
      '/api': {
        target: BACKEND_ORIGIN,
        changeOrigin: true,
      },
      '/media': {
        target: BACKEND_ORIGIN,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    chunkSizeWarningLimit: 1500,
    rollupOptions: {
      output: {
        manualChunks: {
          vue: ['vue', 'vue-router', 'pinia'],
          element: ['element-plus', '@element-plus/icons-vue'],
        },
      },
    },
  },
})
