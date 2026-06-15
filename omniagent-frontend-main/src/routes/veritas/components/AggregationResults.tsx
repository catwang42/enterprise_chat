import { Card, Space, Empty } from '@duxton-web/ui';
import { AggregationResult, AggregationType } from '../types';

interface AggregationResultsProps {
  result: AggregationResult | null;
}

function formatNumber(value: number, type?: AggregationType): string {
  if (value === 0) return '0';
  if (Number.isNaN(value)) return 'N/A';

  // For most types, show as currency for variance
  if (Math.abs(value) >= 1) {
    return `$${  Math.abs(value).toLocaleString('en-US', { maximumFractionDigits: 2 })}`;
  }

  return value.toLocaleString('en-US', { maximumFractionDigits: 2 });
}

export function AggregationResults({ result }: AggregationResultsProps) {
  if (!result || result.rows.length === 0) {
    return (
      <Card title="Aggregation Results">
        <Empty description="No aggregation configured or no results to display" />
      </Card>
    );
  }

  const columnNames = result.config.fields.map((f) => f.name);

  return (
    <Card title="Aggregation Results" style={{ marginBottom: 24 }}>
      <Space direction="vertical" style={{ width: '100%' }} size="middle">
        {/* Summary Info */}
        <div style={{ fontSize: 12, color: '#8c8c8c' }}>
          Aggregating by: <strong>{result.config.groupBy}</strong> | Fields:{' '}
          <strong>
            {result.config.fields.map((f) => `${f.name} (${f.type.toUpperCase()})`).join(', ')}
          </strong>
        </div>

        {/* Results Table */}
        <div style={{ overflowX: 'auto', border: '1px solid #e8e8e8', borderRadius: 4 }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead>
              <tr style={{ backgroundColor: '#fafafa', borderBottom: '2px solid #e8e8e8' }}>
                <th style={{ padding: 12, textAlign: 'left', fontWeight: 'bold', borderRight: '1px solid #e8e8e8' }}>
                  Group
                </th>
                <th style={{ padding: 12, textAlign: 'right', fontWeight: 'bold', borderRight: '1px solid #e8e8e8' }}>
                  Count
                </th>
                {columnNames.map((col) => (
                  <th
                    key={col}
                    style={{ padding: 12, textAlign: 'right', fontWeight: 'bold', borderRight: '1px solid #e8e8e8' }}
                  >
                    {col}
                  </th>
                ))}
                <th style={{ padding: 12, textAlign: 'right', fontWeight: 'bold', borderRight: '1px solid #e8e8e8' }}>
                  Variance
                </th>
                <th style={{ padding: 12, textAlign: 'right', fontWeight: 'bold' }}>%</th>
              </tr>
            </thead>
            <tbody>
              {result.rows.map((row, idx) => (
                <tr key={idx} style={{ borderBottom: '1px solid #e8e8e8' }}>
                  <td style={{ padding: 12, textAlign: 'left', borderRight: '1px solid #e8e8e8' }}>
                    <strong>{row.groupLabel}</strong>
                  </td>
                  <td style={{ padding: 12, textAlign: 'right', borderRight: '1px solid #e8e8e8' }}>
                    {row.count}
                  </td>
                  {columnNames.map((col) => (
                    <td
                      key={col}
                      style={{ padding: 12, textAlign: 'right', borderRight: '1px solid #e8e8e8' }}
                    >
                      {formatNumber(row.aggregations[col] || 0)}
                    </td>
                  ))}
                  <td style={{ padding: 12, textAlign: 'right', borderRight: '1px solid #e8e8e8', color: '#f5222d' }}>
                    <strong>{formatNumber(row.aggregations.variance || 0)}</strong>
                  </td>
                  <td style={{ padding: 12, textAlign: 'right' }}>
                    {(row.percentage || 0).toFixed(1)}%
                  </td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr style={{ backgroundColor: '#fafafa', borderTop: '2px solid #e8e8e8', fontWeight: 'bold' }}>
                <td style={{ padding: 12, textAlign: 'left', borderRight: '1px solid #e8e8e8' }}>
                  TOTAL
                </td>
                <td style={{ padding: 12, textAlign: 'right', borderRight: '1px solid #e8e8e8' }}>
                  {result.rows.reduce((sum, r) => sum + r.count, 0)}
                </td>
                {columnNames.map((col) => (
                  <td
                    key={col}
                    style={{ padding: 12, textAlign: 'right', borderRight: '1px solid #e8e8e8' }}
                  >
                    {formatNumber(result.totals[col] || 0)}
                  </td>
                ))}
                <td style={{ padding: 12, textAlign: 'right', borderRight: '1px solid #e8e8e8', color: '#f5222d' }}>
                  {formatNumber(result.totals.variance || 0)}
                </td>
                <td style={{ padding: 12, textAlign: 'right' }}>100%</td>
              </tr>
            </tfoot>
          </table>
        </div>
      </Space>
    </Card>
  );
}
