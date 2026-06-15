import { routes } from './routes';
import { createBrowserRouter, RouterProvider } from 'react-router-dom';

const AppRouter = createBrowserRouter(routes);

export default function Router() {
  return <RouterProvider router={AppRouter} />;
}
