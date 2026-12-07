// vite.config.docker.mjs — Vite dev server settings for the Docker stack.
//
// Loads the project's own vite.config.js and only adds the `server` settings
// Docker needs, so the project config (inputs, plugins, Tailwind…) stays as it is.
// It works the same for Peak, a plain Statamic site or an existing repository.
//
// Run it in the node container:
//   docker compose exec node npx vite --config vite.config.docker.mjs
//
// How it works: Vite writes APP_URL (https://<slug>.localhost:<port>) to public/hot,
// so the page loads the dev assets from the site's own HTTPS origin. Caddy passes
// those requests (and the HMR websocket on /_vite/ws) to this container.
// APP_URL and NODE_PORT come from the node service in docker-compose.yml.
import { defineConfig, loadEnv, mergeConfig, version as viteVersion } from 'vite'
import projectConfig from './vite.config.js'

export default defineConfig(async (configEnv) => {
  const base = typeof projectConfig === 'function' ? await projectConfig(configEnv) : await projectConfig
  const env = loadEnv(configEnv.mode, process.cwd(), '')

  if (!env.APP_URL) {
    throw new Error('APP_URL is not set. Check the node service environment in docker-compose.yml.')
  }

  const app = new URL(env.APP_URL)
  const https = app.protocol === 'https:'

  // Browser side of the HMR websocket: wss://<slug>.localhost:<port>/_vite/ws (Caddy proxies it)
  const socket = {
    protocol: https ? 'wss' : 'ws',
    host: app.hostname,
    clientPort: Number(app.port || (https ? 443 : 80)),
    path: '/_vite/ws',
  }
  // Vite 8.1+ calls these server.ws (server.hmr.* is deprecated); older Vite only knows server.hmr
  const [major, minor] = viteVersion.split('.').map(Number)
  const socketOption = major > 8 || (major === 8 && minor >= 1) ? { ws: socket } : { hmr: socket }

  return mergeConfig(base ?? {}, {
    server: {
      host: '0.0.0.0',                   // reachable from the Caddy container
      port: Number(env.NODE_PORT || 5173),
      strictPort: true,
      origin: app.origin,                // written to public/hot
      allowedHosts: [app.hostname],
      open: false,                       // there's no browser inside the container
      ...socketOption,
      watch: {
        usePolling: env.VITE_USE_POLLING === 'true',
      },
    },
  })
})
