import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import Spinner from '@components/Spinner';

/**
 * Redirect component for backward compatibility.
 * Message Banners management has been moved to the Admin Panel.
 * This component redirects users to the new location.
 */
export default function MessageBannersRedirect() {
  const navigate = useNavigate();

  useEffect(() => {
    navigate('/admin?panel=message-banners', { replace: true });
  }, [navigate]);

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center">
      <Spinner />
    </div>
  );
}
