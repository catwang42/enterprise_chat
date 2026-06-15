import { useNavigate } from 'react-router-dom';
import { FolderIcon, HomeIcon, QuestionMarkCircleIcon } from '@heroicons/react/24/outline';
import { QUALISIGHT_PATH } from '..';

interface QualiSightHeaderProps {
  className?: string;
}

export function QualiSightHeader({ className = '' }: QualiSightHeaderProps) {
  const navigate = useNavigate();

  return (
    <div
      className={`flex items-center justify-between mb-6 ${className}`}
      data-testid="qualisight-header"
    >
      <div className="flex items-center">
        <img
          src="/images/qualisight-text.png"
          alt="QualiSight"
          className="h-6 w-auto object-contain"
          style={{ maxHeight: '24px' }}
        />
      </div>
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => navigate(QUALISIGHT_PATH)}
          className="flex items-center gap-2 px-4 py-2 rounded-lg border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-800 font-medium text-sm transition-colors"
        >
          <HomeIcon className="w-4 h-4" />
          Home
        </button>
        <button
          type="button"
          onClick={() => navigate(`${QUALISIGHT_PATH}/my-analyses`)}
          className="flex items-center gap-2 px-4 py-2 rounded-lg border-2 border-[#00B14F] text-[#00B14F] hover:bg-[#00B14F]/10 dark:hover:bg-[#00B14F]/20 font-medium text-sm transition-colors"
        >
          <FolderIcon className="w-4 h-4" />
          Explore Analyses
        </button>
        <button
          type="button"
          onClick={() => navigate(`${QUALISIGHT_PATH}/faq`)}
          className="flex items-center gap-2 px-4 py-2 rounded-lg border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-800 font-medium text-sm transition-colors"
        >
          <QuestionMarkCircleIcon className="w-4 h-4" />
          FAQ
        </button>
      </div>
    </div>
  );
}
