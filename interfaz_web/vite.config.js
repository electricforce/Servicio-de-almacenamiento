import { defineConfig } from 'vite';

export default defineConfig({
  server: {
    host: '0.0.0.0', // Escuchar en todas las interfaces de red (exposición local)
    port: 5173      // Puerto de desarrollo estándar
  }
});
