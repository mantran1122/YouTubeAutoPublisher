import { fileURLToPath, URL } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// Repo root — nơi chứa .env dùng chung cho cả backend (pydantic-settings) và Vite.
const repoRoot = fileURLToPath(new URL('..', import.meta.url))

/**
 * Các trang công khai phục vụ Google OAuth verification.
 * Trên Vercel việc rewrite do `vercel.json` lo; ở dev/preview ta tự map
 * để kiểm tra được tại máy: /privacy, /terms trả 200 với nội dung HTML tĩnh.
 * Trang chủ (/) vẫn là dashboard khi chạy local — chỉ Vercel mới trả landing.
 */
const LEGAL_PAGES = ['/privacy', '/terms']

function rewriteLegalPages() {
  const middleware = (req: any, _res: any, next: any) => {
    const url: string = req.url || ''
    const path = url.split('?')[0]
    if (LEGAL_PAGES.includes(path)) {
      req.url = `${path}/index.html`
    }
    next()
  }
  return {
    name: 'rewrite-legal-pages',
    configureServer(server: any) {
      server.middlewares.use(middleware)
    },
    configurePreviewServer(server: any) {
      server.middlewares.use(middleware)
    },
  }
}

export default defineConfig(({ mode }) => {
  // prefix '' để đọc được cả biến không có tiền tố VITE_ (PORT, FRONTEND_PORT)
  const env = loadEnv(mode, repoRoot, '')
  const backendPort = env.PORT || '8000'
  const devPort = Number(env.FRONTEND_PORT || 5173)

  return {
    plugins: [react(), rewriteLegalPages()],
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
      port: devPort + 1,
      strictPort: true,
    },
  }
})
