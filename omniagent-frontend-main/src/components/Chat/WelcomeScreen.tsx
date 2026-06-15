import { useState, useEffect } from 'react';
import { Button } from '@duxton-web/ui';
import { startGleanOAuthPopup } from '@utils/gleanOAuth';
import MarkdownDescription from '@components/MarkdownDescription';

interface SamplePrompt {
  icon: string;
  icon_image?: string;
  text: string;
  description: string;
}

interface QuickAction {
  icon: string;
  iconImage?: string; // Optional image URL for logo-based icons
  label: string;
  action: string;
  isFileUpload?: boolean;
  isExternalLink?: boolean;
  isGleanConnect?: boolean; // Trigger Glean OAuth connection
}

interface CustomSection {
  description: string;
  buttonLabel: string;
  onButtonClick?: () => void;
}

interface WelcomeScreenProps {
  agentName: string;
  agentDescription: string;
  samplePrompts: SamplePrompt[];
  quickActions: QuickAction[];
  onPromptClick: (prompt: string) => void;
  onQuickActionClick: (action: string) => void;
  fileInputRef?: React.RefObject<HTMLInputElement>;
  iconComponent: React.ReactNode;
  layoutVariant: 'grid' | 'centered';
  samplePromptsTitle?: string;
  isTextOnly?: boolean;
  customSection?: CustomSection;
  /** Optional custom class for icon container. If provided, replaces default styling. */
  iconContainerClassName?: string;
}

export default function WelcomeScreen({
  agentName,
  agentDescription,
  samplePrompts,
  quickActions,
  onPromptClick,
  onQuickActionClick,
  fileInputRef,
  iconComponent,
  layoutVariant,
  samplePromptsTitle = 'Try these sample prompts:',
  isTextOnly = false,
  customSection,
  iconContainerClassName,
}: WelcomeScreenProps) {
  const [typingText, setTypingText] = useState('');
  const [isTypingComplete, setIsTypingComplete] = useState(false);

  // Use the passed agentDescription instead of hardcoded text
  const welcomeMessage = agentDescription;

  // Handle quick action clicks with special file upload, external link, and Glean connect cases
  const handleQuickAction = async (action: QuickAction) => {
    if (action.isFileUpload && fileInputRef) {
      fileInputRef.current?.click();
    } else if (action.isExternalLink) {
      window.open(action.action, '_blank', 'noopener,noreferrer');
    } else if (action.isGleanConnect) {
      try {
        await startGleanOAuthPopup();
        // Dispatch event to refresh Glean connection status in MCP panel
        window.dispatchEvent(new CustomEvent('glean-connection-refresh'));
      } catch (error) {
        console.error('Glean connection failed:', error);
      }
    } else {
      onQuickActionClick(action.action);
    }
  };

  // Simple fade-in effect instead of typing
  useEffect(() => {
    // Start with the full text immediately
    setTypingText(welcomeMessage);
    // Set complete after a short delay for animations
    const timeoutId = setTimeout(() => {
      setIsTypingComplete(true);
    }, 200); // Much faster

    return () => clearTimeout(timeoutId);
  }, [welcomeMessage]);

  return (
    <div className="flex-1 flex items-center justify-center px-4 py-4 overflow-auto">
      <div className="max-w-5xl mx-auto text-center space-y-6 w-full">
        {/* Welcome Message with Fade-in Effect */}
        <div className="space-y-3">
          <div
            className={
              iconContainerClassName ||
              'w-12 h-12 lg:w-16 lg:h-16 bg-white dark:bg-gray-800 rounded-2xl flex items-center justify-center mx-auto shadow-lg dark:shadow-gray-900/30'
            }
          >
            {iconComponent}
          </div>

          <div className="space-y-2">
            <h1 className="text-2xl lg:text-3xl font-bold text-slate-800 dark:text-slate-200">
              Welcome to {agentName}
            </h1>
            <div className="text-sm lg:text-base text-slate-600 dark:text-slate-400 min-h-[2rem] flex items-center justify-center">
              <MarkdownDescription className="max-w-3xl leading-relaxed">
                {typingText}
              </MarkdownDescription>
            </div>
          </div>
        </div>

        {/* Sample Prompts */}
        <div
          id="tour-sample-prompts"
          className={`space-y-3 transition-all duration-500 ${
            isTypingComplete
              ? 'opacity-100 translate-y-0'
              : 'opacity-0 translate-y-4'
          }`}
        >
          <h2 className="text-lg lg:text-xl font-semibold text-slate-800 dark:text-slate-200 mb-4">
            {samplePromptsTitle}
          </h2>
          {layoutVariant === 'centered' ? (
            <div className="flex justify-center">
              <div className="w-full max-w-2xl">
                {samplePrompts.map((prompt, index) =>
                  isTextOnly ? (
                    <div
                      key={index}
                      className="w-full p-4 rounded-lg bg-gradient-to-r from-white/80 to-gray-50/80 dark:from-gray-800/80 dark:to-gray-700/80 border border-gray-200/50 dark:border-gray-600/50 text-left backdrop-blur-sm"
                    >
                      <div className="flex items-start gap-3">
                        <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#00B14F]/10 to-emerald-100/50 dark:from-[#00B14F]/20 dark:to-emerald-900/20 flex items-center justify-center flex-shrink-0">
                          {prompt.icon_image ? (
                            <img src={prompt.icon_image} alt="" className="w-5 h-5 object-contain" />
                          ) : (
                            <span className="text-sm">{prompt.icon}</span>
                          )}
                        </div>
                        <div className="flex-1 min-w-0">
                          <p className="font-medium text-slate-800 dark:text-slate-200 text-sm lg:text-base leading-relaxed whitespace-pre-line">
                            {prompt.text}
                          </p>
                          {prompt.description && (
                            <p className="text-xs lg:text-sm text-slate-500 dark:text-slate-400 mt-2 leading-tight">
                              {prompt.description}
                            </p>
                          )}
                        </div>
                      </div>
                    </div>
                  ) : (
                    <button
                      key={index}
                      onClick={() => onPromptClick(prompt.text)}
                      className="group w-full p-4 rounded-lg bg-gradient-to-r from-white/80 to-gray-50/80 dark:from-gray-800/80 dark:to-gray-700/80 border border-gray-200/50 dark:border-gray-600/50 hover:border-[#00B14F]/50 hover:shadow-md transition-all duration-300 text-left backdrop-blur-sm hover:scale-[1.01] active:scale-[0.99]"
                    >
                      <div className="flex items-start gap-3">
                        <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#00B14F]/10 to-emerald-100/50 dark:from-[#00B14F]/20 dark:to-emerald-900/20 flex items-center justify-center flex-shrink-0 group-hover:from-[#00B14F]/20 group-hover:to-emerald-200/60 transition-colors duration-300">
                          {prompt.icon_image ? (
                            <img src={prompt.icon_image} alt="" className="w-5 h-5 object-contain" />
                          ) : (
                            <span className="text-sm">{prompt.icon}</span>
                          )}
                        </div>
                        <div className="flex-1 min-w-0">
                          <p className="font-medium text-slate-800 dark:text-slate-200 text-sm lg:text-base leading-relaxed whitespace-pre-line">
                            "{prompt.text}"
                          </p>
                          {prompt.description && (
                            <p className="text-xs lg:text-sm text-slate-500 dark:text-slate-400 mt-2 leading-tight">
                              {prompt.description}
                            </p>
                          )}
                        </div>
                        <div className="opacity-0 group-hover:opacity-100 transition-opacity duration-300 flex-shrink-0">
                          <svg
                            className="w-4 h-4 text-[#00B14F]"
                            fill="none"
                            stroke="currentColor"
                            viewBox="0 0 24 24"
                          >
                            <path
                              strokeLinecap="round"
                              strokeLinejoin="round"
                              strokeWidth="2"
                              d="M13 7l5 5m0 0l-5 5m5-5H6"
                            />
                          </svg>
                        </div>
                      </div>
                    </button>
                  ),
                )}
              </div>
            </div>
          ) : (
            <div
              className={`grid grid-cols-1 gap-3 ${
                samplePrompts.length === 3
                  ? 'lg:grid-cols-3'
                  : samplePrompts.length === 2
                    ? 'lg:grid-cols-2'
                    : samplePrompts.length === 1
                      ? 'lg:grid-cols-1 max-w-2xl mx-auto'
                      : 'lg:grid-cols-2'
              }`}
            >
              {samplePrompts.map((prompt, index) =>
                isTextOnly ? (
                  <div
                    key={index}
                    className="p-3 rounded-lg bg-gradient-to-r from-white/80 to-gray-50/80 dark:from-gray-800/80 dark:to-gray-700/80 border border-gray-200/50 dark:border-gray-600/50 text-left backdrop-blur-sm"
                  >
                    <div className="flex items-start gap-2.5">
                      <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#00B14F]/10 to-emerald-100/50 dark:from-[#00B14F]/20 dark:to-emerald-900/20 flex items-center justify-center flex-shrink-0">
                        {prompt.icon_image ? (
                          <img src={prompt.icon_image} alt="" className="w-5 h-5 object-contain" />
                        ) : (
                          <span className="text-sm">{prompt.icon}</span>
                        )}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="font-medium text-slate-800 dark:text-slate-200 text-xs lg:text-sm leading-snug whitespace-pre-line">
                          {prompt.text}
                        </p>
                        {prompt.description && (
                          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 leading-tight">
                            {prompt.description}
                          </p>
                        )}
                      </div>
                    </div>
                  </div>
                ) : (
                  <button
                    key={index}
                    onClick={() => onPromptClick(prompt.text)}
                    className="group p-3 rounded-lg bg-gradient-to-r from-white/80 to-gray-50/80 dark:from-gray-800/80 dark:to-gray-700/80 border border-gray-200/50 dark:border-gray-600/50 hover:border-[#00B14F]/50 hover:shadow-md transition-all duration-300 text-left backdrop-blur-sm hover:scale-[1.01] active:scale-[0.99]"
                  >
                    <div className="flex items-start gap-2.5">
                      <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#00B14F]/10 to-emerald-100/50 dark:from-[#00B14F]/20 dark:to-emerald-900/20 flex items-center justify-center flex-shrink-0 group-hover:from-[#00B14F]/20 group-hover:to-emerald-200/60 transition-colors duration-300">
                        {prompt.icon_image ? (
                          <img src={prompt.icon_image} alt="" className="w-5 h-5 object-contain" />
                        ) : (
                          <span className="text-sm">{prompt.icon}</span>
                        )}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="font-medium text-slate-800 dark:text-slate-200 text-xs lg:text-sm leading-snug whitespace-pre-line">
                          "{prompt.text}"
                        </p>
                        {prompt.description && (
                          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 leading-tight">
                            {prompt.description}
                          </p>
                        )}
                      </div>
                      <div className="opacity-0 group-hover:opacity-100 transition-opacity duration-300 flex-shrink-0">
                        <svg
                          className="w-3.5 h-3.5 text-[#00B14F]"
                          fill="none"
                          stroke="currentColor"
                          viewBox="0 0 24 24"
                        >
                          <path
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            strokeWidth="2"
                            d="M13 7l5 5m0 0l-5 5m5-5H6"
                          />
                        </svg>
                      </div>
                    </div>
                  </button>
                ),
              )}
            </div>
          )}
        </div>

        {/* Quick Actions */}
        {quickActions.length > 0 && (
          <div
            className={`space-y-3 transition-all duration-700 ${
              isTypingComplete
                ? 'opacity-100 translate-y-0'
                : 'opacity-0 translate-y-4'
            }`}
            style={{ transitionDelay: '200ms' }}
          >
            <h3 className="text-base lg:text-lg font-semibold text-slate-700 dark:text-slate-300">
              Quick actions:
            </h3>
            <div className="flex flex-wrap justify-center gap-2">
              {quickActions.map((action, index) => (
                <button
                  key={index}
                  onClick={() => handleQuickAction(action)}
                  className="group px-3 py-1.5 rounded-full bg-gradient-to-r from-[#00B14F]/10 to-emerald-100/50 dark:from-[#00B14F]/20 dark:to-emerald-900/20 border border-[#00B14F]/20 hover:border-[#00B14F]/40 hover:from-[#00B14F]/20 hover:to-emerald-200/60 dark:hover:from-[#00B14F]/30 dark:hover:to-emerald-800/30 transition-all duration-300 backdrop-blur-sm hover:scale-105 active:scale-95"
                >
                  <div className="flex items-center gap-1.5">
                    {action.iconImage ? (
                      <img
                        src={action.iconImage}
                        alt={action.label}
                        className="w-4 h-4 object-contain rounded-sm"
                      />
                    ) : (
                      <span className="text-xs">{action.icon}</span>
                    )}
                    <span className="text-xs font-medium text-slate-700 dark:text-slate-300 group-hover:text-slate-800 dark:group-hover:text-slate-200">
                      {action.label}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Custom Section */}
        {customSection && (
          <div
            className={`space-y-3 transition-all duration-700 ${
              isTypingComplete
                ? 'opacity-100 translate-y-0'
                : 'opacity-0 translate-y-4'
            }`}
            style={{ transitionDelay: '200ms' }}
          >
            <p className="text-lg lg:text-xl font-semibold text-slate-800 dark:text-slate-200 mx-auto whitespace-nowrap">
              {customSection.description}
            </p>
            <Button type="primary" onClick={customSection.onButtonClick}>
              {customSection.buttonLabel}
            </Button>
          </div>
        )}

        {/* Hint - hide when customSection is present */}
        {!customSection && (
          <div
            className={`text-xs lg:text-sm text-slate-500 dark:text-slate-400 transition-all duration-900 ${
              isTypingComplete
                ? 'opacity-100 translate-y-0'
                : 'opacity-0 translate-y-4'
            }`}
            style={{ transitionDelay: '400ms' }}
          >
            Or type your own question in the message box below ⬇️
          </div>
        )}
      </div>
    </div>
  );
}
