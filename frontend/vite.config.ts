import { defineConfig } from 'vite';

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

export default defineConfig({
  root: '.',
  publicDir: 'public',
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
