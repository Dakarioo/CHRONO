import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  // Relative by default: the build works from any directory of a static host. GitHub Pages serves
  // the site from /CHRONO/, which its workflow states with CHRONO_BASE.
  base: process.env.CHRONO_BASE ?? './',
  plugins: [react()],
  build: {
    target: 'es2022',
    sourcemap: false,
    // Two pages that share their chunks: the player, and the laboratory of identities.
    rollupOptions: { input: ['index.html', 'identity-lab.html'] },
  },
  test: {
    environment: 'jsdom',
    include: ['src/tests/**/*.test.{ts,tsx}'],
    setupFiles: ['src/tests/setup.ts'],
    coverage: {
      include: ['src/**/*.{ts,tsx}'],
      exclude: ['src/tests/**', 'src/main.tsx', 'src/identity-lab/main.tsx'],
      reporter: ['text', 'text-summary'],
    },
  },
});
