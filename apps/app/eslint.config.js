// ESLint flat config. The three state layers of ADR-0034 are enforced here (AGENTS.md rule 10):
//   axios only in src/api/ · no fetch outside src/api/ · no setInterval polling in screens / components
//   (TanStack Query refetchInterval does it) · zustand stores only declared in src/stores/.
const { defineConfig } = require('eslint/config');
const expoConfig = require('eslint-config-expo/flat');

const NO_AXIOS = {
  paths: [{ name: 'axios', message: 'Gọi /api chỉ qua src/api/ (ADR-0034 §1).' }],
  patterns: [{ group: ['axios/*'], message: 'Gọi /api chỉ qua src/api/ (ADR-0034 §1).' }],
};
const NO_ZUSTAND_CREATE = {
  paths: [
    { name: 'axios', message: 'Gọi /api chỉ qua src/api/ (ADR-0034 §1).' },
    { name: 'zustand', importNames: ['create', 'createStore'], message: 'Store chỉ khai báo trong src/stores/ (ADR-0034 §3).' },
  ],
  patterns: NO_AXIOS.patterns,
};

module.exports = defineConfig([
  expoConfig,
  { ignores: ['dist/*', '.expo/*', 'node_modules/*', 'src/api/types.gen.ts', 'test-results/*', 'e2e-report/*'] },
  {
    files: ['app/**/*.{ts,tsx}', 'src/components/**/*.{ts,tsx}', 'src/queries/**/*.{ts,tsx}', 'src/lib/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-imports': ['error', NO_ZUSTAND_CREATE],
      'no-restricted-globals': ['error', { name: 'fetch', message: 'Gọi /api chỉ qua src/api/ (ADR-0034 §1).' }],
    },
  },
  {
    files: ['app/**/*.{ts,tsx}', 'src/components/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-syntax': ['error', {
        selector: "CallExpression[callee.name='setInterval']",
        message: 'Không poll bằng setInterval: dùng refetchInterval của TanStack Query (ADR-0034 §2).',
      }],
    },
  },
  {
    files: ['src/stores/**/*.{ts,tsx}'],
    rules: { 'no-restricted-imports': ['error', NO_AXIOS] },
  },
]);
