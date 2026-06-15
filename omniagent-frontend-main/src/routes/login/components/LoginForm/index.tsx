import { FC, useState, useEffect } from 'react';
import { Button, Card, Alert, Typography, Modal, Steps } from '@duxton-web/ui';
import { setToken } from '@helpers/loginHelper';
import styles from './index.less';
import { useNavigate } from 'react-router';
import {
  OAuthLoginSuccessResponse,
  OAuthApiFailResponse,
  useOAuthLogin,
} from '@web-platform/oauth-client';
import { getBaseUrl } from '@helpers/utilsHelper';

// Custom 2-line icon component
const TwoLineIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
    <circle cx="5" cy="8" r="2" fill="currentColor"/>
    <line x1="9" y1="8" x2="19" y2="8" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
    <circle cx="19" cy="16" r="2" fill="currentColor"/>
    <line x1="5" y1="16" x2="15" y2="16" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
  </svg>
);

const LoginForm: FC = () => {
  const navigate = useNavigate();
  const urlParams = new URLSearchParams(window.location.search);
  const redirectTo = urlParams.get('redirectTo') || '/';
  const loginUrl = `${getBaseUrl()}/auth/oidc/login?newFrontend=true&redirectTo=${encodeURIComponent(redirectTo)}`;
  const [error, setError] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(false);
  const [isModalOpen, setIsModalOpen] = useState<boolean>(false);
  const [currentDomain, setCurrentDomain] = useState<string>('');

  useEffect(() => {
    setCurrentDomain(window.location.hostname);
  }, []);

  const handleLogin = () => {
    // Use top-level navigation to avoid CORS restrictions on XHR/fetch
    window.location.assign(loginUrl);
  };

  // const handleLoginSuccess = ({
  //   token,
  //   redirectUrl,
  // }: OAuthLoginSuccessResponse) => {
  //   if (!token) {
  //     setError(
  //       "We're sorry, OAuth problems are preventing you from logging in.",
  //     );
  //     return;
  //   }

  //   navigate(redirectUrl || '/');
  // };

  // const handleLoginFailure = ({ message }: OAuthApiFailResponse) => {
  //   setError(message);
  // };

  // const { loading, login } = useOAuthLogin({
  //   onSuccess: handleLoginSuccess,
  //   onFailure: handleLoginFailure,
  // });

  // const loginAsGuest = () => {
  //   setToken('guest');
  //   navigate('/');
  // };

  return (
    <Card
      className={styles.loginContainer}
      style={{ backgroundColor: '#ffffff' }}
    >
      <div className="loginContainer__header">
        <div className="flex items-center justify-center gap-3 mb-4">
          <img
            alt="OmniAgent 3D Icon"
            src="/images/omniagent-logo-3d.png"
            className="h-16 w-16 object-contain"
          />
          <img
            alt="OmniAgent Logo"
            src="/images/omniagent-logo-light.png"
            className="h-12 w-auto object-contain"
          />
        </div>
      </div>

      <Button
        className={styles.loginButton}
        type="primary"
        onClick={handleLogin}
        loading={loading}
      >
        Login with OAuth
      </Button>

      <div className={styles.disclaimer}>
        <Typography.Text className={styles.disclaimerText}>
          OmniAgent requires <strong>Third-party cookies</strong> to log in securely.{' '}
          <Button
            type="link"
            size="small"
            onClick={() => setIsModalOpen(true)}
            className={styles.disclaimerLink}
          >
            For Steps click here
          </Button>
        </Typography.Text>
      </div>

      <Modal
        title="How to Enable Third-party Cookies"
        open={isModalOpen}
        onCancel={() => setIsModalOpen(false)}
        footer={[
          <Button key="close" onClick={() => setIsModalOpen(false)}>
            Close
          </Button>,
          <Button
            key="refresh"
            type="primary"
            onClick={() => window.location.reload()}
          >
            Done! Refresh page
          </Button>,
        ]}
        width={500}
      >
        <div className={styles.modalAssistantContent}>
          <Typography.Paragraph>
            Follow these 4 simple steps to enable third-party cookies in your browser:
          </Typography.Paragraph>

          <Steps
            direction="vertical"
            size="small"
            current={-1}
            items={[
              {
                title: 'Step 1: Find the icon before your address bar, shown below in the image.',
                description: (
                  <div className="mt-2">
                    <div className={styles.mockAddressBar}>
                      <div className={styles.mockIcons}>
                        <div className={styles.siteInfoHighlight}>
                          <TwoLineIcon />
                        </div>
                      </div>
                      <div className={styles.mockUrl}>{currentDomain || 'Loading...'}</div>
                    </div>
                  </div>
                ),
              },
              {
                title: (
                  <div className={styles.inlineIconContainer}>
                    <span>Step 2:</span>
                    <span>Click on</span>
                    <div className={styles.inlineIcon}>
                      <TwoLineIcon />
                    </div>
                    <span>A menu will pop up.</span>
                  </div>
                ),
                description: null,
              },
              {
                title: 'Step 3: Select "Cookies and site data"',
                description: (
                  <div className="mt-2">
                    <p>
                      In the menu, look for <strong>"Cookies and site data"</strong> and click on it.
                    </p>
                  </div>
                ),
              },
              {
                title: 'Step 4: Allow third-party cookies',
                description: (
                  <div className="mt-2">
                    <p>
                      Toggle the switch next to <strong>"Third-party cookies"</strong> to enable them.
                    </p>
                    <div className="flex items-center gap-2 mt-3 p-2 bg-blue-50 rounded border border-blue-100">
                      <div className="text-blue-500 font-bold">✓</div>
                      <div className="text-xs text-blue-700">This setting is safe and only allows OmniAgent to securely verify your login.</div>
                    </div>
                  </div>
                ),
              },
            ]}
          />

          <Typography.Paragraph className="mt-6 font-medium text-center text-green-600 bg-green-50 p-2 rounded border border-green-100">
            After completing Step 4, click the "Refresh page" button below to log in!
          </Typography.Paragraph>
        </div>
      </Modal>

      {/* <Button
        type="primary"
        onClick={loginAsGuest}
        className={styles.loginButton}
      >
        Login As Guest
      </Button> */}

      {error && (
        <Alert className={styles.error} message={error} type="error" showIcon />
      )}
    </Card>
  );
};

export default LoginForm;
