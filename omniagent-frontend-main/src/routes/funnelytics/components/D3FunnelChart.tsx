import React, { useEffect, useRef, useState } from 'react';
import * as d3 from 'd3';

interface ImageDetail {
  imageURL: string;
  annotation?: string;
  description?: string;
  updatedBy?: string;
  updatedAt?: number;
  grabDesignID?: string;
  source?: string;
  contentHash?: number;
  aiAnnotationStatus?: string;
}

interface FunnelStep {
  id: string;
  label: string;
  value: number;
  percentOfInitial?: number;
  percentOfPrevious?: number;
  sourceImages?: ImageDetail[];
  targetImages?: ImageDetail[];
}

interface D3FunnelChartProps {
  steps: FunnelStep[];
  width?: number;
  height?: number;
  title?: string;
  metricType?: string;
  labelOverrides?: Record<string, string>;
  onStepDoubleClick?: (originalLabel: string, currentLabel: string) => void;
  onStepHover?: (stepIndex: number | null) => void;
  hoveredStepIndex?: number | null;
  hideScreenshots?: boolean;
  compact?: boolean; // Compact mode for side-by-side view
}

const D3FunnelChart: React.FC<D3FunnelChartProps> = ({
  steps,
  width = 1050,
  height = 500,
  title = 'Funnel Chart',
  metricType = 'users',
  labelOverrides = {},
  onStepDoubleClick,
  onStepHover,
  hoveredStepIndex = null,
  hideScreenshots = false,
  compact = false,
}) => {
  const svgRef = useRef<SVGSVGElement>(null);
  const tooltipRef = useRef<HTMLDivElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  // Helper function to get display label (with override support)
  // Uses the original label as the key so overrides are shared across chart types.
  // Falls back to legacy ID-based key for backward compatibility with existing overrides.
  const getStepLabel = (stepId: string, originalLabel: string) => {
    return labelOverrides[originalLabel] || labelOverrides[stepId] || originalLabel;
  };

  // Helper function to find event-specific bounding boxes in annotation
  const findEventBoundingBoxes = (
    annotation: string | undefined,
    eventName: string,
  ): any[] => {
    if (!annotation || !eventName) return [];

    try {
      let parsed: any;

      if (typeof annotation === 'string') {
        parsed = JSON.parse(annotation);
      } else {
        parsed = annotation;
      }

      // Normalize to array of boxes
      let boxes: any[] = [];
      if (Array.isArray(parsed)) {
        boxes = parsed;
      } else if (parsed?.boundingBoxes && Array.isArray(parsed.boundingBoxes)) {
        boxes = parsed.boundingBoxes;
      }

      // Match event: annotation has "pax.track.geo.START_NAV", we have "START_NAV"
      const filtered = boxes.filter((item: any) => {
        const annoEvent = item.eventName || item.eventProperties?.name || '';
        return (
          annoEvent === eventName ||
          annoEvent.endsWith(`/${eventName}`) ||
          annoEvent.endsWith(`.${eventName}`)
        );
      });

      return filtered;
    } catch (e) {
      return [];
    }
  };

  // Scale bbox from image coords to display coords (container has objectFit: contain)
  const scaleBboxToDisplay = (
    box: {
      x: number;
      y: number;
      width: number;
      height: number;
      imageWidth?: number;
      imageHeight?: number;
    },
    containerWidth: number,
    containerHeight: number,
  ) => {
    const imgW = box.imageWidth || 300;
    const imgH = box.imageHeight || 628;
    const scaleX = containerWidth / imgW;
    const scaleY = containerHeight / imgH;
    const scale = Math.min(scaleX, scaleY); // objectFit: contain
    const offsetX = (containerWidth - imgW * scale) / 2;
    const offsetY = (containerHeight - imgH * scale) / 2;
    return {
      left: offsetX + box.x * scale,
      top: offsetY + box.y * scale,
      width: box.width * scale,
      height: box.height * scale,
    };
  };

  // Calculate height for each step including screenshot space
  const screenshotHeight = 120; // Height for screenshot thumbnails
  const screenshotMargin = 16; // Margin between screenshots and funnel
  const baseStepHeight = height / steps.length;

  // Margins - consistent with useEffect
  const margin = compact
    ? { top: 20, right: 60, bottom: 20, left: 10 }
    : { top: 40, right: 100, bottom: 40, left: 320 };

  // Calculate bar chart layout to align screenshots
  const chartMargin = { top: 20, right: 40, bottom: 130, left: 60 };
  // Ensure each bar has at least 180px of horizontal space; grow the chart as needed
  const minStepWidth = 180;
  const effectiveWidth = Math.max(
    width,
    steps.length * minStepWidth + chartMargin.left + chartMargin.right,
  );
  const chartWidth = effectiveWidth - chartMargin.left - chartMargin.right;
  const maxValue = d3.max(steps, (d) => d.value) || 1;

  const xScale = d3
    .scaleBand()
    .domain(steps.map((_, i) => i.toString()))
    .range([0, chartWidth])
    .padding(0.3);

  useEffect(() => {
    if (!svgRef.current || !steps.length) return;

    // Clear previous chart
    d3.select(svgRef.current).selectAll('*').remove();

    // Chart dimensions — extra bottom margin to accommodate multi-line labels + summary text
    const chartHeight = 350; // Fixed height for bar chart
    const totalHeight = chartHeight + chartMargin.top + chartMargin.bottom + 80;

    const svg = d3
      .select(svgRef.current)
      .attr('width', effectiveWidth)
      .attr('height', totalHeight);

    const g = svg
      .append('g')
      .attr('transform', `translate(${chartMargin.left},${chartMargin.top})`);

    // Scales - add 10% padding at top to avoid grid line at bar peak
    const yScale = d3
      .scaleLinear()
      .domain([0, maxValue * 1.1])
      .range([chartHeight, 0]);

    // Create tooltip
    const tooltip = d3
      .select(tooltipRef.current)
      .style('position', 'fixed')
      .style('visibility', 'hidden')
      .style('background-color', 'rgba(0, 0, 0, 0.85)')
      .style('color', 'white')
      .style('padding', '12px 16px')
      .style('border-radius', '8px')
      .style('font-size', '13px')
      .style('pointer-events', 'none')
      .style('z-index', '9999')
      .style('max-width', '350px')
      .style('box-shadow', '0 4px 16px rgba(0,0,0,0.25)');

    // Color scale - green gradient from dark to light (left to right)
    const colorScale = d3
      .scaleLinear<string>()
      .domain([0, steps.length - 1])
      .range(['#047857', '#86efac']); // Dark green to light green

    // Draw Y axis
    const yAxis = d3
      .axisLeft(yScale)
      .ticks(5)
      .tickFormat((d) => d3.format('.2s')(d));

    const yAxisGroup = g.append('g').attr('class', 'y-axis').call(yAxis);

    yAxisGroup
      .selectAll('text')
      .style('font-size', '11px')
      .style('fill', '#6b7280');

    // Hide the Y axis domain line
    yAxisGroup.select('.domain').remove();

    // Draw Y grid lines (dotted)
    const gridLines = g
      .append('g')
      .attr('class', 'grid')
      .call(
        d3
          .axisLeft(yScale)
          .ticks(5)
          .tickSize(-chartWidth)
          .tickFormat(() => ''),
      );

    gridLines
      .selectAll('line')
      .style('stroke', '#e5e7eb')
      .style('stroke-dasharray', '1,3') // Dotted: 1px dash, 3px gap
      .style('stroke-width', 1);

    // Hide the grid domain line
    gridLines.select('.domain').remove();

    // Draw Y axis baseline (vertical line)
    g.append('line')
      .attr('x1', 0)
      .attr('x2', 0)
      .attr('y1', 0)
      .attr('y2', chartHeight)
      .style('stroke', '#374151')
      .style('stroke-width', 1.5);

    // Draw X axis baseline (horizontal line at bottom)
    g.append('line')
      .attr('x1', 0)
      .attr('x2', chartWidth)
      .attr('y1', chartHeight)
      .attr('y2', chartHeight)
      .style('stroke', '#374151')
      .style('stroke-width', 1.5);

    // Draw bars
    steps.forEach((step, i) => {
      const stepLabel = getStepLabel(step.id, step.label);
      const barX = Number(xScale(i.toString()) || 0);
      const barWidth = xScale.bandwidth();
      const barHeight = chartHeight - yScale(step.value);
      const barY = yScale(step.value);

      // Draw bar
      const bar = g
        .append('rect')
        .attr('x', barX)
        .attr('y', barY)
        .attr('width', barWidth)
        .attr('height', barHeight)
        .attr('fill', colorScale(i))
        .attr('rx', 4)
        .style('cursor', 'pointer')
        .style('transition', 'opacity 0.2s');

      // Add hover effects
      bar
        .on('mouseover', function (event: MouseEvent) {
          d3.select(this).style('opacity', 0.8);
          if (onStepHover) onStepHover(i);

          const percentInitial =
            step.percentOfInitial !== undefined
              ? step.percentOfInitial.toFixed(1)
              : ((step.value / (steps[0]?.value || 1)) * 100).toFixed(1);
          const percentPrevious =
            step.percentOfPrevious !== undefined
              ? step.percentOfPrevious.toFixed(1)
              : i === 0
                ? '100.0'
                : ((step.value / (steps[i - 1]?.value || 1)) * 100).toFixed(1);

          tooltip.style('visibility', 'visible').html(`
              <div style="margin-bottom: 8px; border-bottom: 1px solid rgba(255,255,255,0.2); padding-bottom: 8px;">
                <strong style="font-size: 14px;">${stepLabel}</strong>
              </div>
              <div style="line-height: 1.6;">
                <div>Volume: <strong>${step.value.toLocaleString()}</strong> ${metricType}</div>
                <div>% of Initial: <strong>${percentInitial}%</strong></div>
                <div>% of Previous: <strong>${percentPrevious}%</strong></div>
                ${i > 0 ? `<div>Drop-off: <strong>${(100 - parseFloat(percentPrevious)).toFixed(1)}%</strong></div>` : ''}
              </div>
            `);
        })
        .on('mousemove', (event: MouseEvent) => {
          tooltip
            .style('top', `${event.clientY - 10}px`)
            .style('left', `${event.clientX + 15}px`);
        })
        .on('mouseout', function () {
          d3.select(this).style('opacity', 1);
          tooltip.style('visibility', 'hidden');
          if (onStepHover) onStepHover(null);
        })
        .on('dblclick', (event: MouseEvent) => {
          event.stopPropagation();
          if (onStepDoubleClick) {
            onStepDoubleClick(step.label, stepLabel);
          }
        });

      // Add value label on top of bar
      g.append('text')
        .attr('x', barX + barWidth / 2)
        .attr('y', barY - 8)
        .attr('text-anchor', 'middle')
        .attr('font-size', '13px')
        .attr('font-weight', '600')
        .attr('fill', '#374151')
        .text(`${step.value.toLocaleString()}`);

      // Add metric type label
      g.append('text')
        .attr('x', barX + barWidth / 2)
        .attr('y', barY - 24)
        .attr('text-anchor', 'middle')
        .attr('font-size', '11px')
        .attr('fill', '#6b7280')
        .text(metricType);

      // Add step label below X axis — multi-line wrapping
      // Labels are typically "STATE_NAME - scope/EVENT_NAME"; split on " - " first,
      // then break any remaining long chunk at natural word boundaries.
      const maxCharsPerLine = Math.max(12, Math.floor(barWidth / 6.5));

      const buildLines = (text: string): string[] => {
        const segments = text.split(' - ');
        const lines: string[] = [];
        segments.forEach((seg) => {
          if (seg.length <= maxCharsPerLine) {
            lines.push(seg);
          } else {
            // Break long segment at '_' or '/' boundaries
            let remaining = seg;
            while (remaining.length > maxCharsPerLine) {
              let bp = maxCharsPerLine;
              for (
                let k = maxCharsPerLine - 1;
                k > maxCharsPerLine - 6 && k > 0;
                k -= 1
              ) {
                if (remaining[k] === '_' || remaining[k] === '/') {
                  bp = k + 1;
                  break;
                }
              }
              lines.push(remaining.slice(0, bp));
              remaining = remaining.slice(bp);
            }
            if (remaining) lines.push(remaining);
          }
        });
        return lines;
      };

      const labelLines = buildLines(stepLabel);

      const labelText = g
        .append('text')
        .attr('x', barX + barWidth / 2)
        .attr('y', chartHeight + 20)
        .attr('text-anchor', 'middle')
        .attr('font-size', '11px')
        .attr('font-weight', '500')
        .attr('fill', '#374151')
        .style('cursor', 'pointer');

      labelLines.forEach((line, li) => {
        labelText
          .append('tspan')
          .attr('x', barX + barWidth / 2)
          .attr('dy', li === 0 ? '0em' : '1.3em')
          .text(line);
      });

      labelText.on('dblclick', (event: MouseEvent) => {
        event.stopPropagation();
        if (onStepDoubleClick) {
          onStepDoubleClick(step.label, stepLabel);
        }
      });
    });

    // Add conversion rate summary at the bottom
    if (steps.length > 0 && steps[0]?.value) {
      const finalValue = steps[steps.length - 1]?.value || 0;
      const initialValue = steps[0].value;
      const conversionRate = ((finalValue / initialValue) * 100).toFixed(1);

      g.append('text')
        .attr('x', chartWidth / 2)
        .attr('y', chartHeight + 140)
        .attr('text-anchor', 'middle')
        .attr('font-size', '12px')
        .attr('font-weight', '600')
        .attr('fill', '#374151')
        .text(
          `Overall Conversion: ${conversionRate}% (${finalValue.toLocaleString()} of ${initialValue.toLocaleString()} ${metricType})`,
        );
    }
  }, [
    steps,
    width,
    effectiveWidth,
    height,
    metricType,
    labelOverrides,
    onStepDoubleClick,
    onStepHover,
    compact,
    margin,
  ]);

  return (
    <div style={{ position: 'relative' }}>
      {title && (
        <h3
          style={{
            textAlign: 'center',
            marginBottom: '24px',
            fontSize: '18px',
            fontWeight: 600,
            color: '#374151',
          }}
        >
          {title}
        </h3>
      )}

      {/* 2-Layer Design: Screenshots on top, Bar chart below — both scroll horizontally together */}
      <div
        style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'flex-start',
          gap: '32px',
          padding: '24px',
          backgroundColor: '#f9fafb',
          borderRadius: '12px',
          width: 'max-content',
          margin: '0 auto',
        }}
      >
        {/* TOP LAYER - Screenshots Row - 40px padding each side to align first/last images */}
        {!hideScreenshots && (
          <div
            style={{
              position: 'relative',
              width: `${effectiveWidth}px`,
              height: '580px',
              display: 'flex',
              justifyContent: 'flex-start',
              gap: '24px',
              padding: '40px 0 0 40px',
              boxSizing: 'border-box',
              flexShrink: 0,
            }}
          >
            {steps.map((step, i) => {
              const stepLabel = getStepLabel(step.id, step.label);

              // Image selection logic:
              // - First step and middle steps: show SOURCE images
              // - Last step: show TARGET images (target state); fall back to sourceImages if target empty
              const isLastStep = i === steps.length - 1;
              const images = isLastStep
                ? step.targetImages?.length
                  ? step.targetImages
                  : step.sourceImages || []
                : step.sourceImages || [];
              const hasImages = images.length > 0;

              // Extract event name from step label for annotation filtering
              // Step label format is like "KM_NAVIGATION - KM_NAVIGATION/SCREEN_LOAD"
              const eventMatch = stepLabel.match(/\/([^/]+)$/);
              const eventName = eventMatch ? eventMatch[1] : '';

              // Generate Scribe URL from step label for placeholder
              const generateScribeUrl = (label: string) => {
                const screenMatch = label.match(/^([A-Z_]+)/);
                const screenName = screenMatch
                  ? screenMatch[1]
                  : label.replace(/[^A-Z_]/g, '_');
                return `https://scribe.example.com/screens/mobile:pax:${screenName}`;
              };

              const isHovered = hoveredStepIndex === i;
              return (
                <div
                  key={`screenshot-${step.id}`}
                  style={{
                    flex: '0 0 auto',
                    width: '180px',
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    gap: '12px',
                    transition: 'transform 0.2s ease, opacity 0.2s ease',
                    transform: isHovered ? 'scale(1.08)' : 'scale(1)',
                    opacity: hoveredStepIndex !== null && !isHovered ? 0.4 : 1,
                    zIndex: isHovered ? 10 : 1,
                    position: 'relative',
                  }}
                >
                  {/* Step number badge */}
                  <div
                    style={{
                      width: '32px',
                      height: '32px',
                      borderRadius: '50%',
                      backgroundColor: '#10b981',
                      color: 'white',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      fontWeight: '600',
                      fontSize: '14px',
                      boxShadow: '0 2px 4px rgba(16, 185, 129, 0.3)',
                    }}
                  >
                    {i + 1}
                  </div>

                  {hasImages ? (
                    <div
                      style={{
                        position: 'relative',
                        width: '100%',
                        height: '420px',
                        border: '3px solid #e5e7eb',
                        borderRadius: '16px',
                        overflow: 'hidden',
                        backgroundColor: '#fff',
                        boxShadow: '0 4px 12px rgba(0,0,0,0.1)',
                        cursor: 'pointer',
                        transition: 'transform 0.2s, box-shadow 0.2s',
                      }}
                      onMouseEnter={(e) => {
                        e.currentTarget.style.transform =
                          'translateY(-4px) scale(1.02)';
                        e.currentTarget.style.boxShadow =
                          '0 8px 24px rgba(0,0,0,0.15)';
                      }}
                      onMouseLeave={(e) => {
                        e.currentTarget.style.transform =
                          'translateY(0) scale(1)';
                        e.currentTarget.style.boxShadow =
                          '0 4px 12px rgba(0,0,0,0.1)';
                      }}
                      onClick={() =>
                        window.open(generateScribeUrl(stepLabel), '_blank')
                      }
                      title="View screen in Scribe"
                    >
                      <img
                        src={images[0].imageURL}
                        alt={images[0].description || `Screenshot ${i + 1}`}
                        style={{
                          width: '100%',
                          height: '100%',
                          objectFit: 'contain',
                        }}
                      />
                      {/* Render bounding boxes for the specific event */}
                      {(() => {
                        const boundingBoxes = findEventBoundingBoxes(
                          images[0].annotation,
                          eventName,
                        );
                        const containerWidth = 180;
                        const containerHeight = 420;

                        return boundingBoxes.map((box: any, boxIdx: number) => {
                          const scaled = scaleBboxToDisplay(
                            box,
                            containerWidth,
                            containerHeight,
                          );
                          return (
                            <div
                              key={`bbox-${boxIdx}`}
                              style={{
                                position: 'absolute',
                                left: scaled.left,
                                top: scaled.top,
                                width: scaled.width,
                                height: scaled.height,
                                border: '3px solid #3b82f6',
                                backgroundColor: 'rgba(59, 130, 246, 0.2)',
                                borderRadius: '6px',
                                pointerEvents: 'none',
                                boxShadow: '0 0 12px rgba(59, 130, 246, 0.6)',
                              }}
                            />
                          );
                        });
                      })()}
                    </div>
                  ) : (
                    <div
                      style={{
                        width: '100%',
                        height: '420px',
                        border: '3px dashed #d1d5db',
                        borderRadius: '16px',
                        backgroundColor: '#f9fafb',
                        display: 'flex',
                        flexDirection: 'column',
                        alignItems: 'center',
                        justifyContent: 'center',
                        padding: '20px',
                        cursor: 'pointer',
                        transition: 'border-color 0.2s, background-color 0.2s',
                      }}
                      onMouseEnter={(e) => {
                        e.currentTarget.style.borderColor = '#9ca3af';
                        e.currentTarget.style.backgroundColor = '#f3f4f6';
                      }}
                      onMouseLeave={(e) => {
                        e.currentTarget.style.borderColor = '#d1d5db';
                        e.currentTarget.style.backgroundColor = '#f9fafb';
                      }}
                      onClick={() =>
                        window.open(generateScribeUrl(stepLabel), '_blank')
                      }
                      title="Click to upload screenshot"
                    >
                      <svg
                        width="56"
                        height="56"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="#9ca3af"
                        strokeWidth="2"
                        style={{ marginBottom: '16px' }}
                      >
                        <rect
                          x="3"
                          y="3"
                          width="18"
                          height="18"
                          rx="2"
                          ry="2"
                        />
                        <circle cx="8.5" cy="8.5" r="1.5" />
                        <polyline points="21 15 16 10 5 21" />
                      </svg>
                      <div
                        style={{
                          fontSize: '13px',
                          color: '#6b7280',
                          textAlign: 'center',
                          lineHeight: '1.5',
                        }}
                      >
                        <div style={{ fontWeight: 600, marginBottom: '8px' }}>
                          No screenshot
                        </div>
                        <div style={{ fontSize: '11px', color: '#9ca3af' }}>
                          Click to upload in Scribe
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
            {/* Spacer to match left padding - ensures 40px space after last image when scrolling */}
            <div style={{ flex: '0 0 40px', minWidth: 40 }} />
          </div>
        )}

        {/* BOTTOM LAYER - Vertical Bar Chart */}
        <div style={{ width: `${effectiveWidth}px`, flexShrink: 0 }}>
          <svg ref={svgRef} style={{ display: 'block' }} />
        </div>
      </div>

      <div ref={tooltipRef} />
    </div>
  );
};

export default D3FunnelChart;
