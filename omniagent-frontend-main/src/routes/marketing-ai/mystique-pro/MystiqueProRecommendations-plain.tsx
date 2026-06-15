import React from 'react';
import { ArrowLeftIcon, ChartBarIcon } from '@heroicons/react/24/outline';
import type { FormData, Recommendation, RecFilters, RecSort } from '../types';
import './MystiqueProRecommendations.css';

const COUNTRY_FLAGS: Record<string, string> = {
  Singapore: '🇸🇬',
  Malaysia: '🇲🇾',
  Thailand: '🇹🇭',
  Philippines: '🇵🇭',
  Indonesia: '🇮🇩',
  Vietnam: '🇻🇳',
};

function getPromoDisplay(pt: string | undefined): string {
  if (!pt || pt === 'no_promo' || pt === 'None') return 'No Promo';
  return pt.charAt(0).toUpperCase() + pt.slice(1).replace(/_/g, ' ');
}

const MAX_RECOMMENDATIONS = 3;

interface MystiqueProRecommendationsProps {
  formData: Pick<FormData, 'country' | 'vertical' | 'productOffering'>;
  recommendations: Recommendation[];
  filteredAndSortedRecs: Recommendation[];
  loading: boolean;
  error: string | null;
  selectedRecommendations: Set<string>;
  recFilters: RecFilters;
  recSort: RecSort;
  recNumVariants: Record<string, number>;
  onBack: () => void;
  onGenerateContent: () => void;
  onToggleRecommendation: (id: string) => void;
  onSetRecFilters: React.Dispatch<React.SetStateAction<RecFilters>>;
  onSetRecSort: React.Dispatch<React.SetStateAction<RecSort>>;
  onSetRecNumVariants: React.Dispatch<
    React.SetStateAction<Record<string, number>>
  >;
  onRetry: () => void;
}

export default function MystiqueProRecommendations({
  formData,
  recommendations,
  filteredAndSortedRecs,
  loading,
  error,
  selectedRecommendations,
  recFilters,
  recSort,
  recNumVariants,
  onBack,
  onGenerateContent,
  onToggleRecommendation,
  onSetRecFilters,
  onSetRecSort,
  onSetRecNumVariants,
  onRetry,
}: MystiqueProRecommendationsProps) {
  if (loading && recommendations.length === 0) {
    return (
      <div className="rec-root">
        <div className="rec-context">
          <div className="rec-context__item">
            <span className="rec-context__label">Country</span>
            <span className="rec-context__value">
              {COUNTRY_FLAGS[formData.country] || '🌏'}{' '}
              {formData.country || '—'}
            </span>
          </div>
          <div className="rec-context__item">
            <span className="rec-context__label">Vertical</span>
            <span className="rec-context__value">
              {formData.vertical || '—'}
            </span>
          </div>
          <div className="rec-context__item">
            <span className="rec-context__label">Product Offering</span>
            <span className="rec-context__value">
              {formData.productOffering || '—'}
            </span>
          </div>
        </div>
        <div style={{ textAlign: 'center', paddingTop: '3rem' }}>
          <div style={{ marginBottom: '1rem' }}>Loading...</div>
          <p style={{ color: '#4b5563', margin: '1rem 0 0.5rem' }}>
            Analyzing historical data and generating recommendations...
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
      <div className="rec-root">
        <div
          style={{
            padding: '1rem',
            border: '1px solid #dc2626',
            borderRadius: '8px',
            background: '#fee2e2',
            color: '#dc2626',
          }}
        >
          <strong>Error:</strong> {error}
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
            Retry
          </button>
        </div>
      </div>
    );
  }

  if (recommendations.length === 0) {
    return (
      <div className="rec-root">
        <div
          style={{
            padding: '3rem',
            textAlign: 'center',
            border: '1px solid #e5e7eb',
            borderRadius: '8px',
            background: '#f9fafb',
          }}
        >
          <ChartBarIcon
            style={{
              width: '48px',
              height: '48px',
              margin: '0 auto 1rem',
              color: '#d1d5db',
            }}
          />
          <p style={{ color: '#64748b', margin: '1rem 0' }}>
            No recommendations yet. Click below to analyze historical data and
            generate recommendations.
          </p>
          <button
            onClick={onRetry}
            className="rec-button rec-button--primary"
            style={{ marginTop: '1rem' }}
          >
            <ChartBarIcon />
            Generate Recommendations
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="rec-root">
      {/* Context strip */}
      <div className="rec-context">
        <div className="rec-context__item">
          <span className="rec-context__label">Country</span>
          <span className="rec-context__value">
            {COUNTRY_FLAGS[formData.country] || '🌏'} {formData.country}
          </span>
        </div>
        <div className="rec-context__item">
          <span className="rec-context__label">Vertical</span>
          <span className="rec-context__value">{formData.vertical}</span>
        </div>
        <div className="rec-context__item">
          <span className="rec-context__label">Product Offering</span>
          <span className="rec-context__value">{formData.productOffering}</span>
        </div>
      </div>

      {/* Filters */}
      <div className="rec-filters">
        <div className="rec-filter-group">
          <label className="rec-filter-label">Value Proposition</label>
          <select
            className="rec-filter-select"
            value={recFilters.valueProp || ''}
            onChange={(e) =>
              onSetRecFilters((f) => ({
                ...f,
                valueProp: e.target.value || '',
              }))
            }
          >
            <option value="">All</option>
            {[...new Set(recommendations.map((r) => r.value_proposition))]
              .sort()
              .map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
          </select>
        </div>
        <div className="rec-filter-group">
          <label className="rec-filter-label">Tone</label>
          <select
            className="rec-filter-select"
            value={recFilters.tone || ''}
            onChange={(e) =>
              onSetRecFilters((f) => ({ ...f, tone: e.target.value || '' }))
            }
          >
            <option value="">All</option>
            {[...new Set(recommendations.map((r) => r.primary_tone))]
              .sort()
              .map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
          </select>
        </div>
        <div className="rec-filter-group">
          <label className="rec-filter-label">Promo Type</label>
          <select
            className="rec-filter-select"
            value={recFilters.promoType || ''}
            onChange={(e) =>
              onSetRecFilters((f) => ({
                ...f,
                promoType: e.target.value || '',
              }))
            }
          >
            <option value="">All</option>
            {[
              ...new Set(
                recommendations.map((r) => getPromoDisplay(r.promo_type)),
              ),
            ]
              .sort()
              .map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
          </select>
        </div>
        <div className="rec-filter-group">
          <label className="rec-filter-label">Target Persona</label>
          <select
            className="rec-filter-select"
            value={recFilters.persona || ''}
            onChange={(e) =>
              onSetRecFilters((f) => ({ ...f, persona: e.target.value || '' }))
            }
          >
            <option value="">All</option>
            {[
              ...new Set(
                recommendations.map((r) => r.user_segment_type || 'All Users'),
              ),
            ]
              .sort()
              .map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
          </select>
        </div>
      </div>

      {/* Sort controls */}
      <div className="rec-sort">
        <button
          className="rec-sort__btn"
          onClick={() =>
            onSetRecFilters({
              valueProp: '',
              tone: '',
              promoType: '',
              persona: '',
            })
          }
        >
          Clear Filters
        </button>
        <div className="rec-sort__buttons">
          <span className="rec-sort__label">Sort by:</span>
          {[
            { value: 'open_rate', label: 'Open Rate' },
            { value: 'sent_count', label: 'Sent Volume' },
            { value: 'value_proposition', label: 'Value Proposition' },
            { value: 'primary_tone', label: 'Tone' },
            { value: 'promo_type', label: 'Promo Type' },
            { value: 'user_segment_type', label: 'Target Persona' },
          ].map(({ value, label }) => (
            <button
              key={value}
              className={`rec-sort__btn ${recSort.column === value ? 'rec-sort__btn--active' : ''}`}
              onClick={() => onSetRecSort((s) => ({ ...s, column: value }))}
            >
              {label}
            </button>
          ))}
          <button
            className="rec-sort__btn"
            onClick={() =>
              onSetRecSort((s) => ({
                ...s,
                direction: s.direction === 'desc' ? 'asc' : 'desc',
              }))
            }
            title={
              recSort.direction === 'desc'
                ? 'Descending (click for asc)'
                : 'Ascending (click for desc)'
            }
          >
            {recSort.direction === 'desc' ? '↓' : '↑'}
          </button>
        </div>
        <span className="rec-sort__count">
          Showing {filteredAndSortedRecs.length} of {recommendations.length}{' '}
          recommendations
        </span>
      </div>

      {/* Title */}
      <div style={{ marginBottom: '1.5rem' }}>
        <h3 style={{ fontSize: '1.125rem', fontWeight: 600, margin: 0 }}>
          Recommendations
        </h3>
        <p style={{ color: '#64748b', margin: '0.5rem 0 0', fontSize: '14px' }}>
          Choose up to {MAX_RECOMMENDATIONS} recommended label combinations
          based on historical performance
          {selectedRecommendations.size > 0 &&
            ` (${selectedRecommendations.size}/${MAX_RECOMMENDATIONS} selected)`}
        </p>
      </div>

      {/* Recommendation cards grid */}
      <div className="rec-grid">
        {filteredAndSortedRecs.map((rec) => {
          const numVariants = recNumVariants[rec.id] ?? rec.num_variants ?? 3;
          const matchScore =
            rec.performance_score ??
            (rec.open_rate != null ? rec.open_rate * 100 : null);
          const isSelected = selectedRecommendations.has(rec.id);
          const isDisabled =
            !isSelected && selectedRecommendations.size >= MAX_RECOMMENDATIONS;

          return (
            <div
              key={rec.id}
              className={`rec-card ${isSelected ? 'rec-card--selected' : ''} ${isDisabled ? 'rec-card--disabled' : ''}`}
              onClick={() => !isDisabled && onToggleRecommendation(rec.id)}
            >
              {/* Header */}
              <div className="rec-card__header">
                <div className="rec-card__title">
                  {rec.value_proposition} ▪ {rec.primary_tone}
                  {rec.secondary_tone ? ` / ${rec.secondary_tone}` : ''}
                </div>
                {matchScore != null && (
                  <div className="rec-card__badge">
                    {matchScore.toFixed(1)}% Open
                  </div>
                )}
              </div>

              {/* Body */}
              <div className="rec-card__body">
                <div className="rec-card__row">
                  <span className="rec-card__stat">
                    Sent:{' '}
                    <strong>
                      {rec.sent_count != null
                        ? rec.sent_count.toLocaleString()
                        : '—'}
                    </strong>
                  </span>
                  <span className="rec-card__stat rec-card__stat--highlighted">
                    Opened:{' '}
                    {rec.opened_count != null
                      ? rec.opened_count.toLocaleString()
                      : '—'}
                  </span>
                </div>
              </div>

              {/* Metadata */}
              <div className="rec-card__meta">
                <div className="rec-card__meta-row">
                  <span className="rec-card__meta-label">Target Persona:</span>
                  <span className="rec-card__meta-value">
                    {rec.user_segment_type || 'All Users'}
                  </span>
                </div>
                <div className="rec-card__meta-row">
                  <span className="rec-card__meta-label">Promo Type:</span>
                  <span className="rec-card__meta-value">
                    {getPromoDisplay(rec.promo_type)}
                  </span>
                </div>
              </div>

              {/* Variants slider */}
              <div className="rec-card__variants">
                <span className="rec-card__variants-label">Variants:</span>
                <input
                  type="range"
                  min="1"
                  max="10"
                  value={numVariants}
                  onChange={(e) => {
                    e.stopPropagation();
                    onSetRecNumVariants((prev) => ({
                      ...prev,
                      [rec.id]: parseInt(e.target.value, 10),
                    }));
                  }}
                  className="rec-card__variants-slider"
                  onClick={(e) => e.stopPropagation()}
                />
                <span className="rec-card__variants-value">{numVariants}</span>
              </div>
            </div>
          );
        })}
      </div>

      {/* Bottom actions */}
      <div className="rec-actions">
        <button className="rec-button" onClick={onBack}>
          <ArrowLeftIcon />
          Back
        </button>
        <div>
          <button
            className="rec-button rec-button--primary"
            onClick={onGenerateContent}
            disabled={selectedRecommendations.size === 0}
          >
            Generate Content
          </button>
          {selectedRecommendations.size === 0 && !loading && (
            <div className="rec-actions__status">
              Select at least one recommendation above to enable
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
