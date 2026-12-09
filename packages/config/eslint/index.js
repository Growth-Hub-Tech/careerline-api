// The ESLint rules every CareerLine app and package shares (moved unchanged from the website).
// Use: export default reactApp({ tsconfigRootDir: import.meta.dirname });
import js from '@eslint/js';
import globals from 'globals';
import tsParser from '@typescript-eslint/parser';
import tseslint from 'typescript-eslint';
import reactHooks from 'eslint-plugin-react-hooks';
import reactRefresh from 'eslint-plugin-react-refresh';
import unusedImports from 'eslint-plugin-unused-imports';
import reactPlugin from 'eslint-plugin-react';
import jsxA11y from 'eslint-plugin-jsx-a11y';
import * as importPlugin from 'eslint-plugin-import';
import { fixupPluginRules } from '@eslint/compat';

// AI and payments go through the API only (app/ai and app/billing): never from a browser bundle.
const restrictedImports = {
  patterns: [
    {
      group: ['openai', 'openai/*', '@anthropic-ai/*', 'paystack', '@paystack/*'],
      message: 'Call the CareerLine API instead: AI and payments are handled only by the API.',
    },
    {
      // A feature folder (src/features/<name>) is used through its index only. Files inside the
      // feature import each other with short relative paths, so this only stops outsiders.
      group: ['**/features/*/*'],
      message: 'Import from the feature itself (features/<name>), not from its files.',
    },
  ],
};

/**
 * @param {{ tsconfigRootDir: string, ignores?: string[] }} options
 */
export const reactApp = ({ tsconfigRootDir, ignores = [] }) =>
  tseslint.config(
    {
      ignores: [
        'dist',
        'node_modules',
        'public',
        '*.config.js',
        '*.config.ts',
        '**/schema.d.ts',
        ...ignores,
      ],
    },

    js.configs.recommended,
    ...tseslint.configs.recommended,
    ...tseslint.configs.strict,
    ...tseslint.configs.stylistic,

    {
      files: ['**/*.{ts,tsx}'],
      languageOptions: {
        parser: tsParser,
        parserOptions: {
          project: './tsconfig.json',
          tsconfigRootDir,
        },
        globals: {
          ...globals.browser,
          ...globals.node,
        },
      },
      plugins: {
        react: fixupPluginRules(reactPlugin),
        'react-hooks': fixupPluginRules(reactHooks),
        'react-refresh': reactRefresh,
        'unused-imports': unusedImports,
        'jsx-a11y': fixupPluginRules(jsxA11y),
        import: fixupPluginRules(importPlugin),
      },
      settings: {
        react: {
          version: 'detect',
        },
        'import/resolver': {
          typescript: {
            alwaysTryTypes: true,
            project: `${tsconfigRootDir}/tsconfig.json`,
          },
        },
      },
      rules: {
        // React 17+ doesn't need React in scope
        'react/react-in-jsx-scope': 'off',

        // Enforce .tsx extension
        'react/jsx-filename-extension': [1, { extensions: ['.tsx'] }],

        // Functional components preferred
        'react/function-component-definition': [
          2,
          {
            namedComponents: 'arrow-function',
            unnamedComponents: 'arrow-function',
          },
        ],

        'no-unused-vars': 'off',
        '@typescript-eslint/no-unused-vars': 'off',
        'unused-imports/no-unused-imports': 'error',
        'unused-imports/no-unused-vars': [
          'warn',
          {
            vars: 'all',
            varsIgnorePattern: '^_',
            args: 'after-used',
            argsIgnorePattern: '^_',
          },
        ],

        // Vite React Refresh
        'react-refresh/only-export-components': ['warn', { allowConstantExport: true }],

        'arrow-body-style': ['error', 'as-needed'],
        'no-console': ['warn', { allow: ['warn', 'error'] }],
        'no-restricted-imports': ['error', restrictedImports],
      },
    },
  );

/** Plain JavaScript files at the repo root (config files, scripts). */
export const node = () =>
  tseslint.config(
    { ignores: ['**/node_modules', '**/dist', '**/.venv', 'apps/**', 'packages/**'] },
    js.configs.recommended,
    {
      files: ['**/*.{js,mjs,cjs}'],
      languageOptions: { globals: { ...globals.node } },
    },
  );
