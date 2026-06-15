import { jwtDecode } from 'jwt-decode';
import AppStorage from 'app-storage';
import { camelCase, queryStringify } from '@utils/stringUtil';
import { DecodedUserInfo } from '@src/types/login';

export const TOKEN_HEADER_KEY = 'X-XSRF-TOKEN';
export const KC_TOKEN_KEY = '__KC_TOKEN__';
export const TOKEN_EMPTY_ERROR = 'TOKEN_EMPTY_ERROR';
export const TOKEN_NAME = '__TOKEN__';
export const REFRESH_TOKEN = '__REFRESH_TOKEN__';
export const CLIENT_TOKEN = '__CLIENT_TOKEN__';
export const OAUTH_STATE = '__OAUTH_STATE__';
export const OAUTH_ENABLE = '__OAUTH_ENABLE__';
export const OAUTH_REDIRECT_URL = '__OAUTH_REDIRECT_URL__'; // This URL will be redirected to after login successfully
export const OAUTH_REFRESH_TIME_ID = '__OAUTH_REFRESH_TIME_ID__'; // This URL will be redirected to after login successfully
export const UNAUTH_ERROR_CODE = 'UNAUTHORIZED';
export const SWITCH_OAUTH_ALERT_CODE = 'SWITCH_OAUTH_ALERT_CODE';
export const SWITCH_GOOGLE_ALERT_CODE = 'SWITCH_GOOGLE_ALERT_CODE';
export const SWITCH_AUTH_ERROR = 'Authentication method is changed';

export function setOAuthState(state: string | number): void {
  AppStorage.setItem(OAUTH_STATE, state);
}

export function getOAuthState(): string | number | undefined {
  return AppStorage.getItem(OAUTH_STATE);
}

export function removeOAuthState(): void {
  AppStorage.removeItem(OAUTH_STATE);
}

export function getToken(): string | undefined {
  return AppStorage.getItem(TOKEN_NAME);
}

export function getRefreshToken(): string | undefined {
  return AppStorage.getItem(REFRESH_TOKEN);
}

export function setToken(token: string, refreshToken = ''): void {
  AppStorage.setItem(TOKEN_NAME, token);
  if (refreshToken) AppStorage.setItem(REFRESH_TOKEN, refreshToken);
}

export function removeToken(): void {
  return AppStorage.removeItem(TOKEN_NAME);
}

export const camelizeToken = (obj: any): any => {
  if (Array.isArray(obj)) {
    return obj.map((v) => camelizeToken(v));
  }
  if (obj != null && obj.constructor === Object) {
    return Object.keys(obj).reduce(
      (result, key) => ({
        ...result,
        [camelCase(key)]: camelizeToken(obj[key]),
      }),
      {},
    );
  }
  return obj;
};

export function getDecodeToken(token?: string): DecodedUserInfo {
  const existToken = token || getToken();
  if (!existToken) return {};

  try {
    const decodedToken = jwtDecode(existToken);
    const userInfo: DecodedUserInfo = camelizeToken(decodedToken);
    return userInfo;
  } catch {
    return {};
  }
}

export const getUserName = () => {
  const decodedToken = getDecodeToken();

  if (Object.keys(decodedToken).length) {
    if (decodedToken.name) {
      return decodedToken.name.split('@')[0];
    }
    return 'anonymous';
  }

  return 'anonymous';
};

export const getUserEmail = () => {
  const decodedToken = getDecodeToken();

  if (Object.keys(decodedToken).length) {
    if (decodedToken.name) {
      return decodedToken.name;
    }
    return 'anonymous';
  }

  return 'anonymous';
};

export const encodeState = (key: string, redirectPath?: string): string => {
  const state = JSON.stringify({ key, redirectPath });
  return Buffer.from(state).toString('base64');
};

export const decodeState = (
  encodedStr: string,
): { key?: string; redirectPath?: string } => {
  try {
    const decodedStr = Buffer.from(encodedStr, 'base64').toString('ascii');
    const state = JSON.parse(decodedStr);
    return state;
  } catch {
    /* Failed to decode state, return empty object */
  }

  return {};
};

export const getLoginPath = (): string => {
  const redirectTo = window.location.pathname;

  let queryParams = '';
  if (redirectTo !== '/login') {
    queryParams = queryStringify({
      redirectTo,
      errorType: UNAUTH_ERROR_CODE,
    });
  }

  return `/login?${queryParams}`;
};
