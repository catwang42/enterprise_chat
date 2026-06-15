import { FC, useEffect, useState, useRef, useMemo, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';

import { getBaseUrl } from '@helpers/utilsHelper';
import AppCard from '@components/AppCard';
import { Button, message, Tour } from '@duxton-web/ui';
import { showErrorMessage } from '@src/helpers/notificationHelper';
import { useTheme } from '@context/ThemeContext';
import { useTilePermissions } from '@hooks/useTilePermissions';
import { useNetworkStatus, isNetworkError } from '@hooks/useNetworkStatus';
import { useAllAgentTypes } from '@hooks/useAgentType';
import { dashboardTourSteps } from '@src/context/TourContext';
import { INSIGHTS_CHAT_PATH } from '@src/routes/insights';
import { INSIGHTS_DATA_AGENT_CHAT_PATH } from '@src/routes/insights-data-agent';
import { COUNTRY_INSIGHTS_CHAT_PATH } from '@src/routes/country-insights';
import { FUNNELYTICS_PATH } from '@src/routes/funnelytics';
import { MEDALLION_ARCHITECTURE_CHAT_PATH } from '@src/routes/medallion-architecture';
import { INSTRUMENTATION_VALIDATOR_CHAT_PATH } from '@src/routes/instrumentation-validator';
import { MARKETMUSE_CHAT_PATH } from '@src/routes/marketmuse';
import { GEO_POI_CHAT_PATH } from '@src/routes/geo-poi';
import { FINSIGHT_CHAT_PATH } from '@src/routes/finsight';
import { STATSIG_CHAT_PATH } from '@src/routes/statsig';
import { DATA_QUALITY_GENERATOR_CHAT_PATH } from '@src/routes/data-quality-generator';
import { QUALISIGHT_PATH } from '@src/routes/qualisight';
import { JARVIS_THAILAND_CHAT_PATH } from '@src/routes/jarvis-thailand';
import { JARVIS_CHAT_PATH } from '@src/routes/jarvis';
import { MI6_CHAT_PATH } from '@src/routes/mi6';
import { FINDATA_CHIMP_CHAT_PATH } from '@src/routes/findata-chimp';
import { CORTANA_TEST_CHAT_PATH } from '@src/routes/cortana-test';
import { CONTEXTIQ_CHAT_PATH } from '@src/routes/contextiq';
import { CORTANA_CHAT_PATH } from '@src/routes/cortana';
import { TOP40_SCORECARD_PATH } from '@src/routes/top40-scorecard';
import { CONTRACTLAB_CHAT_PATH } from '@src/routes/contractlab';
import { GFB_BI_HUB_CHAT_PATH } from '@src/routes/gfb-bi-hub';
import { CX_SELF_SERVE_CHAT_PATH } from '@src/routes/cx-self-serve';
import { EXPEDITE_CHAT_PATH } from '@src/routes/expedite';
import { ACE_INSIGHTS_LAB_CHAT_PATH } from '@src/routes/ace-insights-lab';
import { HideFilled } from '@duxton-web/icons';
import { MARKETING_AI_PATH } from '@src/routes/marketing-ai';
import { MONTE_PATH } from '@src/routes/monte';
import { VERITAS_PATH } from '@src/routes/veritas';
import { CORTANA_DEV_1_CHAT_PATH } from '@src/routes/cortana-dev-1';
import { CORTANA_DEV_2_CHAT_PATH } from '@src/routes/cortana-dev-2';
import { CORTANA_DEV_3_CHAT_PATH } from '@src/routes/cortana-dev-3';
import { SNOOPY_CHAT_PATH } from '@src/routes/snoopy';
import { MARKET_INSIGHTS_HUNTING_FARMING_CHAT_PATH } from '@src/routes/market-insights-hunting-farming';
import { FULFILMENT_ANALYTICS_CHAT_PATH } from '@src/routes/fulfilment-analytics';
import { FULFILMENT_AGENT_CHAT_PATH } from '@src/routes/fulfilment-agent';
import { EVALS_AGENT_CHAT_PATH } from '@src/routes/evals-agent';
import { CAMPAIGN_PULSE_CHAT_PATH } from '@src/routes/campaign-pulse';
import { LENDING_INSIGHTS_LAB_CHAT_PATH } from '@src/routes/lending-insights-lab';
import { PAYMENT_INSIGHTS_LAB_CHAT_PATH } from '@src/routes/payment-insights-lab';

const DASHBOARD_TOUR_COOKIE = 'dashboard_tour_shown';

export const HOME_PATH = '/';

interface IHomeProps {}

export const applications = [
  {
    id: 50,
    name: 'Veritas',
    agentName: 'veritas',
    description:
      'Securely compare, reconcile, and validate data from any two sources — entirely offline in your browser.',
    icon: '/images/veritas_icon.png',
    path: VERITAS_PATH,
    categories: ['all'],
  },
  {
    id: 1,
    name: 'Insights Lab',
    agentName: 'insights_generation',
    description:
      "Instantly access certified insights, perform ad hoc analysis, create visualizations from Enterprise's data " +
      '— or use it to customize your workspace and configure your own models, MCPs, System Context and Prompts.',
    icon: '/images/insights_icon.png',
    path: INSIGHTS_CHAT_PATH,
    categories: ['all'],
  },
  {
    id: 12,
    name: 'Insights powered by Data Agent',
    agentName: 'insights_data_agent',
    description:
      'Advanced insights generation powered by Data Agent for enhanced data analysis and business intelligence',
    icon: '/images/data_agent_icon.png',
    path: INSIGHTS_DATA_AGENT_CHAT_PATH,
    hidden: true,
    categories: ['all'],
  },
  {
    id: 5,
    name: 'Enigma',
    agentName: 'country_insights',
    description:
      'Your friendly guide to country trends and metric data insights (currently only for ID, MY, KH and MM)',
    icon: '/images/enigma_icon.png',
    path: COUNTRY_INSIGHTS_CHAT_PATH,
    categories: ['all'],
  },
  {
    id: 13,
    name: 'Data Quality Generator',
    agentName: 'data_quality_generator',
    description:
      'Generate data quality rules, improve existing rules, and streamline DQ rule setup',
    icon: '/images/data_quality_icon.png',
    path: DATA_QUALITY_GENERATOR_CHAT_PATH,
    hidden: true,
    categories: ['all'],
  },
  {
    id: 6,
    name: 'Funnelytics',
    agentName: 'funnelytics',
    description:
      'Analyze user conversion funnels with step-by-step event tracking',
    icon: '/images/funnelytics_icon.png',
    path: FUNNELYTICS_PATH,
    categories: ['all'],
  },
  {
    id: 7,
    name: 'Medallion Architecture',
    agentName: 'medallion_architecture',
    description:
      'Analyze Bronze/Silver/Gold layers, get recommendations to consolidate multiple gold tables and if your gold table is ready to be rewired.',
    icon: '/images/medallion_icon.png',
    path: MEDALLION_ARCHITECTURE_CHAT_PATH,
    categories: ['all'],
  },
  {
    id: 9,
    name: 'Instrumentation Validator',
    agentName: 'instrumentation_validator',
    description:
      'Perform clickstream instrumentation validation with effortless precision.',
    icon: '/images/validator_icon.png',
    path: INSTRUMENTATION_VALIDATOR_CHAT_PATH,
    categories: ['all'],
  },
  {
    id: 10,
    name: 'Agent Support Compass',
    agentName: 'compass',
    description:
      'Direct Gateway to tools and resources for Enterprise Support Issues to discover patterns, investigate escalations, and generate insights',
    icon: '/images/compass_icon.png',
    path: 'external:compass',
    categories: ['quip'],
  },
  {
    id: 11,
    name: 'Chat Replay',
    agentName: 'chatreplay',
    description:
      'Replay communications and booking interactions to discover pain points and analyze what goes in a chat',
    icon: '/images/chat_replay_icon.png',
    path: 'external:chatreplay',
    categories: ['quip'],
  },
  {
    id: 14,
    name: 'StatSig',
    agentName: 'statsig',
    description:
      'One stop portal to analyse experiment results, deep dive into metrics movement, and empower rollout decisions (AB supported only)',
    icon: '/images/statsig_icon.png',
    path: STATSIG_CHAT_PATH,
    categories: ['all', 'experiments'],
  },
  {
    id: 15,
    name: 'Cortana',
    agentName: 'cortana',
    description: 'Recruitment intelligence at the speed of conversation.',
    icon: '/images/cortana_icon.png',
    path: CORTANA_CHAT_PATH,
    hidden: true,
    categories: ['peopleteam'],
  },
  {
    id: 17,
    name: 'Cortana Test',
    agentName: 'cortana_test',
    description: 'Admin Test tile for Cortana',
    icon: '/images/cortana_icon.png',
    path: CORTANA_TEST_CHAT_PATH,
    hidden: true,
    categories: ['peopleteam'],
  },
  {
    id: 2,
    name: 'MarketMuse',
    agentName: 'marketmuse',
    description:
      "Generate cross-functional marketing strategies powered by Enterprise's data ecosystem across Lending, Insurance, Payments, Mobility, and Food.",
    icon: '/images/marketmuse_icon.png',
    path: MARKETMUSE_CHAT_PATH,
    categories: ['all'],
  },
  {
    id: 3,
    name: 'Geo POI',
    agentName: 'geo_poi',
    description: 'Analyze geographic patterns and POI performance',
    icon: '/images/geo_poi_icon.png',
    path: GEO_POI_CHAT_PATH,
    hidden: true,
    categories: ['all'],
  },
  {
    id: 4,
    name: 'Finsight',
    agentName: 'finsight',
    description:
      'Finsight serves as your intelligent interface for financial data. From tracking General Ledger entries and Accounts Receivable to retrieving FX rates and Cortex-based knowledge, I provide the targeted insights needed for rapid data analysis and strategic decision-making.',
    icon: '/images/finsight_icon.png',
    path: FINSIGHT_CHAT_PATH,
    hidden: true,
    categories: ['finlab'],
  },
  {
    id: 16,
    name: 'ContextIQ',
    agentName: 'contextiq',
    description:
      'Generate, refresh, and manage comprehensive context documentation from various sources',
    icon: '/images/contextiq_icon.png',
    path: CONTEXTIQ_CHAT_PATH,
    hidden: false,
    categories: ['all'],
  },
  {
    id: 18,
    name: 'MI6',
    agentName: 'mi6',
    description:
      'Private Information Exchange Center of the Market Insights Team. No Double-Agenting.',
    icon: '/images/mi6_icon.png',
    path: MI6_CHAT_PATH,
    hidden: true,
    categories: ['all'],
  },
  {
    id: 19,
    name: 'FinData Chimp',
    agentName: 'findata_chimp',
    description:
      'Financial data analysis and insights powered by FinData Chimp.',
    icon: '/images/findata_chimp_icon.png',
    path: FINDATA_CHIMP_CHAT_PATH,
    hidden: true,
    categories: ['finlab'],
  },
  {
    id: 20,
    name: 'Jarvis Pro',
    agentName: 'jarvis',
    description:
      "Jarvis is an LLM powered analytics agent designed for Sales Managers. It aims to provide automated insights and recommendations based on Enterprise's merchant data (Data available from 1st Jan 2024).",
    icon: '/images/jarvis_icon.png',
    path: JARVIS_CHAT_PATH,
    hidden: true,
    categories: ['sales_enablement'],
  },
  {
    id: 21,
    name: 'Jarvis Thailand Demo',
    agentName: 'jarvis_thailand',
    description:
      "Jarvis is an LLM powered analytics agent designed for Sales Managers in Thailand. It aims to provide automated insights and recommendations based on Enterprise's merchant data. DEMO ONLY - Limited data available for past 6 months from Jul 2025 to Jan 2026 for Jian Cha Tea, Molly Tea and Naisnow(Naixue).",
    icon: '/images/jarvis_icon.png',
    path: JARVIS_THAILAND_CHAT_PATH,
    hidden: true,
    categories: ['sales_enablement'],
  },
  {
    id: 22,
    name: 'TopX Impact Score Card',
    agentName: 'top40_scorecard',
    description:
      'Dashboard overview of all TopX initiatives and their impact health status with detailed metrics tracking',
    icon: '/images/topX_icon.png',
    path: TOP40_SCORECARD_PATH,
    categories: ['all'],
    hidden: true, // Only visible to superadmins and specific LDAP groups
  },
  {
    id: 23,
    name: 'ContractLab',
    agentName: 'contractlab',
    description:
      'AI-powered intelligence engine that transforms dense procurement documents into actionable data.',
    icon: '/images/contractlab_icon.png',
    path: CONTRACTLAB_CHAT_PATH,
    hidden: true,
    categories: ['all', 'finlab'],
  },
  {
    id: 24,
    name: 'GFB BI Hub',
    agentName: 'gfb_bi_hub',
    description:
      'Your AI-powered analytics assistant for GFB performance insights. Analyze GMV trends, client segments, transaction metrics, and growth patterns across Midmarket and Longtail businesses in real-time.',
    icon: '/images/gfb_bi_hub_icon.png',
    path: GFB_BI_HUB_CHAT_PATH,
    hidden: true,
    categories: ['all'],
  },
  {
    id: 25,
    name: 'CX Self Serve',
    agentName: 'cx_self_serve',
    description:
      'CX Self Serve is an ad-hoc analytics tool that enables product managers and stakeholders to directly query and explore consumer experience data. It transforms complex datasets into clear, actionable insights — accelerating decision-making and reducing dependency on product analysts.',
    icon: '/images/cx_self_serve_icon.png',
    path: CX_SELF_SERVE_CHAT_PATH,
    hidden: true,
    categories: ['all'],
  },
  {
    id: 26,
    name: 'Expedite',
    agentName: 'expedite',
    description:
      'One stop experiment analysis tool for timeslice, with AI-powered deep dive capabilities.',
    icon: '/images/expedite_icon.png',
    path: EXPEDITE_CHAT_PATH,
    hidden: true,
    categories: ['all', 'experiments'],
  },
  {
    id: 27,
    name: 'QualiSight',
    agentName: 'qualitative_feedback',
    description:
      'A unified hub for product insights from various qualitative sources to understand the "why" behind user behavior',
    icon: '/images/qualisight_icon.png',
    path: QUALISIGHT_PATH,
    hidden: false,
    categories: ['all'],
  },
  {
    id: 28,
    name: 'Marketing AI',
    agentName: 'comms_compass',
    description:
      'Get automated insights on push notification performance and generate AI-powered content tailored for your campaigns.',
    icon: '/images/marketing-ai-icon.png',
    path: MARKETING_AI_PATH,
    isActive: true,
    categories: ['all'],
  },
  {
    id: 29,
    name: 'ACE Insights Lab',
    agentName: 'ace_insights_lab',
    description:
      'Instantly access certified insights, perform ad hoc analysis or create visualizations from ACE data',
    icon: '/images/ace_insights_lab_icon.png',
    path: ACE_INSIGHTS_LAB_CHAT_PATH,
    hidden: true,
    categories: ['all'],
  },
  {
    id: 30,
    name: 'Monte',
    agentName: 'monte',
    description:
      'Build causal models and run Monte Carlo simulations to quantify uncertainty in business decisions',
    icon: '/images/monte_icon.png',
    path: MONTE_PATH,
    categories: ['all'],
  },
  {
    id: 31,
    name: 'Cortana Dev 1',
    agentName: 'cortana_dev_1',
    description: 'Parallel Dev tile [1/2/3] for Cortana',
    icon: '/images/cortana_icon.png',
    path: CORTANA_DEV_1_CHAT_PATH,
    hidden: true,
    categories: ['peopleteam'],
  },
  {
    id: 32,
    name: 'Cortana Dev 2',
    agentName: 'cortana_dev_2',
    description: 'Parallel Dev tile [1/2/3] for Cortana',
    icon: '/images/cortana_icon.png',
    path: CORTANA_DEV_2_CHAT_PATH,
    hidden: true,
    categories: ['peopleteam'],
  },
  {
    id: 33,
    name: 'Cortana Dev 3',
    agentName: 'cortana_dev_3',
    description: 'Parallel Dev tile [1/2/3] for Cortana',
    icon: '/images/cortana_icon.png',
    path: CORTANA_DEV_3_CHAT_PATH,
    hidden: true,
    categories: ['peopleteam'],
  },
  {
    id: 34,
    name: 'Snoop-y',
    agentName: 'snoopy',
    description: 'A Project Intelligence & Strategy Agent',
    icon: '/images/snoopy_icon.jpeg',
    path: SNOOPY_CHAT_PATH,
    categories: ['all'],
  },
  {
    id: 35,
    name: 'Market Insights - Hunting & Farming',
    agentName: 'market_insights_hunting_farming',
    description:
      'Analytics for merchant acquisition (Hunting) and existing merchant growth (Farming). Surfaces competitor lead scores...',
    icon: '/images/market_insights_hunting.webp',
    path: MARKET_INSIGHTS_HUNTING_FARMING_CHAT_PATH,
    hidden: true,
    categories: ['all'],
  },
  {
    id: 36,
    name: 'Fulfilment Analytics',
    agentName: 'fulfilment_analytics',
    description:
      'End-to-end fulfilment insights on supply, batching, and delivery across Mobility, Food, and Mart',
    icon: '/images/fulfilment_analytics_icon.png',
    path: FULFILMENT_ANALYTICS_CHAT_PATH,
    hidden: true,
    categories: ['all'],
  },
  {
    id: 37,
    name: 'Fulfilment Agent',
    agentName: 'fulfilment_agent',
    description:
      'Fulfilment Agent — AI-powered assistant for fulfilment operations.',
    icon: '🚚',
    path: FULFILMENT_AGENT_CHAT_PATH,
    hidden: true,
    categories: ['all'],
  },
  {
    id: 38,
    name: 'Evals Agent',
    agentName: 'evals_agent',
    description: 'Run an eval against your brick and generate a scorecard',
    icon: '/images/evals_agent_icon.png',
    path: EVALS_AGENT_CHAT_PATH,
    categories: ['all'],
  },
  {
    id: 39,
    name: 'CampaignPulse',
    agentName: 'campaign_pulse',
    description:
      'CampaignPulse is your self-service campaign attribution analyst. It measures Treatment vs Control lift, tests statistical significance, and delivers executive-ready reports.',
    icon: '/images/campaign_pulse_icon.png',
    path: CAMPAIGN_PULSE_CHAT_PATH,
    hidden: true,
    categories: ['all'],
  },
  {
    id: 40,
    name: 'Lending Insights Lab',
    agentName: 'lending_insights_lab',
    description:
      'A dedicated space for the GFin PAX/DAX/MEX Lending team to query Lending metrics, generate reports, run RCA, and perform ad-hoc data pulls.',
    icon: '/images/lending_insights_lab_icon.png',
    path: LENDING_INSIGHTS_LAB_CHAT_PATH,
    hidden: false,
    categories: ['all'],
  },
  {
    id: 41,
    name: 'Payment Insights Lab',
    agentName: 'payment_insights_lab',
    description:
      'Self-serve payment analytics. Get the numbers, find the root cause, and move faster on your own.',
    icon: '/images/payment_insights_lab_icon.png',
    path: PAYMENT_INSIGHTS_LAB_CHAT_PATH,
    hidden: false,
    categories: ['all'],
  },
];

const Home: FC<IHomeProps> = () => {
  const { theme } = useTheme();
  const [searchQuery, setSearchQuery] = useState('');
  const [favorites, setFavorites] = useState<string[]>([]);
  const [activeCategory, setActiveCategory] = useState('all'); // Category filter (includes 'favorites')
  const [favoritesLoaded, setFavoritesLoaded] = useState(false);
  const [compassUrl, setCompassUrl] = useState<string>('');
  const [chatReplayUrl, setChatReplayUrl] = useState<string>('');
  const [isTourOpen, setIsTourOpen] = useState(false);
  const navigate = useNavigate();

  // Fetch agent types from backend API
  const {
    data: agentTypes,
    isLoading: agentTypesLoading,
    refetch: refetchAgentTypes,
  } = useAllAgentTypes();

  // Transform backend agent types to application tiles format
  // Merge with external apps (compass, chatreplay) that don't come from backend
  const dynamicApplications = useMemo(() => {
    // External apps that are not in the backend
    const externalApps = applications.filter(
      (app) =>
        app.path.startsWith('external:') ||
        app.agentName === 'funnelytics' ||
        app.agentName === 'top40_scorecard' ||
        app.agentName === 'qualitative_feedback' ||
        app.agentName === 'monte',
      // app.agentName === 'comms_compass' || // hidden from dashboard, deep link only
    );

    if (!agentTypes || agentTypes.length === 0) {
      // Fallback to hardcoded applications if API fails or is loading
      return applications.map((app) => ({
        ...app,
        isActive: true,
        displayOrder: app.id,
        restricted: false,
      }));
    }

    // Transform backend agent types to tile format (include ALL tiles, not just active)
    const backendTiles = agentTypes.map((agent) => ({
      id: agent.display_order,
      name: agent.app_name,
      agentName: agent.agent_name,
      description: agent.home_description || '',
      icon: agent.icon_path,
      path: agent.route_path,
      hidden: agent.features.hidden,
      restricted: agent.features.restricted,
      categories: agent.categories,
      isActive: agent.is_active,
      displayOrder: agent.display_order ?? agent.id,
    }));

    // Merge backend tiles with external apps (avoiding duplicates)
    const backendAgentNames = new Set(backendTiles.map((t) => t.agentName));
    const mergedApps = [
      ...backendTiles,
      ...externalApps
        .filter(
          (app) => !app.agentName || !backendAgentNames.has(app.agentName),
        )
        .map((app) => ({
          ...app,
          isActive: true,
          displayOrder: app.id,
          restricted: false,
        })),
    ];

    return mergedApps;
  }, [agentTypes]);

  // Fetch tile permissions
  const {
    permissions,
    loading: permissionsLoading,
    error: permissionsError,
    hasCachedData,
    canViewTile,
    canEditTile,
    isAdmin,
    refetch: refetchPermissions,
  } = useTilePermissions();

  // Auto-refetch when network is restored after sleep/disconnect
  const handleReconnect = useCallback(() => {
    refetchPermissions();
  }, [refetchPermissions]);

  const { isOnline, wasOffline } = useNetworkStatus(handleReconnect);

  // Helper function to get count for each category
  const getCategoryCount = (category: string) => {
    if (category === 'all') {
      return dynamicApplications.filter((app) => {
        if (isAdmin) return true;
        if (app.hidden) {
          if (app.agentName) {
            return canEditTile(app.agentName) || canViewTile(app.agentName);
          }
          return false;
        }
        return true;
      }).length;
    }
    return dynamicApplications.filter((app) => {
      // Permission check
      if (!isAdmin) {
        if (app.hidden) {
          if (app.agentName) {
            const hasPermission =
              canEditTile(app.agentName) || canViewTile(app.agentName);
            if (!hasPermission) return false;
          } else {
            return false;
          }
        }
      }
      // Category match
      return app.categories?.includes(category);
    }).length;
  };

  // Helper function to check if user has access to any tile in a category
  const hasAccessToCategory = (category: string) => {
    return getCategoryCount(category) > 0;
  };

  // Auto-switch to 'all' if user is on a restricted category they don't have access to
  useEffect(() => {
    if (
      !permissionsLoading &&
      activeCategory !== 'all' &&
      activeCategory !== 'favorites'
    ) {
      if (!hasAccessToCategory(activeCategory)) {
        setActiveCategory('all');
      }
    }
  }, [permissionsLoading, activeCategory, permissions, isAdmin]);

  // Auto-start tour for first-time visitors
  useEffect(() => {
    const hasSeenTour = document.cookie
      .split('; ')
      .find((row) => row.startsWith(`${DASHBOARD_TOUR_COOKIE}=`));

    if (!hasSeenTour) {
      // Small delay to ensure UI is ready
      const timer = setTimeout(() => {
        setIsTourOpen(true);
      }, 500);
      return () => clearTimeout(timer);
    }
    return undefined;
  }, []);

  // Handle tour close - set cookie
  const handleTourClose = () => {
    setIsTourOpen(false);
    // Set cookie to expire in 1 year
    const expires = new Date();
    expires.setFullYear(expires.getFullYear() + 1);
    document.cookie = `${DASHBOARD_TOUR_COOKIE}=true; expires=${expires.toUTCString()}; path=/`;
  };

  // Load favorites from API on component mount
  useEffect(() => {
    const loadFavorites = async () => {
      try {
        const response = await fetch(
          `${getBaseUrl()}/api/user-rules/favorites`,
          {
            method: 'GET',
            credentials: 'include', // Include cookies for authentication
          },
        );

        if (response.ok) {
          const data = await response.json();
          // Handle both null response (no user record) and valid response
          if (data && data.favorites) {
            setFavorites(data.favorites);
          } else {
            setFavorites([]); // Default to empty array if no favorites or no user record
          }
        } else {
          console.error('Error loading favorites:', response.statusText);
          setFavorites([]); // Fallback to empty array on error
        }
      } catch (error) {
        console.error('Error loading favorites from API:', error);
      } finally {
        setFavoritesLoaded(true);
      }
    };

    loadFavorites();
  }, []);

  // Pre-fetch compass URL on component mount for instant navigation
  useEffect(() => {
    const loadCompassUrl = async () => {
      try {
        const response = await fetch(`${getBaseUrl()}/api/compass-url`);
        if (response.ok) {
          const data = await response.json();
          setCompassUrl(data.url);
        } else {
          console.error('Failed to pre-fetch compass URL');
        }
      } catch (error) {
        console.error('Error pre-fetching compass URL:', error);
      }
    };

    loadCompassUrl();
  }, []);

  // Pre-fetch chat replay URL on component mount for instant navigation
  useEffect(() => {
    const loadChatReplayUrl = async () => {
      try {
        const response = await fetch(`${getBaseUrl()}/api/chat-replay-url`);
        if (response.ok) {
          const data = await response.json();
          setChatReplayUrl(data.url);
        } else {
          console.error('Failed to pre-fetch chat replay URL');
        }
      } catch (error) {
        console.error('Error pre-fetching chat replay URL:', error);
      }
    };

    loadChatReplayUrl();
  }, []);

  const toggleFavorite = async (e: React.MouseEvent, appId: number) => {
    e.stopPropagation();

    try {
      const response = await fetch(
        `${getBaseUrl()}/api/user-rules/favorites/toggle`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          credentials: 'include', // Include cookies for authentication
          body: JSON.stringify({ app_id: appId.toString() }),
        },
      );

      if (response.ok) {
        const data = await response.json();
        // Update local state based on server response
        if (data.is_favorite) {
          setFavorites((prev) => [...prev, appId.toString()]);
        } else {
          setFavorites((prev) => prev.filter((id) => id !== appId.toString()));
        }
      } else {
        console.error('Error toggling favorite:', response.statusText);
      }
    } catch (error) {
      console.error('Error toggling favorite:', error);
    }
  };

  const handleTileClick = (path: string) => {
    if (path.startsWith('external:')) {
      // Handle external navigation
      const externalType = path.split(':')[1];
      if (externalType === 'compass') {
        if (compassUrl) {
          // Simple URL with basic tracking parameters
          const urlWithSource = `${compassUrl}?source=omniagent-dashboard&return_url=${encodeURIComponent(window.location.origin)}`;

          // Navigate in same window
          window.location.href = urlWithSource;
        } else {
          console.error('Compass URL not yet loaded');
          // Fallback: show user a loading message or retry
        }
      } else if (externalType === 'chatreplay') {
        if (chatReplayUrl) {
          // Simple URL with basic tracking parameters
          const urlWithSource = `${chatReplayUrl}?source=omniagent-dashboard&return_url=${encodeURIComponent(window.location.origin)}`;

          // Navigate in same window
          window.location.href = urlWithSource;
        } else {
          console.error('Chat Replay URL not yet loaded');
          // Fallback: show user a loading message or retry
        }
      }
    } else {
      // Handle internal navigation
      navigate(path);
    }
  };

  const filteredApps = dynamicApplications
    .filter((app) => {
      // Filter out inactive tiles
      if (!app.isActive) return false;

      // Global admins see all active tiles (including hidden ones)
      if (isAdmin) return true;

      // For hidden/restricted tiles: only users with explicit permissions can see them
      if (app.hidden || app.restricted) {
        if (app.agentName) {
          // Check both edit (tile admin) and view permissions
          return canEditTile(app.agentName) || canViewTile(app.agentName);
        }
        // Hidden/restricted tiles without agentName are not visible to non-admins
        return false;
      }

      // Non-hidden active tiles are accessible to all users (no permission check)
      return true;
    })
    .sort((a, b) => {
      // Sort order:
      // 1. Insights Lab always first
      // 2. Public OmniAgent (non-hidden, non-restricted) — alphabetical
      // 3. Hidden OmniAgent (hidden, non-restricted) — alphabetical
      // 4. Restricted OmniAgent — alphabetical

      // Insights Lab pinned first
      if (a.agentName === 'insights_generation') return -1;
      if (b.agentName === 'insights_generation') return 1;

      const getGroup = (app: typeof a) => {
        if (app.restricted) return 2;
        if (app.hidden) return 1;
        return 0;
      };

      const groupA = getGroup(a);
      const groupB = getGroup(b);

      if (groupA !== groupB) return groupA - groupB;

      // Within same group, sort alphabetically by name
      return a.name.localeCompare(b.name);
    })
    .filter((app) => {
      // Filter by search query (name only)
      return app.name.toLowerCase().includes(searchQuery.toLowerCase());
    })
    .filter((app) => {
      // Filter by category
      if (activeCategory === 'all') return true;
      if (activeCategory === 'favorites') {
        return favorites.includes(app.id.toString());
      }
      return app.categories?.includes(activeCategory);
    });

  const displayedApps = filteredApps;

  // Show loading state while fetching permissions or agent types
  if (permissionsLoading || agentTypesLoading) {
    return (
      <div
        id="home-content"
        className="flex flex-1 text-slate-900 dark:text-white relative overflow-y-auto"
        style={{
          minHeight: 'calc(100vh - 4rem - var(--message-banner-height, 0px))',
        }}
      >
        <div className="container mx-auto px-6 py-12 relative z-10">
          {/* Header Section */}
          <div id="home-header" className="text-center mb-12">
            <div className="flex items-center justify-center gap-3 mb-4">
              <img
                src="/images/omniagent-logo-3d.png"
                alt="OmniAgent 3D Icon"
                className="h-20 w-20 object-contain"
              />
              <img
                src={
                  theme === 'dark'
                    ? '/images/omniagent-logo-dark.png'
                    : '/images/omniagent-logo-light.png'
                }
                alt="OmniAgent Logo"
                className="h-16 w-auto object-contain"
              />
            </div>

            <p className="text-lg text-slate-600 dark:text-slate-300 mb-8 font-medium">
              Configure once. Analyze everywhere. Act fast.
            </p>

            {/* Search Bar and Tabs Row */}
            <div className="max-w-5xl mx-auto mb-8">
              <div>
                <div className="flex flex-col lg:flex-row gap-4 lg:gap-6 items-center justify-center">
                  {/* Glass Search Bar */}
                  <div className="w-full lg:flex-1 lg:max-w-xl">
                    <div className="relative group">
                      <div className="absolute inset-0 bg-gradient-to-r from-[#00B14F]/20 to-emerald-400/20 rounded-lg blur opacity-75 group-hover:opacity-100 transition duration-300"></div>
                      <div className="relative backdrop-blur-md bg-white dark:bg-slate-800/30 rounded-lg border border-gray-200 dark:border-slate-700/30 shadow-xl">
                        <input
                          type="text"
                          className="w-full px-4 py-3 pl-12 rounded-lg bg-transparent text-slate-900 dark:text-white placeholder-slate-600 dark:placeholder-slate-400 border-0 focus:outline-none focus:ring-2 focus:ring-[#00B14F]/50"
                          placeholder="Search for OmniAgent here... (Example: Enigma)"
                          disabled
                        />
                        <div className="absolute inset-y-0 left-0 pl-4 flex items-center pointer-events-none">
                          <svg
                            className="h-5 w-5 text-slate-600 dark:text-slate-400 group-focus-within:text-[#00B14F] transition-colors duration-200"
                            fill="none"
                            stroke="currentColor"
                            viewBox="0 0 24 24"
                          >
                            <path
                              strokeLinecap="round"
                              strokeLinejoin="round"
                              strokeWidth="2"
                              d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"
                            />
                          </svg>
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Glass Tabs */}
                  <div className="w-full lg:w-auto flex justify-center items-center gap-3">
                    <div className="backdrop-blur-md bg-white/20 dark:bg-slate-800/20 rounded-2xl p-2 border border-white/20 dark:border-slate-700/30 shadow-xl">
                      <div className="flex space-x-2">
                        <button
                          disabled
                          className="relative px-6 py-3 rounded-xl font-medium transition-all duration-300 bg-[#00B14F] text-white shadow-lg shadow-[#00B14F]/25"
                        >
                          All Applications
                          <span className="ml-2 px-2 py-1 text-xs rounded-full bg-white/20 text-white">
                            ...
                          </span>
                        </button>
                        <button
                          disabled
                          className="relative px-6 py-3 rounded-xl font-medium transition-all duration-300 text-slate-700 dark:text-slate-300"
                        >
                          <svg
                            className="w-4 h-4 inline mr-2"
                            fill="none"
                            stroke="currentColor"
                            viewBox="0 0 24 24"
                          >
                            <path
                              strokeLinecap="round"
                              strokeLinejoin="round"
                              strokeWidth="2"
                              d="M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z"
                            />
                          </svg>
                          Favorites
                          <span className="ml-2 px-2 py-1 text-xs rounded-full bg-slate-200/50 dark:bg-slate-600/50 text-slate-600 dark:text-slate-400">
                            ...
                          </span>
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Loading Skeleton Grid */}
          <div id="home-grid" className="mb-12">
            <div className="max-w-6xl mx-auto">
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                {/* Show 6 loading skeleton cards */}
                {[...Array(6)].map((_, index) => (
                  <AppCard
                    key={`loading-${index}`}
                    id={0}
                    name="Loading Application"
                    description="Please wait while we fetch your available applications and permissions"
                    icon="/images/omniagent-logo-3d.png"
                    isFavorite={false}
                    onToggleFavorite={() => {}}
                    onClick={() => {}}
                    loading={true}
                  />
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // Determine if the error is a transient network/offline issue
  const isOfflineError =
    permissionsError != null && isNetworkError(permissionsError);

  // Only block the whole page when we have NO cached data at all (true first-load failure)
  if (permissionsError && !hasCachedData) {
    return (
      <div
        id="home-content"
        className="flex flex-1 text-slate-900 dark:text-white relative overflow-y-auto items-center justify-center"
        style={{
          minHeight: 'calc(100vh - 4rem - var(--message-banner-height, 0px))',
        }}
      >
        <div className="max-w-md text-center">
          <div className="backdrop-blur-md bg-white/90 dark:bg-slate-800/90 rounded-3xl p-8 border border-gray-200 dark:border-slate-700 shadow-xl">
            {isOfflineError ? (
              <>
                <div className="text-4xl mb-4">📡</div>
                <h3 className="text-lg font-semibold text-slate-800 dark:text-slate-100 mb-2">
                  You're offline
                </h3>
                <p className="text-slate-500 dark:text-slate-400 mb-6 text-sm">
                  OmniAgent couldn't load your apps. Check your internet connection —
                  this can happen after your laptop wakes from sleep or switches
                  networks.
                </p>
                <p className="text-slate-400 dark:text-slate-500 text-xs mb-6">
                  The page will refresh automatically when you're back online.
                </p>
              </>
            ) : (
              <>
                <div className="text-4xl mb-4">⚠️</div>
                <h3 className="text-lg font-semibold text-slate-800 dark:text-slate-100 mb-2">
                  Couldn't load your apps
                </h3>
                <p className="text-slate-500 dark:text-slate-400 mb-6 text-sm">
                  Something went wrong on our end. Please try again or reach out
                  in{' '}
                  <a
                    href="https://example.enterprise.slack.com/archives/C098RTY9RK2"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-[#00B14F] hover:underline"
                  >
                    #ask-omniagent
                  </a>{' '}
                  if the issue persists.
                </p>
              </>
            )}
            <button
              onClick={() => refetchPermissions()}
              className="bg-[#00B14F] hover:bg-[#009940] text-white px-5 py-2 rounded-lg transition-colors text-sm font-medium"
            >
              Try again
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div
      id="home-content"
      className="flex flex-1 text-slate-900 dark:text-white relative overflow-y-auto"
      style={{
        minHeight: 'calc(100vh - 4rem - var(--message-banner-height, 0px))',
      }}
    >
      {/* Non-blocking network status banner — shown when cached tiles are available */}
      {((!isOnline && hasCachedData) || wasOffline) && (
        <div
          style={{
            position: 'fixed',
            top: 'calc(4rem + var(--message-banner-height, 0px))',
            left: 0,
            right: 0,
            zIndex: 9998,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '8px 16px',
            fontSize: '0.875rem',
            fontWeight: 500,
            backdropFilter: 'blur(8px)',
            backgroundColor:
              wasOffline && isOnline
                ? 'rgba(16, 185, 129, 0.95)'
                : 'rgba(245, 158, 11, 0.95)',
            color: '#fff',
            transition: 'background-color 0.5s',
          }}
        >
          {wasOffline && isOnline ? (
            <span style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <svg
                width="16"
                height="16"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M5 13l4 4L19 7"
                />
              </svg>
              Back online — refreshing your apps…
            </span>
          ) : (
            <span style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <svg
                width="16"
                height="16"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M18.364 5.636a9 9 0 010 12.728M15.536 8.464a5 5 0 010 7.072M12 12h.01M8.464 15.536a5 5 0 010-7.072M5.636 18.364a9 9 0 010-12.728"
                />
              </svg>
              You're offline — showing cached apps. Reconnecting…
            </span>
          )}
        </div>
      )}

      <div className="container mx-auto px-6 py-12 relative z-10">
        {/* Header Section */}
        <div id="home-header" className="text-center mb-12">
          <div className="flex items-center justify-center gap-3 mb-4">
            <img
              src="/images/omniagent-logo-3d.png"
              alt="OmniAgent 3D Icon"
              className="h-20 w-20 object-contain"
            />
            <img
              src={
                theme === 'dark'
                  ? '/images/omniagent-logo-dark.png'
                  : '/images/omniagent-logo-light.png'
              }
              alt="OmniAgent Logo"
              className="h-16 w-auto object-contain"
            />
          </div>

          {/* Tagline */}
          <p className="text-lg text-slate-600 dark:text-slate-300 mb-8 font-medium">
            Configure once. Analyze everywhere. Act fast.
          </p>

          {/* Search Bar and Tabs Row */}
          <div className="max-w-5xl mx-auto mb-8">
            <div>
              <div className="flex flex-col lg:flex-row gap-4 lg:gap-6 items-center justify-center">
                {/* Glass Search Bar */}
                <div
                  id="tour-search-bar"
                  className="w-full lg:flex-1 lg:max-w-xl"
                >
                  <div className="relative group">
                    <div className="absolute inset-0 bg-gradient-to-r from-[#00B14F]/20 to-emerald-400/20 rounded-lg blur opacity-75 group-hover:opacity-100 transition duration-300"></div>
                    <div className="relative backdrop-blur-md bg-white dark:bg-slate-800/30 rounded-lg border border-gray-200 dark:border-slate-700/30 shadow-xl">
                      <input
                        type="text"
                        className="w-full px-4 py-3 pl-12 rounded-lg bg-transparent text-slate-900 dark:text-white placeholder-slate-600 dark:placeholder-slate-400 border-0 focus:outline-none focus:ring-2 focus:ring-[#00B14F]/50"
                        placeholder="Search for OmniAgent here... (Example: Enigma)"
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                      />
                      <div className="absolute inset-y-0 left-0 pl-4 flex items-center pointer-events-none">
                        <svg
                          className="h-5 w-5 text-slate-600 dark:text-slate-400 group-focus-within:text-[#00B14F] transition-colors duration-200"
                          fill="none"
                          stroke="currentColor"
                          viewBox="0 0 24 24"
                        >
                          <path
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            strokeWidth="2"
                            d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"
                          />
                        </svg>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Category Filter Pills */}
            <div className="flex justify-center mt-6">
              <div className="flex flex-wrap gap-3 justify-center">
                <button
                  onClick={() => setActiveCategory('all')}
                  className={`px-5 py-2.5 rounded-full font-medium text-sm transition-all duration-300 ${
                    activeCategory === 'all'
                      ? 'bg-[#00B14F] text-white shadow-lg shadow-[#00B14F]/25'
                      : 'backdrop-blur-md bg-white/40 dark:bg-slate-800/40 text-slate-700 dark:text-slate-300 border border-white/20 dark:border-slate-700/30 hover:bg-white/60 dark:hover:bg-slate-700/40'
                  }`}
                >
                  All
                  <span
                    className={`ml-2 px-2 py-0.5 text-xs rounded-full ${
                      activeCategory === 'all'
                        ? 'bg-white/20 text-white'
                        : 'bg-slate-200/50 dark:bg-slate-600/50 text-slate-600 dark:text-slate-400'
                    }`}
                  >
                    {getCategoryCount('all')}
                  </span>
                </button>
                {/* Favorites */}
                <button
                  onClick={() => setActiveCategory('favorites')}
                  className={`px-5 py-2.5 rounded-full font-medium text-sm transition-all duration-300 ${
                    activeCategory === 'favorites'
                      ? 'bg-[#00B14F] text-white shadow-lg shadow-[#00B14F]/25'
                      : 'backdrop-blur-md bg-white/40 dark:bg-slate-800/40 text-slate-700 dark:text-slate-300 border border-white/20 dark:border-slate-700/30 hover:bg-white/60 dark:hover:bg-slate-700/40'
                  }`}
                >
                  <svg
                    className="w-4 h-4 inline mr-1"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth="2"
                      d="M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z"
                    />
                  </svg>
                  Favorites
                  <span
                    className={`ml-2 px-2 py-0.5 text-xs rounded-full ${
                      activeCategory === 'favorites'
                        ? 'bg-white/20 text-white'
                        : 'bg-slate-200/50 dark:bg-slate-600/50 text-slate-600 dark:text-slate-400'
                    }`}
                  >
                    {favorites.length}
                  </span>
                </button>
                <button
                  onClick={() => setActiveCategory('quip')}
                  className={`px-5 py-2.5 rounded-full font-medium text-sm transition-all duration-300 ${
                    activeCategory === 'quip'
                      ? 'bg-[#00B14F] text-white shadow-lg shadow-[#00B14F]/25'
                      : 'backdrop-blur-md bg-white/40 dark:bg-slate-800/40 text-slate-700 dark:text-slate-300 border border-white/20 dark:border-slate-700/30 hover:bg-white/60 dark:hover:bg-slate-700/40'
                  }`}
                >
                  QuIP
                  <span
                    className={`ml-2 px-2 py-0.5 text-xs rounded-full ${
                      activeCategory === 'quip'
                        ? 'bg-white/20 text-white'
                        : 'bg-slate-200/50 dark:bg-slate-600/50 text-slate-600 dark:text-slate-400'
                    }`}
                  >
                    {getCategoryCount('quip')}
                  </span>
                </button>
                {/* FinLab - only show if user has access to at least one tile */}
                {hasAccessToCategory('finlab') && (
                  <button
                    onClick={() => setActiveCategory('finlab')}
                    className={`px-5 py-2.5 rounded-full font-medium text-sm transition-all duration-300 ${
                      activeCategory === 'finlab'
                        ? 'bg-[#00B14F] text-white shadow-lg shadow-[#00B14F]/25'
                        : 'backdrop-blur-md bg-white/40 dark:bg-slate-800/40 text-slate-700 dark:text-slate-300 border border-white/20 dark:border-slate-700/30 hover:bg-white/60 dark:hover:bg-slate-700/40'
                    }`}
                  >
                    FinLab
                    <span
                      className={`ml-2 px-2 py-0.5 text-xs rounded-full ${
                        activeCategory === 'finlab'
                          ? 'bg-white/20 text-white'
                          : 'bg-slate-200/50 dark:bg-slate-600/50 text-slate-600 dark:text-slate-400'
                      }`}
                    >
                      {getCategoryCount('finlab')}
                    </span>
                  </button>
                )}
                {/* People Team - only show if user has access to at least one tile */}
                {hasAccessToCategory('peopleteam') && (
                  <button
                    onClick={() => setActiveCategory('peopleteam')}
                    className={`px-5 py-2.5 rounded-full font-medium text-sm transition-all duration-300 ${
                      activeCategory === 'peopleteam'
                        ? 'bg-[#00B14F] text-white shadow-lg shadow-[#00B14F]/25'
                        : 'backdrop-blur-md bg-white/40 dark:bg-slate-800/40 text-slate-700 dark:text-slate-300 border border-white/20 dark:border-slate-700/30 hover:bg-white/60 dark:hover:bg-slate-700/40'
                    }`}
                  >
                    People Team
                    <span
                      className={`ml-2 px-2 py-0.5 text-xs rounded-full ${
                        activeCategory === 'peopleteam'
                          ? 'bg-white/20 text-white'
                          : 'bg-slate-200/50 dark:bg-slate-600/50 text-slate-600 dark:text-slate-400'
                      }`}
                    >
                      {getCategoryCount('peopleteam')}
                    </span>
                  </button>
                )}
                {/* Experiments - only show if user has access to at least one tile */}
                {hasAccessToCategory('experiments') && (
                  <button
                    onClick={() => setActiveCategory('experiments')}
                    className={`px-5 py-2.5 rounded-full font-medium text-sm transition-all duration-300 ${
                      activeCategory === 'experiments'
                        ? 'bg-[#00B14F] text-white shadow-lg shadow-[#00B14F]/25'
                        : 'backdrop-blur-md bg-white/40 dark:bg-slate-800/40 text-slate-700 dark:text-slate-300 border border-white/20 dark:border-slate-700/30 hover:bg-white/60 dark:hover:bg-slate-700/40'
                    }`}
                  >
                    Experiments
                    <span
                      className={`ml-2 px-2 py-0.5 text-xs rounded-full ${
                        activeCategory === 'experiments'
                          ? 'bg-white/20 text-white'
                          : 'bg-slate-200/50 dark:bg-slate-600/50 text-slate-600 dark:text-slate-400'
                      }`}
                    >
                      {getCategoryCount('experiments')}
                    </span>
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* QuIP Category Header - Show when QuIP category is selected */}
        {activeCategory === 'quip' && (
          <div className="text-center mb-8">
            <h2 className="text-2xl font-bold text-slate-900 dark:text-white mb-2">
              Welcome to QuIP - Qualitative Insights Portal
            </h2>
            <p className="text-lg text-slate-600 dark:text-slate-300">
              Your one-stop platform for qualitative insights across Enterprise.
              Unlock the full value of every chat and text feedback.
            </p>
          </div>
        )}

        {/* Grid Layout */}
        <div
          id="tour-app-grid"
          className="mb-12 text-center items-center justify-center flex flex-col"
        >
          <div className="max-w-6xl mx-auto">
            {displayedApps.length === 0 ? (
              <div className="text-center py-20">
                <div className="backdrop-blur-md bg-white/10 dark:bg-slate-800/10 rounded-3xl p-12 border border-white/20 dark:border-slate-700/30 shadow-xl max-w-md mx-auto">
                  <p className="text-lg text-slate-500 dark:text-slate-400">
                    {activeCategory === 'favorites'
                      ? 'No favorite applications yet.'
                      : searchQuery
                        ? 'Try adjusting your search terms.'
                        : 'No applications available. Contact your administrator if you believe this is an error.'}
                  </p>
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                {displayedApps.map((app) => (
                  <AppCard
                    key={app.agentName || `ext-${app.id}`}
                    id={app.id}
                    name={app.name}
                    description={app.description}
                    icon={app.icon}
                    isFavorite={favorites.includes(app.id.toString())}
                    onToggleFavorite={toggleFavorite}
                    onClick={() => handleTileClick(app.path)}
                    tourId={app.id === 1 ? 'tour-insights-card' : undefined}
                  />
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Dashboard Tour for new users */}
      <Tour
        open={isTourOpen}
        onClose={handleTourClose}
        steps={dashboardTourSteps}
      />
    </div>
  );
};

Home.displayName = 'Home';

export default Home;
