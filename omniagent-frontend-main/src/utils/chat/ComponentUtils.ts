/* eslint-disable max-classes-per-file */
// ============== UI-SPECIFIC UTILITIES ==============
// These are pure CSS/styling utilities but specific to chat components

// ============== MESSAGE STYLING UTILITIES ==============

export class MessageStyler {
  // Generate message container classes based on user type
  static getMessageContainerClass(isUser: boolean): string {
    const baseClasses = 'px-5 py-4 rounded-2xl shadow-lg border backdrop-blur-sm transition-all duration-200';

    if (isUser) {
      return `${baseClasses} bg-gradient-to-br from-[#00B14F] to-green-700 text-white border-green-400/30 shadow-[#00B14F]/25 ml-auto max-w-[85%]`;
    }
      return `${baseClasses} bg-gradient-to-br from-white to-gray-50 dark:from-gray-800 dark:to-gray-900 text-gray-900 dark:text-gray-100 border-gray-200/50 dark:border-gray-700/50`;

  }

  // Standard assistant message container
  static getAssistantMessageClass(): string {
    return 'px-5 py-4 rounded-2xl bg-gradient-to-br from-white to-gray-50 dark:from-gray-800 dark:to-gray-900 text-gray-900 dark:text-gray-100 shadow-lg border border-gray-200/50 dark:border-gray-700/50 backdrop-blur-sm';
  }

  // Content area classes
  static getContentClass(isUser: boolean = false): string {
    return isUser ? 'text-sm leading-relaxed' : 'text-sm leading-relaxed';
  }

  // Thinking block classes
  static getThinkingBlockClass(): string {
    return 'my-4 p-4 bg-yellow-50 dark:bg-yellow-900/20 border-l-4 border-yellow-400 rounded-r-lg';
  }

  static getThinkingHeaderClass(): string {
    return 'text-xs font-semibold text-yellow-700 dark:text-yellow-300 mb-2 flex items-center gap-2';
  }

  static getThinkingContentClass(): string {
    return 'text-sm text-yellow-800 dark:text-yellow-200 whitespace-pre-wrap font-mono';
  }
}

// ============== VOTE UTILITIES ==============

export class VoteHandler {
  static getVoteButtonClass(isUpvoted: boolean, isDownvoted: boolean): string {
    const baseClass = 'p-1 rounded-full transition-colors';

    if (isUpvoted || isDownvoted) {
      return `${baseClass} text-[#00B14F]`;
    }
      return `${baseClass} text-gray-400 hover:text-gray-600`;

  }

  static createVoteId(threadId: string, messageIndex: number): string {
    return `${threadId}-${messageIndex}`;
  }

  static isUpvoted(votes: Record<string, any>, voteId: string): boolean {
    return votes[voteId]?.upvoted || false;
  }

  static isDownvoted(votes: Record<string, any>, voteId: string): boolean {
    return votes[voteId]?.downvoted || false;
  }
}
