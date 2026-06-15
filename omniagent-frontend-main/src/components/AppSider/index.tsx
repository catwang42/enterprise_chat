/* eslint-disable react/prop-types */
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { MenuProps, Menu, Layout, Tooltip } from '@duxton-web/ui';
import styles from './index.less';
import { useNavigate } from 'react-router';
import {
  EditOutlined,
  HomeOutlined,
  ChevronLeftUniversal,
  ChevronRightUniversal,
  AddUniversal,
  SearchUniversal,
  UserOutlined,
  BrowserOutlined,
} from '@duxton-web/icons';

import {
  HEADER_HEIGHT,
  PRD_HOSTNAME,
  STG_HOSTNAME,
} from '@constants/appConfigs';
import logo from 'public/images/brand.svg';
import logoNoText from 'public/images/logo.png';

type MenuItem = Required<MenuProps>['items'][number];

const { Sider } = Layout;
const { APP_VERSION } = process.env;

const appVersionLabel = (() => {
  const env = (() => {
    switch (window.location.hostname) {
      case PRD_HOSTNAME:
        return 'PRD';
      case STG_HOSTNAME:
        return 'STG';
      default:
        return 'DEV';
    }
  })();

  return `${env}-${APP_VERSION?.split('-').pop()}`;
})();

const AppSider = () => {
  const navigate = useNavigate();
  const [collapsed, setCollapsed] = useState(false);

  const getItem = (props: {
    label: React.ReactNode;
    key: React.Key;
    icon?: React.ReactNode;
    path?: string;
    children?: MenuItem[];
    type?: 'group';
    title?: string;
    className?: string;
  }): MenuItem =>
    ({
      key: props.key,
      icon: props.icon,
      children: props.children,
      label: props.label,
      type: props.type,
      title: props.title,
      className: props.className,
      onClick: () => {
        if (!props.path) return;
        navigate(props.path);
      },
    }) as MenuItem;

  const topMenuItems: MenuProps['items'] = [
    getItem({
      label: 'Home',
      key: 'home',
      icon: <HomeOutlined />,
      path: '/',
    }),
    getItem({
      label: 'Driver',
      key: 'driver',
      icon: <UserOutlined />,
      children: [],
    }),
  ];

  const bottomMenuItems: MenuProps['items'] = [
    getItem({
      label: (
        <Tooltip title={collapsed ? appVersionLabel : undefined}>
          {appVersionLabel}
        </Tooltip>
      ),
      key: 'appVersion',
      icon: <BrowserOutlined />,
      title: APP_VERSION,
      className: `${styles.appVersionMenuItem} ${
        window.location.hostname !== PRD_HOSTNAME
          ? styles.warningAppVersionMenuItem
          : ''
      }`,
    }),
  ];

  return (
    <Sider
      collapsible
      collapsed={collapsed}
      collapsedWidth={76}
      onCollapse={(value) => setCollapsed(value)}
      theme="light"
      width={240}
      className={styles.sider}
      trigger={
        <div className={styles['collapsed-collapse__wrapper']}>
          <div className={styles['collapsed-icon__container']}>
            {collapsed ? <ChevronRightUniversal /> : <ChevronLeftUniversal />}
          </div>
          {!collapsed && (
            <span className={styles['collapsed-icon__title']}>
              Collapse menu
            </span>
          )}
        </div>
      }
    >
      <Link
        to="/"
        className={styles.logoWrapper}
        style={{ height: HEADER_HEIGHT }}
      >
        <img
          className={collapsed ? styles.logo__imageNoText : styles.logo__image}
          alt={'Persona'}
          src={collapsed ? logoNoText : logo}
        />
      </Link>

      <div className={styles.content}>
        <div className={styles.topContent}>
          <Menu
            defaultSelectedKeys={['home']}
            mode="inline"
            items={topMenuItems}
            className={`${collapsed ? styles.sider__menu__triggered : ''}
          `}
          />
        </div>

        <div>
          <Menu
            selectable={false}
            mode="inline"
            items={bottomMenuItems}
            defaultSelectedKeys={['appVersion']}
            className={`${collapsed ? styles.sider__menu__triggered : ''}
            `}
          />
        </div>
      </div>
    </Sider>
  );
};

export default AppSider;
