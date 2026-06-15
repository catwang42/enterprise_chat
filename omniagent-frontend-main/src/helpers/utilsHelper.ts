import {
    PRD_HOSTNAME,
    STG_HOSTNAME,
    DEV_HOSTNAME,
    PRD_API_ENDPOINT,
    STG_API_ENDPOINT,
    DEV_API_ENDPOINT
} from '@constants/appConfigs';

import {
    isProdEnv,
    isStagingEnv
} from '@helpers/envHelper';


export const getBaseHostname = (): string => {
    if (isProdEnv()) return PRD_HOSTNAME;
    if (isStagingEnv()) return STG_HOSTNAME;
    return DEV_HOSTNAME;
};

export const getBaseUrl = (): string => {
    if (isProdEnv()) return PRD_API_ENDPOINT;
    if (isStagingEnv()) return STG_API_ENDPOINT;
    return DEV_API_ENDPOINT;
};

export const getCookie = (name: string): string | undefined => {
    const match = document.cookie
      .split('; ')
      .find((row) => row.startsWith(`${name  }=`));
    return match ? decodeURIComponent(match.split('=')[1]) : undefined;
  };
