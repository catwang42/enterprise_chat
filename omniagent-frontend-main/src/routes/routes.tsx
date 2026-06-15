import { Navigate, Outlet, RouteObject } from 'react-router-dom';
import { ProtectedRoute } from '@web-platform/oauth-client';

import { AgentType } from '@src/types/chat';
import ProtectedTileRoute from '@components/ProtectedTileRoute';

// Layouts
import HomeLayout from '@src/layouts/HomeLayout';
import ChatLayout from '@src/layouts/ChatLayout';
import FunnelyticsLayout from '@src/layouts/FunnelyticsLayout';

// Pages
import LoginPage, { LOGIN_PATH } from './login';
import HomePage, { HOME_PATH } from './home';
import SkillLibraryPage, { SKILL_LIBRARY_PATH } from './skill-library';
import NotFoundPage, { NOT_FOUND_PATH } from './not-found';
import SharedConversationPage, { SHARED_CHAT_PATH } from './shared-chat';
import SharedFilesPage, { SHARED_FILES_PATH } from './shared-files';
import MessageBannersAdminPage, {
  MESSAGE_BANNERS_ADMIN_PATH,
} from './admin/message-banners';
import AdminPage, { ADMIN_PATH } from './admin';
import { QUALISIGHT_PATH } from './qualisight';
import QualiSightMyAnalysesPage from './qualisight/my-analyses';
import QualiSightAnalysisPage from './qualisight/analysis';
import QualiSightResultsPage from './qualisight/results';
import QualiSightVisualizationPage from './qualisight/visualization';
import QualiSightSharedPage from './qualisight/shared';
import QualiSightFaqPage from './qualisight/faq';
import Umonte, { MONTE_PATH } from './monte';
import VeritasPage, { VERITAS_PATH } from './veritas';
// Chat routes use ChatLayout with per-route handle configs
import CountryInsightsChatPage, {
  COUNTRY_INSIGHTS_CHAT_PATH,
  defaultApp as countryInsightsDefaultApp,
  welcomeConfig as countryInsightsWelcomeConfig,
} from './country-insights';
import FinsightChatPage, {
  FINSIGHT_CHAT_PATH,
  defaultApp as finsightDefaultApp,
  welcomeConfig as finsightWelcomeConfig,
} from './finsight';
import GeoPOIChatPage, {
  GEO_POI_CHAT_PATH,
  defaultApp as geoPOIDefaultApp,
} from './geo-poi';
import InsightsChatPage, {
  INSIGHTS_CHAT_PATH,
  defaultApp as insightsDefaultApp,
  welcomeConfig as insightsWelcomeConfig,
} from './insights';
import InsightsDataAgentChatPage, {
  INSIGHTS_DATA_AGENT_CHAT_PATH,
  defaultApp as insightsDataAgentDefaultApp,
  welcomeConfig as insightsDataAgentWelcomeConfig,
} from './insights-data-agent';
import InstrumentationValidatorChatPage, {
  INSTRUMENTATION_VALIDATOR_CHAT_PATH,
  defaultApp as instrumentationValidatorDefaultApp,
  welcomeConfig as instrumentationValidatorWelcomeConfig,
} from './instrumentation-validator';
import MedallionArchitectureChatPage, {
  MEDALLION_ARCHITECTURE_CHAT_PATH,
  defaultApp as medallionArchitectureDefaultApp,
  welcomeConfig as medallionArchitectureWelcomeConfig,
} from './medallion-architecture';
import MarketMuseChatPage, {
  MARKETMUSE_CHAT_PATH,
  defaultApp as marketMuseDefaultApp,
  welcomeConfig as marketMuseWelcomeConfig,
} from './marketmuse';
import StatSignChatPage, {
  STATSIG_CHAT_PATH,
  defaultApp as statsigDefaultApp,
  welcomeConfig as statsigWelcomeConfig,
} from './statsig';
import DataQualityGeneratorChatPage, {
  DATA_QUALITY_GENERATOR_CHAT_PATH,
  defaultApp as dataQualityGeneratorDefaultApp,
  welcomeConfig as dataQualityGeneratorWelcomeConfig,
} from './data-quality-generator';
import ContextIQChatPage, {
  CONTEXTIQ_CHAT_PATH,
  defaultApp as contextIQDefaultApp,
  welcomeConfig as contextIQWelcomeConfig,
} from './contextiq';
import CortanaChatPage, {
  CORTANA_CHAT_PATH,
  defaultApp as cortanaDefaultApp,
  welcomeConfig as cortanaWelcomeConfig,
} from './cortana';
import CortanaTestChatPage, {
  CORTANA_TEST_CHAT_PATH,
  defaultApp as cortana_testDefaultApp,
  welcomeConfig as cortana_testWelcomeConfig,
} from './cortana-test';

import MI6ChatPage, {
  MI6_CHAT_PATH,
  defaultApp as mi6DefaultApp,
  welcomeConfig as mi6WelcomeConfig,
} from './mi6';
import FinDataChimpChatPage, {
  FINDATA_CHIMP_CHAT_PATH,
  defaultApp as finDataChimpDefaultApp,
  welcomeConfig as finDataChimpWelcomeConfig,
} from './findata-chimp';
import JarvisChatPage, {
  JARVIS_CHAT_PATH,
  defaultApp as jarvisDefaultApp,
  welcomeConfig as jarvisWelcomeConfig,
} from './jarvis';
import JarvisThailandChatPage, {
  JARVIS_THAILAND_CHAT_PATH,
  defaultApp as jarvisThailandDefaultApp,
  welcomeConfig as jarvisThailandWelcomeConfig,
} from './jarvis-thailand';
import ContractLabChatPage, {
  CONTRACTLAB_CHAT_PATH,
  defaultApp as contractLabDefaultApp,
  welcomeConfig as contractLabWelcomeConfig,
} from './contractlab';
import GFBBIHubChatPage, {
  GFB_BI_HUB_CHAT_PATH,
  defaultApp as gfbBIHubDefaultApp,
  welcomeConfig as gfbBIHubWelcomeConfig,
} from './gfb-bi-hub';
import CXSelfServeChatPage, {
  CX_SELF_SERVE_CHAT_PATH,
  defaultApp as cxSelfServeDefaultApp,
  welcomeConfig as cxSelfServeWelcomeConfig,
} from './cx-self-serve';
import ExpediteChatPage, {
  EXPEDITE_CHAT_PATH,
  defaultApp as expediteDefaultApp,
  welcomeConfig as expediteWelcomeConfig,
} from './expedite';
import ACEInsightsLabChatPage, {
  ACE_INSIGHTS_LAB_CHAT_PATH,
  defaultApp as aceInsightsLabDefaultApp,
  welcomeConfig as aceInsightsLabWelcomeConfig,
} from './ace-insights-lab';
import CortanaDev1ChatPage, {
  CORTANA_DEV_1_CHAT_PATH,
  defaultApp as cortanaDev1DefaultApp,
  welcomeConfig as cortanaDev1WelcomeConfig,
} from './cortana-dev-1';
import CortanaDev2ChatPage, {
  CORTANA_DEV_2_CHAT_PATH,
  defaultApp as cortanaDev2DefaultApp,
  welcomeConfig as cortanaDev2WelcomeConfig,
} from './cortana-dev-2';
import CortanaDev3ChatPage, {
  CORTANA_DEV_3_CHAT_PATH,
  defaultApp as cortanaDev3DefaultApp,
  welcomeConfig as cortanaDev3WelcomeConfig,
} from './cortana-dev-3';
import SnoopyChatPage, {
  SNOOPY_CHAT_PATH,
  defaultApp as snoopyDefaultApp,
  welcomeConfig as snoopyWelcomeConfig,
} from './snoopy';
import MarketInsightsHuntingFarmingChatPage, {
  MARKET_INSIGHTS_HUNTING_FARMING_CHAT_PATH,
  defaultApp as marketInsightsHuntingFarmingDefaultApp,
  welcomeConfig as marketInsightsHuntingFarmingWelcomeConfig,
} from './market-insights-hunting-farming';
import FulfilmentAnalyticsChatPage, {
  FULFILMENT_ANALYTICS_CHAT_PATH,
  defaultApp as fulfilmentAnalyticsDefaultApp,
  welcomeConfig as fulfilmentAnalyticsWelcomeConfig,
} from './fulfilment-analytics';
import FulfilmentAgentChatPage, {
  FULFILMENT_AGENT_CHAT_PATH,
  defaultApp as fulfilmentAgentDefaultApp,
  welcomeConfig as fulfilmentAgentWelcomeConfig,
} from './fulfilment-agent';
import { EVALS_AGENT_CHAT_PATH } from './evals-agent';
import CampaignPulseChatPage, {
  CAMPAIGN_PULSE_CHAT_PATH,
  defaultApp as campaignPulseDefaultApp,
  welcomeConfig as campaignPulseWelcomeConfig,
} from './campaign-pulse';
import LendingInsightsLabChatPage, {
  LENDING_INSIGHTS_LAB_CHAT_PATH,
  defaultApp as lendingInsightsLabDefaultApp,
  welcomeConfig as lendingInsightsLabWelcomeConfig,
} from './lending-insights-lab';
import PaymentInsightsLabChatPage, {
  PAYMENT_INSIGHTS_LAB_CHAT_PATH,
  defaultApp as paymentInsightsLabDefaultApp,
  welcomeConfig as paymentInsightsLabWelcomeConfig,
} from './payment-insights-lab';
// Funnelytics uses custom layout
import FunnelyticsPage, { FUNNELYTICS_PATH } from './funnelytics';
// Top40 Impact Score Card
import Top40ScoreCardPage, { TOP40_SCORECARD_PATH } from './top40-scorecard';
import EvalsRunnerPage, { EVALS_RUNNER_PATH } from './evals-runner';
import Top40AdminPage from './top40-scorecard/AdminPanel';
import FunnelyticsBuildPage from './funnelytics/build-page/index';
import FunnelyticsExplorePage from './funnelytics/explore/index';
import FunnelyticsFAQPage from './funnelytics/faq/index';
import FunnelyticsSharedPage from './funnelytics/shared/index';
import FunnelyticsHeatMapPage from './funnelytics/heat-map-page/index';

import MarketingAiPage, { MARKETING_AI_PATH } from './marketing-ai';
import EnergonSharedReportPage from './marketing-ai/energon/shared/EnergonReport';

export const routes: RouteObject[] = [
  {
    path: LOGIN_PATH,
    element: <LoginPage />,
  },
  {
    path: HOME_PATH,
    element: <ProtectedRoute element={<HomeLayout />} />,
    children: [
      {
        index: true,
        element: <HomePage />,
      },
      {
        path: MESSAGE_BANNERS_ADMIN_PATH,
        element: <MessageBannersAdminPage />,
      },
      {
        path: ADMIN_PATH,
        element: <AdminPage />,
      },
      {
        path: TOP40_SCORECARD_PATH,
        element: (
          <ProtectedTileRoute agentName="top40_scorecard">
            <Top40ScoreCardPage />
          </ProtectedTileRoute>
        ),
      },
      {
        path: `${TOP40_SCORECARD_PATH}/admin`,
        element: (
          <ProtectedTileRoute agentName="top40_scorecard">
            <Top40AdminPage />
          </ProtectedTileRoute>
        ),
      },
      {
        path: EVALS_RUNNER_PATH,
        element: <EvalsRunnerPage />,
      },
    ],
  },
  {
    path: QUALISIGHT_PATH,
    element: <ProtectedRoute element={<HomeLayout />} />,
    children: [
      {
        index: true,
        element: <QualiSightAnalysisPage />,
      },
      {
        path: 'my-analyses',
        element: <QualiSightMyAnalysesPage />,
      },
      {
        path: 'analysis',
        element: <QualiSightAnalysisPage />,
      },
      {
        path: 'results/:analysisId',
        element: <QualiSightResultsPage />,
      },
      {
        path: 'results/:analysisId/visualization',
        element: <QualiSightVisualizationPage />,
      },
      {
        path: 'shared/:shareToken',
        element: <QualiSightSharedPage />,
      },
      {
        path: 'faq',
        element: <QualiSightFaqPage />,
      },
    ],
  },

  {
    path: MONTE_PATH,
    element: <ProtectedRoute element={<HomeLayout />} />,
    children: [
      {
        index: true,
        element: <Umonte />,
      },
    ],
  },

  {
    path: VERITAS_PATH,
    element: <ProtectedRoute element={<HomeLayout />} />,
    children: [
      {
        index: true,
        element: <VeritasPage />,
      },
    ],
  },

  {
    element: <ProtectedRoute element={<ChatLayout />} />,
    children: [
      {
        path: INSIGHTS_CHAT_PATH,
        element: <InsightsChatPage />,
        handle: {
          chatConfig: {
            appName: 'Insights Lab',
            agentName: 'insights_generation',
            defaultAgentType: AgentType.INSIGHTS_GENERATION,
            recentSessionsKey: 'insights_recent_sessions',
            adkSessionIdsKey: 'insights_adk_session_ids',
            pageType: 'insights',
            defaultApp: insightsDefaultApp,
            welcomeConfig: insightsWelcomeConfig,
          },
        },
      },
      {
        path: INSIGHTS_DATA_AGENT_CHAT_PATH,
        element: <InsightsDataAgentChatPage />,
        handle: {
          chatConfig: {
            appName: 'Insights powered by Data Agent',
            agentName: 'insights_data_agent',
            defaultAgentType: AgentType.INSIGHTS_DATA_AGENT,
            recentSessionsKey: 'insights_data_agent_recent_sessions',
            adkSessionIdsKey: 'insights_data_agent_adk_session_ids',
            pageType: 'insights-data-agent',
            defaultApp: insightsDataAgentDefaultApp,
            welcomeConfig: insightsDataAgentWelcomeConfig,
            useDataAgentLockedDisplay: true,
            hideTemperature: true,
          },
        },
      },
      {
        path: COUNTRY_INSIGHTS_CHAT_PATH,
        element: <CountryInsightsChatPage />,
        handle: {
          chatConfig: {
            appName: 'Country Insights',
            agentName: 'country_insights',
            defaultAgentType: AgentType.COUNTRY_INSIGHTS,
            recentSessionsKey: 'country_insights_recent_sessions',
            adkSessionIdsKey: 'country_insights_adk_session_ids',
            pageType: 'country-insights',
            defaultApp: countryInsightsDefaultApp,
            welcomeConfig: countryInsightsWelcomeConfig,
          },
        },
      },
      {
        path: INSTRUMENTATION_VALIDATOR_CHAT_PATH,
        element: <InstrumentationValidatorChatPage />,
        handle: {
          chatConfig: {
            appName: 'Instrumentation Validator',
            agentName: 'instrumentation_validator',
            defaultAgentType: AgentType.INSTRUMENTATION_VALIDATOR,
            recentSessionsKey: 'instrumentation_validator_recent_sessions',
            adkSessionIdsKey: 'instrumentation_validator_adk_session_ids',
            pageType: 'instrumentation-validator',
            defaultApp: instrumentationValidatorDefaultApp,
            welcomeConfig: instrumentationValidatorWelcomeConfig,
          },
        },
      },
      {
        path: MEDALLION_ARCHITECTURE_CHAT_PATH,
        element: <MedallionArchitectureChatPage />,
        handle: {
          chatConfig: {
            appName: 'Medallion Architecture',
            agentName: 'medallion_architecture',
            defaultAgentType: AgentType.MEDALLION_ARCHITECTURE,
            recentSessionsKey: 'medallion_architecture_recent_sessions',
            adkSessionIdsKey: 'medallion_architecture_adk_session_ids',
            pageType: 'medallion-architecture',
            defaultApp: medallionArchitectureDefaultApp,
            welcomeConfig: medallionArchitectureWelcomeConfig,
          },
        },
      },
      {
        path: FINSIGHT_CHAT_PATH,
        element: (
          <ProtectedTileRoute agentName="finsight">
            <FinsightChatPage />
          </ProtectedTileRoute>
        ),
        handle: {
          chatConfig: {
            appName: 'Finsight',
            agentName: 'finsight',
            defaultAgentType: AgentType.FINSIGHT,
            recentSessionsKey: 'finsight_recent_sessions',
            adkSessionIdsKey: 'finsight_adk_session_ids',
            pageType: 'finsight',
            defaultApp: finsightDefaultApp,
            welcomeConfig: finsightWelcomeConfig,
            restricted: true,
          },
        },
      },
      {
        path: GEO_POI_CHAT_PATH,
        element: <GeoPOIChatPage />,
        handle: {
          chatConfig: {
            appName: 'Geo POI',
            agentName: 'geo_poi',
            defaultAgentType: AgentType.GEO_POI,
            recentSessionsKey: 'geo_poi_recent_sessions',
            adkSessionIdsKey: 'geo_poi_adk_session_ids',
            pageType: 'geo-poi',
            defaultApp: geoPOIDefaultApp,
          },
        },
      },
      {
        path: MARKETMUSE_CHAT_PATH,
        element: <MarketMuseChatPage />,
        handle: {
          chatConfig: {
            appName: 'MarketMuse',
            agentName: 'marketmuse',
            defaultAgentType: AgentType.MARKETMUSE,
            recentSessionsKey: 'marketmuse_recent_sessions',
            adkSessionIdsKey: 'marketmuse_adk_session_ids',
            pageType: 'marketmuse',
            defaultApp: marketMuseDefaultApp,
            welcomeConfig: marketMuseWelcomeConfig,
          },
        },
      },
      {
        path: STATSIG_CHAT_PATH,
        element: <StatSignChatPage />,
        handle: {
          chatConfig: {
            appName: 'StatSig',
            agentName: 'statsig',
            defaultAgentType: AgentType.STATSIG,
            recentSessionsKey: 'statsig_recent_sessions',
            adkSessionIdsKey: 'statsig_adk_session_ids',
            pageType: 'statsig',
            defaultApp: statsigDefaultApp,
            welcomeConfig: statsigWelcomeConfig,
          },
        },
      },
      {
        path: CORTANA_CHAT_PATH,
        element: (
          <ProtectedTileRoute agentName="cortana">
            <CortanaChatPage />
          </ProtectedTileRoute>
        ),
        handle: {
          chatConfig: {
            appName: 'Cortana',
            agentName: 'cortana',
            defaultAgentType: AgentType.CORTANA,
            recentSessionsKey: 'cortana_recent_sessions',
            adkSessionIdsKey: 'cortana_adk_session_ids',
            pageType: 'cortana',
            defaultApp: cortanaDefaultApp,
            welcomeConfig: cortanaWelcomeConfig,
            restricted: true,
          },
        },
      },
      {
        path: CORTANA_TEST_CHAT_PATH,
        element: (
          <ProtectedTileRoute agentName="cortana_test">
            <CortanaTestChatPage />
          </ProtectedTileRoute>
        ),
        handle: {
          chatConfig: {
            appName: 'Cortana Test',
            agentName: 'cortana_test',
            defaultAgentType: AgentType.CORTANA_TEST,
            recentSessionsKey: 'cortana-test_recent_sessions',
            adkSessionIdsKey: 'cortana-test_adk_session_ids',
            pageType: 'cortana-test',
            defaultApp: cortana_testDefaultApp,
            welcomeConfig: cortana_testWelcomeConfig,
            restricted: true,
          },
        },
      },
      {
        path: MI6_CHAT_PATH,
        element: (
          <ProtectedTileRoute agentName="mi6">
            <MI6ChatPage />
          </ProtectedTileRoute>
        ),
        handle: {
          chatConfig: {
            appName: 'MI6',
            agentName: 'mi6',
            defaultAgentType: AgentType.MI6,
            recentSessionsKey: 'mi6_recent_sessions',
            adkSessionIdsKey: 'mi6_adk_session_ids',
            pageType: 'mi6',
            defaultApp: mi6DefaultApp,
            welcomeConfig: mi6WelcomeConfig,
            restricted: true,
          },
        },
      },
      {
        path: FINDATA_CHIMP_CHAT_PATH,
        element: (
          <ProtectedTileRoute agentName="findata_chimp">
            <FinDataChimpChatPage />
          </ProtectedTileRoute>
        ),
        handle: {
          chatConfig: {
            appName: 'FinData Chimp',
            agentName: 'findata_chimp',
            defaultAgentType: AgentType.FINDATA_CHIMP,
            recentSessionsKey: 'findata_chimp_recent_sessions',
            adkSessionIdsKey: 'findata_chimp_adk_session_ids',
            pageType: 'findata-chimp',
            defaultApp: finDataChimpDefaultApp,
            welcomeConfig: finDataChimpWelcomeConfig,
            restricted: true,
          },
        },
      },

      {
        path: JARVIS_CHAT_PATH,
        element: <JarvisChatPage />,
        handle: {
          chatConfig: {
            appName: 'Jarvis',
            agentName: 'jarvis',
            defaultAgentType: AgentType.JARVIS,
            recentSessionsKey: 'jarvis_recent_sessions',
            adkSessionIdsKey: 'jarvis_adk_session_ids',
            pageType: 'jarvis',
            defaultApp: jarvisDefaultApp,
            welcomeConfig: jarvisWelcomeConfig,
          },
        },
      },

      {
        path: JARVIS_THAILAND_CHAT_PATH,
        element: <JarvisThailandChatPage />,
        handle: {
          chatConfig: {
            appName: 'Jarvis Thailand',
            agentName: 'jarvis_thailand',
            defaultAgentType: AgentType.JARVIS_THAILAND,
            recentSessionsKey: 'jarvis-thailand_recent_sessions',
            adkSessionIdsKey: 'jarvis-thailand_adk_session_ids',
            pageType: 'jarvis-thailand',
            defaultApp: jarvisThailandDefaultApp,
            welcomeConfig: jarvisThailandWelcomeConfig,
          },
        },
      },

      {
        path: DATA_QUALITY_GENERATOR_CHAT_PATH,
        element: <DataQualityGeneratorChatPage />,
        handle: {
          chatConfig: {
            appName: 'Data Quality Generator',
            agentName: 'data_quality_generator',
            defaultAgentType: AgentType.DATA_QUALITY_GENERATOR,
            recentSessionsKey: 'data_quality_generator_recent_sessions',
            adkSessionIdsKey: 'data_quality_generator_adk_session_ids',
            pageType: 'data-quality-generator',
            defaultApp: dataQualityGeneratorDefaultApp,
            welcomeConfig: dataQualityGeneratorWelcomeConfig,
          },
        },
      },
      {
        path: CONTEXTIQ_CHAT_PATH,
        element: <ContextIQChatPage />,
        handle: {
          chatConfig: {
            appName: 'ContextIQ',
            agentName: 'contextiq',
            defaultAgentType: AgentType.CONTEXTIQ,
            recentSessionsKey: 'contextiq_recent_sessions',
            adkSessionIdsKey: 'contextiq_adk_session_ids',
            pageType: 'contextiq',
            defaultApp: contextIQDefaultApp,
            welcomeConfig: contextIQWelcomeConfig,
          },
        },
      },
      {
        path: CONTRACTLAB_CHAT_PATH,
        element: (
          <ProtectedTileRoute agentName="contractlab">
            <ContractLabChatPage />
          </ProtectedTileRoute>
        ),
        handle: {
          chatConfig: {
            appName: 'ContractLab',
            agentName: 'contractlab',
            defaultAgentType: AgentType.CONTRACTLAB,
            recentSessionsKey: 'contractlab_recent_sessions',
            adkSessionIdsKey: 'contractlab_adk_session_ids',
            pageType: 'contractlab',
            defaultApp: contractLabDefaultApp,
            welcomeConfig: contractLabWelcomeConfig,
            restricted: true,
          },
        },
      },
      {
        path: GFB_BI_HUB_CHAT_PATH,
        element: <GFBBIHubChatPage />,
        handle: {
          chatConfig: {
            appName: 'GFB BI Hub',
            agentName: 'gfb_bi_hub',
            defaultAgentType: AgentType.GFB_BI_HUB,
            recentSessionsKey: 'gfb_bi_hub_recent_sessions',
            adkSessionIdsKey: 'gfb_bi_hub_adk_session_ids',
            pageType: 'gfb-bi-hub',
            defaultApp: gfbBIHubDefaultApp,
            welcomeConfig: gfbBIHubWelcomeConfig,
          },
        },
      },
      {
        path: CX_SELF_SERVE_CHAT_PATH,
        element: <CXSelfServeChatPage />,
        handle: {
          chatConfig: {
            appName: 'CX Self Serve',
            agentName: 'cx_self_serve',
            defaultAgentType: AgentType.CX_SELF_SERVE,
            recentSessionsKey: 'cx_self_serve_recent_sessions',
            adkSessionIdsKey: 'cx_self_serve_adk_session_ids',
            pageType: 'cx-self-serve',
            defaultApp: cxSelfServeDefaultApp,
            welcomeConfig: cxSelfServeWelcomeConfig,
          },
        },
      },
      {
        path: EXPEDITE_CHAT_PATH,
        element: <ExpediteChatPage />,
        handle: {
          chatConfig: {
            appName: 'Expedite',
            agentName: 'expedite',
            defaultAgentType: AgentType.EXPEDITE,
            recentSessionsKey: 'expedite_recent_sessions',
            adkSessionIdsKey: 'expedite_adk_session_ids',
            pageType: 'expedite',
            defaultApp: expediteDefaultApp,
            welcomeConfig: expediteWelcomeConfig,
          },
        },
      },
      {
        path: ACE_INSIGHTS_LAB_CHAT_PATH,
        element: <ACEInsightsLabChatPage />,
        handle: {
          chatConfig: {
            appName: 'ACE Insights Lab',
            agentName: 'ace_insights_lab',
            defaultAgentType: AgentType.ACE_INSIGHTS_LAB,
            recentSessionsKey: 'ace_insights_lab_recent_sessions',
            adkSessionIdsKey: 'ace_insights_lab_adk_session_ids',
            pageType: 'ace-insights-lab',
            defaultApp: aceInsightsLabDefaultApp,
            welcomeConfig: aceInsightsLabWelcomeConfig,
          },
        },
      },
      {
        path: CORTANA_DEV_1_CHAT_PATH,
        element: (
          <ProtectedTileRoute agentName="cortana_dev_1">
            <CortanaDev1ChatPage />
          </ProtectedTileRoute>
        ),
        handle: {
          chatConfig: {
            appName: 'Cortana Dev 1',
            agentName: 'cortana_dev_1',
            defaultAgentType: AgentType.CORTANA_DEV_1,
            recentSessionsKey: 'cortana_dev_1_recent_sessions',
            adkSessionIdsKey: 'cortana_dev_1_adk_session_ids',
            pageType: 'cortana-dev-1',
            defaultApp: cortanaDev1DefaultApp,
            welcomeConfig: cortanaDev1WelcomeConfig,
            restricted: true,
          },
        },
      },
      {
        path: CORTANA_DEV_2_CHAT_PATH,
        element: (
          <ProtectedTileRoute agentName="cortana_dev_2">
            <CortanaDev2ChatPage />
          </ProtectedTileRoute>
        ),
        handle: {
          chatConfig: {
            appName: 'Cortana Dev 2',
            agentName: 'cortana_dev_2',
            defaultAgentType: AgentType.CORTANA_DEV_2,
            recentSessionsKey: 'cortana_dev_2_recent_sessions',
            adkSessionIdsKey: 'cortana_dev_2_adk_session_ids',
            pageType: 'cortana-dev-2',
            defaultApp: cortanaDev2DefaultApp,
            welcomeConfig: cortanaDev2WelcomeConfig,
            restricted: true,
          },
        },
      },
      {
        path: CORTANA_DEV_3_CHAT_PATH,
        element: (
          <ProtectedTileRoute agentName="cortana_dev_3">
            <CortanaDev3ChatPage />
          </ProtectedTileRoute>
        ),
        handle: {
          chatConfig: {
            appName: 'Cortana Dev 3',
            agentName: 'cortana_dev_3',
            defaultAgentType: AgentType.CORTANA_DEV_3,
            recentSessionsKey: 'cortana_dev_3_recent_sessions',
            adkSessionIdsKey: 'cortana_dev_3_adk_session_ids',
            pageType: 'cortana-dev-3',
            defaultApp: cortanaDev3DefaultApp,
            welcomeConfig: cortanaDev3WelcomeConfig,
            restricted: true,
          },
        },
      },
      {
        path: SNOOPY_CHAT_PATH,
        element: <SnoopyChatPage />,
        handle: {
          chatConfig: {
            appName: 'Snoop-y',
            agentName: 'snoopy',
            defaultAgentType: AgentType.SNOOPY,
            recentSessionsKey: 'snoopy_recent_sessions',
            adkSessionIdsKey: 'snoopy_adk_session_ids',
            pageType: 'snoopy',
            defaultApp: snoopyDefaultApp,
            welcomeConfig: snoopyWelcomeConfig,
          },
        },
      },
      {
        path: MARKET_INSIGHTS_HUNTING_FARMING_CHAT_PATH,
        element: (
          <ProtectedTileRoute agentName="market_insights_hunting_farming">
            <MarketInsightsHuntingFarmingChatPage />
          </ProtectedTileRoute>
        ),
        handle: {
          chatConfig: {
            appName: 'Market Insights - Hunting & Farming',
            agentName: 'market_insights_hunting_farming',
            defaultAgentType: AgentType.MARKET_INSIGHTS_HUNTING_FARMING,
            recentSessionsKey:
              'market_insights_hunting_farming_recent_sessions',
            adkSessionIdsKey: 'market_insights_hunting_farming_adk_session_ids',
            pageType: 'market-insights-hunting-farming',
            defaultApp: marketInsightsHuntingFarmingDefaultApp,
            welcomeConfig: marketInsightsHuntingFarmingWelcomeConfig,
            restricted: true,
          },
        },
      },
      {
        path: FULFILMENT_ANALYTICS_CHAT_PATH,
        element: <FulfilmentAnalyticsChatPage />,
        handle: {
          chatConfig: {
            appName: 'Fulfilment Analytics',
            agentName: 'fulfilment_analytics',
            defaultAgentType: AgentType.FULFILMENT_ANALYTICS,
            recentSessionsKey: 'fulfilment_analytics_recent_sessions',
            adkSessionIdsKey: 'fulfilment_analytics_adk_session_ids',
            pageType: 'fulfilment-analytics',
            defaultApp: fulfilmentAnalyticsDefaultApp,
            welcomeConfig: fulfilmentAnalyticsWelcomeConfig,
          },
        },
      },
      {
        path: FULFILMENT_AGENT_CHAT_PATH,
        element: <FulfilmentAgentChatPage />,
        handle: {
          chatConfig: {
            appName: 'Fulfilment Agent',
            agentName: 'fulfilment_agent',
            defaultAgentType: AgentType.FULFILMENT_AGENT,
            recentSessionsKey: 'fulfilment_agent_recent_sessions',
            adkSessionIdsKey: 'fulfilment_agent_adk_session_ids',
            pageType: 'fulfilment-agent',
            defaultApp: fulfilmentAgentDefaultApp,
            welcomeConfig: fulfilmentAgentWelcomeConfig,
          },
        },
      },
      {
        path: CAMPAIGN_PULSE_CHAT_PATH,
        element: <CampaignPulseChatPage />,
        handle: {
          chatConfig: {
            appName: 'CampaignPulse',
            agentName: 'campaign_pulse',
            defaultAgentType: AgentType.CAMPAIGN_PULSE,
            recentSessionsKey: 'campaign_pulse_recent_sessions',
            adkSessionIdsKey: 'campaign_pulse_adk_session_ids',
            pageType: 'campaign-pulse',
            defaultApp: campaignPulseDefaultApp,
            welcomeConfig: campaignPulseWelcomeConfig,
          },
        },
      },
      {
        path: LENDING_INSIGHTS_LAB_CHAT_PATH,
        element: <LendingInsightsLabChatPage />,
        handle: {
          chatConfig: {
            appName: 'Lending Insights Lab',
            agentName: 'lending_insights_lab',
            defaultAgentType: AgentType.LENDING_INSIGHTS_LAB,
            recentSessionsKey: 'lending_insights_lab_recent_sessions',
            adkSessionIdsKey: 'lending_insights_lab_adk_session_ids',
            pageType: 'lending-insights-lab',
            defaultApp: lendingInsightsLabDefaultApp,
            welcomeConfig: lendingInsightsLabWelcomeConfig,
          },
        },
      },
      {
        path: PAYMENT_INSIGHTS_LAB_CHAT_PATH,
        element: <PaymentInsightsLabChatPage />,
        handle: {
          chatConfig: {
            appName: 'Payment Insights Lab',
            agentName: 'payment_insights_lab',
            defaultAgentType: AgentType.PAYMENT_INSIGHTS_LAB,
            recentSessionsKey: 'payment_insights_lab_recent_sessions',
            adkSessionIdsKey: 'payment_insights_lab_adk_session_ids',
            pageType: 'payment-insights-lab',
            defaultApp: paymentInsightsLabDefaultApp,
            welcomeConfig: paymentInsightsLabWelcomeConfig,
          },
        },
      },
    ],
  },
  {
    element: <ProtectedRoute element={<FunnelyticsLayout />} />,
    children: [
      {
        path: FUNNELYTICS_PATH,
        element: <FunnelyticsPage />,
      },
      {
        path: `${FUNNELYTICS_PATH}/build`,
        element: <FunnelyticsBuildPage />,
      },
      {
        path: `${FUNNELYTICS_PATH}/explore`,
        element: <FunnelyticsExplorePage />,
      },
      {
        path: `${FUNNELYTICS_PATH}/faq`,
        element: <FunnelyticsFAQPage />,
      },
      {
        path: `${FUNNELYTICS_PATH}/heat-map`,
        element: <FunnelyticsHeatMapPage />,
      },
      {
        path: `${FUNNELYTICS_PATH}/shared/:shareToken`,
        element: <FunnelyticsSharedPage />,
      },
    ],
  },
  {
    path: MARKETING_AI_PATH,
    element: <ProtectedRoute element={<HomeLayout />} />,
    children: [
      {
        index: true,
        element: <MarketingAiPage />,
      },
      {
        path: 'energon',
        element: <MarketingAiPage />,
      },
      {
        path: 'energon/shared/:energonReportId',
        element: <EnergonSharedReportPage />,
      },
    ],
  },
  {
    path: SKILL_LIBRARY_PATH,
    element: <ProtectedRoute element={<SkillLibraryPage />} />,
  },
  {
    path: SHARED_CHAT_PATH,
    element: <SharedConversationPage />,
  },
  {
    path: SHARED_FILES_PATH,
    element: <SharedFilesPage />,
  },
  {
    path: EVALS_AGENT_CHAT_PATH,
    element: <Navigate to={EVALS_RUNNER_PATH} replace />,
  },
  // DYNAMIC ROUTE FOR ALL CHAT AGENTS (temporarily disabled — ADW-11490)
  // This catch-all route handles agents via backend API config
  // Specific routes above take precedence over this dynamic route
  // {
  //   path: '/:routePath',
  //   element: <ProtectedRoute element={<ChatLayout />} />,
  // },
  {
    path: NOT_FOUND_PATH,
    element: <NotFoundPage />,
  },
];
