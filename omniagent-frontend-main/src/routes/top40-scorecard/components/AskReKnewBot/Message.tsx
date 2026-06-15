import React from 'react';
import ReactMarkdown from 'react-markdown';

interface MessageProps {
  text: string;
  isUser: boolean;
  timestamp: Date;
}

const Message: React.FC<MessageProps> = ({ text, isUser, timestamp }) => {
  const formatTime = (date: Date) => {
    return date.toLocaleTimeString('en-US', {
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  return (
    <div
      className={`flex flex-col mb-4 ${isUser ? 'items-end' : 'items-start'}`}
    >
      <div
        className={`max-w-[80%] px-4 py-3 rounded-2xl break-words ${
          isUser
            ? 'bg-blue-50 dark:bg-blue-900/30 text-gray-900 dark:text-gray-100 border border-blue-100 dark:border-blue-800/50 rounded-br-none ml-auto'
            : 'bg-gray-50 dark:bg-gray-800 text-gray-900 dark:text-gray-100 border border-gray-100 dark:border-gray-700 rounded-bl-none mr-auto'
        }`}
      >
        {isUser ? (
          <p className="whitespace-pre-wrap">{text}</p>
        ) : (
          <div className="prose prose-sm dark:prose-invert max-w-none">
            <ReactMarkdown
              components={{
                p: ({ children }) => (
                  <p className="mb-2 last:mb-0">{children}</p>
                ),
                ul: ({ children }) => (
                  <ul className="list-disc list-inside mb-2 last:mb-0">
                    {children}
                  </ul>
                ),
                ol: ({ children }) => (
                  <ol className="list-decimal list-inside mb-2 last:mb-0">
                    {children}
                  </ol>
                ),
                code: ({ children, ...props }) => {
                  const isInline = !props.className;
                  return isInline ? (
                    <code className="bg-gray-100 dark:bg-gray-700 px-1.5 py-0.5 rounded text-sm font-mono border border-gray-200 dark:border-gray-600">
                      {children}
                    </code>
                  ) : (
                    <code className="block bg-gray-100 dark:bg-gray-700 p-3 rounded-lg text-sm overflow-x-auto font-mono border border-gray-200 dark:border-gray-600">
                      {children}
                    </code>
                  );
                },
                strong: ({ children }) => (
                  <strong className="font-semibold">{children}</strong>
                ),
              }}
            >
              {text}
            </ReactMarkdown>
          </div>
        )}
      </div>
      <span
        className={`text-xs text-gray-500 dark:text-gray-400 mt-1 ${
          isUser ? 'mr-2' : 'ml-2'
        }`}
      >
        {formatTime(timestamp)}
      </span>
    </div>
  );
};

export default Message;
