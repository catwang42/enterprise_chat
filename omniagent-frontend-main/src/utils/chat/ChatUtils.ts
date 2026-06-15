/* eslint-disable max-classes-per-file */
import React from 'react';
import { getBaseHostname } from '@helpers/utilsHelper';

// ============== ENVIRONMENT & API UTILITIES ==============

export class EnvironmentUtils {
  // Unified environment variable access
  static getRouteEndpoint(): string {
    return getBaseHostname();
  }

  static getCleanRouteEndpoint(): string {
    return this.getRouteEndpoint().replace(/\/$/, '');
  }

  static getRouteServerEndpoint(): string {
    return (typeof process !== 'undefined' && process.env && process.env.NEXT_PUBLIC_ROUTE_SERVER_ENDPOINT
      ? process.env.NEXT_PUBLIC_ROUTE_SERVER_ENDPOINT
      : (typeof window !== 'undefined' && (window as any).NEXT_PUBLIC_ROUTE_SERVER_ENDPOINT)
    ) || '';
  }

  // Environment detection based on the backend endpoint
  static detectEnvironment(): 'dev' | 'stg' | 'prd' {
    const endpoint = this.getRouteEndpoint().toLowerCase();

    if (endpoint.includes('localhost') || endpoint.includes('127.0.0.1') || endpoint.includes(':8089')) {
      return 'dev';
    } if (endpoint.includes('.stg.') || endpoint.includes('stg-') || endpoint.includes('-stg.')) {
      return 'stg';
    }
      return 'prd';

  }

  // Get expected Superset domain patterns for each environment
  static getSupersetDomainPatterns(): string[] {
    const env = this.detectEnvironment();

    switch (env) {
      case 'dev':
        return [
          'localhost',
          '127.0.0.1',
          'superset.dev.data-engineering.example.net',
          'superset-dev.data-engineering.example.net'
        ];
      case 'stg':
        return [
          'superset.stg.data-engineering.example.net',
          'superset-stg.data-engineering.example.net',
          'superset.data-engineering.stg-example.net',
          'superset.data-engineering.stg.example.net'
        ];
      case 'prd':
      default:
        return [
          'superset.data-engineering.example.net',
          'superset-prd.data-engineering.example.net',
          'superset.data-engineering.prd-example.net'
        ];
    }
  }
}

// ============== STATE MANAGEMENT UTILITIES ==============

export class StateUtils {
  // Unified attachment state management
  static addAttachments<T extends { name: string; content: string }>(
    setAttachments: React.Dispatch<React.SetStateAction<T[]>>,
    newAttachments: T[]
  ): void {
    setAttachments(prev => [...prev, ...newAttachments]);
  }

  static addAttachment<T extends { name: string; content: string }>(
    setAttachments: React.Dispatch<React.SetStateAction<T[]>>,
    newAttachment: T
  ): void {
    setAttachments(prev => [...prev, newAttachment]);
  }

  static removeAttachment<T extends { name: string; content: string }>(
    setAttachments: React.Dispatch<React.SetStateAction<T[]>>,
    index: number
  ): void {
    setAttachments(prev => prev.filter((_, i) => i !== index));
  }

  static clearAttachments<T extends { name: string; content: string }>(
    setAttachments: React.Dispatch<React.SetStateAction<T[]>>
  ): void {
    setAttachments([]);
  }
}

// ============== ERROR HANDLING UTILITIES ==============

export class ErrorHandler {
  static async handleApiCall<T>(
    apiCall: () => Promise<T>,
    errorContext: string,
    fallback?: T
  ): Promise<T | undefined> {
    try {
      return await apiCall();
    } catch (error) {
      console.error(`Error ${errorContext}:`, error);
      return fallback;
    }
  }

  static async handleFetchWithFallback<T>(
    url: string,
    options: RequestInit,
    errorContext: string,
    fallback?: T
  ): Promise<T | undefined> {
    return this.handleApiCall(async () => {
      const response = await fetch(url, options);
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: ${response.statusText}`);
      }
      return response.json();
    }, errorContext, fallback);
  }
}

// ============== UTILITY FUNCTIONS ==============

// Utility: Format timestamp for display
export function formatTime(date: Date): string {
  const days = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

  const day = days[date.getDay()];
  const month = months[date.getMonth()];
  const dateNum = date.getDate();
  const year = date.getFullYear();
  const time = date.toLocaleTimeString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
    hour12: true
  });

  return `${day}, ${month} ${dateNum} ${year} ${time}`;
}

// Utility: Format file size for display
export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes  } B`;
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / (k ** i)).toFixed(1))  } ${  sizes[i]}`;
}

// Helper: Convert sandbox plot paths to backend URLs
export function convertSandboxPathToBackendUrl(path: string): string {
  const backendUrl = getBaseHostname()

  // Handle sandbox: prefix
  if (path.startsWith('sandbox:')) {
    return `${backendUrl}${path.substring(8)}`; // Remove 'sandbox:' and prepend backend URL
  }

  // Handle relative paths
  if (path.startsWith('/plots/')) {
    return `${backendUrl}${path}`;
  }

  // Handle just the filename
  if (path.match(/^plot_\d{8}_\d{6}_[a-f0-9]+\.png$/)) {
    return `${backendUrl}/plots/${path}`;
  }

  return path; // Return as-is if no conversion needed
}
