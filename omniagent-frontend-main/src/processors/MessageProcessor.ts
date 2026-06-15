/* eslint-disable max-classes-per-file, class-methods-use-this, no-param-reassign, no-restricted-syntax, no-continue, no-await-in-loop, no-cond-assign */
import React from 'react';

import { convertSandboxPathToBackendUrl } from '../utils/chat/ChatUtils';
import { ToolProcessor } from '../utils/chat/ToolUtils';

// Environment endpoint constants
const ROUTE_SERVER_ENDPOINT =
  (typeof process !== 'undefined' &&
  process.env &&
  process.env.NEXT_PUBLIC_ROUTE_SERVER_ENDPOINT
    ? process.env.NEXT_PUBLIC_ROUTE_SERVER_ENDPOINT
    : typeof window !== 'undefined' &&
      (window as any).NEXT_PUBLIC_ROUTE_SERVER_ENDPOINT) || '';
const ROUTE_SERVER_ENDPOINT_CLEAN = ROUTE_SERVER_ENDPOINT.replace(/\/$/, '');

// ============== MESSAGE TYPE DETECTION ==============

/**
 * Visualization Handling Contract
 *
 * All visualizations MUST be delivered through tool responses with one of these tool names:
 * - plotly_visualization: For Plotly-based interactive visualizations
 * - python_visualization: For Python matplotlib/seaborn visualizations
 *
 * Tool Response Format:
 * <tool-response>
 * {
 *   "tool": "plotly_visualization" | "python_visualization",
 *   "result": { "url": "/api/plots/chart.html" },
 *   "status": "completed"
 * }
 * </tool-response>
 *
 * Supported URL Patterns:
 * - /api/plots/...html - Backend API plots
 * - /plots/...html - Local plots
 * - https://...html - S3 or external URLs
 *
 * Rendering:
 * All tool response visualizations are rendered by renderToolResponseVisualization()
 * which displays them with a consistent UI including metadata and "Open in New Tab" button.
 */
export class MessageTypeDetector {
  static isToolCallMessage(messageText: string): boolean {
    return messageText.includes('<tool-call>');
  }

  static isToolResponseMessage(messageText: string): boolean {
    return messageText.includes('<tool-response>');
  }

  static isToolResponseVisualization(messageText: string): boolean {
    // Check for legacy format in text: [TOOL:visualization_tool] URL
    // This is used for historical messages from /api/conversations/history
    // IMPORTANT: Must have a valid URL, not "Called with args:" which is a tool call
    for (const toolName of ToolProcessor.VISUALIZATION_TOOLS) {
      const prefix = `[TOOL:${toolName}]`;
      if (messageText.startsWith(prefix)) {
        // Extract everything after [TOOL:tool_name]
        const afterPrefix = messageText.substring(prefix.length).trim();

        // Tool calls have "Called with args:" - these are NOT visualizations
        if (afterPrefix.startsWith('Called with args:')) {
          return false;
        }

        // Check if the rest is a valid visualization URL
        if (ToolProcessor.isValidVisualizationUrl(afterPrefix)) {
          return true;
        }
      }
    }

    // IMPORTANT: Reject any other [TOOL:...] formats that are NOT visualization tools
    // This prevents non-visualization tools from being treated as visualizations
    if (messageText.startsWith('[TOOL:')) {
      return false;
    }

    // Check for standalone plot URLs (from /api/plots/..., /plots/..., or https://...html)
    // This handles historical messages that are just URLs
    const trimmed = messageText?.trim() || '';
    if (trimmed && ToolProcessor.isValidVisualizationUrl(trimmed)) {
      return true;
    }

    return false;
  }

  static isSummarizationStartMessage(messageText: string): boolean {
    return messageText.includes('<summarization-start>');
  }

  static isSummarizationResultMessage(messageText: string): boolean {
    return messageText.includes('<summarization-result>');
  }

  static isThinkingMessage(message: { isThinking?: boolean }): boolean {
    return message.isThinking || false;
  }

  static containsThinkingTags(messageText: string): boolean {
    return (
      messageText.includes('<thinking>') && messageText.includes('</thinking>')
    );
  }

  static containsThinkingBlocks(messageText: string): boolean {
    return (
      messageText.includes('[THINKING_BLOCK]') &&
      messageText.includes('[/THINKING_BLOCK]')
    );
  }

  static containsSimpleThinking(messageText: string): boolean {
    // Detect simple [THINKING] prefix format used in shared conversations
    return messageText.startsWith('[THINKING]');
  }

  static isSimpleToolCall(messageText: string): boolean {
    // Detect simple [TOOL:name] prefix format used in shared conversations
    return messageText.startsWith('[TOOL:');
  }

  static isMultimodalMessage(messageText: string): boolean {
    // Check if message is a JSON array with multimodal content
    const trimmed = messageText.trim();
    if (!trimmed.startsWith('[') || !trimmed.endsWith(']')) return false;

    try {
      // Convert Python-like single quotes to JSON double quotes
      const jsonString = TextProcessor.convertToValidJson(trimmed);
      const parsed = JSON.parse(jsonString);
      return (
        Array.isArray(parsed) &&
        parsed.some(
          (item) =>
            (item.type === 'image_url' && item.image_url?.url) ||
            (item.type === 'text' && item.text),
        )
      );
    } catch {
      return false;
    }
  }

  // DISABLED: Iframe functionality temporarily disabled due to production issues
  // static containsSupersetUrls(messageText: string): boolean {
  //   // Import here to avoid circular imports
  //   const { EnvironmentUtils } = require('../utils/chat/ChatUtils');
  //
  //   // Get environment-specific Superset domain patterns
  //   const supersetDomains = EnvironmentUtils.getSupersetDomainPatterns();
  //
  //   // Check if message contains any Superset URL pattern
  //   const hasExploreUrl = supersetDomains.some((domain: string) =>
  //     messageText.includes(`${domain}/superset/explore/p/`)
  //   );
  //
  //   // Also check for standalone iframe parameters (common across environments)
  //   const hasStandaloneParams = messageText.includes('standalone=1&height=');
  //
  //   return hasExploreUrl || hasStandaloneParams;
  // }

  static containsSupersetUrls(messageText: string): boolean {
    // Iframe functionality disabled - always return false
    return false;
  }

  static determineMessageType(message: {
    text: string;
    isUser: boolean;
    isNotification?: boolean;
    isThinking?: boolean;
    toolResponse?: any;
  }): string {
    if (message.isNotification) return 'notification';
    if (this.isThinkingMessage(message)) return 'thinking';
    if (this.isMultimodalMessage(message.text)) return 'multimodal';
    // Check for simple formats first (used in shared conversations)
    if (!message.isUser && this.containsSimpleThinking(message.text))
      return 'simpleThinking';
    if (this.isToolCallMessage(message.text)) return 'toolCall';
    // Tool response visualizations take priority over generic tool calls/responses
    // Check both: structured toolResponse property (live) and text format (historical)
    if (!message.isUser && message.toolResponse) {
      const visualizationUrl = ToolProcessor.extractVisualizationUrl(
        message.toolResponse,
      );
      if (visualizationUrl !== undefined && visualizationUrl !== null) {
        return 'toolResponseVisualization';
      }
      // Non-visualization tool response - render as collapsible
      return 'toolResponse';
    }
    if (!message.isUser && this.isToolResponseVisualization(message.text)) {
      return 'toolResponseVisualization';
    }
    // Check for simple tool call AFTER visualization check, since both start with [TOOL:
    // This ensures [TOOL:visualization_tool] URLs are classified as visualizations, not tool calls
    if (!message.isUser && this.isSimpleToolCall(message.text))
      return 'simpleToolCall';
    if (this.isToolResponseMessage(message.text)) return 'toolResponse';
    if (this.isSummarizationStartMessage(message.text))
      return 'summarizationStart';
    if (this.isSummarizationResultMessage(message.text))
      return 'summarizationResult';
    // DISABLED: Superset iframe functionality temporarily disabled
    // if (!message.isUser && this.containsSupersetUrls(message.text)) return 'supersetChart';
    if (!message.isUser && this.containsThinkingBlocks(message.text))
      return 'thinkingBlocks';
    if (!message.isUser && this.containsThinkingTags(message.text))
      return 'thinkingTags';
    return 'regular';
  }

  static shouldCombineWithPrevious(
    message: { text: string; toolResponse?: any },
    allMessages: { text: string; toolResponse?: any }[],
    currentIndex: number,
  ): boolean {
    const prevMessage = allMessages[currentIndex - 1];
    if (!prevMessage) return false;

    // Handle structured tool response messages (live events from EventProcessor)
    // These have a toolResponse property and empty text
    if (message.toolResponse) {
      const toolData = message.toolResponse;
      // Don't combine visualization tools - they render as separate iframes
      if (ToolProcessor.VISUALIZATION_TOOLS.includes(toolData.tool)) {
        return false;
      }
      // Non-visualization tools should combine with their tool calls
      const matchingCallIndex = ToolProcessor.findMatchingToolCall(
        allMessages,
        currentIndex,
        toolData.tool,
      );
      return matchingCallIndex !== null;
    }

    // Skip tool-response messages that come after tool-call (XML format from historical data)
    // Combine non-visualization tools with their tool calls into a single collapsible component
    // Don't combine visualization tools - they render as separate iframes
    if (this.isToolResponseMessage(message.text)) {
      const toolData = ToolProcessor.parseToolResponse(message.text);
      if (toolData) {
        // Don't combine visualization tools
        if (ToolProcessor.VISUALIZATION_TOOLS.includes(toolData.tool)) {
          return false;
        }
        const matchingCallIndex = ToolProcessor.findMatchingToolCall(
          allMessages,
          currentIndex,
          toolData.tool,
        );
        return matchingCallIndex !== null;
      }
    }

    // Handle legacy [TOOL:...] format from historic conversations
    // Combine tool response with its tool call: "[TOOL:name] data" follows "[TOOL:name] Called with args"
    // BUT: Do NOT combine if it's a visualization tool (those should be rendered as iframes)
    if (message.text?.startsWith('[TOOL:')) {
      const toolMatch = message.text.match(/^\[TOOL:([^\]]+)\]/);
      if (toolMatch) {
        const toolName = toolMatch[1];

        // Don't combine if this is a visualization tool - they need their own rendering
        if (ToolProcessor.VISUALIZATION_TOOLS.includes(toolName)) {
          return false;
        }

        // Check if previous message is a tool call with the same tool
        if (
          prevMessage.text?.startsWith(`[TOOL:${toolName}] Called with args:`)
        ) {
          return true;
        }
      }
    }

    // Skip summarization-result messages that come after summarization-start
    // This combines them into a single collapsible component
    if (
      this.isSummarizationResultMessage(message.text) &&
      this.isSummarizationStartMessage(prevMessage.text)
    ) {
      return true;
    }

    return false;
  }
}

// ============== TEXT PROCESSING ==============

export class TextProcessor {
  static convertToValidJson(pythonLikeString: string): string {
    // Convert Python-like format with single quotes to valid JSON with double quotes
    // Handle edge cases like escaped quotes and quotes within strings
    return pythonLikeString
      .replace(/'/g, '"') // Convert all single quotes to double quotes
      .replace(/True/g, 'true') // Convert Python True to JSON true
      .replace(/False/g, 'false') // Convert Python False to JSON false
      .replace(/None/g, 'null'); // Convert Python None to JSON null
  }

  static processPlotUrls(
    messageText: string,
  ): { cleanedText: string; plotUrls: string[] } | null {
    // First clean up incomplete markdown image syntax and convert sandbox paths
    let cleanedText = messageText;

    // Convert sandbox: paths to backend URLs inline
    cleanedText = cleanedText.replace(
      /sandbox:\/plots\/plot_\d{8}_\d{6}_[a-f0-9]+\.png/g,
      (match) => convertSandboxPathToBackendUrl(match),
    );

    // Remove complete markdown image patterns like "![Daily Refunds Plot](URL)" and replace with just the URL
    const endpointRegex = ROUTE_SERVER_ENDPOINT_CLEAN.replace(
      /[.*+?^${}()|[\]\\]/g,
      '\\$&',
    );
    cleanedText = cleanedText.replace(
      new RegExp(
        `!\\[[^\\]]*\\]\\((https://${endpointRegex}/static/plots/[^)]+)\\)`,
        'g',
      ),
      '$1',
    );

    // Remove incomplete markdown patterns
    cleanedText = cleanedText.replace(/!\[[^\]]*\]\(\s*/g, '');
    cleanedText = cleanedText.replace(/\[[^\]]*\]\(\s*/g, '');

    // NOTE: Removed aggressive parentheses cleanup that was corrupting SQL queries and code
    // The regex /\s*\)\s*/g was removing ALL closing parentheses, including those in SQL, JSON, etc.

    // Extract plot URLs
    const plotUrlRegex = new RegExp(
      `(${endpointRegex}/static/plots/plot_\\d{8}_\\d{6}_[a-f0-9]+\\.png)`,
      'g',
    );
    const plotUrls: string[] = [];
    let match;

    while ((match = plotUrlRegex.exec(cleanedText)) !== null) {
      plotUrls.push(match[1]);
    }

    if (plotUrls.length > 0) {
      return { cleanedText, plotUrls };
    }

    return null;
  }

  // Simple plot URL processing for text cleanup
  static processPlotUrlsInText(text: string): string {
    return text.replace(
      /sandbox:\/plots\/plot_\d{8}_\d{6}_[a-f0-9]+\.png/g,
      (match) => convertSandboxPathToBackendUrl(match),
    );
  }

  // Process Plotly HTML URLs and convert them to iframes
  static processPlotlyHtmlUrls(text: string): string {
    // Match standalone HTML URLs (S3 URLs or local paths)
    const urlRegex = /(https?:\/\/[^\s]+\.html|\/plots\/[^\s]+\.html)/g;

    return text.replace(urlRegex, (url) => {
      // Convert the URL into an iframe tag
      return `\n\n<iframe src="${url}" width="100%" height="600" style="border:1px solid #ddd; border-radius:8px;" title="Plotly Visualization"></iframe>\n\n`;
    });
  }

  static processHtmlImages(text: string): {
    segments: Array<{
      type: 'text' | 'image';
      content: string;
      src?: string;
      alt?: string;
      filename?: string;
    }>;
    hasImages: boolean;
  } | null {
    // Check for both img and iframe tags (for Plotly visualizations)
    if (!text.includes('<img') && !text.includes('<iframe')) return null;

    const imgTagRegex = /<img[^>]*>/g;
    const segments: Array<{
      type: 'text' | 'image';
      content: string;
      src?: string;
      alt?: string;
      filename?: string;
    }> = [];
    let lastIndex = 0;
    let match;
    let hasImages = false;

    while ((match = imgTagRegex.exec(text)) !== null) {
      hasImages = true;

      // Add text before the img tag
      if (match.index > lastIndex) {
        const beforeText = text.substring(lastIndex, match.index);
        if (beforeText.trim()) {
          segments.push({ type: 'text', content: beforeText.trim() });
        }
      }

      // Extract src and alt from the matched img tag
      const imgTag = match[0];
      const srcMatch = imgTag.match(/src="([^"]*)"/);
      const altMatch = imgTag.match(/alt="([^"]*)"/);

      const src = srcMatch ? srcMatch[1] : '';
      const alt = altMatch ? altMatch[1] : 'Generated Chart';

      if (src) {
        const filename = src.split('/').pop() || 'image.png';
        segments.push({
          type: 'image',
          content: imgTag,
          src,
          alt,
          filename,
        });
      }

      lastIndex = imgTagRegex.lastIndex;
    }

    // Add any remaining text
    if (lastIndex < text.length) {
      const remainingText = text.substring(lastIndex);
      if (remainingText.trim()) {
        segments.push({ type: 'text', content: remainingText.trim() });
      }
    }

    return hasImages ? { segments, hasImages } : null;
  }

  static processMultimodalMessage(messageText: string): {
    segments: Array<{
      type: 'text' | 'image';
      content: string;
      src?: string;
      alt?: string;
      filename?: string;
    }>;
  } | null {
    const trimmed = messageText.trim();
    if (!trimmed.startsWith('[') || !trimmed.endsWith(']')) return null;

    try {
      // Convert Python-like single quotes to JSON double quotes
      const jsonString = this.convertToValidJson(trimmed);
      const parsed = JSON.parse(jsonString);
      if (!Array.isArray(parsed)) return null;

      const segments: Array<{
        type: 'text' | 'image';
        content: string;
        src?: string;
        alt?: string;
        filename?: string;
      }> = [];

      for (const item of parsed) {
        if (item.type === 'text' && item.text) {
          segments.push({
            type: 'text',
            content: item.text,
          });
        } else if (item.type === 'image_url' && item.image_url?.url) {
          const imageUrl = item.image_url.url;
          const name = item.image_url.name || 'image.png';
          const alt = name.split('.')[0] || 'Uploaded Image';

          segments.push({
            type: 'image',
            content: `<img src="${imageUrl}" alt="${alt}" />`,
            src: imageUrl,
            alt,
            filename: name,
          });
        }
      }

      return segments.length > 0 ? { segments } : null;
    } catch (e) {
      console.error('Error parsing multimodal message:', e);
      return null;
    }
  }

  static async downloadImage(
    imageUrl: string,
    filename: string,
  ): Promise<void> {
    try {
      const response = await fetch(imageUrl);
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (error) {
      console.error('Error downloading image:', error);
    }
  }
}

// ============== THINKING PROCESSING ==============

export class ThinkingProcessor {
  static processThinkingTags(messageText: string): {
    segments: Array<{ type: 'text' | 'thinking'; content: string }>;
    hasThinking: boolean;
  } {
    const segments: Array<{ type: 'text' | 'thinking'; content: string }> = [];
    const regex = /<thinking>([\s\S]*?)<\/thinking>/g;
    let lastIndex = 0;
    let match;
    let hasThinking = false;

    while ((match = regex.exec(messageText)) !== null) {
      hasThinking = true;

      // Add text before the thinking tag
      if (match.index > lastIndex) {
        const beforeText = messageText.substring(lastIndex, match.index);
        if (beforeText.trim()) {
          segments.push({ type: 'text', content: beforeText.trim() });
        }
      }

      // Add the thinking content
      const thinkingContent = match[1].trim();
      if (thinkingContent) {
        segments.push({ type: 'thinking', content: thinkingContent });
      }

      lastIndex = regex.lastIndex;
    }

    // Add any remaining text after the last thinking tag
    if (lastIndex < messageText.length) {
      const remainingText = messageText.substring(lastIndex);
      if (remainingText.trim()) {
        segments.push({ type: 'text', content: remainingText.trim() });
      }
    }

    // If no thinking tags found, return the original text
    if (!hasThinking) {
      segments.push({ type: 'text', content: messageText });
    }

    return { segments, hasThinking };
  }

  static processThinkingBlocks(messageText: string): {
    content: string | null;
    hasThinking: boolean;
  } {
    const thinkingMatch = messageText.match(
      /\[THINKING_BLOCK\]([\s\S]*?)\[\/THINKING_BLOCK\]/,
    );
    if (thinkingMatch) {
      return {
        content: thinkingMatch[1].trim(),
        hasThinking: true,
      };
    }
    return { content: null, hasThinking: false };
  }

  static renderThinkingBlock(content: string): React.ReactNode {
    return React.createElement(
      'div',
      {
        className:
          'px-5 py-4 rounded-2xl bg-gradient-to-br from-yellow-50 to-yellow-100 dark:from-yellow-900/20 dark:to-yellow-800/20 text-yellow-900 dark:text-yellow-100 shadow-lg border border-yellow-200/50 dark:border-yellow-700/50 backdrop-blur-sm',
      },
      [
        React.createElement(
          'div',
          {
            key: 'header',
            className: 'flex items-center gap-2 mb-3',
          },
          [
            React.createElement(
              'span',
              { key: 'icon', className: 'text-lg' },
              '🤔',
            ),
            React.createElement(
              'span',
              { key: 'title', className: 'font-semibold text-sm' },
              'Assistant is thinking...',
            ),
          ],
        ),
        React.createElement(
          'div',
          {
            key: 'content',
            className:
              'text-sm whitespace-pre-wrap font-mono bg-yellow-100/50 dark:bg-yellow-800/30 p-3 rounded-lg',
          },
          content,
        ),
      ],
    );
  }

  static renderThinkingMessage(message: { text: string }): React.ReactNode {
    return React.createElement(
      'div',
      {
        className:
          'px-5 py-4 rounded-2xl bg-gradient-to-br from-yellow-50 to-yellow-100 dark:from-yellow-900/20 dark:to-yellow-800/20 text-yellow-900 dark:text-yellow-100 shadow-lg border border-yellow-200/50 dark:border-yellow-700/50 backdrop-blur-sm',
      },
      [
        React.createElement(
          'div',
          {
            key: 'header',
            className: 'flex items-center gap-2 mb-3',
          },
          [
            React.createElement(
              'span',
              { key: 'icon', className: 'text-lg' },
              '🤔',
            ),
            React.createElement(
              'span',
              { key: 'title', className: 'font-semibold text-sm' },
              'Assistant is thinking...',
            ),
          ],
        ),
        React.createElement(
          'div',
          {
            key: 'content',
            className: 'text-sm whitespace-pre-wrap',
          },
          message.text,
        ),
      ],
    );
  }
}
