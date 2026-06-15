import { Card, Row, Col, Statistic, Space, Typography } from '@duxton-web/ui';
import { TickMarkFilled, WarningOutlined, CloseCircleOutlined } from '@duxton-web/icons';
import { ReconResult } from '../types';

const { Title, Text } = Typography;

interface ExecutiveSummaryDashboardProps {
  result: ReconResult;
  onChartClick?: (status: string) => void;
}

export function ExecutiveSummaryDashboard({ result, onChartClick }: ExecutiveSummaryDashboardProps) {
  // Determine overall status
  const hasVariances = result.summary.varianceCount > 0;
  const hasCritical = result.summary.missingInA > 0 || result.summary.missingInB > 0;

  let statusIcon: React.ReactNode;
  let statusColor: string;
  let statusText: string;
  let bannerBg: string;
  let bannerBorder: string;

  if (!hasVariances) {
    statusIcon = <span className="v-success-ping" style={{ display: 'inline-flex' }}><TickMarkFilled style={{ fontSize: 22, color: '#00b14f' }} /></span>;
    statusColor = '#00b14f';
    statusText = 'All Matched';
    bannerBg = '#d9fcde';
    bannerBorder = '#00b14f';
  } else if (hasCritical) {
    statusIcon = <CloseCircleOutlined style={{ fontSize: 22, color: '#d42e1c' }} />;
    statusColor = '#d42e1c';
    statusText = 'Critical Issues';
    bannerBg = '#fff1f0';
    bannerBorder = '#d42e1c';
  } else {
    statusIcon = <WarningOutlined style={{ fontSize: 22, color: '#f09800' }} />;
    statusColor = '#f09800';
    statusText = 'Variances Found';
    bannerBg = '#fffbe6';
    bannerBorder = '#f09800';
  }

  // Calculate match percentage against total unique keys from the full outer join
  // (matchedRows + varianceCount). Using totalRowsA alone as denominator is wrong:
  // rows missing-in-A exist only in Source B, so they never appear in totalRowsA,
  // causing the rate to read 100% even when there are unmatched records.
  const totalJoinRows = result.summary.matchedRows + result.summary.varianceCount;
  const matchPercentage = (() => {
    if (totalJoinRows === 0) return 100;
    const pct = parseFloat(((result.summary.matchedRows / totalJoinRows) * 100).toFixed(1));
    // Cap at 99.9 when issues exist — rounding can produce 100.0% for very high
    // match rates (e.g. 157,846/157,849 = 99.998%) which is visually misleading.
    if (result.summary.varianceCount > 0 && pct >= 100) return 99.9;
    return pct;
  })();

  // Sum of absolute variances across all mismatch records
  const totalVarianceAmount = result.summary.totalVarianceAmount ?? result.microVariances.reduce((sum, v) => sum + Math.abs(v.variance), 0);
  // Largest single variance
  const topVariance = result.summary.topVariance
    ?? result.microVariances.reduce((max, v) => Math.max(max, Math.abs(v.variance)), 0);

  // Prepare chart data — using Duxton brand tokens
  const chartData = [
    { name: 'Missing in Source A', value: result.summary.missingInA, color: '#f09800' },
    { name: 'Missing in Source B', value: result.summary.missingInB, color: '#d42e1c' },
    { name: 'Data Mismatch', value: result.summary.amountMismatches, color: '#d42e1c' },
    { name: 'Within Tolerance', value: result.summary.withinToleranceCount, color: '#136fd8' },
    { name: 'Matched', value: result.summary.matchedRows - result.summary.withinToleranceCount, color: '#00b14f' },
  ].filter(item => item.value > 0);

  return (
    <Space direction="vertical" size="large" style={{ width: '100%' }}>
      {/* Status Banner */}
      <Card
        className="v-status-banner"
        style={{
          background: bannerBg,
          borderColor: bannerBorder,
          borderWidth: 1.5,
          boxShadow: `0 4px 16px ${bannerBorder}44`,
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
          <Space size={12}>
            {statusIcon}
            <div>
              <Title level={4} style={{ margin: 0, color: statusColor }}>{statusText}</Title>
              <Text type="secondary">Report: {result.reportName}</Text>
            </div>
          </Space>
          <div style={{ fontSize: 12, color: '#707070', textAlign: 'right', lineHeight: '1.8' }}>
            <div>
              <strong>Run at:</strong>{' '}
              {new Date(result.runAt).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' })}
            </div>
            <div>
              <strong>A:</strong> {result.sourceAFileName} ({result.sourceARowCount.toLocaleString()} rows)
            </div>
            <div>
              <strong>B:</strong> {result.sourceBFileName} ({result.sourceBRowCount.toLocaleString()} rows)
            </div>
          </div>
        </div>
      </Card>

      {/* Key Metrics Grid */}
      <Row gutter={[16, 16]}>
        {[
          { title: 'Total Rows Matched', value: result.summary.matchedRows, color: '#00b14f', precision: 0, prefix: undefined, suffix: undefined },
          { title: 'Total Variance Amount', value: totalVarianceAmount, color: hasVariances ? '#d42e1c' : '#00b14f', precision: 2, prefix: '$', suffix: undefined },
          { title: 'Match Rate', value: matchPercentage, color: matchPercentage === 100 ? '#00b14f' : '#f09800', precision: 1, prefix: undefined, suffix: '%' },
          { title: 'Total Issues', value: result.summary.varianceCount, color: result.summary.varianceCount > 0 ? '#d42e1c' : '#00b14f', precision: 0, prefix: undefined, suffix: undefined },
        ].map((stat, i) => (
          <Col xs={24} sm={12} md={6} key={stat.title}>
            <Card
              className="v-kpi-card v-slide-in-up"
              style={{ borderRadius: 12, boxShadow: '0 2px 12px rgba(28,28,28,0.08)', animationDelay: `${i * 60}ms` }}
            >
              <Statistic
                title={stat.title}
                value={stat.value}
                precision={stat.precision}
                prefix={stat.prefix}
                suffix={stat.suffix}
                valueStyle={{ color: stat.color }}
              />
            </Card>
          </Col>
        ))}
      </Row>

      {/* Variance Distribution Chart */}
      {chartData.length > 0 && (
        <Card
          title="Variance Distribution"
          className="v-slide-in-up"
          style={{ borderRadius: 12, boxShadow: '0 2px 12px rgba(28,28,28,0.08)', cursor: 'pointer', animationDelay: '200ms' }}
          onClick={() => onChartClick?.('any')}
        >
          <Space direction="vertical" style={{ width: '100%' }} size="middle">
            {chartData.map((item, index) => {
              const total = chartData.reduce((sum, d) => sum + d.value, 0);
              const percentage = total > 0 ? (item.value / total) * 100 : 0;
              return (
                <div key={item.name}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                    <span style={{ fontWeight: 600, cursor: 'pointer', fontSize: 13 }} onClick={() => onChartClick?.(item.name)}>
                      {item.name}
                    </span>
                    <span style={{ color: '#707070', fontSize: 13 }}>{item.value.toLocaleString()} ({percentage.toFixed(1)}%)</span>
                  </div>
                  <div
                    style={{
                      width: '100%',
                      height: 22,
                      backgroundColor: '#f0f0f0',
                      borderRadius: 6,
                      overflow: 'hidden',
                      cursor: 'pointer',
                    }}
                    onClick={() => onChartClick?.(item.name)}
                  >
                    <div
                      className="v-bar-fill"
                      style={{
                        height: '100%',
                        width: `${percentage}%`,
                        background: `linear-gradient(90deg, ${item.color}cc, ${item.color})`,
                        borderRadius: 6,
                        animationDelay: `${index * 80 + 250}ms`,
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </Space>
        </Card>
      )}

      {/* Quick Stats Row */}
      <Row gutter={[16, 16]}>
        {[
          { title: 'Critical Issues', value: result.summary.missingInA + result.summary.missingInB, color: '#d42e1c', precision: 0, prefix: undefined, suffix: undefined },
          { title: 'Within Tolerance', value: result.summary.withinToleranceCount, color: '#136fd8', precision: 0, prefix: undefined, suffix: undefined },
          { title: 'Missing Records', value: result.summary.missingInA + result.summary.missingInB, color: (result.summary.missingInA + result.summary.missingInB) > 0 ? '#d42e1c' : '#00b14f', precision: 0, prefix: undefined, suffix: undefined },
          { title: 'Top Variance', value: topVariance, color: topVariance > 0 ? '#d42e1c' : '#00b14f', precision: 2, prefix: '$', suffix: undefined },
        ].map((stat, i) => (
          <Col xs={24} sm={12} md={6} key={stat.title}>
            <Card
              className="v-kpi-card v-slide-in-up"
              style={{ borderRadius: 12, boxShadow: '0 2px 12px rgba(28,28,28,0.08)', animationDelay: `${i * 60 + 320}ms` }}
            >
              <Statistic
                title={stat.title}
                value={stat.value}
                precision={stat.precision}
                prefix={stat.prefix}
                suffix={stat.suffix}
                valueStyle={{ color: stat.color }}
              />
            </Card>
          </Col>
        ))}
      </Row>
    </Space>
  );
}
