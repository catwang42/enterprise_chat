import {
  CliConfigProps,
  WebPlatformConfig,
} from '@web-platform/build-tool/src/types';

export default ({ paths }: CliConfigProps): WebPlatformConfig => ({
  buildToolConfig: {
    enableServiceWorker: true,
    useStyleModules: true,
    relativeImports: {
      '@src': `${paths.appSrc}`,
      '@components': `${paths.appSrc}/components`,
      '@constants': `${paths.appSrc}/constants`,
      '@routes': `${paths.appSrc}/routes`,
      '@helpers': `${paths.appSrc}/helpers`,
      '@utils': `${paths.appSrc}/utils`,
      '@services': `${paths.appSrc}/services`,
      '@hooks': `${paths.appSrc}/hooks`,
      '@context': `${paths.appSrc}/context`,
      '@data': `${paths.appSrc}/data`,
      '@test': `${paths.appDirectory}/test`,
      '@gql': `${paths.appSrc}/gql`,
    },
    devSSL: {
      hostname: 'omniagent-web.example.dev',
      options: {
        key: `${process.env.HOME}/.dinghy/certs/example.dev.key`,
        cert: `${process.env.HOME}/.dinghy/certs/example.dev.crt`,
      },
    },
  },
});
