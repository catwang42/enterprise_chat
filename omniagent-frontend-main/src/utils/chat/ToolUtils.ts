/* eslint-disable class-methods-use-this, no-continue */
import { MessageTypeDetector } from '@src/processors/MessageProcessor';

/**
 * Utility class for processing tool calls and tool responses
 *
 * Visualization Contract:
 * All visualizations must be delivered through structured tool responses with one of these tools:
 * - plotly_visualization: For Plotly-based interactive visualizations
 * - python_visualization: For Python matplotlib/seaborn visualizations
 * - image_generation: For AI-generated images
 * - create_plot, plot_data, generate_chart, create_visualization: Legacy visualization tools
 *
 * See MessageProcessor.ts for complete documentation.
 */
export class ToolProcessor {
  // List of tools that return visualizations (must use tool response format)
  static readonly VISUALIZATION_TOOLS = [
    'plotly_visualization', // Plotly-based interactive visualizations
    'python_visualization', // Python matplotlib/seaborn visualizations
  ];

  static parseToolCall(
    messageText: string,
  ): { tool: string; args: any; status?: string } | null {
    try {
      const toolCallMatch = messageText.match(/<tool-call>(.+?)<\/tool-call>/);
      if (toolCallMatch) {
        return JSON.parse(toolCallMatch[1]);
      }
    } catch (e) {
      console.error('Error parsing tool call:', e);
    }
    return null;
  }

  static parseToolResponse(messageText: string): {
    tool: string;
    result: any;
    status?: string;
    isVisualization?: boolean;
    visualizationUrl?: string;
  } | null {
    try {
      const toolResponseMatch = messageText.match(
        /<tool-response>(.+?)<\/tool-response>/,
      );
      if (toolResponseMatch) {
        const parsed = JSON.parse(toolResponseMatch[1]);

        // Enhance with visualization detection
        const isVisualization = this.isVisualizationTool(parsed.tool);
        let visualizationUrl: string | undefined;

        if (isVisualization) {
          visualizationUrl = this.extractVisualizationUrl(parsed);
        }

        return {
          ...parsed,
          isVisualization,
          visualizationUrl,
        };
      }
    } catch (e) {
      console.error('Error parsing tool response:', e);
    }
    return null;
  }

  /**
   * Check if a tool is a visualization tool
   */
  private static isVisualizationTool(toolName: string): boolean {
    return this.VISUALIZATION_TOOLS.includes(toolName);
  }

  /**
   * Extract visualization URL from tool response result
   * Supports various result formats:
   * - { url: "..." }
   * - { html_url: "..." }
   * - { plot_url: "..." }
   * - { image_url: "..." }
   * - Plain string URL
   *
   * IMPORTANT: Only extracts URLs for actual visualization tools
   */
  static extractVisualizationUrl(toolData: {
    tool: string;
    result: any;
  }): string | undefined {
    // Only process if this is a recognized visualization tool
    if (!this.VISUALIZATION_TOOLS.includes(toolData.tool)) {
      return undefined;
    }

    if (!toolData.result) return undefined;

    const { result } = toolData;

    // If result is a string, treat it as URL directly
    if (typeof result === 'string') {
      if (this.isValidVisualizationUrl(result)) {
        return result;
      }
      return undefined;
    }

    // If result is an object, look for known visualization URL fields
    if (typeof result === 'object' && result !== null) {
      // Try common field names
      const urlFields = [
        'url',
        'html_url',
        'plot_url',
        'image_url',
        'visualization_url',
        'href',
      ];

      const foundUrl = urlFields.find(
        (field) => result[field] && this.isValidVisualizationUrl(result[field]),
      );
      if (foundUrl) {
        return result[foundUrl];
      }

      // If result is a JSON string, try parsing it
      if (typeof result === 'string') {
        try {
          const parsed = JSON.parse(result);
          return this.extractVisualizationUrl({
            tool: toolData.tool,
            result: parsed,
          });
        } catch {
          // Not a JSON string, continue
        }
      }
    }

    return undefined;
  }

  /**
   * Validate if a URL is a valid visualization URL
   * Checks for patterns like /api/plots/...html, /plots/...html, or S3 URLs
   */
  static isValidVisualizationUrl(url: string): boolean {
    if (!url || typeof url !== 'string') return false;

    // Check for common visualization URL patterns
    return (
      /\/api\/plots\/.*\.(html|png|jpg|jpeg|gif|webp|svg)/i.test(url) || // /api/plots/...{html|image}
      /\/plots\/.*\.(html|png|jpg|jpeg|gif|webp|svg)/i.test(url) || // /plots/...{html|image}
      /https?:\/\/.*\.(html|png|jpg|jpeg|gif|webp|svg)/i.test(url) // Any HTTP(S) URL with image/html extension
    );
  }

  /**
   * Search backward from a tool response to find its matching tool call
   * @param messages Array of all messages
   * @param responseIndex Index of the tool response message
   * @param toolName Name of the tool to match
   * @param maxDistance Maximum number of messages to search (default: 5)
   * @returns Index of matching tool call, or null if not found
   */
  static findMatchingToolCall(
    messages: { text: string }[],
    responseIndex: number,
    toolName: string,
    maxDistance: number = 5,
  ): number | null {
    const searchLimit = Math.max(0, responseIndex - maxDistance);

    for (let i = responseIndex - 1; i >= searchLimit; i -= 1) {
      const candidateMessage = messages[i];

      // Stop at another tool response (responses pair with most recent call)
      if (MessageTypeDetector.isToolResponseMessage(candidateMessage.text)) {
        break;
      }

      // Skip non-tool-call messages
      if (!MessageTypeDetector.isToolCallMessage(candidateMessage.text)) {
        continue;
      }

      // Found a tool call - check if it matches
      const toolData = this.parseToolCall(candidateMessage.text);
      if (toolData && toolData.tool === toolName) {
        return i;
      }

      // Tool call found but doesn't match - stop searching
      break;
    }

    return null;
  }

  /**
   * Search forward from a tool call to find its matching tool response
   * @param messages Array of all messages
   * @param callIndex Index of the tool call message
   * @param toolName Name of the tool to match
   * @param maxDistance Maximum number of messages to search (default: 5)
   * @returns Parsed tool response data and index, or null if not found
   */
  static findMatchingToolResponse(
    messages: { text: string; toolResponse?: any }[],
    callIndex: number,
    toolName: string,
    maxDistance: number = 5,
  ): { data: any; index: number } | null {
    const searchLimit = Math.min(messages.length, callIndex + maxDistance + 1);

    for (let i = callIndex + 1; i < searchLimit; i += 1) {
      const candidateMessage = messages[i];

      // Check for structured tool response (new format with toolResponse property)
      if (
        candidateMessage.toolResponse &&
        candidateMessage.toolResponse.tool === toolName
      ) {
        return { data: candidateMessage.toolResponse, index: i };
      }

      // Check for legacy XML-wrapped tool response (old format)
      if (MessageTypeDetector.isToolResponseMessage(candidateMessage.text)) {
        const toolData = this.parseToolResponse(candidateMessage.text);
        if (toolData && toolData.tool === toolName) {
          return { data: toolData, index: i };
        }

        // Tool response found but doesn't match - stop searching
        break;
      }
    }

    return null;
  }
}
