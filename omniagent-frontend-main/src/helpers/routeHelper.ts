import { applications } from '@src/routes/home';
import type { AgentTypeConfig } from '@services/agentTypeService';

export type ChatRoute = string;

export const getRouteForAppName = (
  appName: string,
  agentTypes?: AgentTypeConfig[],
): string => {
  if (!appName) {
    console.warn('[routeHelper] Empty app name provided, using fallback');
    return '/insights';
  }

  const normalizedInput = appName.toLowerCase().trim();

  // Search in backend agent types first (dynamic, always up-to-date)
  if (agentTypes?.length) {
    const match = agentTypes.find((a) => {
      const normalizedAppName = a.app_name.toLowerCase();
      const normalizedAgentName = a.agent_name.toLowerCase();
      return (
        normalizedAppName === normalizedInput ||
        normalizedAgentName === normalizedInput ||
        normalizedAppName.replace(/\s+/g, '-') === normalizedInput
      );
    });
    if (match) {
      return match.route_path;
    }
  }

  // Fallback: search in existing applications array
  const app = applications.find((a) => {
    const normalizedName = a.name.toLowerCase();
    const normalizedAgentName = a.agentName?.toLowerCase() ?? '';

    return (
      normalizedName === normalizedInput ||
      normalizedAgentName === normalizedInput ||
      normalizedName.replace(/\s+/g, '-') === normalizedInput
    );
  });

  if (app) {
    return app.path;
  }

  // Fallback check for legacy names
  const legacyMap: Record<string, string> = {
    enigma: '/country-insights',
    'country insights': '/country-insights',
    'root cause analysis': '/marketmuse',
  };

  const route = legacyMap[normalizedInput];
  if (route) {
    return route;
  }

  console.warn(
    `[routeHelper] Unknown app name "${appName}", using fallback route /insights`,
  );
  return '/insights';
};
