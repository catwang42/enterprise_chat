"use client";

import { useState } from 'react';
import { IoClose, IoInformationCircle, IoCheckmarkCircle, IoWarning, IoCloseCircle } from 'react-icons/io5';
import { Message } from '@src/types/chat';

interface SystemNotificationProps {
  message: Message;
  onDismiss?: (message: Message) => void;
}

export default function SystemNotification({ message, onDismiss }: SystemNotificationProps) {
  const [isDismissed, setIsDismissed] = useState(false);

  if (isDismissed || !message.isNotification) {
    return null;
  }

  const handleDismiss = () => {
    setIsDismissed(true);
    onDismiss?.(message);
  };

  // Get notification styling based on type
  const getNotificationStyles = (type: string) => {
    switch (type) {
      case 'success':
        return {
          container: 'bg-green-50 border-green-200 dark:bg-green-900/20 dark:border-green-800',
          text: 'text-green-800 dark:text-green-200',
          icon: <IoCheckmarkCircle className="w-5 h-5 text-green-600 dark:text-green-400" />,
          closeButton: 'text-green-600 hover:text-green-800 dark:text-green-400 dark:hover:text-green-200'
        };
      case 'warning':
        return {
          container: 'bg-yellow-50 border-yellow-200 dark:bg-yellow-900/20 dark:border-yellow-800',
          text: 'text-yellow-800 dark:text-yellow-200',
          icon: <IoWarning className="w-5 h-5 text-yellow-600 dark:text-yellow-400" />,
          closeButton: 'text-yellow-600 hover:text-yellow-800 dark:text-yellow-400 dark:hover:text-yellow-200'
        };
      case 'error':
        return {
          container: 'bg-red-50 border-red-200 dark:bg-red-900/20 dark:border-red-800',
          text: 'text-red-800 dark:text-red-200',
          icon: <IoCloseCircle className="w-5 h-5 text-red-600 dark:text-red-400" />,
          closeButton: 'text-red-600 hover:text-red-800 dark:text-red-400 dark:hover:text-red-200'
        };
      case 'info':
      default:
        return {
          container: 'bg-blue-50 border-blue-200 dark:bg-blue-900/20 dark:border-blue-800',
          text: 'text-blue-800 dark:text-blue-200',
          icon: <IoInformationCircle className="w-5 h-5 text-blue-600 dark:text-blue-400" />,
          closeButton: 'text-blue-600 hover:text-blue-800 dark:text-blue-400 dark:hover:text-blue-200'
        };
    }
  };

  const styles = getNotificationStyles(message.notificationType || 'info');

  return (
    <div className={`flex items-start gap-3 p-4 mb-4 border-l-4 rounded-r-lg ${styles.container} animate-in slide-in-from-left-5 duration-300`}>
      {/* Icon */}
      <div className="flex-shrink-0 mt-0.5">
        {styles.icon}
      </div>

      {/* Content */}
      <div className={`flex-1 text-sm ${styles.text}`}>
        <div
          className="prose prose-sm max-w-none dark:prose-invert"
          dangerouslySetInnerHTML={{ __html: message.text }}
        />
      </div>

      {/* Dismiss button */}
      {message.dismissible && (
        <button
          onClick={handleDismiss}
          className={`flex-shrink-0 p-1 rounded-full hover:bg-black/5 dark:hover:bg-white/5 transition-colors ${styles.closeButton}`}
          aria-label="Dismiss notification"
        >
          <IoClose className="w-4 h-4" />
        </button>
      )}
    </div>
  );
}
