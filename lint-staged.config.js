// Files outside an app or package. Each app has its own lint-staged.config.js (the nearest one
// wins). Python files are checked by ruff (make lint, CI); apps/api is in .prettierignore.
export default {
  '*.{js,mjs,cjs}': ['eslint --fix', 'prettier --write'],
  '*.{json,md,yml,yaml,css,scss}': ['prettier --write'],
};
