import { Message } from '@src/types/chat';
import { marked } from 'marked';
import { getBaseUrl } from '@src/helpers/utilsHelper';

// Agents that have export functionality enabled
export const EXPORT_ENABLED_AGENTS = [
  'Insights Lab',
  'Insights powered by Data Agent',
  'Country Insights',
  'Enigma',
  'Medallion Architecture',
  'Instrumentation Validator',
  'StatSig',
  'ContextIQ',
] as const;

export function shouldShowExport(
  message: Message,
  agentName?: string,
): boolean {
  // Only for assistant messages
  if (message.isUser) return false;

  // Must be one of the allowed agents
  if (!agentName || !EXPORT_ENABLED_AGENTS.includes(agentName as any)) {
    return false;
  }

  // Relaxed content criteria - show for substantial messages
  const hasMultipleTables = (message.text.match(/\|.*\|/g) || []).length > 3;
  const hasHeadings = (message.text.match(/^#{1,3}\s/gm) || []).length > 0;
  const isMediumMessage = message.text.length > 500; // Lowered from 1500
  const isLongMessage = message.text.length > 1500;
  const hasStructuredSections =
    message.text.includes('##') ||
    message.text.includes('**') ||
    message.text.includes('- ');
  const hasCodeBlocks = message.text.includes('```');

  // Show export if any of these conditions are met:
  return (
    hasMultipleTables || // Has tables
    (hasHeadings && isMediumMessage) || // Has headings and is medium length
    isLongMessage || // Is long (always show)
    (hasStructuredSections && isMediumMessage) || // Has structure and is medium length
    (hasCodeBlocks && isMediumMessage) // Has code and is medium length
  );
}

export function generateExportFilename(
  message: Message,
  format: string,
  agentName?: string,
): string {
  const date = new Date(message.timestamp).toISOString().split('T')[0];
  const prefix = agentName?.toLowerCase().replace(/\s+/g, '-') || 'message';

  // Try to extract first heading as a slug
  const firstHeading = message.text.match(/^#\s+(.+)$/m)?.[1];
  const slug = firstHeading
    ? firstHeading
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .slice(0, 50)
    : 'export';

  return `${prefix}-${slug}-${date}.${format}`;
}

function downloadBlob(blob: Blob, filename: string): void {
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  window.URL.revokeObjectURL(url);
  document.body.removeChild(a);
}

export function exportAsMarkdown(message: Message, agentName?: string): void {
  try {
    const filename = generateExportFilename(message, 'md', agentName);

    const timestamp = new Date(message.timestamp).toLocaleString();
    const header = `# Message Export\n\n**Agent:** ${agentName || 'Unknown'}\n**Date:** ${timestamp}\n\n---\n\n`;

    const content = header + message.text;
    const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' });
    downloadBlob(blob, filename);
  } catch (error) {
    // eslint-disable-next-line no-console
    console.error('Error exporting as Markdown:', error);
    // eslint-disable-next-line no-alert
    alert('Failed to export as Markdown. Please try again.');
  }
}

export function exportAsHtml(message: Message, agentName?: string): void {
  try {
    const filename = generateExportFilename(message, 'html', agentName);

    const markdownContent = message.text;
    const bodyHtml = marked.parse(markdownContent) as string;

    const timestamp = new Date(message.timestamp).toLocaleString();
    const styledHtml = `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>${agentName || 'Message'} Export - ${timestamp}</title>
  <style>
    * {
      margin: 0;
      padding: 0;
      box-sizing: border-box;
    }
    body {
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
      line-height: 1.6;
      color: #1f2937;
      background-color: #f9fafb;
      padding: 2rem;
    }
    .container {
      max-width: 1400px;
      margin: 0 auto;
      background: white;
      padding: 3rem;
      border-radius: 8px;
      box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
    }
    .header {
      border-bottom: 2px solid #e5e7eb;
      padding-bottom: 1.5rem;
      margin-bottom: 2rem;
    }
    .header h1 {
      color: #00B14F;
      font-size: 1.5rem;
      margin-bottom: 0.5rem;
    }
    .metadata {
      color: #6b7280;
      font-size: 0.875rem;
    }
    .metadata strong {
      color: #374151;
    }
    .content h1 {
      font-size: 1.875rem;
      font-weight: 700;
      margin: 2rem 0 1rem;
      color: #111827;
    }
    .content h2 {
      font-size: 1.5rem;
      font-weight: 600;
      margin: 1.5rem 0 0.75rem;
      color: #1f2937;
    }
    .content h3 {
      font-size: 1.25rem;
      font-weight: 600;
      margin: 1.25rem 0 0.5rem;
      color: #374151;
    }
    .content p {
      margin-bottom: 1rem;
    }
    .content ul, .content ol {
      margin: 1rem 0 1rem 1.5rem;
    }
    .content li {
      margin-bottom: 0.5rem;
    }
    .table-wrapper {
      width: 100%;
      overflow-x: auto;
      margin: 1.5rem 0;
      border: 1px solid #e5e7eb;
      border-radius: 0.5rem;
    }
    .content table {
      width: 100%;
      min-width: 600px;
      border-collapse: collapse;
      margin: 0;
      font-size: 0.75rem;
    }
    .content table th {
      background-color: #f3f4f6;
      padding: 0.5rem 0.75rem;
      text-align: left;
      font-weight: 600;
      border: 1px solid #e5e7eb;
      white-space: nowrap;
    }
    .content table td {
      padding: 0.5rem 0.75rem;
      border: 1px solid #e5e7eb;
      word-wrap: break-word;
      max-width: 200px;
    }
    .content table tr:nth-child(even) {
      background-color: #f9fafb;
    }
    .content code {
      background-color: #f3f4f6;
      padding: 0.125rem 0.375rem;
      border-radius: 0.25rem;
      font-family: 'Courier New', monospace;
      font-size: 0.875em;
    }
    .content pre {
      background-color: #1f2937;
      color: #f9fafb;
      padding: 1rem;
      border-radius: 0.5rem;
      overflow-x: auto;
      margin: 1rem 0;
    }
    .content pre code {
      background: none;
      color: inherit;
      padding: 0;
    }
    .content blockquote {
      border-left: 4px solid #00B14F;
      padding-left: 1rem;
      margin: 1rem 0;
      color: #4b5563;
      font-style: italic;
    }
    .content strong {
      font-weight: 600;
      color: #111827;
    }
    .content hr {
      border: none;
      border-top: 1px solid #e5e7eb;
      margin: 2rem 0;
    }
    .footer {
      margin-top: 3rem;
      padding-top: 1.5rem;
      border-top: 1px solid #e5e7eb;
      text-align: center;
      color: #9ca3af;
      font-size: 0.75rem;
    }
    @media print {
      body {
        background: white;
        padding: 0;
      }
      .container {
        box-shadow: none;
        padding: 1rem;
        max-width: 100%;
      }
      .table-wrapper {
        overflow-x: visible;
        border: none;
      }
      .content table {
        font-size: 0.65rem;
        min-width: 0;
      }
      .content table th,
      .content table td {
        padding: 0.25rem 0.5rem;
      }
    }
    @media screen and (max-width: 768px) {
      body {
        padding: 1rem;
      }
      .container {
        padding: 1.5rem;
      }
      .content table {
        font-size: 0.65rem;
      }
    }
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>📊 Message Export</h1>
      <div class="metadata">
        <p><strong>Agent:</strong> ${agentName || 'Unknown'}</p>
        <p><strong>Exported:</strong> ${timestamp}</p>
      </div>
    </div>
    <div class="content">
      ${bodyHtml}
    </div>
    <div class="footer">
      <p>Exported from OmniAgent</p>
    </div>
  </div>
  <script>
    document.addEventListener('DOMContentLoaded', function() {
      const tables = document.querySelectorAll('.content table');
      tables.forEach(function(table) {
        if (!table.parentElement.classList.contains('table-wrapper')) {
          const wrapper = document.createElement('div');
          wrapper.className = 'table-wrapper';
          table.parentNode.insertBefore(wrapper, table);
          wrapper.appendChild(table);
        }
      });
    });
  </script>
</body>
</html>`;

    const blob = new Blob([styledHtml], { type: 'text/html;charset=utf-8' });
    downloadBlob(blob, filename);
  } catch (error) {
    // eslint-disable-next-line no-console
    console.error('Error exporting as HTML:', error);
    // eslint-disable-next-line no-alert
    alert('Failed to export as HTML. Please try again.');
  }
}

export async function exportAsPdf(
  message: Message,
  agentName?: string,
): Promise<void> {
  try {
    const filename = generateExportFilename(message, 'pdf', agentName);

    const backendUrl = getBaseUrl() || '';

    const response = await fetch(`${backendUrl}/api/user-files/create-pdf`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      credentials: 'include',
      body: JSON.stringify({
        content: message.text,
        filename,
        agent_name: agentName,
        source_context: {
          export_timestamp: message.timestamp,
          export_method: 'chat_interface',
        },
      }),
    });

    if (!response.ok) {
      const errorData = await response
        .json()
        .catch(() => ({ detail: 'Unknown error' }));
      throw new Error(errorData.detail || `Server error: ${response.status}`);
    }

    const blob = await response.blob();
    downloadBlob(blob, filename);
  } catch (error) {
    // eslint-disable-next-line no-console
    console.error('Error exporting as PDF:', error);
    // eslint-disable-next-line no-alert
    alert(
      `Failed to export as PDF: ${error instanceof Error ? error.message : 'Unknown error'}`,
    );
  }
}

export type ExportFormat = 'markdown' | 'html' | 'pdf';

export async function exportMessage(
  message: Message,
  format: ExportFormat,
  agentName?: string,
): Promise<void> {
  switch (format) {
    case 'markdown':
      exportAsMarkdown(message, agentName);
      break;
    case 'html':
      exportAsHtml(message, agentName);
      break;
    case 'pdf':
      await exportAsPdf(message, agentName);
      break;
    default:
      // eslint-disable-next-line no-console
      console.error('Unknown export format:', format);
  }
}
