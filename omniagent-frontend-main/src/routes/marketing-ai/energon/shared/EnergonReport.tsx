import { useEffect, useRef, useState } from 'react';
import { useParams, useNavigate, useLocation } from 'react-router-dom';
import {
  ExclamationCircleIcon,
  ArrowLeftIcon,
  ClipboardDocumentIcon,
  CheckIcon,
  ExclamationTriangleIcon,
  DocumentTextIcon,
  ChartBarIcon,
  MagnifyingGlassIcon,
  Bars3Icon,
  GlobeAltIcon,
  RectangleStackIcon,
  TagIcon,
  CalendarDaysIcon,
  ClockIcon,
} from '@heroicons/react/24/outline';
import { getBaseUrl } from '@helpers/utilsHelper';
import { MARKETING_AI_PATH } from '../..';
import '../../marketing-ai-tokens.css';
import './EnergonReport.css';

export const ENERGON_SHARED_PATH = `${MARKETING_AI_PATH}/energon/shared`;

// ─── Constants ────────────────────────────────────────────────────────────────

const NAV_SECTIONS = [
  {
    id: 'executive-summary',
    label: 'Executive Summary',
    Icon: DocumentTextIcon,
  },
  { id: 'comms-overview', label: 'Metrics Overview', Icon: ChartBarIcon },
  {
    id: 'content-deep-dive',
    label: 'Content Deep-Dive',
    Icon: MagnifyingGlassIcon,
  },
] as const;

type SectionId = (typeof NAV_SECTIONS)[number]['id'];

// ─── Loading steps ────────────────────────────────────────────────────────────

const LOADING_STEPS = [
  {
    id: 'connect',
    label: 'Connecting to data sources',
    description: 'Establishing a secure connection to campaign data...',
  },
  {
    id: 'fetch',
    label: 'Fetching last 6 months of data',
    description: 'Retrieving performance data from the last 6 months...',
  },
  {
    id: 'analyse',
    label: 'Generating AI insights',
    description: 'Analysing engagement patterns and content effectiveness...',
  },
  {
    id: 'prepare',
    label: 'Preparing your report',
    description:
      'Compiling findings and formatting your personalised report...',
  },
];

const STEP_PROGRESS: Record<number, number> = {
  0: 0,
  1: 18,
  2: 45,
  3: 72,
  4: 90,
};
const POLL_INTERVAL_MS = 5000;

// ─── Types ────────────────────────────────────────────────────────────────────

interface GenerationRouteState {
  country: string;
  vertical: string;
  productOffering: string;
  energonReportId: string;
}

interface ReportData {
  energon_report_id: string;
  country: string;
  vertical: string;
  product_offering: string;
  analysis_start_date: string;
  analysis_end_date: string;
  generated_by: string;
  generated_at: string;
  report_html: string;
}

/** Format a date string (YYYY-MM-DD, ISO 8601, etc.) into "7 Apr 2026" style. */
function formatDateHuman(raw: string): string {
  if (!raw) return '';
  try {
    // For YYYY-MM-DD strings, parse as local date (not UTC) by replacing hyphens
    const d = raw.includes('T')
      ? new Date(raw)
      : new Date(raw.replace(/-/g, '/'));
    if (Number.isNaN(d.getTime())) return raw;
    return d.toLocaleDateString('en-GB', {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
    });
  } catch {
    return raw;
  }
}

/** Format an ISO timestamp into "9 Apr 2026 · 07:07 PM" in local timezone. */
function formatTimestamp(raw: string): string {
  if (!raw) return '';
  try {
    const d = new Date(raw);
    if (Number.isNaN(d.getTime())) return raw;
    const date = d.toLocaleDateString('en-GB', {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
    });
    const time = d.toLocaleTimeString('en-US', {
      hour: '2-digit',
      minute: '2-digit',
      hour12: true,
    });
    return `${date} · ${time}`;
  } catch {
    return raw;
  }
}

// ─── Component ───────────────────────────────────────────────────────────────

export default function EnergonReport() {
  const { energonReportId } = useParams<{ energonReportId: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const baseUrl = getBaseUrl();

  const routeState = location.state as GenerationRouteState | null;
  const isGenerationMode = !!(
    routeState?.country && routeState?.energonReportId === energonReportId
  );

  // ── State ──────────────────────────────────────────────────────────────────
  const [loadingStep, setLoadingStep] = useState(0);
  const [report, setReport] = useState<ReportData | null>(null);
  const [status, setStatus] = useState<
    'generating' | 'polling' | 'success' | 'failed'
  >('generating');
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [activeSection, setActiveSection] =
    useState<SectionId>('executive-summary');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [detectedSections, setDetectedSections] = useState<SectionId[] | null>(
    null,
  );

  const stepTimersRef = useRef<ReturnType<typeof setTimeout>[]>([]);
  const pollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pollAttemptsRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const iframeRef = useRef<HTMLIFrameElement>(null);
  const sectionInitialisedRef = useRef(false);

  // ── Lock body scroll for this full-screen page ────────────────────────────
  useEffect(() => {
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = prev;
    };
  }, []);

  // ── Section show/hide ──────────────────────────────────────────────────────
  useEffect(() => {
    if (!report) return;
    const iframe = iframeRef.current;
    if (!iframe) return;

    const apply = (attempt = 0) => {
      try {
        const doc = iframe.contentDocument;
        if (!doc?.body) {
          if (attempt < 8) setTimeout(() => apply(attempt + 1), 200);
          return;
        }

        const show = (el: HTMLElement | null) => {
          if (el) {
            // eslint-disable-next-line no-param-reassign
            el.style.display = '';
          }
        };
        const hide = (el: HTMLElement | null) => {
          if (el) {
            // eslint-disable-next-line no-param-reassign
            el.style.display = 'none';
          }
        };

        const composerSections = doc.querySelectorAll(
          '.report-section[data-section-id]',
        );
        const isComposer = composerSections.length > 0;

        if (isComposer) {
          const sectionMap: Record<string, string[]> = {
            'executive-summary': ['executive_summary'],
            'comms-overview': ['comms_overview'],
            'content-deep-dive': ['content_deep_dive'],
          };
          const visible = new Set(sectionMap[activeSection] ?? []);
          composerSections.forEach((el) => {
            const sid =
              (el as HTMLElement).getAttribute('data-section-id') ?? '';
            // eslint-disable-next-line no-param-reassign
            (el as HTMLElement).style.display = visible.has(sid) ? '' : 'none';
          });
        } else {
          const execEl = doc.getElementById(
            'executive-summary-section',
          ) as HTMLElement | null;
          const detailedEl = doc.getElementById(
            'detailed-analysis-section',
          ) as HTMLElement | null;
          const section2El = doc.getElementById(
            'section-content-deep-dive',
          ) as HTMLElement | null;

          if (!execEl || !detailedEl) {
            if (attempt < 8) setTimeout(() => apply(attempt + 1), 200);
            return;
          }

          if (activeSection === 'executive-summary') {
            show(execEl);
            hide(detailedEl);
          } else if (activeSection === 'comms-overview') {
            hide(execEl);
            show(detailedEl);
            if (section2El) {
              let phase: 'show' | 'hide' = 'show';
              Array.from(detailedEl.children).forEach((child) => {
                const el = child as HTMLElement;
                if (el === section2El || el.contains(section2El))
                  phase = 'hide';
                el.style.display = phase === 'show' ? '' : 'none';
              });
            }
          } else if (activeSection === 'content-deep-dive') {
            hide(execEl);
            show(detailedEl);
            if (section2El) {
              let phase: 'hide' | 'show' = 'hide';
              Array.from(detailedEl.children).forEach((child) => {
                const el = child as HTMLElement;
                if (el === section2El || el.contains(section2El))
                  phase = 'show';
                el.style.display = phase === 'show' ? '' : 'none';
              });
            }
          }
        }
      } catch (_) {
        /* cross-origin guard */
      }
    };

    setTimeout(() => apply(), 150);
  }, [activeSection, report]);

  // ── Detect sections in the report HTML ────────────────────────────────────
  const detectSections = () => {
    const doc = iframeRef.current?.contentDocument;
    if (!doc?.body) return;
    try {
      const composerSections = doc.querySelectorAll(
        '.report-section[data-section-id]',
      );
      const isComposer = composerSections.length > 0;
      const available: SectionId[] = [];
      if (isComposer) {
        const sectionIds = new Set(
          Array.from(composerSections).map((el) =>
            el.getAttribute('data-section-id'),
          ),
        );
        if (sectionIds.has('executive_summary'))
          available.push('executive-summary');
        if (sectionIds.has('comms_overview')) available.push('comms-overview');
        if (sectionIds.has('content_deep_dive'))
          available.push('content-deep-dive');
      } else {
        if (doc.getElementById('executive-summary-section'))
          available.push('executive-summary');
        if (doc.getElementById('detailed-analysis-section'))
          available.push('comms-overview');
        if (doc.getElementById('section-content-deep-dive'))
          available.push('content-deep-dive');
      }
      if (available.length > 0) {
        setDetectedSections(available);
        if (!sectionInitialisedRef.current) {
          // First successful detection: always land on Executive Summary if present.
          sectionInitialisedRef.current = true;
          setActiveSection(
            available.includes('executive-summary')
              ? 'executive-summary'
              : available[0],
          );
        } else {
          // Retry calls: preserve whatever the user has already selected.
          setActiveSection((prev) =>
            available.includes(prev) ? prev : available[0],
          );
        }
      }
    } catch (_) {
      /* cross-origin guard */
    }
  };

  const handleIframeLoad = () => {
    detectSections();
    setTimeout(detectSections, 500);
    setTimeout(detectSections, 1500);
  };

  // ── Progress step timers ───────────────────────────────────────────────────
  function startStepTimers() {
    stepTimersRef.current.forEach(clearTimeout);
    const t1 = setTimeout(() => setLoadingStep((s) => Math.max(s, 1)), 0);
    const t2 = setTimeout(() => setLoadingStep((s) => Math.max(s, 2)), 4000);
    const t3 = setTimeout(() => setLoadingStep((s) => Math.max(s, 3)), 9000);
    const t4 = setTimeout(() => setLoadingStep((s) => Math.max(s, 4)), 15000);
    stepTimersRef.current = [t1, t2, t3, t4];
  }
  function clearStepTimers() {
    stepTimersRef.current.forEach(clearTimeout);
    stepTimersRef.current = [];
  }

  // ── Polling ────────────────────────────────────────────────────────────────
  function schedulePoll(id: string) {
    if (pollTimerRef.current) clearTimeout(pollTimerRef.current);
    pollTimerRef.current = setTimeout(() => pollReport(id), POLL_INTERVAL_MS);
  }

  const MAX_POLL_ATTEMPTS = 36;

  async function pollReport(id: string) {
    pollAttemptsRef.current += 1;
    if (pollAttemptsRef.current > MAX_POLL_ATTEMPTS) {
      setStatus('failed');
      setError('Report generation timed out. Please try again.');
      return;
    }
    try {
      const res = await fetch(
        `${baseUrl}/api/marketing-ai/energon/shared/${id}`,
        { credentials: 'include' },
      );
      if (!res.ok) {
        if (res.status === 404) {
          setStatus('failed');
          setError('Report not found');
          return;
        }
        schedulePoll(id);
        return;
      }
      const data = await res.json();
      if (data.status === 'success') {
        try {
          sessionStorage.setItem(`energon_report_${id}`, JSON.stringify(data));
        } catch {
          /* quota exceeded */
        }
        setReport(data);
        setStatus('success');
      } else if (data.status === 'failed') {
        setStatus('failed');
        setError(data.detail || 'Report generation failed');
      } else {
        schedulePoll(id);
      }
    } catch {
      schedulePoll(id);
    }
  }

  // ── Boot ───────────────────────────────────────────────────────────────────
  useEffect(() => {
    if (!energonReportId) {
      setStatus('failed');
      setError('Invalid share link');
      return () => {};
    }

    if (isGenerationMode) {
      setStatus('generating');
      startStepTimers();
      const controller = new AbortController();
      abortRef.current = controller;
      (async () => {
        try {
          const res = await fetch(`${baseUrl}/api/comms-compass/report`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'include',
            signal: controller.signal,
            body: JSON.stringify({
              country: routeState!.country,
              vertical: routeState!.vertical,
              product_offering: routeState!.productOffering,
              energon_report_id: energonReportId,
            }),
          });
          clearStepTimers();
          const data = await res.json().catch(() => ({}));
          if (res.ok && data.success) {
            const reportData: ReportData = {
              energon_report_id: data.energon_report_id ?? energonReportId,
              country: routeState!.country,
              vertical: routeState!.vertical,
              product_offering: routeState!.productOffering,
              analysis_start_date: data.analysis_period?.start ?? '',
              analysis_end_date: data.analysis_period?.end ?? '',
              generated_by: data.generated_by ?? '',
              generated_at: data.generated_at ?? new Date().toISOString(),
              report_html: data.report_html ?? '',
            };
            try {
              sessionStorage.setItem(
                `energon_report_${energonReportId}`,
                JSON.stringify(reportData),
              );
            } catch {
              /* quota exceeded */
            }
            setReport(reportData);
            setStatus('success');
          } else {
            setStatus('failed');
            setError(data.error || data.detail || `HTTP ${res.status}`);
          }
        } catch (e) {
          if ((e as Error).name === 'AbortError') return;
          clearStepTimers();
          setStatus('polling');
          schedulePoll(energonReportId);
        }
      })();
      return () => {
        clearStepTimers();
        controller.abort();
        if (pollTimerRef.current) clearTimeout(pollTimerRef.current);
      };
    }

    try {
      const cached = sessionStorage.getItem(
        `energon_report_${energonReportId}`,
      );
      if (cached) {
        const data = JSON.parse(cached) as ReportData;
        setReport(data);
        setStatus('success');
        return () => {};
      }
    } catch {
      /* parse error or storage unavailable */
    }

    setStatus('polling');
    pollReport(energonReportId);
    return () => {
      if (pollTimerRef.current) clearTimeout(pollTimerRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [energonReportId]);

  // ── Copy link ──────────────────────────────────────────────────────────────
  const handleCopyLink = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      setCopied(false);
    }
  };

  // ─── Topbar breadcrumb ────────────────────────────────────────────────────
  const breadcrumb = (
    <nav className="er-breadcrumb" aria-label="Breadcrumb">
      <button
        type="button"
        className="er-breadcrumb__item"
        onClick={() => navigate(MARKETING_AI_PATH)}
      >
        Marketing AI
      </button>
      <span className="er-breadcrumb__sep">›</span>
      <button
        type="button"
        className="er-breadcrumb__item"
        onClick={() => navigate(`${MARKETING_AI_PATH}?step=comms-report-form`)}
      >
        Energon
      </button>
      <span className="er-breadcrumb__sep">›</span>
      <span className="er-breadcrumb__current">Generated Report</span>
    </nav>
  );

  // ─── Render: failed ────────────────────────────────────────────────────────

  if (status === 'failed') {
    return (
      <div className="marketing-ai er-page">
        <div className="er-error-page">
          <div className="er-error-inner">
            <ExclamationCircleIcon className="er-error-icon" />
            <h2 className="er-error-title">Unable to load report</h2>
            <p className="er-error-msg">{error || 'Unknown error'}</p>
            <button
              type="button"
              className="er-error-btn"
              onClick={() => navigate(MARKETING_AI_PATH)}
            >
              <ArrowLeftIcon />
              Back to Energon
            </button>
          </div>
        </div>
      </div>
    );
  }

  // ─── Render: generating / polling ─────────────────────────────────────────

  if (status === 'generating' || status === 'polling') {
    const isPolling = status === 'polling' && !isGenerationMode;

    return (
      <div className="marketing-ai er-page">
        {/* Top bar — no toggle during loading */}
        <header className="er-topbar">
          <div className="er-topbar__icon-spacer" />
          {breadcrumb}
        </header>

        {/* Metadata strip — show routeState values in generation mode */}
        <div className="er-metastrip">
          <div className="er-meta-item">
            <div className="er-meta-item__chip">
              <GlobeAltIcon />
            </div>
            <div>
              <span className="er-meta-item__label">Country</span>
              <span className="er-meta-item__value">
                {isGenerationMode && routeState ? routeState.country : ''}
              </span>
            </div>
          </div>
          <div className="er-meta-item">
            <div className="er-meta-item__chip">
              <RectangleStackIcon />
            </div>
            <div>
              <span className="er-meta-item__label">Vertical</span>
              <span className="er-meta-item__value">
                {isGenerationMode && routeState ? routeState.vertical : ''}
              </span>
            </div>
          </div>
          <div className="er-meta-item">
            <div className="er-meta-item__chip">
              <TagIcon />
            </div>
            <div>
              <span className="er-meta-item__label">Product Offering</span>
              <span className="er-meta-item__value">
                {isGenerationMode && routeState
                  ? routeState.productOffering
                  : ''}
              </span>
            </div>
          </div>
          <div className="er-meta-item">
            <div className="er-meta-item__chip">
              <CalendarDaysIcon />
            </div>
            <div>
              <span className="er-meta-item__label">Analysis Period</span>
              <div
                className="er-skeleton"
                style={{
                  height: 14,
                  width: 180,
                  borderRadius: 4,
                  marginTop: 3,
                }}
              />
            </div>
          </div>
          <div className="er-meta-item">
            <div className="er-meta-item__chip">
              <ClockIcon />
            </div>
            <div>
              <span className="er-meta-item__label">Report Generated On</span>
              <div
                className="er-skeleton"
                style={{
                  height: 14,
                  width: 160,
                  borderRadius: 4,
                  marginTop: 3,
                }}
              />
            </div>
          </div>
        </div>

        {/* Body row */}
        <div className="er-body">
          {/* Sidebar skeleton */}
          <aside className="er-sidebar-skeleton">
            <div className="er-sidebar-skeleton__copy">
              <div
                className="er-skeleton"
                style={{ height: 36, borderRadius: 7 }}
              />
            </div>
            <div className="er-sidebar-skeleton__nav">
              <div
                className="er-skeleton"
                style={{ height: 10, width: 96, marginBottom: 8 }}
              />
              {[1, 2, 3].map((i) => (
                <div
                  key={i}
                  className="er-skeleton"
                  style={{ height: 38, borderRadius: 8 }}
                />
              ))}
            </div>
            <div style={{ flex: 1 }} />
            <div className="er-sidebar__footer">
              <p className="er-sidebar__footer-text">
                Brought to you by CAMARTECH 💚
              </p>
            </div>
          </aside>

          {/* Loading content */}
          <div className="er-loading-main">
            <div className="er-loading-scroll">
              <div style={{ width: '100%', maxWidth: 640 }}>
                <div
                  style={{
                    textAlign: 'center',
                    marginBottom: 32,
                    marginTop: 60,
                  }}
                >
                  <p
                    style={{
                      fontSize: 13,
                      color: 'var(--er-text-2)',
                      marginBottom: 8,
                    }}
                  >
                    It will take 2–3 minutes to generate the report.
                  </p>
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      gap: 6,
                      color: '#d97706',
                    }}
                  >
                    <ExclamationTriangleIcon
                      style={{ width: 16, height: 16, flexShrink: 0 }}
                    />
                    <span style={{ fontSize: 13, fontWeight: 500 }}>
                      Do not refresh the page while the report is being
                      generated.
                    </span>
                  </div>
                </div>

                <div
                  style={{
                    background: 'var(--er-bg-card)',
                    borderRadius: 20,
                    border: '1px solid var(--er-border)',
                    boxShadow: '0 4px 24px rgba(0,0,0,0.08)',
                    padding: 32,
                    marginTop: 60,
                  }}
                >
                  {/* Progress bar */}
                  <div style={{ marginBottom: 28 }}>
                    <div
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        marginBottom: 8,
                      }}
                    >
                      <span
                        style={{
                          fontSize: 13,
                          fontWeight: 500,
                          color: 'var(--er-text-2)',
                        }}
                      >
                        {isPolling
                          ? 'Waiting for report…'
                          : (LOADING_STEPS[loadingStep - 1]?.label ??
                            'Initialising…')}
                      </span>
                      <span
                        style={{
                          fontSize: 13,
                          fontWeight: 700,
                          color: '#7c3aed',
                        }}
                      >
                        {isPolling
                          ? '–'
                          : `${STEP_PROGRESS[loadingStep] ?? 0}%`}
                      </span>
                    </div>
                    <div
                      style={{
                        height: 8,
                        background: 'var(--er-bg-page)',
                        borderRadius: 99,
                        overflow: 'hidden',
                      }}
                    >
                      <div
                        style={{
                          height: '100%',
                          borderRadius: 99,
                          width: isPolling
                            ? '100%'
                            : `${STEP_PROGRESS[loadingStep] ?? 0}%`,
                          background:
                            'linear-gradient(90deg, #7c3aed 0%, #2563eb 50%, #7c3aed 100%)',
                          backgroundSize: '200% 100%',
                          transition: 'width 1s ease-out',
                          animation: 'shimmer 2s infinite',
                        }}
                      />
                    </div>
                  </div>

                  {/* Steps */}
                  {!isPolling && (
                    <div
                      style={{
                        display: 'flex',
                        flexDirection: 'column',
                        gap: 16,
                      }}
                    >
                      {LOADING_STEPS.map((step, idx) => {
                        const stepNum = idx + 1;
                        const isCompleted = loadingStep > stepNum;
                        const isActive = loadingStep === stepNum;
                        const isPending = loadingStep < stepNum;
                        return (
                          <div
                            key={step.id}
                            style={{
                              display: 'flex',
                              alignItems: 'flex-start',
                              gap: 12,
                            }}
                          >
                            <div
                              style={{
                                width: 24,
                                height: 24,
                                borderRadius: '50%',
                                background:
                                  isCompleted || isActive
                                    ? 'linear-gradient(135deg, #7c3aed, #2563eb)'
                                    : '#e2e8f0',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                flexShrink: 0,
                                marginTop: 2,
                                transition: 'background 0.5s',
                              }}
                            >
                              {isCompleted ? (
                                <CheckIcon
                                  style={{
                                    width: 14,
                                    height: 14,
                                    color: '#fff',
                                  }}
                                />
                              ) : isActive ? (
                                <div
                                  style={{
                                    width: 8,
                                    height: 8,
                                    background: '#fff',
                                    borderRadius: '50%',
                                    animation: 'pulse 1.5s infinite',
                                  }}
                                />
                              ) : (
                                <span
                                  style={{
                                    fontSize: 10,
                                    fontWeight: 700,
                                    color: '#94a3b8',
                                  }}
                                >
                                  {stepNum}
                                </span>
                              )}
                            </div>
                            <div
                              style={{
                                opacity: isPending ? 0.3 : 1,
                                transition: 'opacity 0.5s',
                              }}
                            >
                              <p
                                style={{
                                  fontSize: 13,
                                  fontWeight: 600,
                                  margin: 0,
                                  color: isCompleted
                                    ? 'var(--er-text-3)'
                                    : isActive
                                      ? 'var(--er-text-1)'
                                      : 'var(--er-text-3)',
                                  textDecoration: isCompleted
                                    ? 'line-through'
                                    : 'none',
                                }}
                              >
                                {step.label}
                              </p>
                              {isActive && (
                                <p
                                  style={{
                                    fontSize: 12,
                                    color: 'var(--er-text-2)',
                                    margin: '2px 0 0',
                                  }}
                                >
                                  {step.description}
                                </p>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {isPolling && (
                    <div style={{ display: 'flex', justifyContent: 'center' }}>
                      <div
                        style={{
                          width: 32,
                          height: 32,
                          borderRadius: '50%',
                          border: '2px solid transparent',
                          borderBottomColor: '#16a34a',
                          animation: 'spin 0.8s linear infinite',
                        }}
                      />
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // ─── Render: success ───────────────────────────────────────────────────────

  if (!report) return null;

  const visibleSections =
    detectedSections === null
      ? NAV_SECTIONS
      : NAV_SECTIONS.filter((s) => detectedSections.includes(s.id));

  const generatedAtDisplay = report.generated_at
    ? formatTimestamp(report.generated_at) || null
    : null;

  return (
    <div className="marketing-ai er-page">
      {/* ── Top bar ── */}
      <header className="er-topbar">
        <button
          type="button"
          className="er-topbar__toggle"
          title="Toggle sidebar"
          onClick={() => setSidebarCollapsed((c) => !c)}
        >
          <Bars3Icon />
        </button>
        {breadcrumb}
      </header>

      {/* ── Metadata strip ── */}
      <div
        className="er-metastrip"
        role="region"
        aria-label="Report parameters"
      >
        <div className="er-meta-item">
          <div className="er-meta-item__chip">
            <GlobeAltIcon />
          </div>
          <div>
            <span className="er-meta-item__label">Country</span>
            <span className="er-meta-item__value">{report.country}</span>
          </div>
        </div>
        <div className="er-meta-item">
          <div className="er-meta-item__chip">
            <RectangleStackIcon />
          </div>
          <div>
            <span className="er-meta-item__label">Vertical</span>
            <span className="er-meta-item__value">{report.vertical}</span>
          </div>
        </div>
        <div className="er-meta-item">
          <div className="er-meta-item__chip">
            <TagIcon />
          </div>
          <div>
            <span className="er-meta-item__label">Product Offering</span>
            <span className="er-meta-item__value">
              {report.product_offering}
            </span>
          </div>
        </div>
        <div className="er-meta-item">
          <div className="er-meta-item__chip">
            <CalendarDaysIcon />
          </div>
          <div>
            <span className="er-meta-item__label">Analysis Period</span>
            <span className="er-meta-item__value">
              {formatDateHuman(report.analysis_start_date)} –{' '}
              {formatDateHuman(report.analysis_end_date)}
            </span>
          </div>
        </div>
        <div className="er-meta-item">
          <div className="er-meta-item__chip">
            <ClockIcon />
          </div>
          <div>
            <span className="er-meta-item__label">Report Generated On</span>
            <span className="er-meta-item__value">
              {generatedAtDisplay ?? '—'}
            </span>
          </div>
        </div>
      </div>

      {/* ── Body row ── */}
      <div className="er-body">
        {/* ── Sidebar ── */}
        <aside
          className={`er-sidebar${sidebarCollapsed ? ' is-collapsed' : ''}`}
          aria-label="Report navigation"
        >
          <div className="er-sidebar__scroll">
            {/* Copy report link */}
            <div className="er-sidebar__copy">
              <button
                type="button"
                className={`er-copy-btn${copied ? ' is-copied' : ''}`}
                onClick={handleCopyLink}
                title="Copy Report Link"
              >
                {copied ? <CheckIcon /> : <ClipboardDocumentIcon />}
                <span className="er-copy-btn__label">
                  {copied ? 'Copied!' : 'Copy Report Link'}
                </span>
              </button>
            </div>

            {/* Section navigation */}
            <div className="er-sidebar__nav">
              <p className="er-nav-heading">Report Sections</p>
              {visibleSections.map(({ id, label, Icon }) => (
                <button
                  key={id}
                  type="button"
                  className={`er-nav-btn${activeSection === id ? ' is-active' : ''}`}
                  data-tip={label}
                  onClick={() => setActiveSection(id)}
                >
                  <Icon />
                  <span className="er-nav-btn__label">{label}</span>
                </button>
              ))}
            </div>

            <div className="er-sidebar__spacer" />
          </div>

          <div className="er-sidebar__footer">
            <p className="er-sidebar__footer-text">
              Brought to you by CAMARTECH 💚
            </p>
          </div>
        </aside>

        {/* ── Main content ── */}
        <main className="er-main">
          <iframe
            ref={iframeRef}
            title="Energon Report"
            srcDoc={report.report_html}
            onLoad={handleIframeLoad}
            className="er-report-iframe"
            sandbox="allow-scripts allow-same-origin"
          />
        </main>
      </div>
    </div>
  );
}
