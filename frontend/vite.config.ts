import { fileURLToPath, URL } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// Repo root — nơi chứa .env dùng chung cho cả backend (pydantic-settings) và Vite.
const repoRoot = fileURLToPath(new URL('..', import.meta.url))

export default defineConfig(({ mode }) => {
  // prefix '' để đọc được cả biến không có tiền tố VITE_ (PORT, FRONTEND_PORT)
  const env = loadEnv(mode, repoRoot, '')
  const backendPort = env.PORT || '8000'
  const devPort = Number(env.FRONTEND_PORT || 5173)

  return {
    plugins: [react()],
    server: {
      port: devPort,
      // Phải cố định: OAuth callback redirect về FRONTEND_URL, đổi cổng là gãy luồng kết nối kênh.
      strictPort: true,
      proxy: {
        // Frontend gọi /api/* → proxy sang backend, tránh CORS và tránh hard-code cổng.
        '/api': {
          target: `http://127.0.0.1:${backendPort}`,
          changeOrigin: true,
        },
      },
    },
    preview: {
      port: devPort,
      strictPort: true,
    },
  }
})
