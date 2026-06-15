import { useState, useEffect } from 'react';
import { getBaseUrl } from '@helpers/utilsHelper';

export interface FileConfig {
  maxFileSizeBytes: number;
  maxFileSizeLabel: string;
  acceptedMimeTypes: string[];
  acceptedExtensions: string[];
}

const FALLBACK_CONFIG: FileConfig = {
  maxFileSizeBytes: 100 * 1024 * 1024,
  maxFileSizeLabel: '100MB',
  acceptedMimeTypes: [],
  acceptedExtensions: [],
};

export function useFileConfig(): FileConfig {
  const [config, setConfig] = useState<FileConfig>(FALLBACK_CONFIG);

  useEffect(() => {
    const baseUrl = getBaseUrl();
    fetch(`${baseUrl}/api/file-types/supported`, { credentials: 'include' })
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((data) => {
        setConfig({
          maxFileSizeBytes: data.max_file_size_bytes ?? FALLBACK_CONFIG.maxFileSizeBytes,
          maxFileSizeLabel: data.max_file_size_label ?? FALLBACK_CONFIG.maxFileSizeLabel,
          acceptedMimeTypes: data.accepted_mime_types ?? [],
          acceptedExtensions: data.accepted_extensions ?? [],
        });
      })
      .catch((err) => {
        console.warn('[useFileConfig] Failed to fetch file type config, using fallback:', err);
      });
  }, []);

  return config;
}
