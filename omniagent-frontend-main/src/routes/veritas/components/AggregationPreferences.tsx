import { Card, Space, Checkbox, Select, Row, Col, Empty } from '@duxton-web/ui';
import { AggregationField, AggregationType } from '../types';

interface AggregationPreferencesProps {
  availableFields: AggregationField[];
  selectedFields: AggregationField[];
  onFieldsChange: (fields: AggregationField[]) => void;
}

const AGGREGATION_TYPES: { label: string; value: AggregationType }[] = [
  { label: 'Sum', value: 'sum' },
  { label: 'Average', value: 'avg' },
  { label: 'Minimum', value: 'min' },
  { label: 'Maximum', value: 'max' },
  { label: 'Count', value: 'count' },
];

export function AggregationPreferences({
  availableFields,
  selectedFields,
  onFieldsChange,
}: AggregationPreferencesProps) {
  const selectedFieldNames = new Set(selectedFields.map((f) => f.name));

  const handleFieldToggle = (fieldName: string, isChecked: boolean) => {
    if (isChecked) {
      // Add field if not already present
      if (!selectedFields.find((f) => f.name === fieldName)) {
        const fieldDef = availableFields.find((f) => f.name === fieldName);
        if (fieldDef) {
          onFieldsChange([...selectedFields, fieldDef]);
        }
      }
    } else {
      // Remove field
      onFieldsChange(selectedFields.filter((f) => f.name !== fieldName));
    }
  };

  const handleAggregationTypeChange = (fieldName: string, newType: AggregationType) => {
    const updated = selectedFields.map((f) =>
      f.name === fieldName ? { ...f, type: newType } : f
    );
    onFieldsChange(updated);
  };

  if (availableFields.length === 0) {
    return (
      <Card title="Aggregation Preferences" style={{ marginTop: 24 }}>
        <Empty description="No numeric columns detected in the uploaded data" />
      </Card>
    );
  }

  return (
    <Card title="Aggregation Preferences" style={{ marginTop: 24 }}>
      <Space direction="vertical" style={{ width: '100%' }} size="middle">
        <div style={{ fontSize: 13, color: '#8c8c8c' }}>
          Select numeric fields to aggregate and choose the aggregation type for each field. Leave empty to skip aggregation.
        </div>

        <Space direction="vertical" style={{ width: '100%' }} size="small">
          {availableFields.map((field) => {
            const isSelected = selectedFieldNames.has(field.name);
            const selectedField = selectedFields.find((f) => f.name === field.name);

            return (
              <Row key={field.name} gutter={[16, 16]} align="middle">
                <Col xs={24} sm={8}>
                  <Checkbox
                    checked={isSelected}
                    onChange={(e) => handleFieldToggle(field.name, e.target.checked)}
                  >
                    {field.label}
                  </Checkbox>
                </Col>
                <Col xs={24} sm={16}>
                  {isSelected && selectedField && (
                    <Select
                      value={selectedField.type}
                      onChange={(value) => handleAggregationTypeChange(field.name, value)}
                      options={AGGREGATION_TYPES}
                      style={{ minWidth: 150 }}
                    />
                  )}
                </Col>
              </Row>
            );
          })}
        </Space>

        {selectedFields.length > 0 && (
          <div style={{ marginTop: 12, padding: 12, backgroundColor: '#fafafa', borderRadius: 4 }}>
            <div style={{ fontSize: 12, fontWeight: 500, marginBottom: 8 }}>
              Selected: {selectedFields.map((f) => `${f.label} (${f.type.toUpperCase()})`).join(', ')}
            </div>
          </div>
        )}
      </Space>
    </Card>
  );
}
