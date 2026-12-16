import { defineConfig } from 'vite';

// Relative base so the build works under any sub-path
// (e.g. https://<user>.github.io/calipso-mocap-splat/).
export default defineConfig({
  base: './',
  build: { outDir: 'dist', assetsInlineLimit: 0, chunkSizeWarningLimit: 4000 },
  server: { host: true },
});
