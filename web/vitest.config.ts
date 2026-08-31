import { defineConfig } from 'vitest/config';
import path from 'path';

export default defineConfig({
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./vitest.setup.tsx'],
    testTimeout: 15000,
    // 2026-08-31: M2 페이지에서 Agent 테스트·성능 평가 탭을 UI에서 숨김(코드는 유지).
    // 아래 4개는 숨긴 탭을 렌더·클릭하는 인수 테스트라 제외한다. 탭을 되살리면 함께 해제.
    exclude: [
      '**/node_modules/**',
      '__tests__/acceptance/fe-4.1.test.tsx',
      '__tests__/acceptance/fe-4.1-expert.test.tsx',
      '__tests__/acceptance/fe-4.2.test.tsx',
      '__tests__/acceptance/fe-9.2.test.tsx',
    ],
  },
  resolve: {
    alias: {
      '@': path.resolve(__dirname, '.'),
    },
  },
});
