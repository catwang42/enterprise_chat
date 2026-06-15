import {
  DEV_HOSTNAME,
  PRD_HOSTNAME,
  STG_HOSTNAME,
} from '@constants/appConfigs';

export const isProdEnv = (): boolean =>
  window?.location?.hostname === PRD_HOSTNAME;

export const isStagingEnv = (): boolean =>
  window?.location?.hostname === STG_HOSTNAME;

export const isDevEnv = (): boolean =>
  window?.location?.hostname === DEV_HOSTNAME;

export const isBranchEnv = (): boolean =>
  window?.location?.hostname.endsWith(`-${STG_HOSTNAME}`);

export const isUsingStagingEnv = (): boolean =>
  isStagingEnv() || isDevEnv() || isBranchEnv();

export const getEnv = (): string => {
  if (isProdEnv()) return 'prd';
  if (isStagingEnv()) return 'stg';
  if (isDevEnv()) return 'dev';
  if (isBranchEnv()) return 'stg';
  return '';
};
export const getApiEnv = (): string => (isProdEnv() ? 'prd' : 'stg');

export const getFullEnv = (env: string): string => {
  switch (env) {
    case 'stg':
      return 'staging';
    case 'prd':
      return 'production';
    case 'misc':
      return 'miscellaneous';
    default:
      return '';
  }
};
