import { Modal, Row, Col, Space, Typography, Button, Divider, Tag } from '@duxton-web/ui';
import ArrowLeftUniversal from '@duxton-web/icons/ArrowLeftUniversal';
import ArrowRightUniversal from '@duxton-web/icons/ArrowRightUniversal';
import DownloadUniversal from '@duxton-web/icons/DownloadUniversal';
import { MicroVariance } from '../types';

const { Title, Text } = Typography;

interface DetailInspectorModalProps {
  visible: boolean;
  record: MicroVariance | null;
  allRecords: MicroVariance[];
  currentIndex: number;
  sourceAName: string;
  sourceBName: string;
  onClose: () => void;
  onPrevious: () => void;
  onNext: () => void;
  joinKeyNames: string[];
}

const getStatusColor = (status: string): string => {
  const colorMap: Record<string, string> = {
    'Missing in Source A': 'orange',
    'Missing in Source B': 'red',
    'Amount Mismatch': 'volcano',
    'Missing in BIP': 'orange',
    'Missing in GDL': 'red',
    'Data Mismatch': 'volcano',
    'Within Tolerance': 'blue',
  };
  return colorMap[status] || 'default';
};

const formatValue = (value: any): string => {
  if (value === null || value === undefined) {
    return '(empty)';
  }
  if (typeof value === 'number') {
    return value.toFixed(2);
  }
  return String(value);
};

export function DetailInspectorModal({
  visible,
  record,
  allRecords,
  currentIndex,
  sourceAName,
  sourceBName,
  onClose,
  onPrevious,
  onNext,
  joinKeyNames,
}: DetailInspectorModalProps) {
  if (!record) return null;

  const handleExportRecord = () => {
    const allFieldsA = record.sourceAValues ? Object.entries(record.sourceAValues) : [];
    const allFieldsB = record.sourceBValues ? Object.entries(record.sourceBValues) : [];

    const headerCols = [
      ...joinKeyNames.map(k => `Key: ${k}`),
      ...allFieldsA.map(([f]) => `${sourceAName}: ${f}`),
      ...allFieldsB.map(([f]) => `${sourceBName}: ${f}`),
      'Variance',
      'Status',
    ];

    const dataCols = [
      ...joinKeyNames.map(k => String(record.originalKeys?.[k] ?? '')),
      ...allFieldsA.map(([, v]) => String(v ?? '')),
      ...allFieldsB.map(([, v]) => String(v ?? '')),
      String(record.variance ?? 0),
      record.statusReason,
    ];

    const escape = (s: string) => `"${s.replace(/"/g, '""')}"`;
    const csv = [headerCols.map(escape).join(','), dataCols.map(escape).join(',')].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `record_${record.concatKey || 'detail'}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const isMismatched = (fieldName: string) => record.mismatchedFields?.includes(fieldName) ?? false;

  // Determine which source has the actual data (for "Missing In" scenarios)
  const dataIsInSourceA = record.sourceWithData === 'A';
  const dataIsInSourceB = record.sourceWithData === 'B';
  const bothSourcesHaveData = !dataIsInSourceA && !dataIsInSourceB;

  const fieldNamesA = record.sourceAValues ? Object.keys(record.sourceAValues) : [];
  const fieldNamesB = record.sourceBValues ? Object.keys(record.sourceBValues) : [];

  return (
    <Modal
      title={`Record Details: ${joinKeyNames.map(k => (record.sourceAValues?.[k] || record.sourceBValues?.[k] || '')).join(' | ')}`}
      open={visible}
      onCancel={onClose}
      footer={[
        <Button key="close" onClick={onClose}>
          Close
        </Button>,
        <Button key="export" icon={<DownloadUniversal />} onClick={handleExportRecord}>
          Export
        </Button>,
      ]}
      width="90%"
      style={{ maxWidth: 1200 }}
    >
      {/* Header */}
      <Space style={{ marginBottom: 16, width: '100%' }} direction="vertical" size="small">
        <Space>
          <Tag color={getStatusColor(record.statusReason)}>
            {record.statusReason}
          </Tag>
          <Text type="secondary">
            Record {currentIndex + 1} of {allRecords.length}
          </Text>
        </Space>
      </Space>

      {/* Side-by-Side Comparison */}
      <Row gutter={24}>
        {/* Source A Column */}
        <Col xs={24} md={12}>
          <div style={{ paddingRight: 12 }}>
            <Title level={5} style={{ color: '#1890ff', marginBottom: 16 }}>
              {sourceAName}
              {dataIsInSourceB && <Tag style={{ marginLeft: 8 }} color="red">Missing</Tag>}
            </Title>
            {dataIsInSourceB ? (
              <div style={{ padding: 24, backgroundColor: '#f5f5f5', borderRadius: 4, textAlign: 'center', color: '#8c8c8c' }}>
                <Text>This record is not available in {sourceAName}</Text>
              </div>
            ) : (
              <Space direction="vertical" style={{ width: '100%' }} size="large">
              {fieldNamesA.map(fieldName => {
                const value = record.sourceAValues?.[fieldName];
                const label = fieldName;

                const mismatched = isMismatched(fieldName);
                const standardized = record.standardizedKeys?.[fieldName] !== value && record.standardizedKeys?.[fieldName];

                return (
                  <div
                    key={fieldName}
                    style={{
                      padding: 12,
                      backgroundColor: mismatched ? '#fff1f0' : '#fafafa',
                      borderRadius: 4,
                      border: mismatched ? '1px solid #ffa39e' : '1px solid #e8e8e8',
                    }}
                  >
                    <Text strong style={{ display: 'block', marginBottom: 4 }}>
                      {label}
                    </Text>
                    <Text
                      style={{
                        fontFamily: 'monospace',
                        fontSize: 14,
                        color: mismatched ? '#f5222d' : 'inherit',
                        fontWeight: mismatched ? 'bold' : 'normal',
                        display: 'block',
                      }}
                    >
                      {formatValue(value)}
                    </Text>
                    {standardized && (
                      <Text type="secondary" style={{ fontSize: 12, display: 'block', marginTop: 4 }}>
                        → Standardized: {formatValue(record.standardizedKeys?.[fieldName])}
                      </Text>
                    )}
                  </div>
                );
              })}
            </Space>
            )}
          </div>
        </Col>

        {/* Source B Column */}
        <Col xs={24} md={12}>
          <div style={{ paddingLeft: 12, borderLeft: '1px solid #e8e8e8' }}>
            <Title level={5} style={{ color: '#1890ff', marginBottom: 16 }}>
              {sourceBName}
              {dataIsInSourceA && <Tag style={{ marginLeft: 8 }} color="red">Missing</Tag>}
            </Title>
            {dataIsInSourceA ? (
              <div style={{ padding: 24, backgroundColor: '#f5f5f5', borderRadius: 4, textAlign: 'center', color: '#8c8c8c' }}>
                <Text>This record is not available in {sourceBName}</Text>
              </div>
            ) : (
              <Space direction="vertical" style={{ width: '100%' }} size="large">
              {fieldNamesB.map(fieldName => {
                const value = record.sourceBValues?.[fieldName];
                const label = fieldName;

                const mismatched = isMismatched(fieldName);

                return (
                  <div
                    key={fieldName}
                    style={{
                      padding: 12,
                      backgroundColor: mismatched ? '#f6ffed' : '#fafafa',
                      borderRadius: 4,
                      border: mismatched ? '1px solid #b7eb8f' : '1px solid #e8e8e8',
                    }}
                  >
                    <Text strong style={{ display: 'block', marginBottom: 4 }}>
                      {label}
                    </Text>
                    <Text
                      style={{
                        fontFamily: 'monospace',
                        fontSize: 14,
                        color: mismatched ? '#f5222d' : 'inherit',
                        fontWeight: mismatched ? 'bold' : 'normal',
                        display: 'block',
                      }}
                    >
                      {formatValue(value)}
                    </Text>
                  </div>
                );
              })}
            </Space>
            )}
          </div>
        </Col>
      </Row>

      {/* Variance Summary */}
      {record.variance !== 0 && (
        <>
          <Divider />
          <div style={{ padding: 12, backgroundColor: '#fafafa', borderRadius: 4 }}>
            <Row gutter={24}>
              <Col xs={24} sm={8}>
                <Text strong>Variance:</Text>
                <div style={{ fontFamily: 'monospace', fontSize: 16, marginTop: 4, color: '#f5222d' }}>
                  ${record.variance.toFixed(2)}
                </div>
              </Col>
              <Col xs={24} sm={8}>
                <Text strong>Variance %:</Text>
                <div style={{ fontFamily: 'monospace', fontSize: 16, marginTop: 4 }}>
                  {record.sourceAAmount !== 0
                    ? `${((record.variance / record.sourceAAmount) * 100).toFixed(2)}%`
                    : 'N/A'
                  }
                </div>
              </Col>
            </Row>
          </div>
        </>
      )}

      {/* Navigation Footer */}
      <div style={{ marginTop: 24, display: 'flex', justifyContent: 'space-between' }}>
        <Button
          icon={<ArrowLeftUniversal />}
          onClick={onPrevious}
          disabled={currentIndex === 0}
        >
          Previous
        </Button>
        <Button
          icon={<ArrowRightUniversal />}
          onClick={onNext}
          disabled={currentIndex === allRecords.length - 1}
        >
          Next
        </Button>
      </div>
    </Modal>
  );
}
