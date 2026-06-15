import Sidebar, { App } from '@src/components/Chat/Sidebar';

export const GEO_POI_CHAT_PATH = '/geo-poi';

// Default app for Geo POI
export const defaultApp: App = {
  name: 'Geo POI',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-white dark:bg-gray-800 rounded-full shadow-md dark:shadow-gray-900/30 mr-1 align-middle"
      style={{ width: 22, height: 22 }}
    >
      <img
        src="/images/geo_poi_icon.png"
        alt="Geo POI"
        className="w-full h-full object-contain p-0.5"
      />
    </span>
  ),
  active: true,
  description: 'Analyze geographic patterns and point-of-interest performance.',
  suggested: [
    'Analyze pickup patterns at major shopping malls in Jakarta.',
    'Compare POI performance across different cities.',
    'Identify top-performing pickup locations this month.',
    'Geographic analysis of food delivery hotspots.',
  ],
};

export default function GeoPOIChatPage() {
  return null;
}
