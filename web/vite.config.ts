import { defineConfig, loadEnv, type Plugin } from 'vite'
import { cpSync, createReadStream, existsSync, statSync } from 'node:fs'
import { resolve, join, normalize, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

const WEB = fileURLToPath(new URL('.', import.meta.url))

const ROOT = resolve(WEB, '..')
const ANIMATIONS_DIR = join(ROOT, 'assets', 'animations')

/**
 * Serves `../assets/animations/*` at `/animations/*` in dev and copies the
 * folder into `dist/animations` at build. The exercise videos live outside
 * `web/` (they're shared with the printed material), so they can't sit in
 * `public/`.
 */
function animations(): Plugin {
  let outDir = 'dist'
  return {
    name: 'vinterpas-animations',
    configResolved(cfg) {
      outDir = resolve(cfg.root, cfg.build.outDir)
    },
    configureServer(server) {
      server.middlewares.use('/animations', (req, res, next) => {
        const rel = decodeURIComponent((req.url || '/').split('?')[0])
        const file = normalize(join(ANIMATIONS_DIR, rel))
        if (!file.startsWith(ANIMATIONS_DIR + sep) || !existsSync(file) || !statSync(file).isFile()) return next()
        res.setHeader('Content-Type', file.endsWith('.mp4') ? 'video/mp4' : 'application/octet-stream')
        res.setHeader('Content-Length', String(statSync(file).size))
        createReadStream(file).pipe(res)
      })
    },
    closeBundle() {
      if (existsSync(ANIMATIONS_DIR)) cpSync(ANIMATIONS_DIR, join(outDir, 'animations'), { recursive: true })
    },
  }
}

// SPA routes under /dev/* that must NOT be proxied to the API.
const SPA_DEV_ROUTES = new Set(['/dev/login', '/dev/ui'])

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  // In docker compose the API service is called `api` (compose sets API_PROXY_TARGET).
  // On the host, set VITE_API_TARGET=http://127.0.0.1:5001.
  const target = env.VITE_API_TARGET || env.API_PROXY_TARGET || 'http://api:5001'
  // Keep the browser's Host header (changeOrigin: false) so the API sees
  // localhost:8080 — cookies, redirects and the CSRF origin check match.
  const proxy = { target, changeOrigin: false, xfwd: true }

  return {
    plugins: [animations()],
    build: {
      target: 'es2022',
      outDir: 'dist',
      assetsInlineLimit: 0,
    },
    server: {
      host: '0.0.0.0',
      port: 8080,
      strictPort: true,
      fs: { allow: [resolve(WEB), join(ROOT, 'locales'), join(ROOT, 'content')] },
      proxy: {
        '/api': proxy,
        '/auth': proxy,
        '/dev': {
          ...proxy,
          bypass: (req) => {
            const path = (req.url || '').split('?')[0]
            if (req.method === 'GET' && SPA_DEV_ROUTES.has(path)) return '/index.html'
            return undefined
          },
        },
      },
    },
    preview: { host: '0.0.0.0', port: 8080 },
  }
})
