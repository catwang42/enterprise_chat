import React from 'react';
import {
  ArrowDownTrayIcon,
  ArrowLeftIcon,
  ChevronDownIcon,
  ChevronUpIcon,
  ClipboardDocumentIcon,
  HomeIcon,
} from '@heroicons/react/24/outline';
import type { ContentVariant, FormData } from '../types';
import './MystiqueProResults.css';

function getPromoDisplay(pt: string | undefined): string {
  if (!pt || pt === 'no_promo' || pt === 'None') return 'No Promo';
  return pt.charAt(0).toUpperCase() + pt.slice(1).replace(/_/g, ' ');
}

interface MystiqueProResultsProps {
  formData: Pick<FormData, 'country' | 'vertical' | 'productOffering'>;
  contentVariants: ContentVariant[];
  loading: boolean;
  error: string | null;
  expandedExplanations: Set<number>;
  onBack: () => void;
  onRetry: () => void;
  onExportCSV: () => void;
  onReset: () => void;
  onToggleExplanation: (idx: number) => void;
}

export default function MystiqueProResults({
  contentVariants,
  loading,
  error,
  expandedExplanations,
  onBack,
  onRetry,
  onExportCSV,
  onReset,
  onToggleExplanation,
}: MystiqueProResultsProps) {
  if (loading) {
    return (
      <div className="res-root">
        <div style={{ textAlign: 'center', paddingTop: '3rem' }}>
          <div style={{ marginBottom: '1rem' }}>Loading...</div>
          <p style={{ color: '#4b5563', margin: '1rem 0 0.5rem' }}>
            Generating your content variants...
          </p>
          <p style={{ fontSize: '14px', color: '#64748b' }}>
            This may take 1-2 minutes
          </p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="res-root">
        <div
          style={{
            padding: '1rem',
            border: '1px solid #dc2626',
            borderRadius: '8px',
            background: '#fee2e2',
            color: '#dc2626',
          }}
        >
          <strong>Generation Failed:</strong> {error}
          <button
            onClick={onRetry}
            style={{
              marginLeft: '1rem',
              padding: '4px 12px',
              border: '1px solid #dc2626',
              borderRadius: '4px',
              background: 'none',
              color: '#dc2626',
              cursor: 'pointer',
              fontSize: '13px',
              fontWeight: 500,
            }}
          >
            Try Again
          </button>
        </div>
      </div>
    );
  }

  if (contentVariants.length > 0) {
    const groups = contentVariants.reduce<Map<string, ContentVariant[]>>(
      (acc, v) => {
        const key = [
          v.recommendation?.value_proposition ?? '',
          v.recommendation?.primary_tone ?? '',
          v.recommendation?.user_segment_type ?? '',
          v.recommendation?.promo_type ?? '',
          String(v.recommendation?.open_rate ?? ''),
          String(v.recommendation?.sent_count ?? ''),
        ].join('|');
        if (!acc.has(key)) acc.set(key, []);
        acc.get(key)!.push(v);
        return acc;
      },
      new Map(),
    );

    return (
      <div className="res-root">
        <div className="res-header">
          <h3 className="res-header__title">Generated Content Variants</h3>
          <p className="res-header__desc">
            Review and select the best content for your campaign
          </p>
        </div>

        {Array.from(groups.entries()).map(([key, variants]) => {
          const rec = variants[0]?.recommendation;
          return (
            <div key={key} className="res-group">
              {/* Left sidebar — metadata */}
              {rec && (
                <div className="res-sidebar">
                  <div className="res-sidebar__item">
                    <div className="res-sidebar__label">Value Proposition</div>
                    <div className="res-sidebar__value">
                      {rec.value_proposition || '—'}
                    </div>
                  </div>
                  <div className="res-sidebar__item">
                    <div className="res-sidebar__label">Tone</div>
                    <div className="res-sidebar__value">
                      {rec.primary_tone || '—'}
                    </div>
                  </div>
                  <div className="res-sidebar__item">
                    <div className="res-sidebar__label">Promo Type</div>
                    <div className="res-sidebar__value">
                      {getPromoDisplay(rec.promo_type)}
                    </div>
                  </div>
                  <div className="res-sidebar__item">
                    <div className="res-sidebar__label">User Segment</div>
                    <div className="res-sidebar__value">
                      {rec.user_segment_type || 'All Users'}
                    </div>
                  </div>
                  {rec.open_rate != null && (
                    <div className="res-sidebar__item">
                      <div className="res-sidebar__label">Open Rate</div>
                      <div className="res-sidebar__value">
                        {(rec.open_rate * 100).toFixed(2)}%
                      </div>
                    </div>
                  )}
                  {rec.sent_count != null && (
                    <div className="res-sidebar__item">
                      <div className="res-sidebar__label">Sent Volume</div>
                      <div className="res-sidebar__value">
                        {rec.sent_count.toLocaleString()}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Right — variant cards */}
              <div className="res-content">
                {variants.map((variant, idx) => {
                  const flatIdx = contentVariants.indexOf(variant);
                  const isExpanded = expandedExplanations.has(flatIdx);
                  return (
                    <div key={flatIdx} className="res-card">
                      <div className="res-card__header">
                        <h4 className="res-card__title">
                          {variant.push_title}
                        </h4>
                        <button
                          className="res-card__copy-btn"
                          onClick={() =>
                            navigator.clipboard.writeText(variant.push_title)
                          }
                          title="Copy title"
                        >
                          <ClipboardDocumentIcon />
                        </button>
                      </div>
                      <div className="res-card__body">
                        <p className="res-card__message">
                          {variant.push_message}
                        </p>
                        <button
                          className="res-card__copy-btn"
                          onClick={() =>
                            navigator.clipboard.writeText(variant.push_message)
                          }
                          title="Copy message"
                        >
                          <ClipboardDocumentIcon />
                        </button>
                      </div>
                      {variant.explanation && (
                        <div className="res-explanation">
                          <button
                            className="res-explanation__toggle"
                            onClick={() => onToggleExplanation(flatIdx)}
                          >
                            {isExpanded ? (
                              <ChevronUpIcon />
                            ) : (
                              <ChevronDownIcon />
                            )}
                            {isExpanded ? 'Hide' : 'Show'} AI explanation
                          </button>
                          {isExpanded && (
                            <p className="res-explanation__text">
                              {variant.explanation}
                            </p>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}

        <div className="res-actions">
          <button className="res-button" onClick={onBack}>
            <ArrowLeftIcon />
            Back to Recommendations
          </button>
          <div className="res-actions__group">
            <button className="res-button" onClick={onExportCSV}>
              <ArrowDownTrayIcon />
              Export
            </button>
            <button className="res-button" onClick={onReset}>
              <HomeIcon />
              Back to Home
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="res-root">
      <div className="res-empty">
        <h3 className="res-empty__title">No content generated</h3>
        <p className="res-empty__desc">
          No variants were returned. Try again or select different
          recommendations.
        </p>
        <button
          className="res-button"
          onClick={onBack}
          style={{ marginTop: '1rem' }}
        >
          Back to Recommendations
        </button>
      </div>
    </div>
  );
}
