import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { ExclamationCircleIcon } from '@heroicons/react/24/outline';
import { getBaseUrl } from '@helpers/utilsHelper';
import { QUALISIGHT_PATH } from '..';
import { getQualiSightApiPath } from '../api';
import { QualiSightHeader } from '../components/QualiSightHeader';

export const QUALISIGHT_SHARED_PATH = `${QUALISIGHT_PATH}/shared`;

export default function QualiSightSharedPage() {
  const { shareToken } = useParams<{ shareToken: string }>();
  const navigate = useNavigate();
  const baseUrl = getBaseUrl();
  const qualisightPath = getQualiSightApiPath(baseUrl);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!shareToken) {
      setError('Invalid share link');
      setLoading(false);
      return;
    }

    async function loadShared() {
      setLoading(true);
      setError(null);
      try {
        const res = await fetch(`${qualisightPath}/shared/${shareToken}`, {
          credentials: 'include',
        });
        if (!res.ok) {
          if (res.status === 404) throw new Error('Shared analysis not found');
          if (res.status === 410) throw new Error('Shared analysis has expired');
          if (res.status === 403) throw new Error('This analysis is not publicly accessible');
          throw new Error('Failed to load shared analysis');
        }
        const data = await res.json();
        const analysisId = data.analysis_id;
        if (!analysisId) throw new Error('Invalid shared analysis data');

        // Navigate to results page with prefetched data (avoids re-fetch, preserves tracking)
        navigate(`${QUALISIGHT_PATH}/results/${analysisId}`, {
          replace: true,
          state: {
            fromShared: true,
            shareToken,
            prefetchedAnalysis: data,
            sharedInfo: data.shared_info,
          },
        });
      } catch (e) {
        setError((e as Error).message);
      } finally {
        setLoading(false);
      }
    }

    loadShared();
  }, [shareToken, qualisightPath, navigate]);

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
        <div className="max-w-4xl mx-auto px-4 py-8">
          <QualiSightHeader />
          <div className="flex items-center justify-center py-24">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-green-600" />
          </div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
        <div className="max-w-4xl mx-auto px-4 py-8">
          <QualiSightHeader />
          <div className="flex flex-col items-center justify-center py-24 text-center">
            <ExclamationCircleIcon className="w-16 h-16 text-amber-500 mb-4" />
            <h2 className="text-xl font-semibold text-gray-900 dark:text-white mb-2">
              Unable to load shared analysis
            </h2>
            <p className="text-gray-600 dark:text-gray-400 mb-6">{error}</p>
            <button
              type="button"
              onClick={() => navigate(QUALISIGHT_PATH)}
              className="px-4 py-2 rounded-lg bg-green-600 text-white hover:bg-green-700 font-medium"
            >
              Back to QualiSight
            </button>
          </div>
        </div>
      </div>
    );
  }

  return null;
}
