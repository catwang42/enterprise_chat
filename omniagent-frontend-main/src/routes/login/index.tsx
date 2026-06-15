import { FC, useEffect, useState } from 'react';
import { useNavigate } from 'react-router';
import LoginForm from './components/LoginForm';
import styles from './index.less';
import { useSearchParams } from 'react-router-dom';
import { useOAuthToken, setToken as setOAuthToken } from '@web-platform/oauth-client';
import { setToken as setAppToken } from '@helpers/loginHelper';
import { getCookie } from '@helpers/utilsHelper';
import { getUserInfo, UserInfo } from '@utils/auth';

export const LOGIN_PATH = '/login';

const LoginPage: FC = () => {
  const [searchParams] = useSearchParams();
  const redirectTo = searchParams.get('redirectTo') || '/';
  const navigate = useNavigate();
  const [authChecked, setAuthChecked] = useState(false);
  // const { token } = useOAuthToken();

  useEffect(() => {
    // Prevent multiple auth checks
    if (authChecked) {
      return;
    }

    const fetchUserInfo = async () => {
      setAuthChecked(true);
      const userInfo = await getUserInfo();
      if (userInfo.authenticated) {
        setOAuthToken(userInfo.email);
        navigate(redirectTo);
      }
    };
    fetchUserInfo();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className={styles.container}>
      <div className={styles.loginContainer}>
        <img
          className={styles.brand}
          alt="Enterprise"
          src={require('public/images/brand.svg')}
        />
        <LoginForm />
      </div>
    </div>
  );
};

LoginPage.displayName = 'LoginPage';

export default LoginPage;
