import { createHash } from 'node:crypto';
import { defineConfig, type Plugin } from 'vite';

const FRONTEND_PORT = 5440;
const BACKEND_PORT = Number(process.env.FORMMARK_PORT) || 8440;

if (BACKEND_PORT === FRONTEND_PORT || BACKEND_PORT === FRONTEND_PORT + 1) {
  process.stderr.write(`[formmark] error: FORMMARK_PORT is ${BACKEND_PORT}, a port the window takes (${FRONTEND_PORT} for the window, ${FRONTEND_PORT + 1} for its preview), so the window would send its engine requests to itself. Unset FORMMARK_PORT to use 8440, or set it to another free port.\n`);
  process.exit(1);
}

const proxy = {
  '/api': {
    target: `http://127.0.0.1:${BACKEND_PORT}`,
    changeOrigin: true,
    ws: true,
  },
};

const policy: Plugin = {
  name: 'formmark-policy',
  apply: 'serve',
  transformIndexHtml: {
    order: 'post',
    handler: (html) => {
      const hashes = [...html.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g)].map((m) => `'sha256-${createHash('sha256').update(m[1]).digest('base64')}'`);
      const content = [
        "default-src 'self'",
        `script-src 'self' 'wasm-unsafe-eval' ${hashes.join(' ')}`,
        "style-src-elem 'self' 'unsafe-inline'",
        "style-src-attr 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "font-src 'self' data: blob:",
        `connect-src 'self' ws://localhost:${FRONTEND_PORT} ws://127.0.0.1:${FRONTEND_PORT} ipc: http://ipc.localhost`,
        "worker-src 'self' blob:",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'none'",
      ].join('; ');
      return [{ tag: 'meta', attrs: { 'http-equiv': 'Content-Security-Policy', content }, injectTo: 'head-prepend' }];
    },
  },
};

export default defineConfig({
  root: '.',
  publicDir: 'public',
  plugins: [policy],
  server: {
    port: FRONTEND_PORT,
    host: false,
    strictPort: true,
    proxy,
  },
  preview: {
    port: FRONTEND_PORT + 1,
    host: false,
    strictPort: true,
    proxy,
  },
  build: {
    outDir: 'dist',
    sourcemap: true,
    target: 'es2022',
  },
});
