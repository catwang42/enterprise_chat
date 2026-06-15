import { Card } from '@duxton-web/ui';
import MarkdownDescription from '@components/MarkdownDescription';
import {
  LightBulbIcon,
  MagnifyingGlassIcon,
  GlobeAltIcon,
  BeakerIcon,
  FlagIcon,
  ChartBarIcon,
  FunnelIcon,
  ChatBubbleLeftRightIcon,
} from '@heroicons/react/24/outline';

// Custom Airplane Icon Component - Classic airplane shape
const AirplaneIcon = ({ className }: { className?: string }) => (
  <svg className={className} fill="currentColor" viewBox="0 0 24 24">
    <path d="M21 16v-2l-8-5V3.5c0-.83-.67-1.5-1.5-1.5S10 2.67 10 3.5V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5l8 2.5Z" />
  </svg>
);

// Custom Medal Icon Component - Triangular ribbons converging toward medal
const MedalIcon = ({ className }: { className?: string }) => (
  <svg
    className={className}
    fill="none"
    stroke="currentColor"
    viewBox="0 0 24 24"
    strokeWidth="1.5"
  >
    {/* Top hexagon */}
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M6 2h12l-2 4H8l-2-4Z"
    />

    {/* Left ribbon strap - wider ribbon converging inward */}
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M6 2L7.5 6L9.5 12L11 13L9 13L7 12L5.5 6L6 2Z"
    />

    {/* Right ribbon strap - wider ribbon converging inward */}
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M18 2L16.5 6L14.5 12L13 13L15 13L17 12L18.5 6L18 2Z"
    />

    {/* Medal circle - larger */}
    <circle cx="12" cy="18" r="5" />

    {/* Inner circle */}
    <circle cx="12" cy="18" r="3" />
  </svg>
);

// Custom Validation Icon Component - Magnifying glass with checkmarks for validation/inspection
const ValidationIcon = ({ className }: { className?: string }) => (
  <svg
    className={className}
    fill="none"
    stroke="currentColor"
    viewBox="0 0 24 24"
    strokeWidth="1.5"
  >
    {/* Magnifying glass circle */}
    <circle cx="10.5" cy="10.5" r="7.5" strokeWidth="1.5" />

    {/* Magnifying glass handle */}
    <path strokeLinecap="round" strokeLinejoin="round" d="M16.5 16.5L21 21" />

    {/* Checkmark inside magnifying glass */}
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M7.5 10.5L9.75 12.75L13.5 8.25"
      strokeWidth="1.8"
    />

    {/* Small validation checkmark - top right */}
    <circle
      cx="19"
      cy="5"
      r="2.5"
      fill="currentColor"
      stroke="none"
      opacity="0.8"
    />
    <path
      d="M17.5 5L18.5 6L20.5 4"
      stroke="white"
      strokeWidth="1.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      fill="none"
    />
  </svg>
);

// Custom Compass Icon Component - Classic navigation compass
const CompassIcon = ({ className }: { className?: string }) => (
  <svg
    className={className}
    fill="none"
    stroke="currentColor"
    viewBox="0 0 24 24"
    strokeWidth="1.5"
  >
    {/* Outer circle */}
    <circle cx="12" cy="12" r="9" strokeWidth="1.5" />

    {/* Inner circle */}
    <circle cx="12" cy="12" r="2" strokeWidth="1.5" />

    {/* North pointer (filled) */}
    <path
      d="M12 3L14.5 10L12 8.5L9.5 10L12 3Z"
      fill="currentColor"
      stroke="currentColor"
      strokeWidth="1"
      strokeLinecap="round"
      strokeLinejoin="round"
    />

    {/* South pointer (outline) */}
    <path
      d="M12 21L9.5 14L12 15.5L14.5 14L12 21Z"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
    />

    {/* Cardinal direction markers */}
    {/* North marker */}
    <path d="M12 4.5L12 6" strokeWidth="1.5" strokeLinecap="round" />

    {/* East marker */}
    <path d="M19.5 12L18 12" strokeWidth="1.5" strokeLinecap="round" />

    {/* West marker */}
    <path d="M4.5 12L6 12" strokeWidth="1.5" strokeLinecap="round" />

    {/* South marker */}
    <path d="M12 19.5L12 18" strokeWidth="1.5" strokeLinecap="round" />
  </svg>
);

// Custom Target Icon Component - Concentric circles representing precision and accuracy
const TargetIcon = ({ className }: { className?: string }) => (
  <svg
    className={className}
    fill="none"
    stroke="currentColor"
    viewBox="0 0 24 24"
    strokeWidth="1.5"
  >
    {/* Outer circle */}
    <circle cx="12" cy="12" r="9" strokeWidth="1.5" />

    {/* Middle circle */}
    <circle cx="12" cy="12" r="6" strokeWidth="1.5" />

    {/* Inner circle */}
    <circle cx="12" cy="12" r="3" strokeWidth="1.5" />

    {/* Center dot */}
    <circle cx="12" cy="12" r="1" fill="currentColor" />
  </svg>
);

// Custom StatSig Icon Component - Matching analytics-portal design exactly
const StatSigIcon = ({ className }: { className?: string }) => (
  <svg
    className={className}
    fill="none"
    viewBox="0 0 24 24"
    strokeLinecap="round"
    strokeLinejoin="round"
  >
    {/* Light green background - rounded square */}
    <rect x="2" y="2" width="20" height="20" rx="4" fill="#D1FAE5" />

    {/* Three thicker bars positioned close together - drawn first (background) */}
    {/* Bar 1 - shortest */}
    <rect x="3" y="10" width="3.5" height="7" fill="#6AB187" rx="0.5" />

    {/* Bar 2 - medium */}
    <rect x="7" y="6" width="3.5" height="11" fill="#7DC494" rx="0.5" />

    {/* Bar 3 - tallest */}
    <rect x="11" y="2" width="3.5" height="15" fill="#93D8A4" rx="0.5" />

    {/* Zigzag arrow path: up-down-up pattern - drawn on top */}
    <path
      d="M2 18 L7 14 L11 18 L18 10"
      stroke="#047857"
      strokeWidth="2.5"
      fill="none"
    />

    {/* Proper isosceles triangular arrow head - symmetrical, pointing northeast at 45 degrees */}
    <path d="M22 6 L16 8 L20 12 Z" fill="#047857" />
  </svg>
);

interface AppCardProps {
  id: number;
  name: string;
  description: string;
  icon: string;
  isFavorite: boolean;
  onToggleFavorite: (e: React.MouseEvent, id: number) => void;
  onClick: () => void;
  loading?: boolean;
  tourId?: string;
}

// Map emoji icons to Heroicons
const getIconComponent = (iconKey: string) => {
  const iconMap = {
    '💡': LightBulbIcon,
    '🔍': MagnifyingGlassIcon,
    '🌍': GlobeAltIcon,
    '🧪': BeakerIcon,
    '🏴': FlagIcon,
    '📈': ChartBarIcon,
    '🔻': FunnelIcon,
    '🏅': MedalIcon,
    '✈️': AirplaneIcon,
    '🔍✓': ValidationIcon,
    '💬': ChatBubbleLeftRightIcon,
    '🧭': CompassIcon,
    '🎯': TargetIcon,
    '📊': StatSigIcon,
  };
  return iconMap[iconKey as keyof typeof iconMap] || LightBulbIcon;
};

export default function AppCard({
  id,
  name,
  description,
  icon,
  isFavorite,
  onToggleFavorite,
  onClick,
  loading = false,
  tourId,
}: AppCardProps) {
  // Check if icon is an image path (starts with / or http)
  const isImageIcon = icon ? (icon.startsWith('/') || icon.startsWith('http')) : false;
  const IconComponent = !isImageIcon ? getIconComponent(icon) : null;

  return (
    <Card
      id={tourId}
      size="small"
      onClick={onClick}
      hoverable
      elevated
      loading={loading}
      className="group relative overflow-hidden transition-all duration-300 transform cursor-pointer hover:scale-[1.02] hover:-translate-y-0.5"
    >
      <div className="relative p-5 h-full flex flex-col">
        {/* Subtle Favorite Button */}
        <button
          onClick={(e) => onToggleFavorite(e, id)}
          className="absolute top-3 right-3 z-20 p-1.5 rounded-lg backdrop-blur-sm border border-white/10 dark:border-slate-600/20 transition-all duration-200 bg-white/5 dark:bg-slate-700/20 text-slate-600 dark:text-slate-300 hover:text-[#00B14F] hover:bg-white/10 dark:hover:bg-slate-600/30 hover:scale-[1.05] hover:border-[#00B14F]/30"
        >
          <svg
            className={`h-4 w-4 transition-all duration-200 ${
              isFavorite
                ? 'text-[#00B14F] fill-current'
                : 'text-slate-500 dark:text-slate-400'
            }`}
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth="1.5"
              d="M11.049 2.927c.3-.921 1.603-.921 1.902 0l1.519 4.674a1 1 0 00.95.69h4.915c.969 0 1.371 1.24.588 1.81l-3.976 2.888a1 1 0 00-.363 1.118l1.518 4.674c.3.922-.755 1.688-1.538 1.118l-3.976-2.888a1 1 0 00-1.176 0l-3.976 2.888c-.783.57-1.838-.197-1.538-1.118l1.518-4.674a1 1 0 00-.363-1.118l-3.976-2.888c-.784-.57-.38-1.81.588-1.81h4.914a1 1 0 00.951-.69l1.519-4.674z"
            />
          </svg>
        </button>

        {/* Icon */}
        <div className="mb-4">
          {isImageIcon ? (
            // Image icons - display cleanly without gradient background (duxton-web pattern)
            <div className="relative w-14 h-14 flex items-center justify-center">
              <img
                src={icon}
                alt={name}
                className="w-14 h-14 object-contain transition-all duration-300 group-hover:scale-110"
              />
            </div>
          ) : (
            // SVG/Icon component icons - keep gradient background for consistency
            <div className="relative w-14 h-14 rounded-lg bg-gradient-to-br from-[#00B14F]/8 to-[#00B14F]/4 dark:from-[#00B14F]/12 dark:to-[#00B14F]/6 flex items-center justify-center shadow-sm group-hover:shadow-md group-hover:scale-[1.05] transition-all duration-300">
              {IconComponent && (
                <IconComponent className="w-8 h-8 text-[#00B14F] stroke-1.5 opacity-80 group-hover:opacity-100 transition-opacity duration-300" />
              )}
            </div>
          )}
        </div>

        {/* Content */}
        <div className="flex-grow space-y-2.5 text-left">
          <h3 className="text-lg font-semibold text-slate-900 dark:text-white group-hover:text-[#00B14F] transition-colors duration-300 text-left">
            {name}
          </h3>
          <MarkdownDescription className="text-slate-600 dark:text-slate-400 text-sm leading-relaxed opacity-90 text-left">
            {description}
          </MarkdownDescription>
        </div>

        {/* Hover Action Indicator */}
        <div className="mt-3 flex items-center justify-start text-[#00B14F] font-medium opacity-0 group-hover:opacity-100 transition-all duration-300 transform translate-y-1 group-hover:translate-y-0">
          <span className="text-xs mr-1.5">Launch</span>
          <svg
            className="h-3 w-3 transition-transform duration-300 group-hover:translate-x-0.5"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
            strokeWidth="2"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M13 7l5 5m0 0l-5 5m5-5H6"
            />
          </svg>
        </div>
      </div>
    </Card>
  );
}
