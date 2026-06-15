import { useState, useEffect, useMemo } from 'react';
import {
  Steps,
  Button,
  Space,
  Card,
  Typography,
  Progress,
  Alert,
  message,
  Row,
  Col,
  Modal,
} from '@duxton-web/ui';
import {
  UploadUniversal,
  SettingsFilled,
  CheckmarkUniversal,
  RefreshUniversal,
  MoreInfoOutlined,
  SafetyCentreUniversal,
} from '@duxton-web/icons';
import { ReconConfig, ColumnMapping } from '../types';
import { useReconciliation } from '../hooks/useReconciliation';
import { FileUploadStep } from './FileUploadStep';
import { ColumnMappingStep } from './ColumnMappingStep';
import { ResultsView } from './ResultsView';
import { PRESET_CONFIGS } from '../lib/presetConfigs';
import { getDuckDB } from '../lib/duckdb-provider';
import { trackValidationRun } from '../api/client';
import '../veritas.css';

const { Title, Text } = Typography;

export function ReconDashboard() {
  const [messageApi, contextHolder] = message.useMessage();
  const [isConfirmOpen, setIsConfirmOpen] = useState(false);
  const [isGuidanceOpen, setIsGuidanceOpen] = useState(false);
  const [currentStep, setCurrentStep] = useState(0);
  const [config, setConfig] = useState<ReconConfig>(() => {
    const base = PRESET_CONFIGS.custom as ReconConfig;
    return {
      ...base,
      standardizeDates: false,
      sourceA: { ...base.sourceA },
      sourceB: { ...base.sourceB },
      columnMappings: [],
    };
  });
  const {
    loading,
    reconStage,
    result,
    cursor,
    sourceAData,
    sourceBData,
    columnMappings,
    setColumnMappings,
    updateMapping,
    uploadSourceA,
    uploadSourceB,
    executeReconciliation,
    loadMoreMicro,
    applyMicroFilters,
    searchMicro,
    reset,
    uploadProgress,
    isConverting,
    ingestProgress,
  } = useReconciliation();

  // Track reconciliation errors so we can show a Retry button instead of
  // silently jumping back to the mapping step.
  const [reconError, setReconError] = useState<string | null>(null);

  // Update config when columnMappings change in hook
  useEffect(() => {
    setConfig((prev) => ({ ...prev, columnMappings }));
  }, [columnMappings]);

  // Pre-warm DuckDB as soon as the dashboard mounts so the 33-38 MB WASM
  // binary downloads in the background while the user uploads files.
  // Without this, the download only starts when reconciliation runs, making
  // it race against the 120s timeout on slower CDN connections.
  const [dbReady, setDbReady] = useState(false);
  const [dbError, setDbError] = useState<string | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      if (!dbReady)
        setDbError(
          'This is taking longer than usual. Please check your internet connection.',
        );
    }, 30000);
    getDuckDB()
      .then(() => {
        setDbReady(true);
        clearTimeout(timer);
      })
      .catch(() => {
        clearTimeout(timer);
        setDbError(
          'Something went wrong while loading the tool. Please try refreshing the page.',
        );
      });
    return () => clearTimeout(timer);
  }, [dbReady]);

  /**
   * Real progress derived from ingestProgress (the actual DuckDB file-ingest
   * callbacks) instead of a fake timer:
   *
   *   0 – 40%  : ingesting Source A  (ingestProgress.a: 0 → 100)
   *  40 – 80%  : ingesting Source B  (ingestProgress.b: 0 → 100)
   *  80 – 95%  : running SQL queries (held until result arrives)
   *  95 – 100% : complete
   */
  const reconProgress = (() => {
    if (!loading && result) return 100;
    const a = ingestProgress.a ?? 0;
    const b = ingestProgress.b ?? 0;
    if (a < 100) return Math.round(a * 0.4); // 0 – 40
    if (b < 100) return Math.round(40 + b * 0.4); // 40 – 80
    return 90; // SQL in-flight
  })();

  const reconProgressLabel = (() => {
    if (!loading && result) return 'Complete';
    const a = ingestProgress.a ?? 0;
    const b = ingestProgress.b ?? 0;
    if (!dbReady && a === 0) return 'Getting the tool ready…';
    if (a < 100) return 'Loading your first file…';
    if (b < 100) return 'Loading your second file…';
    // Use fine-grained stage once files are loaded
    if (reconStage === 'indexing') return 'Building comparison indexes…';
    if (reconStage === 'analysing') return 'Computing variances…';
    if (reconStage === 'rendering') return 'Preparing results…';
    return 'Comparing your data…';
  })();

  const handleUploadA = async (file: File) => {
    try {
      const parsed = await uploadSourceA(file, (exactCount) => {
        messageApi.success(
          `Source A loaded: ${exactCount.toLocaleString()} rows`,
        );
      });

      // For large CSV / Parquet paths the exact count is already in parsed —
      // fire the toast immediately. For small CSVs the callback above handles it.
      const isExactAlready =
        parsed.fileType === 'parquet' ||
        (parsed.fileType === 'csv' &&
          (parsed.rawFile?.size ?? 0) >= 100 * 1024 * 1024);
      if (isExactAlready) {
        messageApi.success(
          `Source A loaded: ${(parsed.rowCount ?? parsed.data.length).toLocaleString()} rows`,
        );
      }

      // Auto-update report name if extracted from file or fallback to filename
      const extractedName =
        parsed.reportName ||
        (parsed.fileName ? parsed.fileName.replace(/\.[^/.]+$/, '') : null);
      if (extractedName) {
        setConfig((prev) => ({ ...prev, reportName: extractedName }));
      }
    } catch (error) {
      messageApi.error(
        error instanceof Error
          ? error.message
          : 'Failed to parse Source A file',
      );
    }
  };

  const handleUploadB = async (file: File) => {
    try {
      const parsed = await uploadSourceB(file, (exactCount) => {
        messageApi.success(
          `Source B loaded: ${exactCount.toLocaleString()} rows`,
        );
      });

      const isExactAlready =
        parsed.fileType === 'parquet' ||
        (parsed.fileType === 'csv' &&
          (parsed.rawFile?.size ?? 0) >= 100 * 1024 * 1024);
      if (isExactAlready) {
        messageApi.success(
          `Source B loaded: ${(parsed.rowCount ?? parsed.data.length).toLocaleString()} rows`,
        );
      }
    } catch (error) {
      messageApi.error(
        error instanceof Error
          ? error.message
          : 'Failed to parse Source B file',
      );
    }
  };

  const friendlyErrorMessage = (error: unknown): string => {
    const raw = error instanceof Error ? error.message : String(error);
    const lower = raw.toLowerCase();
    if (
      lower.includes('out of memory') ||
      lower.includes('cannot allocate') ||
      lower.includes('memory limit')
    ) {
      return 'Your files are too large to process in one go — the browser ran out of memory.\n\nTry one of the following:\n• Split each file into smaller batches (e.g. by date range or ledger) and validate each batch separately.\n• Close other browser tabs to free up memory, then click Try Again.\n• Use a CSV export instead of Excel — CSV files use significantly less memory.';
    }
    if (
      lower.includes('network') ||
      lower.includes('fetch') ||
      lower.includes('failed to load')
    ) {
      return 'A network error occurred while loading the validation engine. Please check your internet connection and try again.';
    }
    if (lower.includes('timeout')) {
      return 'The validation took too long to complete. Try reducing the file size or splitting the data into smaller batches.';
    }
    // Generic fallback — strip any internal DuckDB stack/URL noise
    return 'Something went wrong during validation. Please try again, or go back to adjust your column mappings.';
  };

  const handleRunValidation = async () => {
    try {
      if (config.standardizeDates) {
        messageApi.info(
          'Date fields are being standardized to YYYY-MM-DD for comparison.',
        );
      }
      setReconError(null);
      // Move to results step first so progress bar shows
      setCurrentStep(2);
      const reconResult = await executeReconciliation(config);
      if (reconResult) {
        messageApi.success(
          `Validation complete: ${reconResult.summary.varianceCount} variances found`,
        );
        // Fire-and-forget: persist run metrics to the backend for usage analytics
        trackValidationRun(reconResult, config);
      }
    } catch (error) {
      setReconError(friendlyErrorMessage(error));
      // Stay on step 2 so the Retry button is visible
    }
  };

  const handleNext = async () => {
    if (currentStep === 0 && (!sourceAData || !sourceBData)) {
      return;
    }
    if (currentStep === 1) {
      // Validate configuration
      const hasJoinKey = config.columnMappings?.some(
        (m) => m.isJoinKey && m.isEnabled && m.sourceBCol,
      );

      if (!hasJoinKey) {
        messageApi.warning('Please select at least one Match On key');
        return;
      }

      await handleRunValidation();
      return;
    }
    setCurrentStep(currentStep + 1);
  };

  const handlePrevious = () => {
    setCurrentStep(currentStep - 1);
  };

  const handleReset = () => {
    reset();
    setCurrentStep(0);
    const base = PRESET_CONFIGS.custom as ReconConfig;
    setConfig({
      ...base,
      columnMappings: [],
    });
  };

  const handleStartNewValidation = () => {
    setIsConfirmOpen(true);
  };

  const handleAddMapping = () => {
    const newMapping: ColumnMapping = {
      sourceACol: sourceAData?.headers[0] || '',
      sourceBCol: null,
      confidence: 0,
      isJoinKey: false,
      isEnabled: false,
    };
    setColumnMappings([...columnMappings, newMapping]);
  };

  const handleRemoveMapping = (index: number) => {
    const next = [...columnMappings];
    next.splice(index, 1);
    setColumnMappings(next);
  };

  const steps = useMemo(
    () => [
      {
        title: 'Upload Files',
        icon: <UploadUniversal />,
        content: (
          <div>
            <FileUploadStep
              onUploadSourceA={handleUploadA}
              onUploadSourceB={handleUploadB}
              sourceAUploaded={!!sourceAData}
              sourceBUploaded={!!sourceBData}
              sourceAData={sourceAData}
              sourceBData={sourceBData}
              sourceAName={config.sourceA.name}
              sourceBName={config.sourceB.name}
              loading={loading}
              uploadProgressA={uploadProgress.a}
              uploadProgressB={uploadProgress.b}
              isConvertingA={isConverting.a}
              isConvertingB={isConverting.b}
            />
            {!dbReady && (
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 8,
                  marginTop: 12,
                  justifyContent: 'center',
                }}
              >
                <span
                  style={{
                    display: 'inline-block',
                    width: 10,
                    height: 10,
                    borderRadius: '50%',
                    background: 'linear-gradient(135deg, #00b14f, #136fd8)',
                    animation: 'orbitalPulse 1.6s ease-in-out infinite',
                    flexShrink: 0,
                  }}
                />
                <Text type="secondary" style={{ fontSize: 12 }}>
                  Getting the tool ready in the background…
                </Text>
              </div>
            )}
          </div>
        ),
      },
      {
        title: 'Map Columns',
        icon: <SettingsFilled />,
        content: (
          <ColumnMappingStep
            config={config}
            onChange={setConfig}
            columnMappings={columnMappings}
            onMappingChange={updateMapping}
            onAddMapping={handleAddMapping}
            onRemoveMapping={handleRemoveMapping}
            sourceAHeaders={sourceAData?.headers || []}
            sourceBHeaders={sourceBData?.headers || []}
          />
        ),
      },
      {
        title: 'Results',
        icon: <CheckmarkUniversal />,
        content: result ? (
          <ResultsView
            result={result}
            config={config}
            sourceAData={sourceAData?.data}
            sourceAName={config.sourceA.name}
            sourceBName={config.sourceB.name}
            joinKeyNames={
              config.columnMappings
                ?.filter((m) => m.isJoinKey)
                .map((m) => m.sourceACol) || []
            }
            cursor={cursor}
            onLoadMore={loadMoreMicro}
            onSearchMicro={searchMicro}
            onApplyFilters={applyMicroFilters}
            loadingMore={loading}
          />
        ) : reconError ? (
          <Card>
            <div style={{ textAlign: 'center', padding: '60px 0' }}>
              <Alert
                type="error"
                message="Validation Failed"
                description={
                  <span style={{ whiteSpace: 'pre-line' }}>{reconError}</span>
                }
                showIcon
                style={{
                  maxWidth: 520,
                  margin: '0 auto 24px',
                  textAlign: 'left',
                }}
              />
              <Space>
                <Button
                  icon={<RefreshUniversal />}
                  type="primary"
                  size="large"
                  onClick={handleRunValidation}
                >
                  Try Again
                </Button>
                <Button
                  onClick={() => {
                    setReconError(null);
                    setCurrentStep(1);
                  }}
                >
                  Go Back to Mapping
                </Button>
              </Space>
            </div>
          </Card>
        ) : (
          <Card
            style={{
              borderRadius: 16,
              boxShadow: '0 2px 12px rgba(28,28,28,0.08)',
            }}
          >
            <div style={{ textAlign: 'center', padding: '60px 0' }}>
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'center',
                  marginBottom: 18,
                }}
              >
                <Progress
                  type="circle"
                  size={104}
                  percent={reconProgress}
                  strokeColor={{
                    '0%': '#136fd8',
                    '100%': '#00b14f',
                  }}
                  trailColor="#e8e8e8"
                />
              </div>
              <Title level={4} style={{ marginBottom: 4 }}>
                Validation in Progress...
              </Title>
              <div style={{ maxWidth: 400, margin: '24px auto 0' }}>
                <Progress
                  percent={reconProgress}
                  status="active"
                  showInfo={false}
                  strokeColor={{
                    '0%': '#136fd8',
                    '100%': '#00b14f',
                  }}
                />
                <Text
                  type="secondary"
                  style={{ marginTop: 12, display: 'block' }}
                >
                  {reconProgressLabel}
                </Text>
              </div>
            </div>
          </Card>
        ),
      },
      // eslint-disable-next-line react-hooks/exhaustive-deps
    ],
    [
      sourceAData,
      sourceBData,
      result,
      columnMappings,
      config,
      loading,
      dbReady,
      cursor,
      uploadProgress,
      isConverting,
      reconProgress,
      reconProgressLabel,
      reconError,
    ],
  );

  const isNextDisabled = () => {
    if (currentStep === 0) {
      return !sourceAData || !sourceBData;
    }
    if (currentStep === 1) {
      const hasJoinKey = config.columnMappings?.some(
        (m) => m.isJoinKey && m.isEnabled && m.sourceBCol,
      );
      return !hasJoinKey;
    }
    return false;
  };

  const GuidanceContent = () => (
    <div>
      <Title level={5} style={{ marginTop: 0 }}>
        What is Veritas?
      </Title>
      <p style={{ marginBottom: 16 }}>
        A browser-native comparison engine that detects missing records, amount
        mismatches, and row-level variances between any two data sources —
        across up to 1 million rows, entirely in your browser. No data is
        uploaded to any server.
      </p>

      <Title level={5}>Step 1 — Upload Files</Title>
      <p style={{ marginBottom: 16 }}>
        Drop a CSV, Excel (.xlsx/.xls), or Parquet file into each source panel
        (Source A and Source B). Columns are detected automatically. Both files
        must be loaded before you can proceed. For files over 100 MB, a
        conversion spinner will appear — wait for it to finish before
        continuing.
      </p>

      <Title level={5}>Step 2 — Map Columns</Title>
      <p style={{ marginBottom: 8 }}>
        Configure the comparison before running:
      </p>
      <ul style={{ paddingLeft: 20, marginBottom: 16 }}>
        <li style={{ marginBottom: 6 }}>
          <strong>Match On:</strong> Select one or more columns that identify
          the same record across Source A and Source B (for example: transaction
          ID or order ID).
        </li>
        <li style={{ marginBottom: 6 }}>
          <strong>Compare:</strong> Enable columns to include in row-level
          difference checks.
        </li>
        <li style={{ marginBottom: 6 }}>
          <strong>Measure:</strong> Select one or more numeric fields to sum and
          compare (for example: amount, revenue, tip, quantity).
        </li>
        <li style={{ marginBottom: 6 }}>
          <strong>Group By</strong> <em>(optional):</em> Pick one or more
          categorical columns to aggregate results by (for example: category,
          region, business unit). This powers the <em>Totals by Group</em> tab.
        </li>
        <li style={{ marginBottom: 6 }}>
          <strong>Tolerance</strong> <em>(optional):</em> Set a numeric
          threshold below which differences are treated as matched (for example:
          0.01 to ignore minor rounding differences).
        </li>
      </ul>
      <p style={{ marginBottom: 16 }}>
        Click <strong>Run Validation</strong> to execute. Progress is shown in
        real time.
      </p>

      <Title level={5}>Step 3 — Results</Title>
      <ul style={{ paddingLeft: 20, marginBottom: 16 }}>
        <li style={{ marginBottom: 6 }}>
          <strong>Overview:</strong> KPI summary — match rate, total variance,
          and missing record counts. Export as PDF.
        </li>
        <li style={{ marginBottom: 6 }}>
          <strong>Totals by Group:</strong> Aggregate variance broken down by
          your Group By column. Export as CSV or PDF.
        </li>
        <li style={{ marginBottom: 6 }}>
          <strong>Row-by-Row Detail:</strong> Every row with its status, key
          values, and variance. Use filters, search, and sort to drill down.
          Export as CSV.
        </li>
      </ul>

      <Title level={5}>Row Status Definitions</Title>
      <ul style={{ paddingLeft: 20, marginBottom: 0 }}>
        <li style={{ marginBottom: 6 }}>
          <strong style={{ color: '#00b14f' }}>Match:</strong> Row exists in
          both sources and the compared value agrees within tolerance.
        </li>
        <li style={{ marginBottom: 6 }}>
          <strong style={{ color: '#f09800' }}>Within Tolerance:</strong> Values
          differ but the variance is within the configured tolerance threshold.
        </li>
        <li style={{ marginBottom: 6 }}>
          <strong style={{ color: '#d42e1c' }}>Amount Mismatch:</strong> Row
          exists in both sources but the compared value differs beyond
          tolerance.
        </li>
        <li style={{ marginBottom: 6 }}>
          <strong style={{ color: '#ba70ff' }}>
            Missing in Source A / Missing in Source B:
          </strong>{' '}
          Row exists in only one of the two sources.
        </li>
      </ul>
    </div>
  );

  return (
    <div
      style={{
        padding: '40px 24px',
        background: '#f8f9fa',
        minHeight: '100vh',
      }}
    >
      {contextHolder}
      <div style={{ maxWidth: 1200, margin: '0 auto' }}>
        {/* Header Section */}
        <div
          style={{
            marginBottom: 40,
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-start',
          }}
        >
          <div style={{ flex: 1 }}>
            <div
              className="veritasLockup"
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '12px',
                marginBottom: '8px',
              }}
            >
              <span className="veritasLogoWrap" aria-hidden="true">
                <img
                  src="/images/veritas_icon.png"
                  alt="Veritas"
                  className="veritasLogo"
                  style={{
                    width: 72,
                    height: 72,
                    objectFit: 'contain',
                    flexShrink: 0,
                    display: 'block',
                  }}
                />
              </span>
              <div>
                <Title
                  level={1}
                  style={{
                    margin: 0,
                    fontSize: '32px',
                    fontWeight: 700,
                    letterSpacing: '-0.5px',
                    lineHeight: 1.2,
                    display: 'inline-block',
                    background:
                      'linear-gradient(100deg, #136fd8 0%, #0f8dc5 48%, #00b14f 100%)',
                    WebkitBackgroundClip: 'text',
                    backgroundClip: 'text',
                    WebkitTextFillColor: 'transparent',
                    color: 'transparent',
                    filter: 'drop-shadow(0 2px 4px rgba(19, 111, 216, 0.28))',
                  }}
                >
                  Veritas
                </Title>
                <Text
                  style={{
                    color: '#3d3d3d',
                    fontSize: 15,
                    display: 'block',
                    lineHeight: '1.55',
                    marginTop: 4,
                  }}
                >
                  Compare, reconcile, and validate data from any two sources —
                  entirely in your browser.
                </Text>
              </div>
            </div>
          </div>
          <Space>
            <Button
              icon={<MoreInfoOutlined />}
              onClick={() => setIsGuidanceOpen(true)}
            >
              Guidance
            </Button>
            {currentStep === 2 && result && (
              <Button
                icon={<RefreshUniversal />}
                onClick={handleStartNewValidation}
                style={{ borderRadius: '8px', fontWeight: 500 }}
              >
                Start New Validation
              </Button>
            )}
          </Space>
        </div>

        {dbError && (
          <Alert
            type="error"
            message={dbError}
            showIcon
            style={{ marginBottom: 16, borderRadius: '8px' }}
          />
        )}

        <Card
          style={{
            marginBottom: 32,
            borderRadius: '16px',
            boxShadow: '0 2px 8px rgba(0,0,0,0.04)',
            border: '1px solid #f0f0f0',
          }}
        >
          <Steps
            current={currentStep}
            onChange={(step) => {
              if (!loading && step < currentStep) {
                setCurrentStep(step);
              }
            }}
            items={steps.map((s, i) => ({
              title: s.title,
              icon: s.icon,
              disabled: loading || i > currentStep,
            }))}
            style={{ padding: '8px 0' }}
          />
        </Card>

        <div
          key={currentStep}
          className="v-step-content"
          style={{ marginBottom: 32 }}
        >
          {steps[currentStep].content}
        </div>

        {currentStep < 2 && (
          <Card
            style={{
              borderRadius: '16px',
              boxShadow: '0 4px 20px rgba(0,0,0,0.05)',
              border: '1px solid #f0f0f0',
            }}
          >
            <Row align="middle" justify="space-between">
              <Col>
                {currentStep === 0 && (
                  <Space style={{ color: '#8c8c8c' }}>
                    <MoreInfoOutlined />
                    <Text type="secondary" style={{ fontSize: '13px' }}>
                      Files are processed entirely in your browser for maximum
                      security.
                    </Text>
                  </Space>
                )}
              </Col>
              <Col>
                <Space size="middle">
                  {currentStep > 0 && (
                    <Button
                      onClick={handlePrevious}
                      style={{ borderRadius: '8px', minWidth: '100px' }}
                    >
                      Previous
                    </Button>
                  )}
                  <Button
                    type="primary"
                    onClick={handleNext}
                    disabled={isNextDisabled()}
                    loading={loading}
                    size="large"
                    className={isNextDisabled() ? '' : 'v-run-btn'}
                    style={{
                      borderRadius: '8px',
                      minWidth: '160px',
                      fontWeight: 600,
                      height: '44px',
                    }}
                  >
                    {currentStep === 1
                      ? 'Run Validation'
                      : 'Continue to Mapping'}
                  </Button>
                </Space>
              </Col>
            </Row>
          </Card>
        )}

        {currentStep === 0 && (
          <Row gutter={[32, 16]} style={{ marginTop: 32 }}>
            {[
              {
                icon: (
                  <CheckmarkUniversal
                    style={{ fontSize: 18, color: '#136fd8' }}
                  />
                ),
                label: 'Up to 1M rows',
                detail:
                  'Processes large files natively in the browser — no size limits imposed by a server.',
              },
              {
                icon: (
                  <SafetyCentreUniversal
                    style={{ fontSize: 18, color: '#00b14f' }}
                  />
                ),
                label: 'Fully browser-native',
                detail:
                  'No server, no uploads — your data never leaves the device.',
              },
              {
                icon: (
                  <UploadUniversal style={{ fontSize: 18, color: '#ba70ff' }} />
                ),
                label: 'CSV · XLS · Parquet',
                detail:
                  'Works with all common data export formats out of the box.',
              },
            ].map((item) => (
              <Col key={item.label} xs={24} sm={8}>
                <Space align="start" size={12}>
                  <div style={{ flexShrink: 0, marginTop: 2 }}>{item.icon}</div>
                  <div>
                    <Text
                      style={{
                        display: 'block',
                        fontWeight: 600,
                        fontSize: 15,
                      }}
                    >
                      {item.label}
                    </Text>
                    <Text style={{ fontSize: 13, color: '#8c8c8c' }}>
                      {item.detail}
                    </Text>
                  </div>
                </Space>
              </Col>
            ))}
          </Row>
        )}
      </div>

      <Modal
        title="Begin a New Validation Session?"
        open={isConfirmOpen}
        onCancel={() => setIsConfirmOpen(false)}
        footer={
          <Space>
            <Button onClick={() => setIsConfirmOpen(false)}>
              Keep Current Session
            </Button>
            <Button
              type="primary"
              danger
              onClick={() => {
                setIsConfirmOpen(false);
                handleReset();
              }}
            >
              Clear &amp; Start Fresh
            </Button>
          </Space>
        }
      >
        <p>
          All uploaded files, column mappings, and current results will be
          permanently cleared. This action cannot be undone.
        </p>
      </Modal>

      <Modal
        title="Veritas — How to Use"
        open={isGuidanceOpen}
        onCancel={() => setIsGuidanceOpen(false)}
        footer={[
          <Button
            key="close"
            type="primary"
            onClick={() => setIsGuidanceOpen(false)}
          >
            Got it
          </Button>,
        ]}
        width={720}
      >
        <GuidanceContent />
      </Modal>
    </div>
  );
}
