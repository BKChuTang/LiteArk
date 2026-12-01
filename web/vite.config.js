import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 默认根路径部署；部署到子路径（如 https://example.com/liteark/）时用：
//   VITE_BASE=/liteark/ npm run build
// 资源与接口路径都会跟随该前缀，无需改代码
const BASE = process.env.VITE_BASE || '/'

export default defineConfig({
  base: BASE,
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://localhost:8080', changeOrigin: true },
    },
  },
  build: {
    outDir: 'dist',
    chunkSizeWarningLimit: 1200,
  },
})
