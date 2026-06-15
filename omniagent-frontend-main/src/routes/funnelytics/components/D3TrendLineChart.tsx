import React, { useEffect, useRef, useState } from 'react';
import * as d3 from 'd3';

interface TrendLineDataPoint {
  time_period: string;
  pair_id: string;
  pair_label: string;
  source_event: string;
  target_event: string;
  // User counts
  source_user_count: number;
  target_user_count: number;
  conversion_user_count: number;
  // Session counts
  source_session_count: number;
  target_session_count: number;
  conversion_session_count: number;
}

// Helper to get counts based on selected metric
const getMetricCounts = (point: TrendLineDataPoint, metric: string) => {
  if (metric === 'sessions') {
    return {
      sourceCount: point.source_session_count || 0,
      targetCount: point.target_session_count || 0,
      conversionCount: point.conversion_session_count || 0,
    };
  }
  // Default to users
  return {
    sourceCount: point.source_user_count || 0,
    targetCount: point.target_user_count || 0,
    conversionCount: point.conversion_user_count || 0,
  };
};

// Calculate conversion rate based on metric
const getConversionRate = (
  point: TrendLineDataPoint,
  metric: string,
): number => {
  const { sourceCount, conversionCount } = getMetricCounts(point, metric);
  return sourceCount > 0
    ? Math.round(((100.0 * conversionCount) / sourceCount) * 100) / 100
    : 0;
};

interface TrendLinePairSummary {
  pair_id: string;
  pair_label: string;
  source_event: string;
  target_event: string;
  avg_conversion_rate: number;
  min_conversion_rate: number;
  max_conversion_rate: number;
  total_source_count: number;
  total_conversion_count: number;
  data_points: number;
}

interface D3TrendLineChartProps {
  dataPoints: TrendLineDataPoint[];
  pairSummaries: TrendLinePairSummary[];
  width?: number;
  height?: number;
  title?: string;
  granularity?: string;
  metric?: string;
  selectedPairs?: string[];
  pairAliases?: Record<string, string>;
  onPairRename?: (pairId: string, newName: string) => void;
  onPairHover?: (
    pairId: string | null,
    sourceEvent?: string,
    targetEvent?: string,
  ) => void;
}

// Color palette for different conversion pairs
const PAIR_COLORS = [
  '#00A86B', // Enterprise green
  '#3B82F6', // Blue
  '#F59E0B', // Amber
  '#EF4444', // Red
  '#8B5CF6', // Purple
  '#EC4899', // Pink
  '#14B8A6', // Teal
  '#F97316', // Orange
  '#6366F1', // Indigo
  '#84CC16', // Lime
];

const D3TrendLineChart: React.FC<D3TrendLineChartProps> = ({
  dataPoints,
  pairSummaries,
  width = 900,
  height = 450,
  title = 'Conversion Rate Trend',
  granularity = 'daily',
  metric = 'users',
  selectedPairs,
  pairAliases = {},
  onPairRename,
  onPairHover,
}) => {
  const svgRef = useRef<SVGSVGElement>(null);
  const tooltipRef = useRef<HTMLDivElement>(null);
  const legendRef = useRef<HTMLDivElement>(null);
  const [hoveredPair, setHoveredPair] = useState<string | null>(null);

  // Get display label for a pair
  const getPairLabel = (pairId: string, defaultLabel: string) => {
    return pairAliases[pairId] || defaultLabel;
  };

  // Fire onPairHover with the pair's original source/target events for screen key matching
  const firePairHover = (pairId: string | null) => {
    if (!onPairHover) return;
    if (pairId === null) {
      onPairHover(null);
      return;
    }
    const pairData = dataPoints.find((d) => d.pair_id === pairId);
    onPairHover(pairId, pairData?.source_event, pairData?.target_event);
  };

  useEffect(() => {
    if (!svgRef.current || !dataPoints.length) return;

    // Clear previous chart
    d3.select(svgRef.current).selectAll('*').remove();

    // Filter data by selected pairs if specified
    const filteredData =
      selectedPairs && selectedPairs.length > 0
        ? dataPoints.filter((d) => selectedPairs.includes(d.pair_id))
        : dataPoints;

    if (filteredData.length === 0) return;

    // Setup dimensions
    const margin = { top: 30, right: 150, bottom: 60, left: 70 };
    const innerWidth = width - margin.left - margin.right;
    const innerHeight = height - margin.top - margin.bottom;

    const svg = d3
      .select(svgRef.current)
      .attr('width', width)
      .attr('height', height);

    const g = svg
      .append('g')
      .attr('transform', `translate(${margin.left},${margin.top})`);

    // Parse dates and group by pair
    const parseDate = d3.timeParse('%Y-%m-%d');
    const pairGroups = d3.group(filteredData, (d) => d.pair_id);
    const uniquePairs = Array.from(pairGroups.keys());

    // Create color scale
    const colorScale = d3
      .scaleOrdinal<string>()
      .domain(uniquePairs)
      .range(PAIR_COLORS);

    // Create scales
    const allDates = filteredData
      .map((d) => parseDate(d.time_period))
      .filter(Boolean) as Date[];
    const xScale = d3
      .scaleTime()
      .domain(d3.extent(allDates) as [Date, Date])
      .range([0, innerWidth]);

    const maxRate =
      d3.max(filteredData, (d) => getConversionRate(d, metric)) || 100;
    const yScale = d3
      .scaleLinear()
      .domain([0, Math.min(maxRate * 1.1, 100)])
      .range([innerHeight, 0]);

    // Create axes
    const xAxis = d3
      .axisBottom(xScale)
      .ticks(
        d3.timeDay.every(
          granularity === 'daily' ? 1 : granularity === 'weekly' ? 7 : 30,
        ),
      )
      .tickFormat((d) => {
        const date = d as Date;
        if (granularity === 'yearly') return d3.timeFormat('%Y')(date);
        if (granularity === 'monthly') return d3.timeFormat('%b %Y')(date);
        if (granularity === 'weekly') return d3.timeFormat('%b %d')(date);
        return d3.timeFormat('%b %d')(date);
      });

    const yAxis = d3
      .axisLeft(yScale)
      .ticks(10)
      .tickFormat((d) => `${d}%`);

    // Add X axis
    g.append('g')
      .attr('transform', `translate(0,${innerHeight})`)
      .call(xAxis)
      .selectAll('text')
      .attr('transform', 'rotate(-45)')
      .style('text-anchor', 'end')
      .attr('dx', '-0.5em')
      .attr('dy', '0.5em')
      .attr('fill', '#6b7280')
      .attr('font-size', '11px');

    // Add Y axis
    g.append('g')
      .call(yAxis)
      .selectAll('text')
      .attr('fill', '#6b7280')
      .attr('font-size', '11px');

    // Add Y axis label
    g.append('text')
      .attr('transform', 'rotate(-90)')
      .attr('y', -50)
      .attr('x', -innerHeight / 2)
      .attr('text-anchor', 'middle')
      .attr('fill', '#374151')
      .attr('font-size', '12px')
      .attr('font-weight', '500')
      .text('Conversion Rate (%)');

    // Create line generator
    const line = d3
      .line<TrendLineDataPoint>()
      .x((d) => xScale(parseDate(d.time_period) as Date))
      .y((d) => yScale(getConversionRate(d, metric)))
      .curve(d3.curveMonotoneX);

    // Create tooltip
    const tooltip = d3
      .select(tooltipRef.current)
      .style('position', 'fixed')
      .style('visibility', 'hidden')
      .style('background-color', 'rgba(0, 0, 0, 0.9)')
      .style('color', 'white')
      .style('padding', '12px 16px')
      .style('border-radius', '8px')
      .style('font-size', '13px')
      .style('pointer-events', 'none')
      .style('z-index', '9999')
      .style('max-width', '350px')
      .style('box-shadow', '0 4px 16px rgba(0,0,0,0.3)');

    // Draw lines and points for each pair
    pairGroups.forEach((pairData, pairId) => {
      const sortedData = pairData.sort(
        (a, b) =>
          (parseDate(a.time_period)?.getTime() || 0) -
          (parseDate(b.time_period)?.getTime() || 0),
      );
      const color = colorScale(pairId);
      // Draw line — class used by hover effect to update styles without full redraw
      g.append('path')
        .datum(sortedData)
        .attr(
          'class',
          `trend-line pair-${pairId.replace(/[^a-zA-Z0-9]/g, '_')}`,
        )
        .attr('data-pair-id', pairId)
        .attr('fill', 'none')
        .attr('stroke', color)
        .attr('stroke-width', 2)
        .attr('opacity', 1)
        .attr('d', line)
        .style('transition', 'opacity 0.2s, stroke-width 0.2s');

      // Wide transparent hit area — only updates hoveredPair state, no firePairHover
      // (firePairHover is called from legend to avoid D3 redraw race conditions)
      g.append('path')
        .datum(sortedData)
        .attr('fill', 'none')
        .attr('stroke', 'transparent')
        .attr('stroke-width', 16)
        .attr('d', line)
        .style('cursor', 'pointer')
        .on('mouseover', () => setHoveredPair(pairId))
        .on('mouseout', () => setHoveredPair(null));

      // Draw points — class used by hover effect
      g.selectAll(`.point-${pairId.replace(/[^a-zA-Z0-9]/g, '_')}`)
        .data(sortedData)
        .enter()
        .append('circle')
        .attr(
          'class',
          `trend-point point-${pairId.replace(/[^a-zA-Z0-9]/g, '_')}`,
        )
        .attr('data-pair-id', pairId)
        .attr('cx', (d) => xScale(parseDate(d.time_period) as Date))
        .attr('cy', (d) => yScale(getConversionRate(d, metric)))
        .attr('r', 4)
        .attr('fill', color)
        .attr('stroke', 'white')
        .attr('stroke-width', 2)
        .attr('opacity', 1)
        .style('cursor', 'pointer')
        .on('mouseover', function (event: MouseEvent, d: TrendLineDataPoint) {
          d3.select(this).attr('r', 7).attr('stroke-width', 3);
          setHoveredPair(d.pair_id);
          firePairHover(d.pair_id);

          const pairLabel = getPairLabel(d.pair_id, d.pair_label);
          tooltip.style('visibility', 'visible').html(`
              <div style="margin-bottom: 8px; border-bottom: 1px solid rgba(255,255,255,0.2); padding-bottom: 8px;">
                <strong style="font-size: 14px; color: ${color};">${pairLabel}</strong>
              </div>
              <div style="line-height: 1.8;">
                <div><strong>Date:</strong> ${d.time_period}</div>
                <div><strong>Conversion Rate:</strong> ${getConversionRate(d, metric).toFixed(2)}%</div>
                <div><strong>Source ${metric}:</strong> ${getMetricCounts(d, metric).sourceCount.toLocaleString()}</div>
                <div><strong>Converted:</strong> ${getMetricCounts(d, metric).conversionCount.toLocaleString()}</div>
              </div>
            `);
        })
        .on('mousemove', (event: MouseEvent) => {
          tooltip
            .style('top', `${event.clientY - 10}px`)
            .style('left', `${event.clientX + 15}px`);
        })
        .on('mouseout', function () {
          d3.select(this).attr('r', 4).attr('stroke-width', 2);
          tooltip.style('visibility', 'hidden');
          setHoveredPair(null);
          // firePairHover(null) not called here — SVG onMouseLeave handles it
          // to avoid D3 DOM removal triggering a spurious clear
        });
    });

    // Add title
    svg
      .append('text')
      .attr('x', width / 2)
      .attr('y', 20)
      .attr('text-anchor', 'middle')
      .attr('font-size', '16px')
      .attr('font-weight', '600')
      .attr('fill', '#374151')
      .text(title);
  }, [
    dataPoints,
    selectedPairs,
    pairAliases,
    width,
    height,
    title,
    granularity,
    metric,
    onPairHover,
  ]);

  // Lightweight hover effect — updates line/point styles without rebuilding the chart,
  // preventing D3 DOM removal from firing spurious mouseout events
  useEffect(() => {
    if (!svgRef.current) return;
    const svg = d3.select(svgRef.current);

    svg.selectAll<SVGPathElement, unknown>('.trend-line').each(function () {
      const el = d3.select(this);
      const pid = el.attr('data-pair-id');
      const isHovered = hoveredPair === pid;
      const isOther = hoveredPair !== null && !isHovered;
      el.attr('stroke-width', isHovered ? 3 : 2).attr(
        'opacity',
        isOther ? 0.2 : 1,
      );
    });

    svg.selectAll<SVGCircleElement, unknown>('.trend-point').each(function () {
      const el = d3.select(this);
      const pid = el.attr('data-pair-id');
      const isOther = hoveredPair !== null && hoveredPair !== pid;
      el.attr('opacity', isOther ? 0.2 : 1);
    });
  }, [hoveredPair]);

  // Render legend separately for interactivity
  const uniquePairs = Array.from(new Set(dataPoints.map((d) => d.pair_id)));
  const filteredPairs =
    selectedPairs && selectedPairs.length > 0
      ? uniquePairs.filter((id) => selectedPairs.includes(id))
      : uniquePairs;

  return (
    <div
      style={{ position: 'relative' }}
      onMouseLeave={() => {
        setHoveredPair(null);
        if (onPairHover) onPairHover(null);
      }}
    >
      <svg ref={svgRef} style={{ display: 'block', margin: '0 auto' }} />
      <div ref={tooltipRef} />

      {/* Interactive Legend */}
      <div
        ref={legendRef}
        style={{
          position: 'absolute',
          top: '40px',
          right: '20px',
          background: 'rgba(255, 255, 255, 0.95)',
          border: '1px solid #e5e7eb',
          borderRadius: '8px',
          padding: '12px',
          maxWidth: '200px',
          boxShadow: '0 2px 8px rgba(0,0,0,0.1)',
        }}
      >
        <div
          style={{
            fontSize: '12px',
            fontWeight: '600',
            marginBottom: '8px',
            color: '#374151',
          }}
        >
          Conversion Pairs
        </div>
        {filteredPairs.map((pairId, index) => {
          const pairData = dataPoints.find((d) => d.pair_id === pairId);
          const summary = pairSummaries.find((s) => s.pair_id === pairId);
          const label = getPairLabel(pairId, pairData?.pair_label || pairId);
          const color = PAIR_COLORS[index % PAIR_COLORS.length];

          return (
            <div
              key={pairId}
              style={{
                display: 'flex',
                alignItems: 'center',
                padding: '6px 4px',
                borderRadius: '4px',
                cursor: 'pointer',
                backgroundColor:
                  hoveredPair === pairId ? '#f3f4f6' : 'transparent',
                transition: 'background-color 0.2s',
              }}
              onMouseEnter={() => {
                setHoveredPair(pairId);
                firePairHover(pairId);
              }}
              onMouseLeave={() => {
                setHoveredPair(null);
                firePairHover(null);
              }}
              onDoubleClick={() => {
                if (onPairRename) {
                  const newName = prompt(
                    'Enter new name for this conversion pair:',
                    label,
                  );
                  if (newName && newName.trim()) {
                    onPairRename(pairId, newName.trim());
                  }
                }
              }}
              title={onPairRename ? 'Double-click to rename' : undefined}
            >
              <div
                style={{
                  width: '12px',
                  height: '12px',
                  borderRadius: '50%',
                  backgroundColor: color,
                  marginRight: '8px',
                  flexShrink: 0,
                }}
              />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div
                  style={{
                    fontSize: '11px',
                    color: '#374151',
                    whiteSpace: 'nowrap',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                  }}
                >
                  {label}
                </div>
                {summary && (
                  <div style={{ fontSize: '10px', color: '#6b7280' }}>
                    Avg: {summary.avg_conversion_rate.toFixed(1)}%
                  </div>
                )}
              </div>
            </div>
          );
        })}
        {onPairRename && (
          <div
            style={{
              fontSize: '10px',
              color: '#9ca3af',
              marginTop: '8px',
              paddingTop: '8px',
              borderTop: '1px solid #e5e7eb',
            }}
          >
            Double-click to rename
          </div>
        )}
      </div>
    </div>
  );
};

export default D3TrendLineChart;
