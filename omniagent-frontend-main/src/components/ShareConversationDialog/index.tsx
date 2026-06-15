import { useState, useEffect } from 'react';
import { IoClose, IoTrash, IoShareSocialOutline } from 'react-icons/io5';

interface ShareConversationDialogProps {
  isOpen: boolean;
  onClose: () => void;
  sessionId: string;
  conversationTitle?: string;
  onShare: (shareData: {
    conversation_title?: string;
    expires_in_hours: number;
    share_description?: string;
  }) => Promise<{
    share_url: string;
    share_token: string;
    expires_at: string;
  }>;
  onDeleteShare?: (shareToken: string) => Promise<void>;
  onGetExistingShare?: () => Promise<{
    share_url: string;
    share_token: string;
    expires_at: string;
    conversation_title?: string;
    share_description?: string;
  } | null>;
}

export default function ShareConversationDialog({
  isOpen,
  onClose,
  sessionId,
  conversationTitle: defaultTitle,
  onShare,
  onDeleteShare,
  onGetExistingShare
}: ShareConversationDialogProps) {
  const [conversationTitle, setConversationTitle] = useState(defaultTitle || '');
  const [shareDescription, setShareDescription] = useState('');
  const [expiresInHours, setExpiresInHours] = useState(0); // Never expire
  const [isLoading, setIsLoading] = useState(false);
  const [isCheckingExisting, setIsCheckingExisting] = useState(false);
  const [shareResult, setShareResult] = useState<{
    share_url: string;
    share_token: string;
    expires_at: string;
  } | null>(null);
  const [copied, setCopied] = useState(false);

  // Check for existing share link when dialog opens
  useEffect(() => {
    if (isOpen && !shareResult) {
      checkForExistingShare();
    }
  }, [isOpen]);

  const checkForExistingShare = async () => {
    if (onGetExistingShare) {
      setIsCheckingExisting(true);
      try {
        const existingShare = await onGetExistingShare();
        if (existingShare) {
          console.log('Found existing share link, loading it');
          setShareResult(existingShare);
          // Populate form fields with existing data if available
          if (existingShare.conversation_title) {
            setConversationTitle(existingShare.conversation_title);
          }
          if (existingShare.share_description) {
            setShareDescription(existingShare.share_description);
          }

          // Auto-copy the existing link to clipboard
          const fullUrl = `${window.location.origin}${existingShare.share_url}`;
          try {
            await navigator.clipboard.writeText(fullUrl);
            setCopied(true);
            setTimeout(() => setCopied(false), 3000);
          } catch (copyError) {
            console.warn('Could not auto-copy link:', copyError);
          }
        }
      } catch (error) {
        console.warn('Could not check for existing share link:', error);
      } finally {
        setIsCheckingExisting(false);
      }
    }
  };

  const createShareLinkAndCopy = async () => {
    setIsLoading(true);
    try {
      const result = await onShare({
        conversation_title: conversationTitle.trim() || undefined,
        expires_in_hours: expiresInHours,
        share_description: shareDescription.trim() || undefined
      });
      setShareResult(result);

      // Auto-copy the link
      const fullUrl = `${window.location.origin}${result.share_url}`;
      await navigator.clipboard.writeText(fullUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 3000);
    } catch (error) {
      console.error('Failed to share conversation:', error);
      // You might want to show an error toast here
    } finally {
      setIsLoading(false);
    }
  };

  const handleCopyUrl = async () => {
    if (!shareResult) return;

    const fullUrl = `${window.location.origin}${shareResult.share_url}`;

    try {
      await navigator.clipboard.writeText(fullUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (error) {
      console.error('Failed to copy URL:', error);
    }
  };

  const handleDeleteShare = async () => {
    if (!shareResult || !onDeleteShare) return;

    setIsLoading(true);
    try {
      await onDeleteShare(shareResult.share_token);
      handleClose();
    } catch (error) {
      console.error('Failed to delete share link:', error);
    } finally {
      setIsLoading(false);
    }
  };

  const handleUpdateShare = async () => {
    setIsLoading(true);
    try {
      // Delete the old share link first if it exists
      if (shareResult && onDeleteShare) {
        try {
          await onDeleteShare(shareResult.share_token);
        } catch (error) {
          console.warn('Failed to delete old share link, continuing with new creation:', error);
        }
      }

      // Create a new share link with updated settings
      const result = await onShare({
        conversation_title: conversationTitle.trim() || undefined,
        expires_in_hours: expiresInHours,
        share_description: shareDescription.trim() || undefined
      });
      setShareResult(result);
    } catch (error) {
      console.error('Failed to update share:', error);
    } finally {
      setIsLoading(false);
    }
  };

  const handleClose = () => {
    setShareResult(null);
    setConversationTitle(defaultTitle || '');
    setShareDescription('');
    setExpiresInHours(0);
    setCopied(false);
    setIsCheckingExisting(false);
    onClose();
  };

  const expirationOptions = [
    { value: 1, label: '1 hour' },
    { value: 24, label: '1 day' },
    { value: 168, label: '1 week' },
    { value: 720, label: '1 month' },
    { value: 0, label: 'Never expire' }
  ];

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 z-50 flex items-center justify-center p-4">
      <div className="bg-white dark:bg-gray-800 rounded-xl shadow-2xl w-full max-w-md max-h-[90vh] overflow-y-auto">
        {/* Header */}
        <div className="flex items-center justify-between px-6 pt-6 pb-4">
          <div className="flex items-center gap-3">
            {shareResult && (
              <div className="w-10 h-10 bg-blue-600 rounded-lg flex items-center justify-center">
                <IoShareSocialOutline className="w-5 h-5 text-white" />
              </div>
            )}
            <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
              {shareResult ? 'Share Conversation' : 'Share Chat'}
            </h2>
          </div>
          <button
            onClick={handleClose}
            className="text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-300 p-1 rounded-md hover:bg-gray-100 dark:hover:bg-gray-700 transition-colors"
          >
            <IoClose size={20} />
          </button>
        </div>

        <div className="px-6 pb-8">
          {isCheckingExisting ? (
            // Loading state while checking for existing share
            <div className="flex flex-col items-center justify-center py-12">
              <div className="animate-spin rounded-full h-10 w-10 border-3 border-blue-600 border-t-transparent mb-4" />
              <p className="text-sm text-gray-600 dark:text-gray-400">Checking for existing share link...</p>
            </div>
          ) : !shareResult ? (
            // UI for creating new share link (Image 1)
            <>
              {/* Form fields */}
              <div className="space-y-4 mb-6">
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                    Conversation Title (Optional)
                  </label>
                  <input
                    type="text"
                    value={conversationTitle}
                    onChange={(e) => setConversationTitle(e.target.value)}
                    placeholder="Enter a custom title..."
                    className="w-full px-4 py-2.5 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500 text-sm focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                    Description (Optional)
                  </label>
                  <textarea
                    value={shareDescription}
                    onChange={(e) => setShareDescription(e.target.value)}
                    placeholder="Add a description for this shared conversation..."
                    rows={3}
                    className="w-full px-4 py-2.5 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500 text-sm focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors resize-none"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                    Expiration
                  </label>
                  <select
                    value={expiresInHours}
                    onChange={(e) => setExpiresInHours(Number(e.target.value))}
                    className="w-full px-4 py-2.5 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 text-sm focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors"
                  >
                    {expirationOptions.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* Action buttons */}
              <div className="flex gap-3">
                <button
                  onClick={handleClose}
                  disabled={isLoading}
                  className="flex-1 px-4 py-3 text-sm rounded-lg font-medium transition-all bg-gray-200 dark:bg-gray-700 text-gray-700 dark:text-gray-300 hover:bg-gray-300 dark:hover:bg-gray-600 disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  Cancel
                </button>
                <button
                  onClick={createShareLinkAndCopy}
                  disabled={isLoading}
                  className="flex-1 px-4 py-3 text-sm rounded-lg font-medium transition-all bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
                >
                  {isLoading ? (
                    <>
                      <div className="animate-spin rounded-full h-4 w-4 border-2 border-white border-t-transparent" />
                      Creating...
                    </>
                  ) : (
                    <>
                      <IoShareSocialOutline size={18} />
                      Create Share Link
                    </>
                  )}
                </button>
              </div>
            </>
          ) : (
            // UI for existing share link (Image 2 - Simplified view)
            <>
              {/* Info text for existing link */}
              <p className="text-sm text-gray-600 dark:text-gray-400 mb-4">
                This conversation has an active share link. Copy the link to share it with others, or delete it to revoke access.
              </p>

              {/* Auto-copy success message */}
              {copied && (
                <div className="mb-4 p-3 bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 rounded-lg flex items-center gap-2">
                  <span className="text-green-600 dark:text-green-400">✓</span>
                  <p className="text-sm text-green-800 dark:text-green-200 font-medium">
                    Link copied to clipboard!
                  </p>
                </div>
              )}

              {/* Share URL display */}
              <div className="mb-6">
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                  Share URL
                </label>
                <div className="px-4 py-3 bg-gray-50 dark:bg-gray-700/50 border border-gray-300 dark:border-gray-600 rounded-lg">
                  <p className="text-sm text-gray-700 dark:text-gray-300 break-all">
                    {window.location.origin}{shareResult.share_url}
                  </p>
                </div>
              </div>

              {/* Expiration info */}
              {expiresInHours > 0 && (
                <p className="text-sm text-gray-500 dark:text-gray-400 mb-6">
                  Link expires on {new Date(shareResult.expires_at).toLocaleString()}
                </p>
              )}

              {/* Action buttons */}
              <div className="flex gap-3">
                <button
                  onClick={handleDeleteShare}
                  disabled={isLoading || !onDeleteShare}
                  className="flex-1 flex items-center justify-center gap-2 px-4 py-3 text-sm border-2 border-red-500 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/30 disabled:opacity-50 disabled:cursor-not-allowed rounded-lg transition-colors font-medium"
                >
                  <IoTrash size={18} />
                  Delete Link
                </button>
                <button
                  onClick={handleCopyUrl}
                  disabled={isLoading}
                  className="flex-1 px-4 py-3 text-sm rounded-lg font-medium transition-all bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
                >
                  {copied ? (
                    <>
                      <span>✓</span>
                      Copied!
                    </>
                  ) : (
                    <>
                      <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
                      </svg>
                      Copy Link
                    </>
                  )}
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
