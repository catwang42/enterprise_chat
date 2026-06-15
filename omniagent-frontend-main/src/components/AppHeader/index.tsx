import {
  Button,
  Dropdown,
  Layout,
  MenuProps,
  Tooltip,
  theme,
} from '@duxton-web/ui';
import styles from './index.less';
import { HEADER_HEIGHT } from '@constants/appConfigs';
import { useNavigate } from 'react-router';
import { ChatOutlined } from '@duxton-web/icons';
import { removeToken } from '@helpers/loginHelper';

const { Header } = Layout;

type MenuItem = Required<MenuProps>['items'][number];

const AppHeader = () => {
  const navigate = useNavigate();
  const {
    token: { colorBgContainer },
  } = theme.useToken();

  const onClickLogout = () => {
    removeToken();
    navigate('/login');
  };

  const onClickFeedbackButton = () => {};

  const avatarMenuItems: MenuItem[] = [
    {
      key: 'logout',
      label: 'Logout',
      onClick: onClickLogout,
    },
  ];

  return (
    <Header
      style={{ background: colorBgContainer, height: HEADER_HEIGHT }}
      className={styles.header}
    >
      <div className={styles.leftSide}></div>
      <div className={styles.rightSide}>
        <Tooltip title="Help us improve!">
          <div className={styles.headerRightButton}>
            <Button onClick={onClickFeedbackButton} type="link">
              <ChatOutlined />
            </Button>
          </div>
        </Tooltip>

        <Dropdown menu={{ items: avatarMenuItems }} placement="topRight">
          <div className={styles.headerRightButton}>
            <a onClick={(e) => e.preventDefault()} className="avatar">
              SP
            </a>
          </div>
        </Dropdown>
      </div>
    </Header>
  );
};

export default AppHeader;
