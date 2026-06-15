/** Keep ?monte_project=<uuid> in sync so refresh / bookmark returns to the same DAG. */

export function syncProjectToUrl(projectId: string | null) {
  if (typeof window === 'undefined') return;
  const url = new URL(window.location.href);
  if (projectId) {
    url.searchParams.set('monte_project', projectId);
  } else {
    url.searchParams.delete('monte_project');
  }
  window.history.replaceState(null, '', url.pathname + url.search + url.hash);
}

export function readProjectIdFromUrl(): string | null {
  if (typeof window === 'undefined') return null;
  return new URLSearchParams(window.location.search).get('monte_project');
}
