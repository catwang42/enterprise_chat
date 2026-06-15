import Spinner from '@components/Spinner';
import { Suspense } from 'react';
import WithUpdateWorker from '@services/update-worker/WithUpdateWorker';
import Router from './routes';
import { ConfigProvider, theme } from '@duxton-web/ui';
import { useTheme } from '@context/ThemeContext';

const ThemedApp = () => {
  const { theme: currentTheme } = useTheme();

  return (
    <ConfigProvider
      theme={{
        algorithm:
          currentTheme === 'dark'
            ? theme.darkAlgorithm
            : theme.defaultAlgorithm,
        token: {
          colorPrimary: '#00b14f', // Enterprise green
          // Custom dark mode colors to match page background
          ...(currentTheme === 'dark' && {
            colorBgContainer: '#1e293b', // Dark blue-gray for cards (matches page theme)
            colorBgElevated: '#1e293b', // Dark blue-gray for elevated elements
            colorBgLayout: '#0f172a', // Darker blue for layout background
            colorBorder: '#334155', // Subtle border color
            colorBorderSecondary: '#334155', // Secondary border
            colorText: '#f1f5f9', // Light text
            colorTextSecondary: '#cbd5e1', // Secondary text
            colorTextTertiary: '#94a3b8', // Tertiary text
          }),
        },
      }}
    >
      <Suspense fallback={<Spinner />}>
        <Router />
      </Suspense>
    </ConfigProvider>
  );
};

const App = () => <ThemedApp />;

export default WithUpdateWorker(App);
