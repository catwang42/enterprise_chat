import { Card, Space, Checkbox, Select, InputNumber, Button, Divider, Row, Col } from '@duxton-web/ui';
import type { AggregationConfig, AggregationField, AggregationType } from '../types';

interface AggregationConfigProps {
  availableFields: AggregationField[];
  currentConfig: AggregationConfig;
  onConfigChange: (config: AggregationConfig) => void;
  onApply: () => void;
}

const AGGREGATION_TYPES: { label: string; value: AggregationType }[] = [
  { label: 'Sum', value: 'sum' },
  { label: 'Average', value: 'avg' },
  { label: 'Minimum', value: 'min' },
  { label: 'Maximum', value: 'max' },
  { label: 'Count', value: 'count' },
];

const GROUP_BY_OPTIONS = [
  { label: 'None (Flat)', value: 'none' },
  { label: 'By Status Type', value: 'type' },
  { label: 'By Summary Level', value: 'summaryLevel' },
  { label: 'By Amount Bucket', value: 'amountBucket' },
  { label: 'By Custom Column', value: 'customColumn' },
];

export function AggregationConfig({
  availableFields,
  currentConfig,
  onConfigChange,
  onApply,
}: AggregationConfigProps) {
  const handleFieldToggle = (fieldName: string, isChecked: boolean) => {
    let {fields} = currentConfig;

    if (isChecked) {
      // Add field if not already present
      if (!fields.find((f) => f.name === fieldName)) {
        const fieldDef = availableFields.find((f) => f.name === fieldName);
        if (fieldDef) {
          fields = [...fields, fieldDef];
        }
      }
    } else {
      // Remove field
      fields = fields.filter((f) => f.name !== fieldName);
    }

    onConfigChange({ ...currentConfig, fields });
  };

  const handleAggregationTypeChange = (fieldName: string, newType: AggregationType) => {
    const fields = currentConfig.fields.map((f) =>
      f.name === fieldName ? { ...f, type: newType } : f
    );
    onConfigChange({ ...currentConfig, fields });
  };

  const handleGroupByChange = (value: string) => {
    onConfigChange({
      ...currentConfig,
      groupBy: value as any,
    });
  };

  const handleBucketSizeChange = (value: number | null) => {
    onConfigChange({
      ...currentConfig,
      bucketSize: value || 1000,
    });
  };

  const handleCustomColumnChange = (value: string) => {
    onConfigChange({
      ...currentConfig,
      customGroupColumn: value,
    });
  };

  const selectedFieldNames = new Set(currentConfig.fields.map((f) => f.name));

  return (
    <Space direction="vertical" style={{ width: '100%' }} size="large">
      {/* Fields Selection */}
      <Card title="1. Select Fields to Aggregate">
        <Space direction="vertical" style={{ width: '100%' }}>
          {availableFields.length === 0 ? (
            <div style={{ color: '#8c8c8c', padding: '12px' }}>No numeric fields found in data</div>
          ) : (
            availableFields.map((field) => (
              <Row key={field.name} gutter={[16, 16]} align="middle">
                <Col xs={24} sm={8}>
                  <Checkbox
                    checked={selectedFieldNames.has(field.name)}
                    onChange={(e) => handleFieldToggle(field.name, e.target.checked)}
                  >
                    {field.label}
                  </Checkbox>
                </Col>
                <Col xs={24} sm={16}>
                  {selectedFieldNames.has(field.name) && (
                    <Select
                      value={
                        currentConfig.fields.find((f) => f.name === field.name)?.type || 'sum'
                      }
                      onChange={(value) => handleAggregationTypeChange(field.name, value)}
                      options={AGGREGATION_TYPES}
                      style={{ minWidth: 150 }}
                    />
                  )}
                </Col>
              </Row>
            ))
          )}
        </Space>
      </Card>

      <Divider />

      {/* Grouping Configuration */}
      <Card title="2. Configure Grouping">
        <Space direction="vertical" style={{ width: '100%' }} size="middle">
          <div>
            <label style={{ display: 'block', marginBottom: 8, fontWeight: 500 }}>
              Group By:
            </label>
            <Select
              value={currentConfig.groupBy}
              onChange={handleGroupByChange}
              options={GROUP_BY_OPTIONS}
              style={{ width: '100%' }}
            />
          </div>

          {currentConfig.groupBy === 'amountBucket' && (
            <div>
              <label style={{ display: 'block', marginBottom: 8, fontWeight: 500 }}>
                Bucket Size:
              </label>
              <InputNumber
                value={currentConfig.bucketSize || 1000}
                onChange={handleBucketSizeChange}
                min={1}
                step={100}
                style={{ width: '100%' }}
                placeholder="Enter bucket size (e.g., 1000)"
              />
            </div>
          )}

          {currentConfig.groupBy === 'customColumn' && (
            <div>
              <label style={{ display: 'block', marginBottom: 8, fontWeight: 500 }}>
                Select Column:
              </label>
              <Select
                value={currentConfig.customGroupColumn || ''}
                onChange={handleCustomColumnChange}
                options={availableFields.map((f) => ({ label: f.name, value: f.name }))}
                placeholder="Select a column to group by"
                style={{ width: '100%' }}
              />
            </div>
          )}
        </Space>
      </Card>

      <Divider />

      {/* Configuration Summary */}
      {currentConfig.fields.length > 0 && (
        <Card title="Configuration Summary" style={{ backgroundColor: '#fafafa' }}>
          <Space direction="vertical" size="small">
            <div>
              <strong>Fields to Aggregate:</strong> {currentConfig.fields.map((f) => f.label).join(', ')}
            </div>
            <div>
              <strong>Aggregation Types:</strong>{' '}
              {currentConfig.fields
                .map((f) => `${f.label} (${f.type.toUpperCase()})`)
                .join(', ')}
            </div>
            <div>
              <strong>Group By:</strong> {GROUP_BY_OPTIONS.find((o) => o.value === currentConfig.groupBy)?.label}
              {currentConfig.groupBy === 'amountBucket' && ` (${currentConfig.bucketSize})`}
              {currentConfig.groupBy === 'customColumn' && ` (${currentConfig.customGroupColumn})`}
            </div>
          </Space>
        </Card>
      )}

      {/* Apply Button */}
      <div style={{ textAlign: 'right' }}>
        <Button
          type="primary"
          onClick={onApply}
          disabled={currentConfig.fields.length === 0}
          size="large"
        >
          Apply Aggregation
        </Button>
      </div>
    </Space>
  );
}
