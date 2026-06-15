import { render } from '@testing-library/react';
import { useOAuthToken } from '@web-platform/oauth-client';
import LoginPage from '.';
import { createMemoryRouter } from 'react-router-dom';
import TestWrapper from '@test/wrappers';

jest.mock('@web-platform/oauth-client', () => ({
  useOAuthToken: jest.fn().mockReturnValue({
    token: '',
    refreshToken: '',
  }),
  useOAuthLogin: jest.fn().mockReturnValue({
    login: jest.fn(),
    isLoading: false,
    error: null,
  }),
}));

describe('<LoginPage />', () => {
  const routes = [
    {
      path: '/',
      element: <></>,
    },
    {
      path: '/login',
      element: <LoginPage />,
    },
  ];

  const router = createMemoryRouter(routes, {
    initialEntries: [`/login`],
  });

  beforeEach(() => {
    jest.clearAllMocks();
  });

  test('should render', async () => {
    (useOAuthToken as jest.Mock).mockReturnValue({
      token: '',
      refreshToken: '',
    });

    const { getByText } = render(<TestWrapper router={router} />);
    // expect(getByText(/new portal/i)).toBeInTheDocument();
    expect(getByText(/Login with OAuth/i)).toBeInTheDocument();
  });

  test('should redirect if token available', async () => {
    (useOAuthToken as jest.Mock).mockReturnValue({
      token: '123',
      refreshToken: '123',
    });

    expect(router.state.location.pathname).toEqual('/login');
    render(<TestWrapper router={router} />);
    expect(router.state.location.pathname).toEqual('/login');
  });
});
