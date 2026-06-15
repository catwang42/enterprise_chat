import { FileAttachment, formatFileSize, EnvironmentUtils, StateUtils, ErrorHandler, SetFileAttachments, SetBoolean } from '@src/types/chat';
import { isFileTypeSupportedDynamic, showUnsupportedFileErrorDynamic, isFileTypeSupported, getUnsupportedFiles, showUnsupportedFileError, getSupportedExtensions } from '@src/utils/chat/FileValidation';
import { FileConfig } from '@src/hooks/useFileConfig';
import { getBaseUrl } from '@helpers/utilsHelper';

export interface ProcessFilesOptions {
  config?: FileConfig;
  onEncodingStart?: () => void;
  onEncodingEnd?: () => void;
}

// Helper function to process and validate files
export const processFiles = async (
  files: File[],
  options: ProcessFilesOptions = {}
): Promise<FileAttachment[] | null> => {
  const { config, onEncodingStart, onEncodingEnd } = options;

  // File type validation — use dynamic lists from API when available, fall back to static list
  const unsupportedFiles = config && (config.acceptedMimeTypes.length > 0 || config.acceptedExtensions.length > 0)
    ? files.filter(f => !isFileTypeSupportedDynamic(f, config.acceptedMimeTypes, config.acceptedExtensions))
    : getUnsupportedFiles(files);

  if (unsupportedFiles.length > 0) {
    if (config && config.acceptedExtensions.length > 0) {
      showUnsupportedFileErrorDynamic(unsupportedFiles, config.acceptedExtensions);
    } else {
      showUnsupportedFileError(unsupportedFiles);
    }
    return null;
  }

  const maxSize = config?.maxFileSizeBytes ?? (100 * 1024 * 1024);
  const maxLabel = config?.maxFileSizeLabel ?? '100MB';
  const oversizedFiles = files.filter(file => file.size > maxSize);
  if (oversizedFiles.length > 0) {
    const fileNames = oversizedFiles.map(f => f.name).join(', ');
    alert(`The following files exceed the ${maxLabel} limit and cannot be uploaded: ${fileNames}\n\nPlease use smaller files to avoid context limit issues with the AI model.`);
    return null;
  }

  onEncodingStart?.();

  const filePromises = files.map(file => new Promise<FileAttachment>((resolve, reject) => {
    const reader = new FileReader();

    // Determine proper MIME type (fallback for files with no/incorrect MIME type)
    const getMimeType = (file: File): string => {
      // Only use browser MIME type if it's not empty and looks valid
      if (file.type && file.type.trim() !== '') return file.type;

      // Fallback MIME types based on extension (for data analysis files)
      const fileName = file.name.toLowerCase();

      // Database & query files
      if (fileName.endsWith('.sql')) return 'application/sql';

      // Data formats
      if (fileName.endsWith('.csv')) return 'text/csv';
      if (fileName.endsWith('.tsv')) return 'text/tab-separated-values';
      if (fileName.endsWith('.json')) return 'application/json';
      if (fileName.endsWith('.parquet')) return 'application/x-parquet';
      if (fileName.endsWith('.avro')) return 'application/x-avro';
      if (fileName.endsWith('.feather')) return 'application/x-feather';

      // Notebooks & scripts
      if (fileName.endsWith('.ipynb')) return 'application/x-ipynb+json';
      if (fileName.endsWith('.py')) return 'text/x-python';
      if (fileName.endsWith('.r') || fileName.endsWith('.R')) return 'text/x-r-source';
      if (fileName.endsWith('.jl')) return 'text/x-julia';
      if (fileName.endsWith('.scala')) return 'text/x-scala';

      // Configuration files
      if (fileName.endsWith('.yaml') || fileName.endsWith('.yml')) return 'text/yaml';
      if (fileName.endsWith('.toml')) return 'application/toml';
      if (fileName.endsWith('.ini')) return 'text/x-ini';
      if (fileName.endsWith('.properties')) return 'text/x-properties';

      // Markup & web
      if (fileName.endsWith('.xml')) return 'text/xml';
      if (fileName.endsWith('.html') || fileName.endsWith('.htm')) return 'text/html';
      if (fileName.endsWith('.md')) return 'text/markdown';

      // Scripts
      if (fileName.endsWith('.sh') || fileName.endsWith('.bash')) return 'text/x-shellscript';
      if (fileName.endsWith('.js')) return 'application/javascript';
      if (fileName.endsWith('.ts')) return 'text/x-typescript';

      return 'text/plain'; // Safe default for text files
    };

    reader.onloadend = () => {
      if (reader.result) {
        const mimeType = getMimeType(file);
        console.log(`[FileReader] Successfully read file: ${file.name}, MIME: ${mimeType}, Size: ${file.size}`);

        resolve({
          type: file.type.startsWith('image/') ? 'image' : 'file',
          name: file.name,
          content: reader.result as string,
          size: formatFileSize(file.size),
          mimeType
        });
      } else {
        console.error(`[FileReader] Failed to read file: ${file.name} - reader.result is null`);
        reject(new Error(`Failed to read file: ${file.name}`));
      }
    };

    reader.onerror = (error) => {
      console.error(`[FileReader] Error reading file: ${file.name}`, error);
      reject(new Error(`Error reading file: ${file.name}`));
    };

    console.log(`[FileReader] Starting to read file: ${file.name}, Type: ${file.type || 'empty'}, Size: ${file.size}`);
    reader.readAsDataURL(file);
  }));

  try {
    return await Promise.all(filePromises);
  } catch (error) {
    console.error('Error processing files:', error);
    const errorMsg = error instanceof Error ? error.message : 'Unknown error occurred while processing files';
    alert(`File processing error: ${errorMsg}\n\nPlease try again or use a different file.`);
    return null;
  } finally {
    onEncodingEnd?.();
  }
};

// Google Drive OAuth popup handler - uses polling pattern for omniagent-web
export const startGoogleOAuthPopup = (): Promise<void> => {
  return new Promise((resolve, reject) => {
    const baseUrl = getBaseUrl();
    const popupWidth = 500;
    const popupHeight = 600;
    const left = window.screenX + (window.outerWidth - popupWidth) / 2;
    const top = window.screenY + (window.outerHeight - popupHeight) / 2;

    console.log('[Google OAuth] Opening popup window...');

    const popup = window.open(
      `${baseUrl}/auth/google/login?popup=true&frontend=omniagent-web&return_to=file_picker`,
      'google-oauth',
      `width=${popupWidth},height=${popupHeight},left=${left},top=${top},toolbar=no,menubar=no,location=no,scrollbars=yes,resizable=yes`
    );

    if (!popup) {
      console.error('[Google OAuth] Failed to open popup');
      reject(new Error('Failed to open popup window. Please allow popups for this site.'));
      return;
    }

    // Poll for authentication completion via API
    const maxAttempts = 120; // 2 minutes at 1 second intervals
    let attempts = 0;
    let popupClosed = false;

    const pollForAuth = setInterval(async () => {
      attempts += 1;

      // Check if popup was closed
      try {
        if (popup.closed) {
          popupClosed = true;
        }
      } catch (e) {
        // COOP may block this check, continue polling
      }

      // Poll the status endpoint
      try {
        const response = await fetch(`${baseUrl}/auth/google/status`, {
          method: 'GET',
          credentials: 'include',
        });

        if (response.ok) {
          const status = await response.json();
          if (status.connected) {
            console.log('[Google OAuth] Authentication successful!');
            clearInterval(pollForAuth);
            try { popup.close(); } catch (e) { /* ignore */ }
            resolve();
            return;
          }
        }
      } catch (e) {
        // Ignore fetch errors during polling
      }

      // Check for timeout or popup closed
      if (popupClosed || attempts >= maxAttempts) {
        clearInterval(pollForAuth);

        // Final status check
        try {
          const response = await fetch(`${baseUrl}/auth/google/status`, {
            method: 'GET',
            credentials: 'include',
          });
          if (response.ok) {
            const status = await response.json();
            if (status.connected) {
              console.log('[Google OAuth] Authentication confirmed on final check');
              resolve();
              return;
            }
          }
        } catch (e) { /* ignore */ }

        if (attempts >= maxAttempts) {
          reject(new Error('Authentication timeout'));
        } else {
          reject(new Error('Authentication was cancelled'));
        }
      }
    }, 1000);
  });
};

// Google Drive upload handler
export const handleDriveUpload = async (
  setShowUploadOptions: SetBoolean,
  setShowGoogleDrivePicker: SetBoolean
) => {
  console.log('Google Drive upload clicked');
  setShowUploadOptions(false);

  try {
    // Check if user is authenticated with Google Drive
    const baseUrl = getBaseUrl();
    const response = await fetch(`${baseUrl}/auth/google/status`, {
      method: 'GET',
      credentials: 'include',
    });

    if (response.status === 401) {
      // User not authenticated, start popup OAuth flow
      const confirmAuth = window.confirm(
        'You need to connect your Google Drive account to upload files.\n\nWould you like to connect now?'
      );

      if (confirmAuth) {
        await startGoogleOAuthPopup();
        setShowGoogleDrivePicker(true);
      }
      return;
    }

    if (!response.ok) {
      throw new Error('Failed to check Google Drive status');
    }

    const status = await response.json();

    if (!status.connected) {
      // User has account but not connected to Google Drive
      const confirmAuth = window.confirm(
        'Your Google Drive is not connected.\n\nWould you like to connect now?'
      );

      if (confirmAuth) {
        await startGoogleOAuthPopup();
        setShowGoogleDrivePicker(true);
      }
      return;
    }

    // User is authenticated, show Google Drive file picker
    setShowGoogleDrivePicker(true);

  } catch (error) {
    console.error('Error with Google Drive integration:', error);
    if (error instanceof Error) {
      alert(`Google Drive Error: ${error.message}`);
    } else {
      alert('Failed to connect to Google Drive. Please try again.');
    }
  }
};

// File change handler
export const handleFileChange = async (
  e: React.ChangeEvent<HTMLInputElement>,
  type: 'file' | 'image',
  setAttachments: SetFileAttachments,
  setShowUploadOptions: SetBoolean,
  options: ProcessFilesOptions = {}
) => {
  const {files} = e.target;
  if (!files || files.length === 0) {
    console.log('[FileChange] No files selected');
    return;
  }

  console.log(`[FileChange] Processing ${files.length} file(s)`);
  const selectedFiles = Array.from(files);

  try {
    const newAttachments = await processFiles(selectedFiles, options);

    if (!newAttachments) {
      console.log('[FileChange] File processing returned null (validation failed)');
      // Reset input on validation failure
      e.target.value = '';
      return;
    }

    console.log(`[FileChange] Successfully processed ${newAttachments.length} file(s), adding to attachments`);
    StateUtils.addAttachments(setAttachments, newAttachments);
    setShowUploadOptions(false);

    // Reset the input so the same file can be selected again
    e.target.value = '';
  } catch (error) {
    console.error('[FileChange] Error processing files:', error);
    alert(`Error processing files: ${error instanceof Error ? error.message : 'Unknown error'}`);
    e.target.value = '';
  }
};

// Handle clipboard paste for files
export const handleClipboardPasteEvent = async (
  e: ClipboardEvent,
  setAttachments: SetFileAttachments,
  options: ProcessFilesOptions = {}
) => {
  const items = e.clipboardData?.items;
  if (!items) return;

  const imageItems = Array.from(items).filter(item => item.type.startsWith('image/'));

  imageItems.forEach((item) => {
    const file = item.getAsFile();
    if (!file) return;

    // File format validation - check for unsupported file types
    if (!isFileTypeSupported(file)) {
      const supportedFormats = getSupportedExtensions().join(', ');
      alert(
        `The pasted file "${file.name}" is not supported.\n\n` +
        `Supported formats: ${supportedFormats}\n\n` +
        `Please paste files in supported formats only.`
      );
      return;
    }

    const maxSize = options.config?.maxFileSizeBytes ?? (100 * 1024 * 1024);
    const maxLabel = options.config?.maxFileSizeLabel ?? '100MB';
    if (file.size > maxSize) {
      alert(`The pasted image exceeds the ${maxLabel} limit and cannot be uploaded.\n\nPlease use smaller images to avoid context limit issues with the AI model.`);
      return;
    }

    const reader = new FileReader();
    reader.onloadend = () => {
      const newAttachment: FileAttachment = {
        type: 'image',
        name: `Pasted Image ${new Date().toISOString()}.png`,
        content: reader.result as string,
        size: formatFileSize(file.size),
        mimeType: file.type
      };
      StateUtils.addAttachment(setAttachments, newAttachment);
    };
    reader.readAsDataURL(file);
  });
};

// Google Drive file selection handler
export const handleGoogleDriveFileSelect = (
  file: any,
  setAttachments: SetFileAttachments
) => {
  const driveFile: FileAttachment = {
    type: 'drive' as const,
    name: file.name,
    content: file.webViewLink || file.id, // Use webViewLink or file ID
    size: file.size ? formatFileSize(file.size) : 'Unknown size',
    mimeType: file.mimeType
  };
  StateUtils.addAttachment(setAttachments, driveFile);
};

// Remove attachment helper
export const removeAttachment = (
  index: number,
  setAttachments: SetFileAttachments
) => {
  StateUtils.removeAttachment(setAttachments, index);
};
