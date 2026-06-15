import { useState, useEffect } from 'react';
import { Upload, Card, Row, Col, Space, Typography, Button, Tag, Alert, Progress } from '@duxton-web/ui';
import { UploadUniversal, CheckmarkUniversal, RefreshUniversal, AlertUniversal as AlertIcon } from '@duxton-web/icons';
import type { UploadProps } from '@duxton-web/ui';
import { ParsedData } from '../types';

const { Title, Text } = Typography;
const { Dragger } = Upload;

interface FileUploadStepProps {
  onUploadSourceA: (file: File) => Promise<void>;
  onUploadSourceB: (file: File) => Promise<void>;
  sourceAUploaded: boolean;
  sourceBUploaded: boolean;
  sourceAData: ParsedData | null;
  sourceBData: ParsedData | null;
  sourceAName?: string;
  sourceBName?: string;
  loading: boolean;
  /** Upload/parse progress for source A (0–100) */
  uploadProgressA?: number;
  /** Upload/parse progress for source B (0–100) */
  uploadProgressB?: number;
  /** True while source A large CSV is being auto-converted to Parquet */
  isConvertingA?: boolean;
  /** True while source B large CSV is being auto-converted to Parquet */
  isConvertingB?: boolean;
}

function formatFileSize(bytes: number): string {
  if (bytes >= 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`;
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${bytes} B`;
}

function getProgressLabel(
  data: ParsedData | null,
  progress: number,
  isConverting?: boolean
): string {
  if (progress <= 0 || progress >= 100) return '';
  if (isConverting) {
    if (progress < 10) return 'Preparing your file...';
    if (progress < 45) return 'Reading your data...';
    if (progress < 65) return 'Optimising file for faster processing...';
    if (progress < 80) return 'Detecting columns and row count...';
    if (progress < 95) return 'Finishing up...';
    return 'Finalising...';
  }
  if (data?.fileType === 'parquet') {
    return progress < 50 ? 'Reading your file...' : 'Preparing columns...';
  }
  if (data?.fileType === 'excel') {
    return progress < 45 ? 'Reading your spreadsheet...' : 'Optimising for processing...';
  }
  return 'Detecting file structure...';
}

export function FileUploadStep({
  onUploadSourceA,
  onUploadSourceB,
  sourceAUploaded,
  sourceBUploaded,
  sourceAData,
  sourceBData,
  sourceAName = 'Source A',
  sourceBName = 'Source B',
  loading,
  uploadProgressA = 0,
  uploadProgressB = 0,
  isConvertingA = false,
  isConvertingB = false,
}: FileUploadStepProps) {
  // Local override to re-show the dragger after a file is already uploaded
  const [reuploadA, setReuploadA] = useState(false);
  const [reuploadB, setReuploadB] = useState(false);
  // Large Excel file warning per source
  const [xlsxWarnA, setXlsxWarnA] = useState<string | null>(null);
  const [xlsxWarnB, setXlsxWarnB] = useState<string | null>(null);

  // Auto-dismiss re-upload mode once new data arrives
  useEffect(() => { if (sourceAData) setReuploadA(false); }, [sourceAData]);
  useEffect(() => { if (sourceBData) setReuploadB(false); }, [sourceBData]);

  const EXCEL_WARN_BYTES = 50 * 1024 * 1024; // 50 MB

  const isExcel = (file: File) => /\.(xlsx|xls)$/i.test(file.name);

  const uploadPropsA: UploadProps = {
    name: 'file',
    multiple: false,
    accept: '.csv,.xlsx,.xls,.parquet',
    beforeUpload: (file) => {
      setXlsxWarnA(isExcel(file) && file.size >= EXCEL_WARN_BYTES
        ? `This Excel file is large (${formatFileSize(file.size)}). For best performance, export as CSV first.`
        : null);
      onUploadSourceA(file);
      return false;
    },
    showUploadList: false,
  };

  const uploadPropsB: UploadProps = {
    name: 'file',
    multiple: false,
    accept: '.csv,.xlsx,.xls,.parquet',
    beforeUpload: (file) => {
      setXlsxWarnB(isExcel(file) && file.size >= EXCEL_WARN_BYTES
        ? `This Excel file is large (${formatFileSize(file.size)}). For best performance, export as CSV first.`
        : null);
      onUploadSourceB(file);
      return false;
    },
    showUploadList: false,
  };

  const isBipStrippedA = !!(sourceAData?.reportName);
  const isBipStrippedB = !!(sourceBData?.reportName);

  /** Dragger zone with optional in-progress bar */
  const renderDropZone = (
    uploadProps: UploadProps,
    accent: string,
    label: string,
    data: ParsedData | null,
    progress: number,
    isConverting?: boolean
  ) => (
    <Dragger
      {...uploadProps}
      disabled={loading}
      style={{
        borderRadius: 12,
        borderColor: `${accent  }66`,
        background: `${accent  }08`,
        transition: 'border-color 200ms ease, background 200ms ease',
      }}
    >
      <div style={{ padding: '28px 16px' }}>
        <UploadUniversal style={{ fontSize: 40, color: accent, transition: 'transform 200ms ease' }} />
        <div style={{ marginTop: 10 }}>
          <Text strong>{label}</Text>
        </div>
        <div style={{ marginTop: 4 }}>
          <Text type="secondary" style={{ fontSize: 12 }}>CSV · XLS · XLSX · Parquet</Text>
        </div>
        {loading && progress > 0 && progress < 100 && (
          <div style={{ marginTop: 16, padding: '0 8px' }}>
            <Progress percent={progress} status="active" size="small" strokeColor={accent} />
            <Text type="secondary" style={{ fontSize: 11, display: 'block', marginTop: 4 }}>
              {getProgressLabel(data, progress, isConverting)}
            </Text>
          </div>
        )}
      </div>
    </Dragger>
  );

  /** Metadata summary card shown after a file is successfully uploaded */
  const renderMetadataCard = (
    data: ParsedData,
    name: string,
    accent: string,
    isBipStripped: boolean,
    onReupload: () => void
  ) => {
    const {rawFile} = data;
    const rowCount = data.rowCount ?? data.data.length;
    const {headers} = data;
    const MAX_CHIPS = 5;

    return (
      <Space direction="vertical" size="small" style={{ width: '100%' }} className="v-slide-in-up">
        {/* File identity */}
        <div style={{
          padding: '12px 14px',
          background: `${accent  }0d`,
          borderRadius: 8,
          border: `1px solid ${accent}33`,
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 2 }}>
            <span className="v-check-pop" style={{ display: 'inline-flex', flexShrink: 0 }}>
              <CheckmarkUniversal style={{ color: accent, fontSize: 16 }} />
            </span>
            <Text strong style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {rawFile?.name ?? 'Uploaded file'}
            </Text>
          </div>
          <Text type="secondary" style={{ fontSize: 12, paddingLeft: 24 }}>
            {rawFile ? formatFileSize(rawFile.size) : ''}{rowCount > 0 ? ` · ${rowCount.toLocaleString()} rows` : ''}{data.fileType ? ` · ${data.fileType.toUpperCase()}` : ''}
          </Text>
        </div>

        {isBipStripped && (
          <Alert
            message="Report title row detected and skipped"
            type="info"
            showIcon
            icon={<AlertIcon />}
            style={{ borderRadius: 8, fontSize: 12 }}
          />
        )}

        {data.fileType === 'parquet' && !isBipStripped && (
          <Alert
            message="File loaded successfully"
            type="success"
            showIcon
            style={{ borderRadius: 8, fontSize: 12 }}
          />
        )}

        {/* Column chips */}
        {headers.length > 0 && (
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}>
              Columns detected ({headers.length}):
            </Text>
            <div style={{ marginTop: 6, display: 'flex', flexWrap: 'wrap', gap: 4 }}>
              {headers.slice(0, MAX_CHIPS).map(h => (
                <Tag key={h} color="default" style={{ maxWidth: 160, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontSize: 11 }}>
                  {h}
                </Tag>
              ))}
              {headers.length > MAX_CHIPS && (
                <Tag style={{ fontSize: 11, color: '#8c8c8c' }}>+{headers.length - MAX_CHIPS} more</Tag>
              )}
            </div>
          </div>
        )}

        <Button
          type="text"
          size="small"
          icon={<RefreshUniversal />}
          style={{ marginTop: 4, padding: '0 2px', color: '#8c8c8c' }}
          onClick={onReupload}
        >
          Re-upload
        </Button>
      </Space>
    );
  };

  const showMetadataA = sourceAUploaded && !!sourceAData && !reuploadA;
  const showMetadataB = sourceBUploaded && !!sourceBData && !reuploadB;

  return (
    <Space direction="vertical" size="large" style={{ width: '100%' }}>
      {/* Header */}
      <div>
        <Title level={5} style={{ margin: 0, fontWeight: 700 }}>Upload your data files</Title>
        <Text style={{ fontSize: 13, color: '#8c8c8c' }}>
          Supported formats: CSV · XLS · XLSX · Parquet &nbsp;(max ~500 MB per file)
        </Text>
      </div>

      {/* Side-by-side upload panels */}
      <Row gutter={[24, 24]}>
        {/* Source A */}
        <Col xs={24} md={12}>
          <Card
            title={
              <Space>
                <span style={{ color: '#136fd8', fontWeight: 600 }}>{sourceAName}</span>
                {showMetadataA && <span className="v-check-pop" style={{ display: 'inline-flex' }}><CheckmarkUniversal style={{ color: '#00b14f', fontSize: 14 }} /></span>}
              </Space>
            }
            className="v-upload-card"
            style={{
              borderRadius: 12,
              borderTop: '3px solid #136fd8',
              boxShadow: '0 2px 12px rgba(28,28,28,0.08)',
              height: '100%',
            }}
          >
            {showMetadataA ? (
              renderMetadataCard(sourceAData!, sourceAName, '#136fd8', isBipStrippedA, () => setReuploadA(true))
            ) : (
              renderDropZone(uploadPropsA, '#136fd8', 'Drop file here', sourceAData, uploadProgressA, isConvertingA)
            )}
            {xlsxWarnA && (
              <Alert
                type="warning"
                message={xlsxWarnA}
                showIcon
                closable
                onClose={() => setXlsxWarnA(null)}
                style={{ marginTop: 12, borderRadius: 8, fontSize: 12 }}
              />
            )}
          </Card>
        </Col>

        {/* Source B */}
        <Col xs={24} md={12}>
          <Card
            title={
              <Space>
                <span style={{ color: '#00b14f', fontWeight: 600 }}>{sourceBName}</span>
                {showMetadataB && <span className="v-check-pop" style={{ display: 'inline-flex' }}><CheckmarkUniversal style={{ color: '#00b14f', fontSize: 14 }} /></span>}
              </Space>
            }
            className="v-upload-card"
            style={{
              borderRadius: 12,
              borderTop: '3px solid #00b14f',
              boxShadow: '0 2px 12px rgba(28,28,28,0.08)',
              height: '100%',
            }}
          >
            {showMetadataB ? (
              renderMetadataCard(sourceBData!, sourceBName, '#00b14f', isBipStrippedB, () => setReuploadB(true))
            ) : (
              renderDropZone(uploadPropsB, '#00b14f', 'Drop file here', sourceBData, uploadProgressB, isConvertingB)
            )}
            {xlsxWarnB && (
              <Alert
                type="warning"
                message={xlsxWarnB}
                showIcon
                closable
                onClose={() => setXlsxWarnB(null)}
                style={{ marginTop: 12, borderRadius: 8, fontSize: 12 }}
              />
            )}
          </Card>
        </Col>
      </Row>

      {/* Both uploaded success banner */}
      {showMetadataA && showMetadataB && (
        <div className="v-slide-in-up" style={{
          display: 'flex',
          alignItems: 'center',
          gap: 8,
          padding: '12px 18px',
          background: '#d9fcde',
          border: '1px solid #00b14f',
          borderRadius: 10,
          boxShadow: '0 2px 12px rgba(0, 177, 79, 0.12)',
        }}>
          <span className="v-success-ping" style={{ display: 'inline-flex' }}>
            <CheckmarkUniversal style={{ color: '#00b14f', fontSize: 18 }} />
          </span>
          <Text strong style={{ color: '#005339' }}>Both files loaded — click &ldquo;Continue to Mapping&rdquo; to proceed.</Text>
        </div>
      )}
    </Space>
  );
}
