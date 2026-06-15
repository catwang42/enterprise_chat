import React, { useState, useEffect } from 'react';

interface BotIconProps {
  onClick: () => void;
}

const BotIcon: React.FC<BotIconProps> = ({ onClick }) => {
  const [showNotification, setShowNotification] = useState(false);

  useEffect(() => {
    // Check if notification has been dismissed in this session
    const dismissed = sessionStorage.getItem('re-knew-notification-dismissed');
    if (!dismissed) {
      // Show notification after a short delay
      const timer = setTimeout(() => {
        setShowNotification(true);
      }, 1000);

      // Auto-hide after 8 seconds
      const hideTimer = setTimeout(() => {
        setShowNotification(false);
      }, 9000);

      return () => {
        clearTimeout(timer);
        clearTimeout(hideTimer);
      };
    }
    return undefined;
  }, []);

  const handleClick = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    onClick();
  };

  const handleDismissNotification = (e: React.MouseEvent) => {
    e.stopPropagation();
    setShowNotification(false);
    sessionStorage.setItem('re-knew-notification-dismissed', 'true');
  };

  return (
    <>
      {/* Notification Bubble */}
      {showNotification && (
        <div
          style={{
            position: 'fixed',
            bottom: '100px',
            right: '32px',
            zIndex: 9999,
          }}
          className="animate-in fade-in slide-in-from-bottom-2 duration-300"
        >
          <div className="relative">
            {/* Speech bubble */}
            <div className="bg-blue-500 text-white px-4 py-3 rounded-2xl shadow-lg max-w-[240px] relative">
              <button
                onClick={handleDismissNotification}
                className="absolute -top-1 -right-1 w-5 h-5 bg-white text-blue-500 rounded-full flex items-center justify-center text-xs font-bold hover:bg-gray-100 transition-colors"
                aria-label="Dismiss"
              >
                ×
              </button>
              <p className="text-sm font-medium">
                Have a question? Ask Re-knew!
              </p>
            </div>
            {/* Arrow pointing down to bot */}
            <div
              className="absolute -bottom-2 right-4 w-4 h-4 bg-blue-500 transform rotate-45"
              style={{ clipPath: 'polygon(0 0, 100% 0, 0 100%)' }}
            />
          </div>
        </div>
      )}

      {/* Bot Icon Button */}
      <button
        onClick={handleClick}
        style={{
          position: 'fixed',
          bottom: '32px',
          right: '32px',
          zIndex: 9999,
        }}
        className="w-14 h-14 rounded-full
                   bg-white dark:bg-gray-800
                   shadow-2xl hover:shadow-[0_20px_50px_rgba(0,0,0,0.3)]
                   border-2 border-gray-300 dark:border-gray-600
                   hover:scale-110 transition-all duration-200
                   cursor-pointer flex items-center justify-center p-1"
        aria-label="Open Re-knew chat assistant"
        title="Chat with Re-knew"
      >
        <img
          src="/images/ask-re-knew_bot_icon.png"
          alt="Re-knew bot"
          className="w-full h-full rounded-full object-cover"
        />
      </button>
    </>
  );
};

export default BotIcon;
