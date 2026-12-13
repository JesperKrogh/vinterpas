import { build as viteBuild, defineConfig, loadEnv, type Plugin } from 'vite'
import { createHash } from 'node:crypto'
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


/**
 * The service worker (src/sw.ts) is built on its own into dist/sw.js as one
 * classic script (a service worker can't share chunks with the app), plus
 * dist/precache.json: the list of app files it caches on install. The version
 * is a hash of the (content-hashed) file names, so every deploy gets a new
 * cache and the old one is deleted on activate. Dev server: no service worker.
 */
function serviceWorker(): Plugin {
  let root = WEB
  let outDir = 'dist'
  let isBuild = false
  return {
    name: 'vinterpas-service-worker',
    apply: 'build',
    configResolved(cfg) {
      root = cfg.root
      outDir = resolve(cfg.root, cfg.build.outDir)
      isBuild = cfg.command === 'build'
    },
    generateBundle(_opts, bundle) {
      const files = Object.keys(bundle).filter(f => /\.(js|css)$/.test(f)).map(f => `/${f}`).sort()
      const all = ['/', '/icons/icon-192.png', '/icons/favicon.svg', '/manifest.webmanifest', '/fonts/inter-latin.woff2', '/fonts/inter-latin-ext.woff2', '/fonts/montserrat-latin.woff2', '/fonts/montserrat-latin-ext.woff2', ...files]
      const version = createHash('sha1').update(files.join('|')).digest('hex').slice(0, 10)
      this.emitFile({ type: 'asset', fileName: 'precache.json', source: JSON.stringify({ version, files: all }) })
    },
    async closeBundle() {
      if (!isBuild) return
      await viteBuild({
        configFile: false,
        root,
        logLevel: 'warn',
        publicDir: false,
        build: {
          outDir,
          emptyOutDir: false,
          target: 'es2022',
          lib: { entry: resolve(root, 'src/sw.ts'), formats: ['iife'], name: 'vinterpasSw', fileName: () => 'sw.js' },
        },
      })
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
  // Hosts besides localhost the dev server answers to (an HTTPS tunnel for phone tests, README):
  // VITE_ALLOWED_HOSTS (comma separated) plus the host of PUBLIC_BASE_URL.
  const allowedHosts = (env.VITE_ALLOWED_HOSTS || '').split(',').map(h => h.trim()).filter(Boolean)
  try {
    if (env.PUBLIC_BASE_URL) allowedHosts.push(new URL(env.PUBLIC_BASE_URL).hostname)
  } catch { /* an unparsable PUBLIC_BASE_URL is the API's problem, not Vite's */ }

  return {
    plugins: [animations(), serviceWorker()],
    build: {
      target: 'es2022',
      outDir: 'dist',
      assetsInlineLimit: 0,
    },
    server: {
      host: '0.0.0.0',
      port: 8080,
      strictPort: true,
      allowedHosts,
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
    preview: { host: '0.0.0.0', port: 8080, allowedHosts },
  }
})
