import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // Geliştirme sırasında /api istekleri FastAPI'ye yönlendirilir; böylece
    // tarayıcı açısından her şey aynı origin'den gelir ve CORS devreye girmez.
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: true,
    rollupOptions: {
      output: {
        // Grafik kütüphanesi paketin en büyük parçası ve nadiren değişir;
        // ayrı bir chunk'a alınması tarayıcı önbelleğinin uygulama kodu her
        // güncellendiğinde boşa çıkmasını engeller.
        manualChunks: {
          charts: ['recharts'],
          vendor: ['react', 'react-dom', 'axios', 'zustand'],
        },
      },
    },
  },
})
