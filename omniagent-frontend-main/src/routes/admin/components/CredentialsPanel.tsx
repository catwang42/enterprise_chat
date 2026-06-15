import { useState, useEffect } from 'react';
import { ClipboardDocumentIcon, CheckIcon } from '@heroicons/react/24/outline';
import { getBaseUrl } from '@helpers/utilsHelper';

interface UserCredentials {
  authenticated: boolean;
  'jwt-token': string;
  'auth-session': string;
  path: string;
  domain: string;
  expiry: string;
}

export default function CredentialsPanel() {
  const [credentials, setCredentials] = useState<{
    data: UserCredentials | null;
    loading: boolean;
    error: string | null;
  }>({
    data: null,
    loading: true,
    error: null,
  });

  const [copiedField, setCopiedField] = useState<string | null>(null);

  useEffect(() => {
    loadUserCredentials();
  }, []);

  const loadUserCredentials = async () => {
    setCredentials((prev) => ({ ...prev, loading: true, error: null }));

    try {
      const response = await fetch(
        `${getBaseUrl()}/auth/oidc/user-credentials`,
        {
          credentials: 'include',
        },
      );

      if (response.ok) {
        const data = await response.json();
        setCredentials({
          data,
          loading: false,
          error: null,
        });
      } else {
        setCredentials({
          data: null,
          loading: false,
          error: 'Failed to load credentials. Please try again.',
        });
      }
    } catch (error) {
      console.error('Error loading user credentials:', error);
      setCredentials({
        data: null,
        loading: false,
        error: 'Failed to load credentials. Please check your connection.',
      });
    }
  };

  const copyToClipboard = async (value: string, fieldName: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedField(fieldName);
      setTimeout(() => setCopiedField(null), 2000);
    } catch (error) {
      console.error('Failed to copy:', error);
    }
  };

  const CopyButton = ({
    value,
    fieldName,
  }: {
    value: string;
    fieldName: string;
  }) => {
    const isCopied = copiedField === fieldName;
    return (
      <button
        onClick={() => copyToClipboard(value, fieldName)}
        className={`px-4 py-2 rounded-lg flex items-center gap-2 transition-colors ${
          isCopied
            ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-300'
            : 'bg-blue-100 text-blue-700 hover:bg-blue-200 dark:bg-blue-900/30 dark:text-blue-300 dark:hover:bg-blue-900/50'
        }`}
        title="Copy to clipboard"
      >
        {isCopied ? (
          <>
            <CheckIcon className="w-4 h-4" />
            Copied
          </>
        ) : (
          <>
            <ClipboardDocumentIcon className="w-4 h-4" />
            Copy
          </>
        )}
      </button>
    );
  };

  return (
    <div className="p-6">
      <div className="max-w-4xl mx-auto">
        {/* Header */}
        <div className="mb-8">
          <h2 className="text-2xl font-bold text-gray-900 dark:text-white mb-2">
            Authentication Credentials
          </h2>
          <p className="text-gray-600 dark:text-gray-400">
            View your authentication credentials. These values are read-only but
            can be copied for use in external applications.
          </p>
        </div>

        {/* Python Usage Instructions */}
        <div className="mb-8 bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg p-4">
          <h3 className="text-base font-semibold text-blue-900 dark:text-blue-100 mb-2">
            Using Credentials in Python Requests
          </h3>
          <p className="text-sm text-blue-800 dark:text-blue-200 mb-3">
            To authenticate your Python requests with full cookie attributes,
            use the following approach:
          </p>
          <pre className="bg-white dark:bg-gray-800 border border-blue-200 dark:border-blue-700 rounded p-3 overflow-x-auto text-xs font-mono text-gray-800 dark:text-gray-200">
            {`import requests
from http.cookiejar import Cookie
from datetime import datetime

# Your credentials (copy from below)
auth_session = "your-auth-session-token-here"
domain = "your-domain-here"  # e.g., ".example.com"
path = "your-path-here"      # e.g., "/"
expiry = "your-expiry-here"  # e.g., "2026-01-17T12:00:00Z"

# Convert expiry to timestamp (if needed)
expiry_timestamp = int(datetime.fromisoformat(
    expiry.replace('Z', '+00:00')
).timestamp())

# Create session with properly configured cookies
session = requests.Session()

# Add auth-session cookie with proper domain settings
# IMPORTANT: Domain must match exactly for third-party cookies
auth_cookie = Cookie(
    version=0,
    name='auth-session',
    value=auth_session,
    port=None,
    port_specified=False,
    domain=domain,  # CRITICAL: Must be set correctly!
    domain_specified=True,
    domain_initial_dot=domain.startswith('.'),
    path=path,
    path_specified=True,
    secure=True,  # Set to True for HTTPS
    expires=expiry_timestamp,
    discard=False,
    comment=None,
    comment_url=None,
    rest={},
    rfc2109=False
)
session.cookies.set_cookie(auth_cookie)

# Make authenticated request
response = session.get(
    "https://your-api-endpoint.com/api/example"
)

print(response.json())`}
          </pre>
          <p className="text-xs text-blue-700 dark:text-blue-300 mt-2">
            <strong>Important:</strong> The <strong>Domain</strong> value must
            be set correctly for third-party cookies to work. Copy the exact
            Domain value shown below and ensure{' '}
            <code className="bg-blue-100 dark:bg-blue-800 px-1 rounded">
              domain_specified=True
            </code>{' '}
            is set. If the domain doesn&apos;t match, the cookie will not be
            sent with your requests.
          </p>
        </div>

        {/* Loading State */}
        {credentials.loading && (
          <div className="bg-white dark:bg-gray-800 rounded-lg shadow-md p-12 text-center">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-[#00B14F] mx-auto"></div>
            <p className="mt-4 text-gray-600 dark:text-gray-400">
              Loading credentials...
            </p>
          </div>
        )}

        {/* Error State */}
        {credentials.error && (
          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-4 mb-6">
            <p className="text-red-800 dark:text-red-200">{credentials.error}</p>
            <button
              onClick={loadUserCredentials}
              className="mt-2 text-sm text-red-600 dark:text-red-400 hover:underline"
            >
              Try again
            </button>
          </div>
        )}

        {/* Credentials Display */}
        {credentials.data && (
          <div className="bg-white dark:bg-gray-800 rounded-lg shadow-md overflow-hidden">
            <div className="px-6 py-4 border-b border-gray-200 dark:border-gray-700">
              <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
                Your Credentials
              </h3>
            </div>

            <div className="p-6 space-y-4">
              {/* Auth Session */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                  Auth Session
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={credentials.data['auth-session']}
                    readOnly
                    className="flex-1 p-3 bg-gray-50 dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded-lg text-gray-700 dark:text-gray-200 font-mono text-sm"
                  />
                  <CopyButton
                    value={credentials.data['auth-session']}
                    fieldName="auth-session"
                  />
                </div>
              </div>

              {/* Path */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                  Path
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={credentials.data.path}
                    readOnly
                    className="flex-1 p-3 bg-gray-50 dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded-lg text-gray-700 dark:text-gray-200 font-mono text-sm"
                  />
                  <CopyButton value={credentials.data.path} fieldName="path" />
                </div>
              </div>

              {/* Domain */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                  Domain
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={credentials.data.domain}
                    readOnly
                    className="flex-1 p-3 bg-gray-50 dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded-lg text-gray-700 dark:text-gray-200 font-mono text-sm"
                  />
                  <CopyButton
                    value={credentials.data.domain}
                    fieldName="domain"
                  />
                </div>
              </div>

              {/* Expiry */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                  Expiry
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={credentials.data.expiry}
                    readOnly
                    className="flex-1 p-3 bg-gray-50 dark:bg-gray-700 border border-gray-300 dark:border-gray-600 rounded-lg text-gray-700 dark:text-gray-200 font-mono text-sm"
                  />
                  <CopyButton
                    value={credentials.data.expiry}
                    fieldName="expiry"
                  />
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
