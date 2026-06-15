import { App } from '@duxton-web/ui';
import { ReconDashboard } from './components/ReconDashboard';

export const VERITAS_PATH = '/veritas';

export default function VeritasPage() {
  return (
    <App>
      <ReconDashboard />
    </App>
  );
}
