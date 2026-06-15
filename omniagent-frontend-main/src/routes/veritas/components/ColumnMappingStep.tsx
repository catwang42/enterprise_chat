import { useState, useMemo } from 'react';
import { Table, Select, Switch, Badge, Button, Space, Card, Typography, Divider, Collapse, InputNumber, Form, Input, Tooltip } from '@duxton-web/ui';
import { TrashCanOutlined, AddUniversal, SettingsOutlined, MoreInfoOutlined } from '@duxton-web/icons';
import { ColumnMapping, ReconConfig } from '../types';

type MappingRow = ColumnMapping & { key: number };

const { Title, Text } = Typography;

interface ColumnMappingStepProps {
  config: ReconConfig;
  onChange: (config: ReconConfig) => void;
  columnMappings: ColumnMapping[];
  onMappingChange: (index: number, updates: Partial<ColumnMapping>) => void;
  onAddMapping: () => void;
  onRemoveMapping: (index: number) => void;
  sourceAHeaders: string[];
  sourceBHeaders: string[];
}

export function ColumnMappingStep({
  config,
  onChange,
  columnMappings,
  onMappingChange,
  onAddMapping,
  onRemoveMapping,
  sourceAHeaders,
  sourceBHeaders,
}: ColumnMappingStepProps) {

  const [showAll, setShowAll] = useState(false);

  const handleSummaryToggle = (checked: boolean, record: ColumnMapping & { key: number }) => {
    const originalIndex = record.key;
    const updatedMappings = columnMappings.map((m, i) =>
      i === originalIndex ? { ...m, isSummary: checked } : m
    );

    onMappingChange(originalIndex, { isSummary: checked });

    // Multi-select for summary columns
    const summaryMappings = updatedMappings.filter((m) => m.isSummary);
    onChange({
      ...config,
      sourceA: { 
        ...config.sourceA, 
        summaryCol: summaryMappings.map((m) => m.sourceACol).join(' | ') || '' 
      },
      sourceB: { 
        ...config.sourceB, 
        summaryCol: summaryMappings.map((m) => m.sourceBCol).join(' | ') || '' 
      },
    });
  };

  // Detect Source B columns mapped to more than one Source A column (among enabled mappings)
  const duplicateBCols = useMemo(() => {
    const seen = new Set<string>();
    const dupes = new Set<string>();
    columnMappings.forEach((m) => {
      if (m.sourceBCol && m.isEnabled) {
        if (seen.has(m.sourceBCol)) dupes.add(m.sourceBCol);
        seen.add(m.sourceBCol);
      }
    });
    return dupes;
  }, [columnMappings]);

  // Rows with no B-column match and disabled — hidden by default for large datasets
  const allRows: MappingRow[] = columnMappings.map((m, i) => ({ ...m, key: i }));
  const visibleRows = showAll ? allRows : allRows.filter((m) => m.isEnabled || m.sourceBCol !== null);
  const hiddenCount = allRows.length - visibleRows.length;

  const columns = [
    {
      title: 'Source A',
      dataIndex: 'sourceACol',
      key: 'sourceACol',
      render: (text: string, record: MappingRow) => (
        <Select
          style={{ width: '100%' }}
          value={text}
          onChange={(val) => onMappingChange(record.key, { sourceACol: val })}
          options={sourceAHeaders.map((h) => ({ label: h, value: h }))}
        />
      ),
    },
    {
      title: 'Confidence',
      dataIndex: 'confidence',
      key: 'confidence',
      width: 100,
      render: (val: number, record: MappingRow) => {
        if (!record.sourceBCol) return <Text type="secondary">-</Text>;

        let color = 'default';
        if (val >= 0.8) color = 'success';
        else if (val >= 0.5) color = 'warning';
        else if (val > 0) color = 'error';

        return <Badge status={color as any} text={`${Math.round(val * 100)}%`} />;
      },
    },
    {
      title: 'Source B',
      dataIndex: 'sourceBCol',
      key: 'sourceBCol',
      render: (text: string | null, record: MappingRow) => {
        const isDuplicate = text !== null && duplicateBCols.has(text);
        return (
          <div>
            <Select
              style={{ width: '100%', borderColor: isDuplicate ? '#fa8c16' : undefined }}
              value={text}
              allowClear
              placeholder="Select matching column"
              onChange={(val) => onMappingChange(record.key, { sourceBCol: val, isEnabled: !!val })}
              options={sourceBHeaders.map((h) => ({ label: h, value: h }))}
            />
            {isDuplicate && (
              <div style={{ fontSize: 11, color: '#fa8c16', marginTop: 2 }}>
                ⚠ Already mapped to another Source A column
              </div>
            )}
          </div>
        );
      },
    },
    {
      title: (
        <Tooltip title="Use this as a join key when aligning rows between Source A and Source B.">
          <span>Match On <MoreInfoOutlined style={{ fontSize: 12, color: '#8c8c8c' }} /></span>
        </Tooltip>
      ),
      dataIndex: 'isJoinKey',
      key: 'isJoinKey',
      width: 100,
      align: 'center' as const,
      render: (val: boolean, record: MappingRow) => (
        <Switch
          checked={val}
          disabled={!record.sourceBCol}
          onChange={(checked) => onMappingChange(record.key, { isJoinKey: checked })}
        />
      ),
    },
    {
      title: (
        <Space direction="vertical" size={0} align="center">
          <Tooltip title="Include this column in row-level difference checks.">
            <span>Compare <MoreInfoOutlined style={{ fontSize: 12, color: '#8c8c8c' }} /></span>
          </Tooltip>
          <Switch
            size="small"
            defaultChecked
            onChange={(checked) => {
              columnMappings.forEach((m, i) => {
                if (m.sourceBCol) onMappingChange(i, { isEnabled: checked });
              });
            }}
          />
        </Space>
      ),
      dataIndex: 'isEnabled',
      key: 'isEnabled',
      width: 100,
      align: 'center' as const,
      render: (val: boolean, record: MappingRow) => (
        <Switch
          checked={val}
          disabled={!record.sourceBCol}
          onChange={(checked) => onMappingChange(record.key, { isEnabled: checked })}
        />
      ),
    },
    {
      title: (
        <Tooltip title="Select one or more numeric fields to sum and compare (for example: amount, revenue, tip, quantity).">
          <span>Measure <MoreInfoOutlined style={{ fontSize: 12, color: '#8c8c8c' }} /></span>
        </Tooltip>
      ),
      dataIndex: 'isAmount',
      key: 'isAmount',
      width: 90,
      align: 'center' as const,
      render: (val: boolean, record: MappingRow) => (
        <Switch
          checked={val}
          disabled={!record.sourceBCol}
          onChange={(checked) => {
            // Multi-select: no exclusivity, just sync the first selected as primary amountCol in config
            onMappingChange(record.key, { isAmount: checked });
            const updatedMappings = columnMappings.map((m, i) =>
              i === record.key ? { ...m, isAmount: checked } : m
            );
            const firstAmount = updatedMappings.find((m) => m.isAmount);
            onChange({
              ...config,
              sourceA: { ...config.sourceA, amountCol: firstAmount?.sourceACol || '' },
              sourceB: { ...config.sourceB, amountCol: firstAmount?.sourceBCol || '' }
            });
          }}
        />
      ),
    },
    {
      title: (
        <Tooltip title="Select one or more categorical columns to group totals by (for example: category, region, business unit). Used in the 'Totals by Group' tab.">
          <span>Group By <MoreInfoOutlined style={{ fontSize: 12, color: '#8c8c8c' }} /></span>
        </Tooltip>
      ),
      dataIndex: 'isSummary',
      key: 'isSummary',
      width: 90,
      align: 'center' as const,
      render: (val: boolean, record: MappingRow) => (
        <Switch
          checked={val}
          disabled={!record.sourceBCol}
          onChange={(checked) => handleSummaryToggle(checked, record)}
        />
      ),
    },
    {
      title: '',
      key: 'action',
      width: 50,
      render: (_: unknown, record: MappingRow) => (
        <Button
          type="text"
          danger
          icon={<TrashCanOutlined />}
          aria-label={`Remove mapping for ${record.sourceACol}`}
          onClick={() => onRemoveMapping(record.key)}
        />
      ),
    },
  ];

  return (
    <Space direction="vertical" size="large" style={{ width: '100%' }}>
      <Card>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <Title level={4}>Column Mapping</Title>
            <Text type="secondary">Review and confirm how columns from Source A match to Source B</Text>
          </div>
          <Space>
            {hiddenCount > 0 && (
              <Button size="small" onClick={() => setShowAll(prev => !prev)}>
                {showAll ? 'Hide unmatched' : `Show all (${hiddenCount} unmatched hidden)`}
              </Button>
            )}
            <Button type="primary" icon={<AddUniversal />} onClick={onAddMapping}>
              Add Mapping
            </Button>
          </Space>
        </div>
        <Divider />
        <Table
          dataSource={visibleRows}
          columns={columns}
          pagination={false}
          size="middle"
        />
      </Card>

      <Collapse
        expandIcon={({ isActive }) => <SettingsOutlined rotate={isActive ? 90 : 0} />}
        items={[
          {
            key: 'settings',
            label: 'Advanced Settings & Validation Logic',
            children: (
              <Form layout="vertical">
                <Space direction="vertical" style={{ width: '100%' }} size="middle">
                  <Form.Item label="Report Name">
                    <Input
                      value={config.reportName}
                      onChange={(e) => onChange({ ...config, reportName: e.target.value })}
                    />
                  </Form.Item>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '24px' }}>
          <Form.Item label="Variance Tolerance" help="Ignore variances within this threshold">
                      <InputNumber
                        style={{ width: '100%' }}
                        value={config.tolerance}
                        onChange={(val) => onChange({ ...config, tolerance: val || 0 })}
                        step={0.01}
                      />
                    </Form.Item>
          <Form.Item label="Standardize Keys" help="Trim, lowercase, and normalize numeric IDs (e.g. 513808.0 → 513808)">
                      <Switch
                        checked={config.standardizeKeys}
                        onChange={(checked) => onChange({ ...config, standardizeKeys: checked })}
                      />
                    </Form.Item>
                  </div>
                  <Form.Item label="Standardize Dates" help="Strip time components from timestamps (supports T-format and space-separated: 2025-12-01 00:00:00)">
                    <Switch
                      checked={config.standardizeDates}
                      onChange={(checked) => onChange({ ...config, standardizeDates: checked })}
                    />
                  </Form.Item>
                </Space>
              </Form>
            ),
          },
        ]}
      />

    </Space>
  );
}
