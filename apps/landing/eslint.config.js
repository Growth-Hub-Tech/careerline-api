import { reactApp } from '@careerline/eslint-config';

export default reactApp({ tsconfigRootDir: import.meta.dirname, ignores: ['dist-server'] });
