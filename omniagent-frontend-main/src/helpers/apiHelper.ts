import axios, {
  AxiosError,
  InternalAxiosRequestConfig,
  AxiosResponse,
  AxiosRequestHeaders,
} from 'axios';
import { getToken, removeToken, getLoginPath } from '@helpers/loginHelper';
import { isStagingEnv, isDevEnv } from '@helpers/envHelper';
import { showErrorMessage } from './notificationHelper';
import {
  DEV_API_ENDPOINT,
  STG_API_ENDPOINT,
  PRD_API_ENDPOINT,
} from '@constants/appConfigs';

export const excludeValidate = 'generate-token';

export interface IErrorData {
  target: string;
  reason: string;
  message: string;
}

// Determine API endpoint based on environment
const getApiEndpoint = () => {
  if (isDevEnv()) {
    console.log('[apiHelper] Using DEV_API_ENDPOINT:', DEV_API_ENDPOINT);
    return DEV_API_ENDPOINT;
  }
  if (isStagingEnv()) {
    console.log('[apiHelper] Using STG_API_ENDPOINT:', STG_API_ENDPOINT);
    return STG_API_ENDPOINT;
  }
  console.log('[apiHelper] Using PRD_API_ENDPOINT:', PRD_API_ENDPOINT);
  return PRD_API_ENDPOINT;
};

const customInstance = axios.create({
  baseURL: getApiEndpoint(),
  timeout: 10000,
  withCredentials: true, // Enable sending cookies with requests
});

export const requestInterceptor = (
  config: InternalAxiosRequestConfig,
): InternalAxiosRequestConfig => {
  const url = config?.url ?? '';
  if (url.indexOf(excludeValidate) > -1) {
    return config;
  }

  const newConfig: InternalAxiosRequestConfig = {
    ...config,
    headers: { ...config.headers } as AxiosRequestHeaders,
  };

  const token = getToken();
  if (token) {
    newConfig.headers.Authorization = `Bearer ${token}`;
  }

  return newConfig;
};

export const responseSuccessInterceptor: any = (res: AxiosResponse<any, any>) =>
  res;

export const responseErrorInterceptor: any = (
  error: AxiosError<IErrorData>,
) => {
  const { status, config } = error.response || {};
  let customMessage = '';

  if (status === 401) {
    customMessage = `You have no access to perform such operation.`;

    if (config?.method === 'get') {
      removeToken();
      window.location.href = getLoginPath();
    }
  } else if (status === 403) {
    customMessage = `You don't have permission to access this resource.`;
  }

  if (status && (status === 401 || status === 403)) {
    showErrorMessage({ error, customMessage });
  }

  return Promise.reject(error);
};

customInstance.interceptors.request.use(requestInterceptor);
customInstance.interceptors.response.use(
  responseSuccessInterceptor,
  responseErrorInterceptor,
);

export default customInstance;
