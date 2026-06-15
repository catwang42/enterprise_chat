import React, { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';

export const FUNNELYTICS_PATH = '/funnelytics';

export default function FunnelyticsPage() {
  const navigate = useNavigate();

  useEffect(() => {
    // Redirect to explore page when accessing the base funnelytics route
    navigate('/funnelytics/explore', { replace: true });
  }, [navigate]);

  return null; // Return null while redirecting
}
