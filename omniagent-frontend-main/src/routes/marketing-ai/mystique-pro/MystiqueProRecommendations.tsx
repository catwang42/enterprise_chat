import React from 'react';
import {
  Card,
  Select,
  Button,
  Alert,
  Spin,
  Slider,
  Typography,
} from '@duxton-web/ui';
import { ArrowLeftIcon, ChartBarIcon } from '@heroicons/react/24/outline';
import type { FormData, Recommendation, RecFilters, RecSort } from '../types';

const { Title, Text } = Typography;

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
  return (
    <div className="max-w-7xl mx-auto">
      {loading && recommendations.length === 0 ? (
        <div>
          <div className="flex flex-row flex-wrap gap-6 md:gap-8 p-4 mb-6 bg-gray-50 dark:bg-gray-800/50 rounded-lg border-l-4 border-[color:var(--ma-brand)]">
            <div className="flex items-center gap-2">
              <Text className="text-xs text-gray-500 dark:text-gray-400 shrink-0">
                Country
              </Text>
              <Text className="font-semibold text-[color:var(--ma-brand)]">
                {COUNTRY_FLAGS[formData.country] || '🌏'}{' '}
                {formData.country || '—'}
              </Text>
            </div>
            <div className="flex items-center gap-2">
              <Text className="text-xs text-gray-500 dark:text-gray-400 shrink-0">
                Vertical
              </Text>
              <Text className="font-semibold text-[color:var(--ma-brand)]">
                {formData.vertical || '—'}
              </Text>
            </div>
            <div className="flex items-center gap-2">
              <Text className="text-xs text-gray-500 dark:text-gray-400 shrink-0">
                Product Offering
              </Text>
              <Text className="font-semibold text-[color:var(--ma-brand)]">
                {formData.productOffering || '—'}
              </Text>
            </div>
          </div>
          <div className="text-center py-12">
            <Spin size="large" />
            <Text className="block mt-4 font-medium text-gray-600 dark:text-gray-400">
              Analyzing historical data and generating recommendations...
            </Text>
            <Text className="block mt-2 text-sm text-gray-500">
              This may take 1-2 minutes
            </Text>
          </div>
        </div>
      ) : error ? (
        <Alert
          message="Error"
          description={<span className="whitespace-pre-wrap">{error}</span>}
          type="error"
          showIcon
          action={
            <Button size="small" onClick={onRetry}>
              Retry
            </Button>
          }
        />
      ) : recommendations.length === 0 ? (
        <Card className="text-center py-12">
          <ChartBarIcon className="w-12 h-12 text-gray-300 mx-auto mb-4" />
          <Text className="block mb-4 text-gray-500">
            No recommendations yet. Click below to analyze historical data and
            generate recommendations.
          </Text>
          <Button
            type="primary"
            icon={<ChartBarIcon className="w-4 h-4" />}
            onClick={onRetry}
            className="bg-[color:var(--ma-brand)] hover:bg-[color:var(--ma-brand-hover)]"
          >
            Generate Recommendations
          </Button>
        </Card>
      ) : (
        <>
          {/* Context strip */}
          <div className="flex flex-row flex-wrap gap-6 md:gap-8 p-4 mb-6 bg-gray-50 dark:bg-gray-800/50 rounded-lg border-l-4 border-[color:var(--ma-brand)]">
            <div className="flex items-center gap-2">
              <Text className="text-xs text-gray-500 dark:text-gray-400 shrink-0">
                Country
              </Text>
              <Text className="font-semibold text-[color:var(--ma-brand)]">
                {COUNTRY_FLAGS[formData.country] || '🌏'} {formData.country}
              </Text>
            </div>
            <div className="flex items-center gap-2">
              <Text className="text-xs text-gray-500 dark:text-gray-400 shrink-0">
                Vertical
              </Text>
              <Text className="font-semibold text-[color:var(--ma-brand)]">
                {formData.vertical}
              </Text>
            </div>
            <div className="flex items-center gap-2">
              <Text className="text-xs text-gray-500 dark:text-gray-400 shrink-0">
                Product Offering
              </Text>
              <Text className="font-semibold text-[color:var(--ma-brand)]">
                {formData.productOffering}
              </Text>
            </div>
          </div>

          {/* Filters */}
          <div className="w-full flex flex-wrap gap-x-10 gap-y-5 mb-4 px-6 py-5 bg-gray-50 dark:bg-gray-800/50 rounded-lg">
            <div className="flex flex-col gap-1.5 min-w-0 flex-1 min-w-[120px] pr-4">
              <label className="text-xs font-medium text-gray-600 dark:text-gray-400 whitespace-normal break-words">
                Value Proposition
              </label>
              <Select
                size="small"
                className="w-full min-w-[100px]"
                value={recFilters.valueProp || undefined}
                placeholder="All"
                onChange={(v) =>
                  onSetRecFilters((f) => ({ ...f, valueProp: v || '' }))
                }
                options={[
                  { value: '', label: 'All' },
                  ...[
                    ...new Set(recommendations.map((r) => r.value_proposition)),
                  ]
                    .sort()
                    .map((v) => ({ value: v, label: v })),
                ]}
              />
            </div>
            <div className="flex flex-col gap-1.5 min-w-0 flex-1 min-w-[100px] pr-4">
              <label className="text-xs font-medium text-gray-600 dark:text-gray-400 whitespace-normal break-words">
                Tone
              </label>
              <Select
                size="small"
                className="w-full min-w-[80px]"
                value={recFilters.tone || undefined}
                placeholder="All"
                onChange={(v) =>
                  onSetRecFilters((f) => ({ ...f, tone: v || '' }))
                }
                options={[
                  { value: '', label: 'All' },
                  ...[...new Set(recommendations.map((r) => r.primary_tone))]
                    .sort()
                    .map((v) => ({ value: v, label: v })),
                ]}
              />
            </div>
            <div className="flex flex-col gap-1.5 min-w-0 flex-1 min-w-[100px] pr-4">
              <label className="text-xs font-medium text-gray-600 dark:text-gray-400 whitespace-normal break-words">
                Promo Type
              </label>
              <Select
                size="small"
                className="w-full min-w-[80px]"
                value={recFilters.promoType || undefined}
                placeholder="All"
                onChange={(v) =>
                  onSetRecFilters((f) => ({ ...f, promoType: v || '' }))
                }
                options={[
                  { value: '', label: 'All' },
                  ...[
                    ...new Set(
                      recommendations.map((r) => getPromoDisplay(r.promo_type)),
                    ),
                  ]
                    .sort()
                    .map((v) => ({ value: v, label: v })),
                ]}
              />
            </div>
            <div className="flex flex-col gap-1.5 min-w-0 flex-1 min-w-[110px] pr-4">
              <label className="text-xs font-medium text-gray-600 dark:text-gray-400 whitespace-normal break-words">
                Target Persona
              </label>
              <Select
                size="small"
                className="w-full min-w-[90px]"
                value={recFilters.persona || undefined}
                placeholder="All"
                onChange={(v) =>
                  onSetRecFilters((f) => ({ ...f, persona: v || '' }))
                }
                options={[
                  { value: '', label: 'All' },
                  ...[
                    ...new Set(
                      recommendations.map(
                        (r) => r.user_segment_type || 'All Users',
                      ),
                    ),
                  ]
                    .sort()
                    .map((v) => ({ value: v, label: v })),
                ]}
              />
            </div>
          </div>

          {/* Sort controls */}
          <div className="flex items-center justify-between mb-4">
            <Button
              size="small"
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
            </Button>
            <div className="flex items-center gap-2 flex-wrap">
              <Text className="text-sm font-medium text-gray-600 dark:text-gray-400 shrink-0">
                Sort by:
              </Text>
              {[
                { value: 'open_rate', label: 'Open Rate' },
                { value: 'sent_count', label: 'Sent Volume' },
                { value: 'value_proposition', label: 'Value Proposition' },
                { value: 'primary_tone', label: 'Tone' },
                { value: 'promo_type', label: 'Promo Type' },
                { value: 'user_segment_type', label: 'Target Persona' },
              ].map(({ value, label }) => (
                <Button
                  key={value}
                  size="small"
                  type={recSort.column === value ? 'primary' : 'default'}
                  onClick={() => onSetRecSort((s) => ({ ...s, column: value }))}
                  className={
                    recSort.column === value
                      ? 'bg-[color:var(--ma-brand)] hover:bg-[color:var(--ma-brand-hover)] border-[color:var(--ma-brand)]'
                      : ''
                  }
                >
                  {label}
                </Button>
              ))}
              <Button
                size="small"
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
                className="shrink-0"
              >
                {recSort.direction === 'desc' ? '↓' : '↑'}
              </Button>
            </div>
            <Text className="text-sm text-gray-500">
              Showing {filteredAndSortedRecs.length} of {recommendations.length}{' '}
              recommendations
            </Text>
          </div>

          <div className="mb-6">
            <Title level={3}>Recommendations</Title>
            <Text className="text-gray-600 dark:text-gray-400 mb-4">
              Choose up to {MAX_RECOMMENDATIONS} recommended label combinations
              based on historical performance
              {selectedRecommendations.size > 0 &&
                ` (${selectedRecommendations.size}/${MAX_RECOMMENDATIONS} selected)`}
            </Text>
          </div>

          {/* Recommendation cards */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 mb-6">
            {filteredAndSortedRecs.map((rec) => {
              const numVariants =
                recNumVariants[rec.id] ?? rec.num_variants ?? 3;
              const matchScore =
                rec.performance_score ??
                (rec.open_rate != null ? rec.open_rate * 100 : null);
              const isSelected = selectedRecommendations.has(rec.id);
              const isDisabled =
                !isSelected &&
                selectedRecommendations.size >= MAX_RECOMMENDATIONS;
              return (
                <Card
                  key={rec.id}
                  className={`transition-all ${
                    isDisabled
                      ? 'opacity-60 cursor-not-allowed'
                      : `cursor-pointer ${isSelected ? 'border-[color:var(--ma-brand)] border-2 bg-[color:var(--ma-brand-faint)]' : 'hover:border-[color:var(--ma-brand-soft)]'}`
                  }`}
                  onClick={() => !isDisabled && onToggleRecommendation(rec.id)}
                >
                  <div className="flex flex-col gap-2">
                    {/* Value prop + Tone + match score */}
                    <div className="flex items-center justify-between gap-2">
                      <Text className="text-base font-semibold text-gray-900 dark:text-gray-100">
                        {rec.value_proposition}
                        <span className="font-normal text-gray-500 dark:text-gray-400 mx-0.5">
                          {' '}
                          ▪{' '}
                        </span>
                        {rec.primary_tone}
                        {rec.secondary_tone ? ` / ${rec.secondary_tone}` : ''}
                      </Text>
                      {matchScore != null && (
                        <span
                          className="inline-flex items-center text-sm font-medium text-[color:var(--ma-brand)] px-3 py-1 rounded shrink-0"
                          style={{ backgroundColor: 'rgba(0, 177, 79, 0.15)' }}
                        >
                          {matchScore.toFixed(1)}% Open
                        </span>
                      )}
                    </div>

                    {/* Sent + Opened */}
                    <div className="flex gap-4 text-sm flex-wrap">
                      <span className="text-gray-900 dark:text-gray-100">
                        Sent:{' '}
                        <span className="font-medium text-gray-900 dark:text-gray-100">
                          {rec.sent_count != null
                            ? rec.sent_count.toLocaleString()
                            : '—'}
                        </span>
                      </span>
                      <span className="font-medium text-[color:var(--ma-brand)]">
                        Opened:{' '}
                        {rec.opened_count != null
                          ? rec.opened_count.toLocaleString()
                          : '—'}
                      </span>
                    </div>

                    {/* Target Persona + Promo Type */}
                    <div className="flex flex-col gap-0.5 text-sm text-gray-500 dark:text-gray-400">
                      <div className="flex items-baseline gap-2">
                        <span className="w-[115px] shrink-0">
                          Target Persona:
                        </span>
                        <span className="break-words">
                          {rec.user_segment_type || 'All Users'}
                        </span>
                      </div>
                      <div className="flex items-baseline gap-2">
                        <span className="w-[115px] shrink-0">Promo Type:</span>
                        <span className="break-words">
                          {getPromoDisplay(rec.promo_type)}
                        </span>
                      </div>
                    </div>

                    {/* Variants slider */}
                    <div
                      className="flex items-center gap-2 pt-3 mt-2 border-t border-gray-100 dark:border-gray-700/50"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <Text className="text-sm text-gray-500 dark:text-gray-400 shrink-0">
                        Variants:
                      </Text>
                      <Slider
                        min={1}
                        max={10}
                        value={numVariants}
                        onChange={(v) =>
                          onSetRecNumVariants((prev) => ({
                            ...prev,
                            [rec.id]: v as number,
                          }))
                        }
                        className="flex-1"
                      />
                      <Text className="text-sm font-medium text-gray-600 dark:text-gray-400 w-6 shrink-0">
                        {numVariants}
                      </Text>
                    </div>
                  </div>
                </Card>
              );
            })}
          </div>

          {/* Bottom actions */}
          <div className="flex justify-between items-center">
            <Button
              icon={<ArrowLeftIcon className="w-4 h-4" />}
              onClick={onBack}
            >
              Back
            </Button>
            <div>
              <Button
                type="primary"
                onClick={onGenerateContent}
                disabled={selectedRecommendations.size === 0}
                loading={loading}
                className="bg-[color:var(--ma-brand)] hover:bg-[color:var(--ma-brand-hover)]"
                title={
                  selectedRecommendations.size === 0
                    ? 'Select at least one recommendation'
                    : undefined
                }
              >
                Generate Content
              </Button>
              {selectedRecommendations.size === 0 && !loading && (
                <Text className="block mt-1 text-xs text-amber-600 dark:text-amber-400">
                  Select at least one recommendation above to enable
                </Text>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
