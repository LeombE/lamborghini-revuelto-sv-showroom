import js from '@eslint/js';
import globals from 'globals';

export default [
  { ignores: ['vendor/', 'dist/', '.work/'] },
  js.configs.recommended,
  { files: ['js/**/*.js'], languageOptions: { globals: globals.browser } },
  // The tests run in Node and hand functions over to the page, so they see both worlds
  {
    files: ['tools/**', 'blender/**', 'js/**/*.mjs'],
    languageOptions: { globals: { ...globals.node, ...globals.browser, __app: 'readonly' } },
  },
  {
    rules: {
      'no-unused-vars': ['error', { args: 'none', caughtErrors: 'none' }],
      'prefer-const': 'error',
    },
  },
];
