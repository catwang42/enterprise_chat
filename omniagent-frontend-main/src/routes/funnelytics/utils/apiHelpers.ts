/**
 * Funnelytics API Helper Functions
 *
 * Centralizes API requests with proper headers including frontend context
 */

import { getBaseUrl } from '@helpers/utilsHelper';

/**
 * Get the Funnelytics API URL for a given endpoint
 */
export const getFunnelyticsApiUrl = (endpoint: string): string => {
  const backendUrl = getBaseUrl();

  if (backendUrl && backendUrl.trim().length > 0) {
    return `${backendUrl.replace(/\/$/, '')}${endpoint}`;
  }

  return endpoint;
};

/**
 * Get default headers for Funnelytics API requests
 * Includes the X-Frontend-Context header to identify omniagent-web
 */
export const getFunnelyticsHeaders = (): HeadersInit => {
  return {
    'Accept': 'application/json',
    'Content-Type': 'application/json',
    'X-Frontend-Context': 'omniagent-web',
  };
};

/**
 * Make a GET request to Funnelytics API with proper headers
 */
export const funnelyticsGet = async (endpoint: string, options: RequestInit = {}): Promise<Response> => {
  const url = getFunnelyticsApiUrl(endpoint);

  return fetch(url, {
    method: 'GET',
    headers: {
      ...getFunnelyticsHeaders(),
      ...(options.headers || {}),
    },
    credentials: 'include',
    ...options,
  });
};

/**
 * Make a POST request to Funnelytics API with proper headers
 */
export const funnelyticsPost = async (
  endpoint: string,
  data?: any,
  options: RequestInit = {}
): Promise<Response> => {
  const url = getFunnelyticsApiUrl(endpoint);

  return fetch(url, {
    method: 'POST',
    headers: {
      ...getFunnelyticsHeaders(),
      ...(options.headers || {}),
    },
    credentials: 'include',
    body: data ? JSON.stringify(data) : undefined,
    ...options,
  });
};

/**
 * Make a DELETE request to Funnelytics API with proper headers
 */
export const funnelyticsDelete = async (endpoint: string, options: RequestInit = {}): Promise<Response> => {
  const url = getFunnelyticsApiUrl(endpoint);

  return fetch(url, {
    method: 'DELETE',
    headers: {
      ...getFunnelyticsHeaders(),
      ...(options.headers || {}),
    },
    credentials: 'include',
    ...options,
  });
};

/**
 * Make a PATCH request to Funnelytics API with proper headers
 */
export const funnelytticsPatch = async (
  endpoint: string,
  data?: any,
  options: RequestInit = {}
): Promise<Response> => {
  const url = getFunnelyticsApiUrl(endpoint);

  return fetch(url, {
    method: 'PATCH',
    headers: {
      ...getFunnelyticsHeaders(),
      ...(options.headers || {}),
    },
    credentials: 'include',
    body: data ? JSON.stringify(data) : undefined,
    ...options,
  });
};
