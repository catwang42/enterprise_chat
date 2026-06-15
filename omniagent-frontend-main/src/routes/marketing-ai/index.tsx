import React, { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ConfigProvider, theme as antdTheme } from '@duxton-web/ui';
import { getBaseUrl } from '@helpers/utilsHelper';
import { useTheme } from '@context/ThemeContext';
import { getUserInfo } from '@utils/auth';
import type { UserInfo } from '@utils/auth';
import { marketingAiColorPrimary } from './marketing-ai-theme';
import './marketing-ai-tokens.css';
import type {
  ActionType,
  ContentVariant,
  FormData,
  RecFilters,
  RecSort,
  Recommendation,
  Step,
} from './types';
import HomePage from './home/HomePage';
import EnergonForm from './energon/EnergonForm';
import MystiqueProForm from './mystique-pro/MystiqueProForm-plain';
import MystiqueProRecommendations from './mystique-pro/MystiqueProRecommendations-plain';
import MystiqueProResults from './mystique-pro/MystiqueProResults-plain';

export const MARKETING_AI_PATH = '/marketing-ai';
/** @deprecated use MARKETING_AI_PATH */
export const COMMS_COMPASS_PATH = MARKETING_AI_PATH;

// ── Product mapping helpers ───────────────────────────────────────────────────

const FALLBACK_MAPPING: Record<
  string,
  Record<string, { 'Product Offerings': string[] }>
> = {
  Singapore: {
    Food: {
      'Product Offerings': [
        'Enterprise Dine Out Deals',
        'ServiceFood Saver Delivery',
        'ServiceFood Group Order',
        'ServiceFood 5-Star',
      ],
    },
    Mart: { 'Product Offerings': ['EnterpriseMart'] },
    Transport: {
      'Product Offerings': [
        'Enterprise Share',
        'Enterprise Advance Booking',
        'Enterprise Family Account',
        'PremiumRide Premium',
      ],
    },
    ServiceUnlimited: { 'Product Offerings': ['ServiceUnlimited'] },
  },
  Malaysia: {
    Food: {
      'Product Offerings': [
        'ServiceFood Group Order',
        'ServiceFood Saver Delivery',
        'ServiceFood Dine Out Deals',
        'ServiceFood 5-Star',
        'Enterprise Signatures',
      ],
    },
    Mart: { 'Product Offerings': ['EnterpriseMart'] },
    Transport: { 'Product Offerings': ['PremiumRide Saver'] },
    ServiceUnlimited: { 'Product Offerings': ['ServiceUnlimited'] },
  },
  Philippines: {
    Food: {
      'Product Offerings': [
        'ServiceFood Group Order',
        'ServiceFood Saver Delivery',
        'Enterprise Signatures',
      ],
    },
    Mart: { 'Product Offerings': ['EnterpriseMart'] },
    Transport: {
      'Product Offerings': [
        'PremiumRide Premium',
        'PremiumRide Saver',
        'Enterprise Advance Booking',
        'ServiceShare',
      ],
    },
  },
  Thailand: {
    Food: {
      'Product Offerings': [
        'ServiceFood Group Order',
        'ServiceFood Saver Delivery',
        'ServiceFood 5-Star',
        'Enterprise Dine Out Deals',
      ],
    },
    Mart: { 'Product Offerings': ['EnterpriseMart'] },
    Transport: {
      'Product Offerings': ['PremiumRide', 'PremiumRide Premium', 'ServiceShare'],
    },
  },
};

const VERTICAL_ORDER = [
  'Food',
  'Mart',
  'Omnicommerce',
  'Digital Goods',
  'Transport',
  'ServiceUnlimited',
] as const;

function sortVerticalKeys(keys: string[]): string[] {
  const rank = new Map<string, number>(VERTICAL_ORDER.map((v, i) => [v, i]));
  return [...keys].sort((a, b) => {
    const ra = rank.has(a) ? rank.get(a)! : 1000;
    const rb = rank.has(b) ? rank.get(b)! : 1000;
    if (ra !== rb) return ra - rb;
    return a.localeCompare(b);
  });
}

function generateEnergonReportId(): string {
  const now = new Date();
  const date = now.toISOString().slice(0, 10).replace(/-/g, '');
  const time = now.toTimeString().slice(0, 8).replace(/:/g, '');
  const bytes = new Uint8Array(5);
  crypto.getRandomValues(bytes);
  const suffix = Array.from(bytes)
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('')
    .slice(0, 9);
  return `${date}-${time}-${suffix}`;
}

function getPromoDisplay(pt: string | undefined): string {
  if (!pt || pt === 'no_promo' || pt === 'None') return 'No Promo';
  return pt.charAt(0).toUpperCase() + pt.slice(1).replace(/_/g, ' ');
}

// ── Component ─────────────────────────────────────────────────────────────────

export default function MarketingAiPage() {
  const { theme } = useTheme();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const maColorPrimary = marketingAiColorPrimary(theme);

  // ── Navigation state ──────────────────────────────────────────────────────
  const [currentStep, setCurrentStep] = useState<Step>('home');

  // ── Form state ────────────────────────────────────────────────────────────
  const [formData, setFormData] = useState<FormData>({
    country: '',
    vertical: '',
    productOffering: '',
    campaignObjective: '',
    promoMechanics: '',
    additionalContext: '',
    mode: 'performance_based',
  });

  // ── Product mapping ───────────────────────────────────────────────────────
  const [productMapping, setProductMapping] = useState<
    Record<string, Record<string, { 'Product Offerings': string[] }>>
  >({});
  const [productMappingLoading, setProductMappingLoading] = useState(true);

  // ── Content Buddy state ───────────────────────────────────────────────────
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [contentVariants, setContentVariants] = useState<ContentVariant[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedRecommendations, setSelectedRecommendations] = useState<
    Set<string>
  >(new Set());
  const [recFilters, setRecFilters] = useState<RecFilters>({
    valueProp: '',
    tone: '',
    promoType: '',
    persona: '',
  });
  const [recSort, setRecSort] = useState<RecSort>({
    column: 'open_rate',
    direction: 'desc',
  });
  const [recNumVariants, setRecNumVariants] = useState<Record<string, number>>(
    {},
  );
  const [expandedExplanations, setExpandedExplanations] = useState<Set<number>>(
    new Set(),
  );

  // ── Energon state ─────────────────────────────────────────────────────────
  const [reportError, setReportError] = useState<string | null>(null);

  // ── Landing page state ────────────────────────────────────────────────────
  const [userName, setUserName] = useState<string>('');
  const [promptIndex] = useState(() => Math.floor(Math.random() * 12));

  // ── Derived: cascading dropdowns ──────────────────────────────────────────
  const countries = Object.keys(productMapping).sort();
  const verticals =
    formData.country && productMapping[formData.country]
      ? sortVerticalKeys(Object.keys(productMapping[formData.country]))
      : [];
  const productOfferings =
    formData.country &&
    formData.vertical &&
    productMapping[formData.country]?.[formData.vertical]?.['Product Offerings']
      ? productMapping[formData.country][formData.vertical]['Product Offerings']
      : [];

  // ── Derived: filtered/sorted recommendations ──────────────────────────────
  const filteredAndSortedRecs = (() => {
    let list = [...recommendations];
    if (recFilters.valueProp)
      list = list.filter((r) => r.value_proposition === recFilters.valueProp);
    if (recFilters.tone)
      list = list.filter((r) => r.primary_tone === recFilters.tone);
    if (recFilters.promoType)
      list = list.filter(
        (r) => getPromoDisplay(r.promo_type) === recFilters.promoType,
      );
    if (recFilters.persona)
      list = list.filter(
        (r) => (r.user_segment_type || 'All Users') === recFilters.persona,
      );
    list.sort((a, b) => {
      const mult = recSort.direction === 'desc' ? -1 : 1;
      switch (recSort.column) {
        case 'value_proposition':
        case 'primary_tone':
        case 'promo_type':
        case 'user_segment_type': {
          const aVal = (a[recSort.column as keyof Recommendation] ?? '')
            .toString()
            .toLowerCase();
          const bVal = (b[recSort.column as keyof Recommendation] ?? '')
            .toString()
            .toLowerCase();
          return mult * (aVal < bVal ? -1 : aVal > bVal ? 1 : 0);
        }
        case 'sent_count':
        case 'open_rate': {
          const aVal = (a[recSort.column as keyof Recommendation] ??
            0) as number;
          const bVal = (b[recSort.column as keyof Recommendation] ??
            0) as number;
          return mult * (aVal - bVal);
        }
        default:
          return 0;
      }
    });
    return list;
  })();

  // ── Effects ───────────────────────────────────────────────────────────────

  // Initialize currentStep from URL query parameter if present
  useEffect(() => {
    const stepParam = searchParams.get('step');
    if (
      stepParam === 'comms-report-form' ||
      stepParam === 'form' ||
      stepParam === 'inputs' ||
      stepParam === 'results'
    ) {
      setCurrentStep(stepParam);
    }
  }, [searchParams]);

  useEffect(() => {
    const fetchUser = async () => {
      try {
        const userInfo = await getUserInfo();
        if (userInfo.authenticated) {
          const authenticatedUser = userInfo as UserInfo;
          const displayName =
            authenticatedUser.name || authenticatedUser.username || '';
          setUserName(displayName.split(' ')[0]);
        }
      } catch {
        // silently fail; greeting will just omit the name
      }
    };
    fetchUser();
  }, []);

  useEffect(() => {
    const fetchConfig = async () => {
      try {
        const baseUrl = getBaseUrl();
        const response = await fetch(`${baseUrl}/api/comms-compass/config`, {
          credentials: 'include',
        });
        if (response.ok) {
          const data = await response.json();
          if (data.mapping && Object.keys(data.mapping).length > 0) {
            setProductMapping(data.mapping);
            setProductMappingLoading(false);
            return;
          }
        }
      } catch {
        // Fall through to fallback
      }
      setProductMapping(FALLBACK_MAPPING);
      setProductMappingLoading(false);
    };
    fetchConfig();
  }, []);

  // ── Scroll to top on step change ────────────────────────────────────────────
  const scrollContainerRef = React.useRef<HTMLDivElement>(null);
  useEffect(() => {
    // Reset scroll on every step change — covers both the inner
    // container and any ancestor that might be scrolling.
    window.scrollTo(0, 0);
    document.documentElement.scrollTop = 0;
    if (scrollContainerRef.current) {
      scrollContainerRef.current.scrollTop = 0;
    }
  }, [currentStep]);

  // ── Handlers ──────────────────────────────────────────────────────────────

  const handleFormChange = (field: keyof FormData, value: string) => {
    setFormData((prev) => ({ ...prev, [field]: value }));
  };

  const handleActionClick = (action: ActionType) => {
    if (action === 'content-buddy') {
      setCurrentStep('form');
    } else if (action === 'comms-report') {
      setCurrentStep('comms-report-form');
    }
  };

  const handleGenerateReport = () => {
    if (!formData.country || !formData.vertical || !formData.productOffering) {
      setReportError('Please select Country, Vertical, and Product Offering.');
      return;
    }
    setReportError(null);
    const reportId = generateEnergonReportId();
    navigate(`/marketing-ai/energon/shared/${reportId}`, {
      state: {
        country: formData.country,
        vertical: formData.vertical,
        productOffering: formData.productOffering,
        energonReportId: reportId,
      },
    });
  };

  const isFormValid =
    !productMappingLoading &&
    !!formData.country &&
    !!formData.vertical &&
    !!formData.productOffering &&
    !!formData.campaignObjective &&
    !!formData.promoMechanics &&
    !!formData.additionalContext;

  const handleProceed = async () => {
    if (!isFormValid) return;
    setRecommendations([]);
    setSelectedRecommendations(new Set());
    setContentVariants([]);
    setError(null);
    setCurrentStep('inputs');
    await fetchRecommendations();
  };

  const fetchRecommendations = async () => {
    setLoading(true);
    setError(null);
    try {
      const baseUrl = getBaseUrl();
      const response = await fetch(
        `${baseUrl}/api/comms-compass/recommendations`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({
            country: formData.country,
            vertical: formData.vertical,
            product_offering: formData.productOffering,
            campaign_objective: formData.campaignObjective,
            promo_mechanics: formData.promoMechanics,
            additional_context: formData.additionalContext,
          }),
        },
      );
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        const msg =
          errorData.detail ||
          errorData.error ||
          `HTTP ${response.status}: Failed to fetch recommendations`;
        throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
      }
      const data = await response.json();
      if (data.success) {
        const recs = data.recommendations ?? [];
        setRecommendations(recs);
        setRecNumVariants({});
        if (recs.length === 0) {
          setError(
            data.message ||
              'No recommendations found for this combination. Try different country, vertical, or product offering.',
          );
        }
      } else {
        throw new Error(data.error || 'Failed to fetch recommendations');
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to fetch recommendations',
      );
    } finally {
      setLoading(false);
    }
  };

  const handleGenerateContent = async () => {
    const selected = filteredAndSortedRecs.filter((rec) =>
      selectedRecommendations.has(rec.id),
    );
    if (selected.length === 0) {
      setError('Please select at least one recommendation before generating.');
      return;
    }
    setLoading(true);
    setError(null);
    setCurrentStep('results');
    try {
      const baseUrl = getBaseUrl();
      const body = {
        country: formData.country,
        vertical: formData.vertical,
        product_offering: formData.productOffering,
        campaign_objective: formData.campaignObjective,
        promo_mechanics: formData.promoMechanics,
        additional_context: formData.additionalContext,
        mode: formData.mode,
        selected_recommendations:
          formData.mode === 'performance_based'
            ? selected.map((rec) => ({
                valueProposition: rec.value_proposition,
                primaryTone: rec.primary_tone,
                secondaryTone: rec.secondary_tone,
                urgency: rec.urgency,
                userSegmentType: rec.user_segment_type || 'All Users',
                promoType: rec.promo_type || 'no_promo',
                numVariants: recNumVariants[rec.id] ?? rec.num_variants ?? 3,
                openRate: rec.open_rate,
                sentCount: rec.sent_count,
              }))
            : undefined,
      };
      const response = await fetch(`${baseUrl}/api/comms-compass/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify(body),
      });
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        const msg =
          errorData.detail ||
          errorData.error ||
          `HTTP ${response.status}: Failed to generate content`;
        throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
      }
      const data = await response.json();
      if (data.success && data.variants) {
        setContentVariants(data.variants);
        setExpandedExplanations(new Set());
      } else if (
        data.success &&
        (!data.variants || data.variants.length === 0)
      ) {
        setContentVariants([]);
        setError(
          'No content variants were generated. Try selecting different recommendations or adjusting your campaign context.',
        );
      } else {
        throw new Error(data.error || 'Failed to generate content');
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to generate content',
      );
    } finally {
      setLoading(false);
    }
  };

  const handleReset = () => {
    setFormData({
      country: '',
      vertical: '',
      productOffering: '',
      campaignObjective: '',
      promoMechanics: '',
      additionalContext: '',
      mode: 'performance_based',
    });
    setRecommendations([]);
    setContentVariants([]);
    setSelectedRecommendations(new Set());
    setRecNumVariants({});
    setRecFilters({ valueProp: '', tone: '', promoType: '', persona: '' });
    setError(null);
    setCurrentStep('home');
  };

  const handleBackToRecommendations = () => {
    setContentVariants([]);
    setError(null);
    setLoading(false);
    setCurrentStep('inputs');
  };

  const escapeCsvField = (val: string | number | undefined): string => {
    const s = String(val ?? '');
    const needsQuotes = /[",\n\r]/.test(s);
    return needsQuotes ? `"${s.replace(/"/g, '""')}"` : `"${s}"`;
  };

  const handleExportCSV = () => {
    const header =
      'Country,Vertical,Product Offering,Value Proposition,Tone,Promo Type,User Segment,Variant #,Push Title,Title Length,Push Message,Message Length,AI Explanation';
    const getPromoDisplayLocal = (pt: string | undefined) => {
      if (!pt || pt === 'no_promo' || pt === 'None') return 'No Promo';
      return pt.charAt(0).toUpperCase() + pt.slice(1).replace(/_/g, ' ');
    };
    const groups = contentVariants.reduce<Map<string, ContentVariant[]>>(
      (acc, v) => {
        const key = [
          v.recommendation?.value_proposition ?? '',
          v.recommendation?.primary_tone ?? '',
          v.recommendation?.user_segment_type ?? '',
          v.recommendation?.promo_type ?? '',
          String(v.recommendation?.open_rate ?? ''),
          String(v.recommendation?.sent_count ?? ''),
        ].join('|');
        if (!acc.has(key)) acc.set(key, []);
        acc.get(key)!.push(v);
        return acc;
      },
      new Map(),
    );
    const rows: string[] = [header];
    Array.from(groups.values()).forEach((variants) => {
      const rec = variants[0]?.recommendation;
      variants.forEach((v, i) => {
        rows.push(
          [
            escapeCsvField(formData.country),
            escapeCsvField(formData.vertical),
            escapeCsvField(formData.productOffering),
            escapeCsvField(rec?.value_proposition),
            escapeCsvField(rec?.primary_tone),
            escapeCsvField(getPromoDisplayLocal(rec?.promo_type)),
            escapeCsvField(rec?.user_segment_type ?? 'All Users'),
            escapeCsvField(i + 1),
            escapeCsvField(v.push_title),
            escapeCsvField(v.push_title?.length ?? 0),
            escapeCsvField(v.push_message),
            escapeCsvField(v.push_message?.length ?? 0),
            escapeCsvField(v.explanation),
          ].join(','),
        );
      });
    });
    const csv = rows.join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `generation_output_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const toggleRecommendation = (id: string) => {
    setSelectedRecommendations((prev) => {
      const newSet = new Set(prev);
      if (newSet.has(id)) {
        newSet.delete(id);
      } else if (newSet.size >= 3) {
        return prev;
      } else {
        newSet.add(id);
      }
      return newSet;
    });
  };

  const toggleExplanation = (idx: number) => {
    setExpandedExplanations((prev) => {
      const next = new Set(prev);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  // ── Render ────────────────────────────────────────────────────────────────

  return (
    <ConfigProvider
      theme={{
        algorithm:
          theme === 'dark'
            ? antdTheme.darkAlgorithm
            : antdTheme.defaultAlgorithm,
        token: { colorPrimary: maColorPrimary },
      }}
    >
      <div
        className="marketing-ai flex flex-col flex-1 text-slate-900 dark:text-white relative w-full"
        style={{
          minHeight: 'calc(100vh - 4rem - var(--message-banner-height, 0px))',
        }}
      >
        <div
          ref={scrollContainerRef}
          className={`flex flex-col flex-1 min-h-0 ${currentStep === 'home' ? 'overflow-y-auto' : 'overflow-y-auto'}`}
        >
          {currentStep === 'home' && (
            <div className="w-full px-6 pt-6 pb-4 flex items-start justify-center">
              <div className="w-full max-w-6xl">
                <HomePage
                  userName={userName}
                  promptIndex={promptIndex}
                  onActionClick={handleActionClick}
                />
              </div>
            </div>
          )}

          {currentStep === 'comms-report-form' && (
            <EnergonForm
              formData={formData}
              countries={countries}
              verticals={verticals}
              productOfferings={productOfferings}
              productMappingLoading={productMappingLoading}
              reportError={reportError}
              onFormChange={(field, value) => {
                handleFormChange(field, value);
                if (field !== 'productOffering') setReportError(null);
              }}
              onBack={() => {
                setReportError(null);
                setCurrentStep('home');
              }}
              onGenerateReport={handleGenerateReport}
            />
          )}

          {currentStep === 'form' && (
            <div className="w-full p-6">
              <MystiqueProForm
                formData={formData}
                countries={countries}
                verticals={verticals}
                productOfferings={productOfferings}
                productMappingLoading={productMappingLoading}
                formValid={isFormValid}
                onFormChange={handleFormChange}
                onBack={() => setCurrentStep('home')}
                onProceed={handleProceed}
                onReset={handleReset}
              />
            </div>
          )}

          {currentStep === 'inputs' && (
            <div className="w-full p-6">
              <MystiqueProRecommendations
                formData={formData}
                recommendations={recommendations}
                filteredAndSortedRecs={filteredAndSortedRecs}
                loading={loading}
                error={error}
                selectedRecommendations={selectedRecommendations}
                recFilters={recFilters}
                recSort={recSort}
                recNumVariants={recNumVariants}
                onBack={() => setCurrentStep('form')}
                onGenerateContent={handleGenerateContent}
                onToggleRecommendation={toggleRecommendation}
                onSetRecFilters={setRecFilters}
                onSetRecSort={setRecSort}
                onSetRecNumVariants={setRecNumVariants}
                onRetry={fetchRecommendations}
              />
            </div>
          )}

          {currentStep === 'results' && (
            <div className="w-full p-6">
              <MystiqueProResults
                formData={formData}
                contentVariants={contentVariants}
                loading={loading}
                error={error}
                expandedExplanations={expandedExplanations}
                onBack={handleBackToRecommendations}
                onRetry={handleGenerateContent}
                onExportCSV={handleExportCSV}
                onReset={handleReset}
                onToggleExplanation={toggleExplanation}
              />
            </div>
          )}
        </div>
      </div>
    </ConfigProvider>
  );
}
