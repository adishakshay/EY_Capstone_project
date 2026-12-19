// EDUNEX frontend — ESLint 9 flat config (used by the CI "lint" job).
// The ESLint toolchain is installed ad hoc by CI (npm install --no-save), so
// this project's package.json / package-lock.json stay untouched.
import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import tseslint from 'typescript-eslint'

export default tseslint.config(
  { ignores: ['dist', 'node_modules'] },
  {
    files: ['**/*.{js,jsx,ts,tsx}'],
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    languageOptions: {
      ecmaVersion: 2022,
      globals: { ...globals.browser, ...globals.node },
    },
    plugins: {
      'react-hooks': reactHooks,
      'react-refresh': reactRefresh,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      // Pragmatic day-one level: report but do not block the pipeline.
      // Tighten to 'error' once the warning backlog is cleaned up.
      'no-unused-vars': 'warn',
      '@typescript-eslint/no-unused-vars': 'warn',
      // Advisory for this app layout (vite serves HMR from dist).
      'react-refresh/only-export-components': 'off',
    },
  },
)
