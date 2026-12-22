import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Dev: Vite proxies /api to the local backend (uvicorn on :8000).
// Prod: nginx serves the built SPA and proxies /api/ to http://api:8000.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  preview: {
    port: 4173,
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    // Recharts (loaded lazily only on the product detail view) is a separate chunk.
    chunkSizeWarningLimit: 700,
  },
});
