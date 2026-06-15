import App from './App';
import { datadogLogs } from '@datadog/browser-logs';
import Storage from 'app-storage';
import { createRoot } from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import '@duxton-web/inter';
// Prefer built output to guarantee Tailwind CSS is present in the bundle
import './generated/tailwind.build.css';
import './globalStyles.less';
import {
  OAuthClientConfigProps,
  OAuthClientProvider,
  GetTokenProps,
  getRefreshToken,
} from '@web-platform/oauth-client';
import { isProdEnv } from '@helpers/envHelper';
import api from '@helpers/apiHelper';
import { OAUTH_CLIENT_ID } from '@constants/appConfigs';
import { ThemeProvider } from '@context/ThemeContext';

window.App = {
  config: {},
  storage: Storage,
};

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: false,
      staleTime: 60000 /* Data is consider stale after 1 minute */,
      refetchOnWindowFocus: false,
    },
  },
});

/* Get the token and refreshToken value from your backend */
const handleGetToken = async ({ codeValue }: GetTokenProps) => {
  const res = await api.post(`/v1/auth/getToken`, {
    code: codeValue,
  });
  const { token, refreshToken } = res.data;
  return { token, refreshToken };
};

const handleRefreshToken = async () => {
  const res = await api.post(`/v1/auth/refreshToken`, {
    refreshToken: getRefreshToken(),
  });
  const { token, refreshToken } = res.data;
  return { token, refreshToken };
};

/* Set config */
const oauthAuthConfig: OAuthClientConfigProps = {
  clientId: OAUTH_CLIENT_ID,
  handleGetToken,
  handleRefreshToken,
  isProdEnv: isProdEnv(),
  redirectUri: `${window.location.protocol}//${window.location.hostname}/login`,
};

function renderApp() {
  const container = document.getElementById('root');
  if (!container) return;

  const root = createRoot(container);
  root.render(
    <QueryClientProvider client={queryClient}>
      <OAuthClientProvider config={oauthAuthConfig}>
        <ThemeProvider>
          <App />
        </ThemeProvider>
      </OAuthClientProvider>
    </QueryClientProvider>,
  );
}

window
  .fetch(require('config.json'))
  .then(async (configResponse) => {
    if (configResponse.status !== 200) return;
    window.App.config = await configResponse.json();

    const isProductionEnv = process.env.NODE_ENV === 'production';
    const datadogClientTokenExists =
      window.App.config.datadog && window.App.config.datadog.clientToken;

    if (isProductionEnv && datadogClientTokenExists) {
      datadogLogs.init({
        clientToken: window.App.config.datadog.clientToken,
        site: 'datadoghq.com',
        service: window.App.config.appId,
        env: window.App.config.env,
        version: process.env.APP_VERSION,
        forwardErrorsToLogs: true,
        sessionSampleRate: 100,
      });
      window.onerror = (message, source, lineno, colno, error) => {
        if (error) {
          datadogLogs.logger.error(error.message || '', {
            error: { stack: error.stack },
          });
        }
      };
    }

    renderApp();
  })
  .catch((err) => {
    datadogLogs.logger.error(err.message, { error: { stack: err.stack } });
    console.error(err);
  });
