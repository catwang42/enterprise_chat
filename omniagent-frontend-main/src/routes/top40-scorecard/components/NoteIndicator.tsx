import { FC, useState } from 'react';
import { MetricNote } from '@services/top40Service';

interface NoteIndicatorProps {
  note: MetricNote | undefined;
  onClick: () => void;
  isAdmin: boolean;
}

export const NoteIndicator: FC<NoteIndicatorProps> = ({ note, onClick, isAdmin }) => {
  const [showTooltip, setShowTooltip] = useState(false);

  if (!note && !isAdmin) {
    // No note and not admin - don't show anything
    return null;
  }

  const hasNote = !!note;
  const notePreview = note?.noteText || '';
  const truncatedPreview = notePreview.length > 150 ? `${notePreview.substring(0, 150)  }...` : notePreview;

  return (
    <div className="absolute top-0 right-0 z-10 pointer-events-none">
      {/* Note indicator - Google Sheets style triangle in top-right corner */}
      <button
        onClick={onClick}
        onMouseEnter={() => setShowTooltip(true)}
        onMouseLeave={() => setShowTooltip(false)}
        className={`
          block pointer-events-auto leading-none
          ${hasNote
            ? 'text-orange-600 dark:text-orange-400 hover:text-orange-700 dark:hover:text-orange-300'
            : 'text-gray-300 dark:text-gray-600 hover:text-gray-400 dark:hover:text-gray-500 opacity-0 group-hover:opacity-100'
          }
          transition-all
        `}
        title={hasNote ? 'Click to view/edit note' : 'Click to add note'}
      >
        {/* Triangle indicator in corner */}
        <svg
          width="8"
          height="8"
          viewBox="0 0 8 8"
          fill="currentColor"
          className="drop-shadow-sm"
        >
          <path d="M 0 0 L 8 0 L 8 8 Z" />
        </svg>
      </button>

      {/* Tooltip on hover */}
      {showTooltip && hasNote && (
        <div className="absolute z-[9999] left-0 top-full mt-1 w-80 max-w-[90vw] bg-yellow-50 dark:bg-yellow-900/90 border border-yellow-200 dark:border-yellow-700 rounded-lg shadow-lg p-3 pointer-events-none transition-opacity duration-150">
          <div className="text-xs text-gray-800 dark:text-gray-200 whitespace-pre-wrap break-words">
            {truncatedPreview}
          </div>
          <div className="mt-2 text-[10px] text-gray-600 dark:text-gray-400 italic">
            Click to view full note or edit
          </div>
        </div>
      )}
    </div>
  );
};
