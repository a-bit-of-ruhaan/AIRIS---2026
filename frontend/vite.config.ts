import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  base: '/',
  build: {
    outDir: 'dist',
    assetsDir: 'assets',
    sourcemap: false,
    emptyOutDir: true,
  },
  server: {
    port: 5173,
    proxy: {
      '/index': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/vintages': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/sensitivity': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/collection': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/sources': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/synthetic': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/export': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
});
