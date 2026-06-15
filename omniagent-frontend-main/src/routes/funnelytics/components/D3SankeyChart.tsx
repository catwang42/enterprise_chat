import React, { useEffect, useRef } from 'react';
import * as d3 from 'd3';
import { sankey, sankeyLinkHorizontal } from 'd3-sankey';

interface SankeyNodeData {
  id: string;
  label: string;
  isDropoff?: boolean;
}

interface SankeyLinkData {
  source: string;
  target: string;
  value: number;
  conversionRate?: number;
  timeSpent?: string;
  isDropoff?: boolean;
}

interface D3SankeyChartProps {
  nodes: SankeyNodeData[];
  links: SankeyLinkData[];
  width?: number;
  height?: number;
  title?: string;
  metricType?: string;
  labelOverrides?: Record<string, string>;
  onNodeDoubleClick?: (originalLabel: string, currentLabel: string) => void;
  onNodeHover?: (nodeId: string | null, nodeLabel?: string) => void;
  onLinkHover?: (
    sourceNodeId: string | null,
    targetNodeId: string | null,
    sourceLabel?: string,
    targetLabel?: string,
  ) => void;
  compact?: boolean; // Compact mode for side-by-side view
}

const D3SankeyChart: React.FC<D3SankeyChartProps> = ({
  nodes,
  links,
  width = 900,
  height = 600,
  title = 'Funnel Flow',
  metricType = 'users',
  labelOverrides = {},
  onNodeDoubleClick,
  onNodeHover,
  onLinkHover,
  compact = false,
}) => {
  // Helper function to get display label (with override support)
  // Uses the original label as the key so overrides are shared across chart types.
  // Falls back to legacy ID-based key for backward compatibility with existing overrides.
  const getNodeLabel = (
    nodeId: string,
    originalLabel: string,
    truncate = true,
  ) => {
    const label = labelOverrides[originalLabel] || labelOverrides[nodeId] || originalLabel || '';
    if (truncate && compact && label.length > 15) {
      return `${label.slice(0, 13)}...`;
    }
    return label;
  };
  const svgRef = useRef<SVGSVGElement>(null);
  const tooltipRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    console.log('🎨 D3SankeyChart rendering with:', {
      nodes: nodes?.length,
      links: links?.length,
    });

    if (!svgRef.current) {
      console.log('⚠️ D3SankeyChart: svgRef not ready');
      return;
    }
    if (!nodes || !nodes.length) {
      console.log('⚠️ D3SankeyChart: No nodes provided');
      return;
    }
    if (!links || !links.length) {
      console.log('⚠️ D3SankeyChart: No links provided');
      return;
    }

    // Clear previous chart
    d3.select(svgRef.current).selectAll('*').remove();

    // Adjust margins based on compact mode
    // Left margin must be large enough for the longest label (text-anchor: end, so text extends leftward)
    const margin = compact
      ? { top: 15, right: 80, bottom: 20, left: 110 }
      : { top: 20, right: 130, bottom: 30, left: 180 };
    const innerWidth = width - margin.left - margin.right;
    const innerHeight = height - margin.top - margin.bottom;

    const svg = d3
      .select(svgRef.current)
      .attr('width', width)
      .attr('height', height);

    const g = svg
      .append('g')
      .attr('transform', `translate(${margin.left},${margin.top})`);

    // Create node map for sankey (string id -> index)
    const nodeMap = new Map<string, number>();
    nodes.forEach((node, i) => nodeMap.set(node.id, i));

    // Prepare data for d3-sankey - keep string IDs in links
    const sankeyNodes = nodes.map((n) => ({ ...n }));
    const sankeyLinks = links.map((l) => ({
      source: l.source, // Keep as string ID
      target: l.target, // Keep as string ID
      value: l.value,
      conversionRate: l.conversionRate,
      timeSpent: l.timeSpent,
      isDropoff: l.isDropoff,
    }));

    // Create sankey generator - nodeId must match how links reference nodes
    const sankeyGenerator = sankey()
      .nodeId((d: any) => d.id) // Nodes have 'id' property
      .nodeWidth(20)
      .nodePadding(20)
      .extent([
        [0, 0],
        [innerWidth, innerHeight],
      ]);

    console.log(
      '🎨 D3Sankey: Prepared',
      sankeyNodes.length,
      'nodes and',
      sankeyLinks.length,
      'links for layout',
    );
    console.log(
      '🎨 D3Sankey nodes:',
      sankeyNodes.map((n) => n.id),
    );
    console.log(
      '🎨 D3Sankey links:',
      sankeyLinks.map((l) => ({ source: l.source, target: l.target })),
    );

    // Generate layout
    const graph = sankeyGenerator({
      nodes: sankeyNodes.map((d) => ({ ...d })),
      links: sankeyLinks.map((d) => ({ ...d })),
    } as any);

    const layoutNodes = graph.nodes as any[];
    const layoutLinks = graph.links as any[];

    // Create tooltip - use fixed positioning for proper placement near cursor
    const tooltip = d3
      .select(tooltipRef.current)
      .style('position', 'fixed')
      .style('visibility', 'hidden')
      .style('background-color', 'rgba(0, 0, 0, 0.85)')
      .style('color', 'white')
      .style('padding', '12px')
      .style('border-radius', '6px')
      .style('font-size', '13px')
      .style('pointer-events', 'none')
      .style('z-index', '9999')
      .style('max-width', '350px')
      .style('box-shadow', '0 4px 12px rgba(0,0,0,0.3)');

    // Create link path generator
    const linkPath = sankeyLinkHorizontal();

    // Draw links
    const linkGroup = g.append('g').attr('class', 'links').attr('fill', 'none');

    linkGroup
      .selectAll('path')
      .data(layoutLinks)
      .join('path')
      .attr('d', (d: any) => linkPath(d))
      .attr('stroke', (d: any) => {
        // d.source and d.target are now objects with id property after sankey layout
        const sourceId = typeof d.source === 'object' ? d.source.id : d.source;
        const targetId = typeof d.target === 'object' ? d.target.id : d.target;
        const originalLink = links.find(
          (l) => l.source === sourceId && l.target === targetId,
        );
        return originalLink?.isDropoff ? 'rgba(0,0,0,0)' : '#f0ede6';
      })
      .attr('stroke-width', (d: any) => Math.max(1, d.width))
      .attr('stroke-opacity', 0.7)
      .style('cursor', (d: any) => {
        const sourceId = typeof d.source === 'object' ? d.source.id : d.source;
        const targetId = typeof d.target === 'object' ? d.target.id : d.target;
        const originalLink = links.find(
          (l) => l.source === sourceId && l.target === targetId,
        );
        return originalLink?.isDropoff ? 'default' : 'pointer';
      })
      .style('pointer-events', (d: any) => {
        const sourceId = typeof d.source === 'object' ? d.source.id : d.source;
        const targetId = typeof d.target === 'object' ? d.target.id : d.target;
        const originalLink = links.find(
          (l) => l.source === sourceId && l.target === targetId,
        );
        return originalLink?.isDropoff ? 'none' : 'stroke';
      })
      .on('mouseover', function (event: MouseEvent, d: any) {
        const sourceId = typeof d.source === 'object' ? d.source.id : d.source;
        const targetId = typeof d.target === 'object' ? d.target.id : d.target;
        const originalLink = links.find(
          (l) => l.source === sourceId && l.target === targetId,
        );

        if (originalLink?.isDropoff) return;

        d3.select(this).attr('stroke-opacity', 1).attr('stroke', '#d4c8b8');

        const sourceNode =
          typeof d.source === 'object'
            ? d.source
            : layoutNodes.find((n: any) => n.id === sourceId);
        const targetNode =
          typeof d.target === 'object'
            ? d.target
            : layoutNodes.find((n: any) => n.id === targetId);
        // Pass truncate=false for tooltips to show full labels
        const sourceLabel = getNodeLabel(
          sourceId,
          sourceNode?.label || 'Source',
          false,
        );
        const targetLabel = getNodeLabel(
          targetId,
          targetNode?.label || 'Target',
          false,
        );

        // Pass original labels (not overrides) for screen key matching in buildScreenKeyFromLabel
        const sourceOrigLabel = sourceNode?.label || sourceLabel;
        const targetOrigLabel = targetNode?.label || targetLabel;
        if (onLinkHover)
          onLinkHover(sourceId, targetId, sourceOrigLabel, targetOrigLabel);

        tooltip.style('visibility', 'visible').html(`
            <div style="margin-bottom: 8px; border-bottom: 1px solid rgba(255,255,255,0.2); padding-bottom: 8px;">
              <strong>${sourceLabel}</strong><br/>
              <span style="color: #aaa;">→</span> <strong>${targetLabel}</strong>
            </div>
            <div>
              <div>Conversion: <strong>${originalLink?.conversionRate?.toFixed(1) || 0}%</strong></div>
              <div>Volume: <strong>${d.value.toLocaleString()} ${metricType}</strong></div>
              ${originalLink?.timeSpent ? `<div>Time Spent: <strong>${originalLink.timeSpent}</strong></div>` : ''}
            </div>
          `);
      })
      .on('mousemove', (event: MouseEvent) => {
        // Use clientX/clientY for fixed positioning
        tooltip
          .style('top', `${event.clientY - 10}px`)
          .style('left', `${event.clientX + 15}px`);
      })
      .on('mouseout', function (event: MouseEvent, d: any) {
        const sourceId = typeof d.source === 'object' ? d.source.id : d.source;
        const targetId = typeof d.target === 'object' ? d.target.id : d.target;
        const originalLink = links.find(
          (l) => l.source === sourceId && l.target === targetId,
        );

        if (originalLink?.isDropoff) return;

        d3.select(this).attr('stroke-opacity', 0.7).attr('stroke', '#f0ede6');

        if (onLinkHover) onLinkHover(null, null);

        tooltip.style('visibility', 'hidden');
      });

    // Draw nodes
    const nodeGroup = g.append('g').attr('class', 'nodes');

    // Filter out drop-off nodes from rendering entirely
    const visibleNodes = layoutNodes.filter(
      (d: any) => !d.isDropoff && d.id !== '__dropoff__',
    );

    // Function to update link paths after node drag
    const updateLinks = () => {
      linkGroup.selectAll('path').attr('d', (d: any) => linkPath(d));
    };

    // Function to update node label position
    const updateNodeLabel = (nodeData: any) => {
      nodeGroup
        .selectAll('text')
        .filter((d: any) => d.id === nodeData.id)
        .attr(
          'x',
          nodeData.x0 < innerWidth / 2 ? nodeData.x0 - 6 : nodeData.x1 + 6,
        )
        .attr('y', (nodeData.y0 + nodeData.y1) / 2)
        .attr('text-anchor', nodeData.x0 < innerWidth / 2 ? 'end' : 'start');
    };

    // Create drag behavior (supports both horizontal and vertical movement)
    const dragBehavior = d3
      .drag<SVGRectElement, any>()
      .on('start', function (event, d) {
        // Bring node to front during drag
        d3.select(this.parentNode as Element).raise();
        d3.select(this).attr('fill', '#9a928a').style('cursor', 'grabbing');
        tooltip.style('visibility', 'hidden');
      })
      .on('drag', function (event, d) {
        const nodeWidth = d.x1 - d.x0;
        const nodeHeight = d.y1 - d.y0;

        // Store old positions to calculate delta
        const oldY0 = d.y0;

        // Calculate new X position (constrain to chart bounds)
        const newX0 = Math.max(
          0,
          Math.min(innerWidth - nodeWidth, event.x - nodeWidth / 2),
        );
        const newX1 = newX0 + nodeWidth;

        // Calculate new Y position (constrain to chart bounds)
        const newY0 = Math.max(
          0,
          Math.min(innerHeight - nodeHeight, event.y - nodeHeight / 2),
        );
        const newY1 = newY0 + nodeHeight;

        // Calculate vertical delta for link updates
        const deltaY = newY0 - oldY0;

        // Update node data (eslint-disable for D3 drag pattern which requires mutating node data)
        // eslint-disable-next-line no-param-reassign
        d.x0 = newX0;
        // eslint-disable-next-line no-param-reassign
        d.x1 = newX1;
        // eslint-disable-next-line no-param-reassign
        d.y0 = newY0;
        // eslint-disable-next-line no-param-reassign
        d.y1 = newY1;

        // Update link connection points based on node movement
        // For links where this node is the source: update y0 (source connection point)
        // For links where this node is the target: update y1 (target connection point)
        layoutLinks.forEach((link: any) => {
          if (link.source === d || link.source.id === d.id) {
            // eslint-disable-next-line no-param-reassign
            link.y0 += deltaY;
          }
          if (link.target === d || link.target.id === d.id) {
            // eslint-disable-next-line no-param-reassign
            link.y1 += deltaY;
          }
        });

        // Update rect position
        d3.select(this).attr('x', d.x0).attr('y', d.y0);

        // Update label position
        updateNodeLabel(d);

        // Update connected links
        updateLinks();
      })
      .on('end', function (event, d) {
        d3.select(this).attr('fill', '#b7afa5').style('cursor', 'grab');
      });

    const nodeRects = nodeGroup
      .selectAll('rect')
      .data(visibleNodes)
      .join('rect')
      .attr('x', (d: any) => d.x0)
      .attr('y', (d: any) => d.y0)
      .attr('width', (d: any) => d.x1 - d.x0)
      .attr('height', (d: any) => Math.max(1, d.y1 - d.y0))
      .attr('fill', '#b7afa5')
      .attr('stroke', 'none')
      .style('cursor', 'grab')
      .call(dragBehavior as any);

    // Add node labels (only for visible nodes)
    nodeGroup
      .selectAll('text')
      .data(visibleNodes)
      .join('text')
      .attr('x', (d: any) => (d.x0 < innerWidth / 2 ? d.x0 - 6 : d.x1 + 6))
      .attr('y', (d: any) => (d.y0 + d.y1) / 2)
      .attr('dy', '0.35em')
      .attr('text-anchor', (d: any) =>
        d.x0 < innerWidth / 2 ? 'end' : 'start',
      )
      .attr('font-size', compact ? '10px' : '12px')
      .attr('fill', '#374151')
      .style('cursor', 'pointer')
      .text((d: any) => getNodeLabel(d.id, d.label || ''))
      .on('dblclick', (event: MouseEvent, d: any) => {
        event.stopPropagation();
        if (onNodeDoubleClick) {
          const currentLabel = getNodeLabel(d.id, d.label || '');
          onNodeDoubleClick(d.label || '', currentLabel);
        }
      });

    // Node hover (all visible nodes are interactive)
    nodeRects
      .on('mouseover', function (event: MouseEvent, d: any) {
        if (!event.buttons) {
          // Only show tooltip when not dragging
          d3.select(this).attr('fill', '#9a928a');
          const nodeLabel = getNodeLabel(d.id, d.label || 'Node', false);
          // Pass the original label (not the override) so screen key matching
          // in buildScreenKeyFromLabel always uses the "STATE - EVENT" format
          if (onNodeHover) onNodeHover(d.id, d.label || nodeLabel);

          tooltip.style('visibility', 'visible').html(`
              <div>
                <strong>${nodeLabel}</strong><br/>
                <div>Volume: <strong>${d.value?.toLocaleString() || 0} ${metricType}</strong></div>
                <div style="font-size: 11px; color: #9ca3af; margin-top: 4px;">Drag to move • Double-click to rename</div>
              </div>
            `);
        }
      })
      .on('mousemove', (event: MouseEvent) => {
        if (!event.buttons) {
          // Only update tooltip when not dragging
          // Use clientX/clientY for fixed positioning
          tooltip
            .style('top', `${event.clientY - 10}px`)
            .style('left', `${event.clientX + 15}px`);
        }
      })
      .on('mouseout', function (event: MouseEvent, d: any) {
        if (!event.buttons) {
          // Only reset when not dragging
          d3.select(this).attr('fill', '#b7afa5');
          tooltip.style('visibility', 'hidden');
          if (onNodeHover) onNodeHover(null);
        }
      })
      .on('dblclick', (event: MouseEvent, d: any) => {
        event.stopPropagation();
        if (onNodeDoubleClick) {
          const currentLabel = getNodeLabel(d.id, d.label || '');
          onNodeDoubleClick(d.label || '', currentLabel);
        }
      });
  }, [
    nodes,
    links,
    width,
    height,
    metricType,
    labelOverrides,
    onNodeDoubleClick,
    onNodeHover,
    onLinkHover,
    compact,
  ]);

  return (
    <div style={{ position: 'relative' }}>
      {title && (
        <h3
          style={{
            textAlign: 'center',
            marginBottom: '16px',
            fontSize: '18px',
            fontWeight: 600,
            color: '#374151',
          }}
        >
          {title}
        </h3>
      )}
      <svg
        ref={svgRef}
        style={{ display: 'block', margin: '0 auto' }}
        overflow="visible"
      />
      <div ref={tooltipRef} />
    </div>
  );
};

export default D3SankeyChart;
