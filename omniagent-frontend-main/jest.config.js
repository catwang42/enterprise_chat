const { pathsToModuleNameMapper } = require('ts-jest');
const { compilerOptions } = require('./tsconfig');
const rootPaths = require('../../build-tools/utils/paths');

const allPackagesPath = rootPaths.packagesRoot;

module.exports = {
  rootDir: '.',
  cache: true,
  cacheDirectory: '<rootDir>/.jest-cache',
  bail: 1,
  errorOnDeprecated: true,
  collectCoverageFrom: [
    'src/**/*.{js,jsx,ts,tsx}',
    '!<rootDir>/src/**/*.d.ts',
    '!<rootDir>/src/**/(use)[a-zA-Z]+.ts' /* Ignore hooks coverage */,
    '!<rootDir>/src/common/components/charts/**/*.*' /* Ignore charts */,
    '!<rootDir>/src/server/**/*.*' /* Ignore server */,
  ],
  coveragePathIgnorePatterns: ['<rootDir>/src/index.tsx'],
  coverageDirectory: '<rootDir>/coverage/',
  coverageReporters: ['json', 'lcov', 'text', 'text-summary'],
  moduleDirectories: ['node_modules', '<rootDir>'],
  moduleFileExtensions: ['js', 'jsx', 'ts', 'tsx', 'json', 'node'],
  modulePaths: ['node_modules', '<rootDir>', allPackagesPath],
  setupFiles: [
    `${allPackagesPath}/../build-tools/utils/polyfills.js`,
    `${allPackagesPath}/../build-tools/utils/setupJest.js`,
  ],
  setupFilesAfterEnv: [`<rootDir>/test/setup.ts`],
  testPathIgnorePatterns: [
    '<rootDir>[/\\\\](build|docs|node_modules|public)[/\\\\]',
  ],
  testMatch: [
    '<rootDir>/src/**/__tests__/**/*.{js,jsx,ts,tsx}',
    '<rootDir>/src/**/?(*.)(spec|test).{js,jsx,ts,tsx}',
  ],
  testEnvironment: 'jest-environment-jsdom',
  testEnvironmentOptions: {
    url: 'http://localhost',
  },
  transform: {
    '^.+\\.(js|jsx|ts|tsx)$': [
      'ts-jest',
      {
        isolatedModules: true,
        diagnostics: false,
      },
    ],
  },
  transformIgnorePatterns: [
    '[/\\\\]node_modules[/\\\\].+\\.(js|jsx|ts|tsx)$',
    '^.+\\.module\\.(css|sass|scss)$',
  ],
  moduleNameMapper: {
    '\\.(jpg|jpeg|png|gif|eot|otf|webp|svg|ttf|woff|woff2|mp4|webm|wav|mp3|m4a|aac|oga)$': `${allPackagesPath}/../build-tools/utils/fileMock.js`,
    '\\.(css|scss|less)$': `${allPackagesPath}/../build-tools/utils/styleMock.js`,
    ...pathsToModuleNameMapper(compilerOptions.paths),
    '^memorystorage$': '<rootDir>/../app-storage/node_modules/memorystorage',
    axios: require.resolve('axios'),
    '^axios$': require.resolve('axios'),
  },
  globals: {
    window: {
      Enterprise: {},
    },
  },
};
