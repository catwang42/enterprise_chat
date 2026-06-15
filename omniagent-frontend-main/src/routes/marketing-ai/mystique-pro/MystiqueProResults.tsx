import React from 'react';
import { Card, Button, Alert, Space, Spin, Typography } from '@duxton-web/ui';
import {
  ArrowDownTrayIcon,
  ArrowLeftIcon,
  ChevronDownIcon,
  ChevronUpIcon,
  ClipboardDocumentIcon,
  HomeIcon,
} from '@heroicons/react/24/outline';
import type { ContentVariant, FormData } from '../types';

const { Title, Text } = Typography;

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
  return (
    <div className="max-w-7xl mx-auto">
      {loading ? (
        <div className="text-center py-12">
          <Spin size="large" />
          <Text className="block mt-4 font-medium text-gray-600 dark:text-gray-400">
            Generating your content variants...
          </Text>
          <Text className="block mt-2 text-sm text-gray-500">
            This may take 1-2 minutes
          </Text>
        </div>
      ) : error ? (
        <Alert
          message="Generation Failed"
          description={<span className="whitespace-pre-wrap">{error}</span>}
          type="error"
          showIcon
          action={
            <Button size="small" onClick={onRetry}>
              Try Again
            </Button>
          }
        />
      ) : contentVariants.length > 0 ? (
        <>
          <div className="mb-6">
            <Title level={3}>Generated Content Variants</Title>
            <Text className="text-gray-600 dark:text-gray-400">
              Review and select the best content for your campaign
            </Text>
          </div>

          {/* Group variants by recommendation */}
          {(() => {
            const groups = contentVariants.reduce<
              Map<string, ContentVariant[]>
            >((acc, v) => {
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
            }, new Map());

            return Array.from(groups.entries()).map(([key, variants]) => {
              const rec = variants[0]?.recommendation;
              return (
                <div key={key} className="flex flex-col lg:flex-row gap-6 mb-8">
                  {/* Left sidebar — metadata */}
                  {rec && (
                    <div className="lg:w-56 shrink-0 p-4 rounded-lg bg-gray-50 dark:bg-gray-800/50 border-l-4 border-[color:var(--ma-brand)] space-y-2">
                      <div className="text-xs text-gray-500 dark:text-gray-400 uppercase tracking-wide">
                        Value Proposition
                      </div>
                      <div className="font-semibold text-[color:var(--ma-brand)]">
                        {rec.value_proposition || '—'}
                      </div>
                      <div className="text-xs text-gray-500 dark:text-gray-400 uppercase tracking-wide mt-3">
                        Tone
                      </div>
                      <div className="font-semibold text-[color:var(--ma-brand)]">
                        {rec.primary_tone || '—'}
                      </div>
                      <div className="text-xs text-gray-500 dark:text-gray-400 uppercase tracking-wide mt-3">
                        Promo Type
                      </div>
                      <div className="font-semibold text-[color:var(--ma-brand)]">
                        {getPromoDisplay(rec.promo_type)}
                      </div>
                      <div className="text-xs text-gray-500 dark:text-gray-400 uppercase tracking-wide mt-3">
                        User Segment
                      </div>
                      <div className="font-semibold text-[color:var(--ma-brand)]">
                        {rec.user_segment_type || 'All Users'}
                      </div>
                      {rec.open_rate != null && (
                        <>
                          <div className="text-xs text-gray-500 dark:text-gray-400 uppercase tracking-wide mt-3">
                            Open Rate
                          </div>
                          <div className="font-semibold text-[color:var(--ma-brand)]">
                            {(rec.open_rate * 100).toFixed(2)}%
                          </div>
                        </>
                      )}
                      {rec.sent_count != null && (
                        <>
                          <div className="text-xs text-gray-500 dark:text-gray-400 uppercase tracking-wide mt-3">
                            Sent Volume
                          </div>
                          <div className="font-semibold text-[color:var(--ma-brand)]">
                            {rec.sent_count.toLocaleString()}
                          </div>
                        </>
                      )}
                    </div>
                  )}

                  {/* Right — variant cards */}
                  <div className="flex-1 space-y-6">
                    {variants.map((variant) => {
                      const flatIdx = contentVariants.indexOf(variant);
                      const isExpanded = expandedExplanations.has(flatIdx);
                      return (
                        <Card
                          key={flatIdx}
                          className="border-l-4 border-l-[color:var(--ma-brand-soft)]"
                        >
                          <div className="space-y-4">
                            <div className="flex items-start justify-between gap-2">
                              <Text className="font-semibold text-base">
                                {variant.push_title}
                              </Text>
                              <Button
                                type="text"
                                size="small"
                                icon={
                                  <ClipboardDocumentIcon className="w-4 h-4" />
                                }
                                onClick={(e) => {
                                  e.stopPropagation();
                                  navigator.clipboard.writeText(
                                    variant.push_title,
                                  );
                                }}
                                title="Copy title"
                              />
                            </div>
                            <div className="flex justify-between gap-2">
                              <Text className="text-gray-700 dark:text-gray-300 flex-1">
                                {variant.push_message}
                              </Text>
                              <Button
                                type="text"
                                size="small"
                                icon={
                                  <ClipboardDocumentIcon className="w-4 h-4" />
                                }
                                onClick={(e) => {
                                  e.stopPropagation();
                                  navigator.clipboard.writeText(
                                    variant.push_message,
                                  );
                                }}
                                title="Copy message"
                              />
                            </div>
                            {variant.explanation && (
                              <div>
                                <button
                                  type="button"
                                  onClick={() => onToggleExplanation(flatIdx)}
                                  className="text-sm text-[color:var(--ma-brand)] hover:underline flex items-center gap-1"
                                >
                                  {isExpanded ? (
                                    <ChevronUpIcon className="w-4 h-4" />
                                  ) : (
                                    <ChevronDownIcon className="w-4 h-4" />
                                  )}
                                  {isExpanded ? 'Hide' : 'Show'} AI explanation
                                </button>
                                {isExpanded && (
                                  <Text className="text-sm text-gray-600 dark:text-gray-400 mt-2 block italic">
                                    {variant.explanation}
                                  </Text>
                                )}
                              </div>
                            )}
                          </div>
                        </Card>
                      );
                    })}
                  </div>
                </div>
              );
            });
          })()}

          <div className="flex justify-between items-center">
            <Button
              icon={<ArrowLeftIcon className="w-4 h-4" />}
              onClick={onBack}
            >
              Back to Recommendations
            </Button>
            <Space>
              <Button
                icon={<ArrowDownTrayIcon className="w-4 h-4" />}
                onClick={onExportCSV}
              >
                Export
              </Button>
              <Button icon={<HomeIcon className="w-4 h-4" />} onClick={onReset}>
                Back to Home
              </Button>
            </Space>
          </div>
        </>
      ) : (
        <Alert
          message="No content generated"
          description="No variants were returned. Try again or select different recommendations."
          type="info"
          showIcon
          action={
            <Button size="small" onClick={onBack}>
              Back to Recommendations
            </Button>
          }
        />
      )}
    </div>
  );
}
