// ============== PURE FILE VALIDATION UTILITIES ==============
// No UI dependencies - can be used across the entire application

// Supported file formats
export const SUPPORTED_FILE_TYPES = {
  // Document formats
  'text/csv': ['.csv'],
  'text/tab-separated-values': ['.tsv'],
  'text/plain': ['.txt', '.tsv'], // TSV often comes as text/plain
  'application/json': ['.json'],
  'text/markdown': ['.md'],
  'text/x-log': ['.log'],
  'application/pdf': ['.pdf'],
  // SQL files
  'application/sql': ['.sql'],
  'text/x-sql': ['.sql'],
  'application/x-sql': ['.sql'],
  // Data analysis notebooks
  'application/x-ipynb+json': ['.ipynb'],
  // Programming languages (common in data science)
  'text/x-python': ['.py'],
  'text/x-python-script': ['.py'],
  'text/x-r-source': ['.r', '.R'],
  'text/x-r': ['.r', '.R'],
  'text/x-scala': ['.scala'],
  'text/x-julia': ['.jl'],
  'application/x-julia': ['.jl'],
  // Configuration formats (common in data pipelines)
  'text/x-yaml': ['.yaml', '.yml'],
  'application/x-yaml': ['.yaml', '.yml'],
  'text/yaml': ['.yaml', '.yml'],
  'application/yaml': ['.yaml', '.yml'],
  'text/x-toml': ['.toml'],
  'application/toml': ['.toml'],
  'text/x-ini': ['.ini'],
  'text/x-properties': ['.properties'],
  // Shell scripts
  'text/x-sh': ['.sh'],
  'text/x-shellscript': ['.sh', '.bash'],
  'application/x-sh': ['.sh'],
  // Web and markup formats
  'text/xml': ['.xml'],
  'application/xml': ['.xml'],
  'text/html': ['.html', '.htm'],
  'application/xhtml+xml': ['.html', '.htm'],
  'text/css': ['.css'],
  'text/javascript': ['.js'],
  'application/javascript': ['.js'],
  'text/x-typescript': ['.ts'],
  'application/typescript': ['.ts', '.tsx'],
  // Data formats (Parquet, Avro, Feather, Arrow)
  'application/x-parquet': ['.parquet'],
  'application/vnd.apache.parquet': ['.parquet'],
  'application/x-avro': ['.avro'],
  'application/x-feather': ['.feather'],
  'application/x-arrow': ['.arrow'],
  // Other useful formats
  'text/x-java': ['.java'],
  'text/x-c': ['.c', '.h'],
  'text/x-c++': ['.cpp', '.hpp', '.cc'],
  'text/x-go': ['.go'],
  'text/x-ruby': ['.rb'],
  'text/x-php': ['.php'],
  // Excel formats
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
  'application/vnd.ms-excel': ['.xls'],
  // Word formats
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
  'application/msword': ['.doc'],
  // PowerPoint formats
  'application/vnd.openxmlformats-officedocument.presentationml.presentation': ['.pptx'],
  'application/vnd.ms-powerpoint': ['.ppt'],
  // Google Workspace formats (will be exported to Office formats)
  'application/vnd.google-apps.document': ['.gdoc'],
  'application/vnd.google-apps.spreadsheet': ['.gsheet'],
  'application/vnd.google-apps.presentation': ['.gslides'],
  'application/vnd.google-apps.form': ['.gform'],
  // Image formats
  'image/jpeg': ['.jpg', '.jpeg'],
  'image/png': ['.png'],
  'image/gif': ['.gif'],
  'image/webp': ['.webp'],
  'image/svg+xml': ['.svg'],
  'image/bmp': ['.bmp'],
  'image/tiff': ['.tiff', '.tif']
};

// Helper function to get supported extensions
export const getSupportedExtensions = (): string[] => {
  return Object.values(SUPPORTED_FILE_TYPES).flat();
};

// Helper function to check if file type is supported
export const isFileTypeSupported = (file: File): boolean => {
  const fileName = file.name.toLowerCase();
  const mimeType = file.type.toLowerCase();

  // For SQL/TSV files, prioritize extension check since MIME types are often empty or incorrect
  const supportedExtensions = getSupportedExtensions();
  const hasValidExtension = supportedExtensions.some(ext => fileName.endsWith(ext));

  // If we have a valid extension, accept the file
  if (hasValidExtension) {
    return true;
  }

  // Check by MIME type as secondary check (for files without extensions)
  if (mimeType && SUPPORTED_FILE_TYPES[mimeType as keyof typeof SUPPORTED_FILE_TYPES]) {
    return true;
  }

  return false;
};

// Helper function to get unsupported files from a list
export const getUnsupportedFiles = (files: File[]): File[] => {
  return files.filter(file => !isFileTypeSupported(file));
};

// Show error for unsupported files
export const showUnsupportedFileError = (unsupportedFiles: File[]) => {
  const fileNames = unsupportedFiles.map(f => f.name).join(', ');
  const supportedFormats = getSupportedExtensions().join(', ');

  alert(
    `Unsupported file format(s): ${fileNames}\n\n` +
    `Supported formats: ${supportedFormats}`
  );
};

// Dynamic file type validation using API-supplied lists.
// Falls back to the static SUPPORTED_FILE_TYPES check when the API lists are empty.
export const isFileTypeSupportedDynamic = (
  file: File,
  acceptedMimeTypes: string[],
  acceptedExtensions: string[]
): boolean => {
  if (acceptedMimeTypes.length === 0 && acceptedExtensions.length === 0) {
    return isFileTypeSupported(file);
  }

  const fileName = file.name.toLowerCase();
  const mimeType = file.type.toLowerCase();

  if (acceptedExtensions.some(ext => fileName.endsWith(ext.toLowerCase()))) {
    return true;
  }

  if (mimeType && acceptedMimeTypes.includes(mimeType)) {
    return true;
  }

  return false;
};

export const showUnsupportedFileErrorDynamic = (
  unsupportedFiles: File[],
  acceptedExtensions: string[]
) => {
  const fileNames = unsupportedFiles.map(f => f.name).join(', ');
  const formats = acceptedExtensions.length > 0
    ? acceptedExtensions.join(', ')
    : getSupportedExtensions().join(', ');

  alert(
    `Unsupported file format(s): ${fileNames}\n\n` +
    `Supported formats: ${formats}`
  );
};
