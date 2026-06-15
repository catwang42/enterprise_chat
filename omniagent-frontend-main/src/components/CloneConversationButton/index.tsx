import { useState } from 'react';
import { Button, Alert } from '@duxton-web/ui';
import { DocumentDuplicateIcon } from '@heroicons/react/24/outline';
import { IoClose } from 'react-icons/io5';
import { useCloneConversation } from '@hooks/useCloneConversation';

interface CloneConversationButtonProps {
  shareToken: string;
  appName: string | null;
}

export default function CloneConversationButton({
  shareToken,
  appName,
}: CloneConversationButtonProps) {
  const { isCloning, error, cloneConversation, clearError } =
    useCloneConversation();
  const [isDialogOpen, setIsDialogOpen] = useState(false);
  const [conversationTitle, setConversationTitle] = useState('');
  const [titleError, setTitleError] = useState('');

  const handleOpenDialog = () => {
    setIsDialogOpen(true);
    setConversationTitle('');
    setTitleError('');
    clearError();
  };

  const handleCloseDialog = () => {
    setIsDialogOpen(false);
    setConversationTitle('');
    setTitleError('');
  };

  const handleTitleChange = (value: string) => {
    setConversationTitle(value);
    if (value.length > 50) {
      setTitleError('Title must be 50 characters or less');
    } else {
      setTitleError('');
    }
  };

  const handleClone = () => {
    if (conversationTitle.length > 50) {
      setTitleError('Title must be 50 characters or less');
      return;
    }

    const title = conversationTitle.trim() === '' ? null : conversationTitle;
    cloneConversation(shareToken, appName, title);
    handleCloseDialog();
  };

  return (
    <>
      <div className="space-y-3">
        <Button
          icon={<DocumentDuplicateIcon className="w-4 h-4" />}
          onClick={handleOpenDialog}
          loading={isCloning}
          disabled={isCloning}
        >
          Clone Chat
        </Button>

        {error && (
          <Alert
            type="error"
            message="Clone Failed"
            description={error}
            showIcon
            closable
            onClose={clearError}
          />
        )}
      </div>

      {/* Naming Dialog */}
      {isDialogOpen && (
        <div className="fixed inset-0 bg-black bg-opacity-50 z-[9999] flex items-center justify-center">
          <div className="bg-white dark:bg-gray-800 rounded-lg max-w-md w-[90vw] flex flex-col">
            <div className="flex justify-between items-center p-6 border-b border-gray-200 dark:border-gray-700">
              <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
                Clone Conversation
              </h3>
              <button
                onClick={handleCloseDialog}
                className="p-2 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-full text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-300 transition-colors"
                disabled={isCloning}
              >
                <IoClose size={20} />
              </button>
            </div>

            <div className="p-6 space-y-4">
              <div>
                <label
                  htmlFor="conversation-title"
                  className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2"
                >
                  Name your cloned conversation (optional)
                </label>
                <input
                  id="conversation-title"
                  type="text"
                  value={conversationTitle}
                  onChange={(e) => handleTitleChange(e.target.value)}
                  placeholder="Leave empty to use the original title"
                  className={`w-full px-4 py-2 border rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500 focus:outline-none focus:ring-2 transition-colors ${
                    titleError
                      ? 'border-red-500 dark:border-red-500 focus:ring-red-500'
                      : 'border-gray-300 dark:border-gray-600 focus:ring-blue-500'
                  }`}
                  maxLength={50}
                  disabled={isCloning}
                />
                <div className="flex justify-between items-center mt-1">
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    {conversationTitle.length}/50 characters
                  </p>
                  {titleError && (
                    <p className="text-xs text-red-600 dark:text-red-400">
                      {titleError}
                    </p>
                  )}
                </div>
              </div>
            </div>

            <div className="flex justify-end gap-3 p-6 border-t border-gray-200 dark:border-gray-700">
              <button
                onClick={handleCloseDialog}
                className="px-4 py-2 bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-300 rounded-lg hover:bg-gray-200 dark:hover:bg-gray-600 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                disabled={isCloning}
              >
                Cancel
              </button>
              <button
                onClick={handleClone}
                disabled={isCloning || !!titleError}
                className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2 transition-colors"
              >
                <DocumentDuplicateIcon className="w-4 h-4" />
                {isCloning ? 'Cloning...' : 'Clone'}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
