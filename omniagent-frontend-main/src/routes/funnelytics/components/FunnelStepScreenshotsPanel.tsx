import React from 'react';

interface ImageDetail {
  imageURL: string;
  annotation?: string;
  description?: string;
}

export interface FunnelStepForScreenshots {
  id: string;
  label: string;
  sourceStateName?: string;
  sourceEventName?: string;
  sourceEventWhere?: string;
  sourceEventParam?: string;
  targetStateName?: string;
  targetEventName?: string;
  targetEventWhere?: string;
  targetEventParam?: string;
  sourceImages?: ImageDetail[];
  targetImages?: ImageDetail[];
}

interface FunnelStepScreenshotsPanelProps {
  steps: FunnelStepForScreenshots[];
  labelOverrides?: Record<string, string>;
  hoveredScreenKeys?: string[];
}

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
    let boxes: any[] = [];
    if (Array.isArray(parsed)) {
      boxes = parsed;
    } else if (parsed?.boundingBoxes && Array.isArray(parsed.boundingBoxes)) {
      boxes = parsed.boundingBoxes;
    }
    return boxes.filter((item: any) => {
      const annoEvent = item.eventName || item.eventProperties?.name || '';
      return (
        annoEvent === eventName ||
        annoEvent.endsWith(`/${eventName}`) ||
        annoEvent.endsWith(`.${eventName}`)
      );
    });
  } catch {
    return [];
  }
};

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
  const scale = Math.min(scaleX, scaleY);
  const offsetX = (containerWidth - imgW * scale) / 2;
  const offsetY = (containerHeight - imgH * scale) / 2;
  return {
    left: offsetX + box.x * scale,
    top: offsetY + box.y * scale,
    width: box.width * scale,
    height: box.height * scale,
  };
};

// Build a content key from a card's displayed state/event/params for semantic matching.
// Exported so parent components can build keys from sankey node/link labels.
export const buildScreenKey = (
  stateName: string,
  eventName: string,
  eventWhere: string,
  eventParam: string,
): string =>
  [stateName, eventName, eventWhere, eventParam].filter(Boolean).join('|');

// Parse a d3 step label ("STATE - EVENT" or "STATE - EVENT - WHERE") into a screen key.
export const buildScreenKeyFromLabel = (label: string): string => {
  const parts = label.split(' - ');
  const state = parts[0]?.trim() || '';
  const event = parts[1]?.trim() || '';
  const where = parts.slice(2).join(' - ').trim();
  return buildScreenKey(state, event, where, '');
};

const FunnelStepScreenshotsPanel: React.FC<FunnelStepScreenshotsPanelProps> = ({
  steps,
  labelOverrides = {},
  hoveredScreenKeys = [],
}) => {
  if (!steps.length) return null;

  const getStepLabel = (stepId: string, originalLabel: string) =>
    labelOverrides[originalLabel] || labelOverrides[stepId] || originalLabel;

  const generateScribeUrl = (label: string) => {
    const screenMatch = label.match(/^([A-Z_]+)/);
    const screenName = screenMatch
      ? screenMatch[1]
      : label.replace(/[^A-Z_]/g, '_');
    return `https://scribe.example.com/screens/mobile:pax:${screenName}`;
  };

  // Keys are passed in directly from parents (built from sankey node/link labels or funnel step labels).
  const hoveredKeys = new Set<string>(hoveredScreenKeys);

  // Deduplicate: keep only the first occurrence of each unique state+event+params combination
  const seenKeys = new Set<string>();
  const uniqueSteps = steps.filter((step, i) => {
    const isLast = i === steps.length - 1;
    const stateName = isLast
      ? step.targetStateName || step.sourceStateName || ''
      : step.sourceStateName || '';
    const eventName = isLast
      ? step.targetEventName || step.sourceEventName || ''
      : step.sourceEventName || '';
    const eventWhere = isLast
      ? step.targetEventWhere || step.sourceEventWhere || ''
      : step.sourceEventWhere || '';
    const eventParam = isLast
      ? step.targetEventParam || step.sourceEventParam || ''
      : step.sourceEventParam || '';
    const key = buildScreenKey(stateName, eventName, eventWhere, eventParam);
    if (!key || seenKeys.has(key)) return false;
    seenKeys.add(key);
    return true;
  });

  return (
    <div
      style={{
        width: '100%',
        overflowX: 'auto',
        overflowY: 'visible',
        paddingBottom: '8px',
      }}
    >
      <div
        style={{
          display: 'flex',
          justifyContent: 'center',
          gap: '16px',
          padding: '16px 24px',
          backgroundColor: '#f9fafb',
          borderRadius: '12px',
          minWidth: 'max-content',
          margin: '0 auto',
        }}
      >
        {uniqueSteps.map((step, i) => {
          const CARD_WIDTH = 190;
          const CARD_HEIGHT = 340;
          const stepLabel = getStepLabel(step.id, step.label);
          const isLastStep = i === uniqueSteps.length - 1;

          // Each card shows the screen at that position in the journey:
          // - Non-last cards: source screen (where the user is at step i)
          // - Last card: target screen (final destination)
          const images = isLastStep
            ? step.targetImages?.length
              ? step.targetImages
              : step.sourceImages || []
            : step.sourceImages || [];
          const hasImages = images.length > 0;

          // Single info box: show the state/event/params of the screen being displayed
          const displayStateName = isLastStep
            ? step.targetStateName || step.sourceStateName || ''
            : step.sourceStateName || '';
          const displayEventName = isLastStep
            ? step.targetEventName || step.sourceEventName || ''
            : step.sourceEventName || '';
          const displayEventWhere = isLastStep
            ? step.targetEventWhere || step.sourceEventWhere || ''
            : step.sourceEventWhere || '';
          const displayEventParam = isLastStep
            ? step.targetEventParam || step.sourceEventParam || ''
            : step.sourceEventParam || '';

          // Highlight if this card's state+event+params matches any hovered screen key
          const cardKey = buildScreenKey(
            displayStateName,
            displayEventName,
            displayEventWhere,
            displayEventParam,
          );
          const isHovered =
            hoveredKeys.size > 0 && cardKey !== '' && hoveredKeys.has(cardKey);

          const eventMatch = stepLabel.match(/\/([^/]+)$/);
          const eventName = eventMatch ? eventMatch[1] : '';

          return (
            <div
              key={`screenshot-${step.id}`}
              style={{
                flex: '0 0 auto',
                width: `${CARD_WIDTH}px`,
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: '8px',
                transition: 'transform 0.2s ease, opacity 0.2s ease',
                transform: isHovered ? 'scale(1.08)' : 'scale(1)',
                opacity: hoveredKeys.size > 0 && !isHovered ? 0.4 : 1,
                zIndex: isHovered ? 10 : 1,
                position: 'relative',
              }}
            >
              {hasImages ? (
                <div
                  style={{
                    position: 'relative',
                    width: '100%',
                    height: `${CARD_HEIGHT}px`,
                    border: '2px solid #e5e7eb',
                    borderRadius: '12px',
                    overflow: 'hidden',
                    backgroundColor: '#fff',
                    boxShadow: '0 2px 8px rgba(0,0,0,0.08)',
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
                    e.currentTarget.style.transform = 'translateY(0) scale(1)';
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
                  {(() => {
                    const boundingBoxes = findEventBoundingBoxes(
                      images[0].annotation,
                      eventName,
                    );
                    return boundingBoxes.map((box: any, boxIdx: number) => {
                      const scaled = scaleBboxToDisplay(
                        box,
                        CARD_WIDTH,
                        CARD_HEIGHT,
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
                    height: `${CARD_HEIGHT}px`,
                    border: '2px dashed #d1d5db',
                    borderRadius: '12px',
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
                    width="36"
                    height="36"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="#9ca3af"
                    strokeWidth="2"
                    style={{ marginBottom: '8px' }}
                  >
                    <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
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

              {/* Screen info box — state + event + params of the screen shown */}
              <div
                style={{
                  width: '100%',
                  backgroundColor: '#f8fafc',
                  border: '1px solid #e2e8f0',
                  borderRadius: '8px',
                  padding: '6px 8px',
                  fontSize: '10px',
                  lineHeight: '1.5',
                  wordBreak: 'break-word',
                }}
              >
                {displayStateName ? (
                  <div
                    style={{
                      fontWeight: 700,
                      color: '#1e293b',
                    }}
                  >
                    {displayStateName}
                  </div>
                ) : null}
                {displayEventName ? (
                  <div
                    style={{
                      color: '#6366f1',
                    }}
                  >
                    {displayEventName}
                  </div>
                ) : null}
                {displayEventParam ? (
                  <div
                    style={{
                      color: '#64748b',
                      fontSize: '9px',
                      marginTop: '2px',
                    }}
                  >
                    param: {displayEventParam}
                  </div>
                ) : null}
                {displayEventWhere ? (
                  <div
                    style={{
                      color: '#64748b',
                      fontSize: '9px',
                      marginTop: displayEventParam ? '1px' : '2px',
                    }}
                  >
                    where: {displayEventWhere}
                  </div>
                ) : null}
                {!displayStateName &&
                  !displayEventName &&
                  !displayEventParam &&
                  !displayEventWhere && (
                    <div style={{ color: '#94a3b8' }}>—</div>
                  )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default FunnelStepScreenshotsPanel;
