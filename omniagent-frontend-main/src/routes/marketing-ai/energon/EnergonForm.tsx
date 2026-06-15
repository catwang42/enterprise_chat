import React from 'react';
import { Button, Alert, Spin } from '@duxton-web/ui';
import {
  ArrowLeftIcon,
  ArrowPathIcon,
  BoltIcon,
  CheckIcon,
  ExclamationTriangleIcon,
  LockClosedIcon,
} from '@heroicons/react/24/outline';
import type { FormData } from '../types';
import '../marketing-ai-form.css';

const COUNTRY_FLAGS: Record<string, string> = {
  Singapore: '🇸🇬',
  Malaysia: '🇲🇾',
  Thailand: '🇹🇭',
  Philippines: '🇵🇭',
  Indonesia: '🇮🇩',
  Vietnam: '🇻🇳',
};

interface EnergonFormProps {
  formData: Pick<FormData, 'country' | 'vertical' | 'productOffering'>;
  countries: string[];
  verticals: string[];
  productOfferings: string[];
  productMappingLoading: boolean;
  reportError: string | null;
  onFormChange: (
    field: 'country' | 'vertical' | 'productOffering',
    value: string,
  ) => void;
  onBack: () => void;
  onGenerateReport: () => void;
}

interface DynamicStepProps {
  stepNumber: number;
  label: string;
  options: string[];
  activeValue: string;
  isLocked: boolean;
  onSelect: (value: string) => void;
  renderOption?: (opt: string) => React.ReactNode;
  isLoading?: boolean;
}

function DynamicStep({
  stepNumber,
  label,
  options,
  activeValue,
  isLocked,
  onSelect,
  renderOption,
  isLoading,
}: DynamicStepProps) {
  return (
    <div className={`ef-step${isLocked ? ' is-locked' : ''}`}>
      <div className="ef-step__header">
        <div className="ef-step__header-left">
          <div
            className="ef-step__num"
            style={{
              background: activeValue
                ? 'linear-gradient(135deg, #7c3aed, #2563eb)'
                : 'var(--ma-step-inactive)',
            }}
          >
            {activeValue ? <CheckIcon /> : stepNumber}
          </div>
          <span className="ef-step__label">{label}</span>
        </div>
        {isLocked && (
          <span className="ef-step__lock">
            <LockClosedIcon />
          </span>
        )}
      </div>

      <div className="ef-options">
        {isLoading ? (
          <div className="ef-loading">
            <Spin size="small" />
            <span>Loading options…</span>
          </div>
        ) : options.length > 0 ? (
          options.map((opt) => {
            const isSelected = activeValue === opt;
            return (
              <button
                key={opt}
                onClick={() => onSelect(opt)}
                className={`ef-option-btn${isSelected ? ' is-selected' : ''}`}
                style={
                  isSelected
                    ? {
                        backgroundColor: 'var(--ma-chip-selected-bg)',
                        borderColor: 'var(--ma-chip-selected-border)',
                      }
                    : undefined
                }
              >
                {renderOption ? renderOption(opt) : opt}
              </button>
            );
          })
        ) : (
          <p className="ef-empty">No options available for current selection</p>
        )}
      </div>
    </div>
  );
}

export default function EnergonForm({
  formData,
  countries,
  verticals,
  productOfferings,
  productMappingLoading,
  reportError,
  onFormChange,
  onBack,
  onGenerateReport,
}: EnergonFormProps) {
  const beginAnalysisDisabled =
    productMappingLoading ||
    !formData.country ||
    !formData.vertical ||
    !formData.productOffering;

  return (
    <div className="ef-root">
      {/* ── Atmospheric background ─────────────────────────── */}
      <div className="ef-bg">
        <div className="ef-bg__dot-grid" />
        <div className="ef-bg__line-grid" />
        <div className="ef-orb-1" />
        <div className="ef-orb-2" />
        <div className="ef-orb-3" />
        <div className="ef-orb-4" />
        <div className="ef-bg__vignette" />
      </div>

      {/* ── Top edge beam ──────────────────────────────────── */}
      <div className="ef-beam" />

      {/* ── Breadcrumb mini bar ─────────────────────────────── */}
      <div className="ef-breadcrumb">
        <nav className="ef-breadcrumb__nav" aria-label="Breadcrumb">
          <button onClick={onBack} className="ef-breadcrumb__link">
            Marketing AI
          </button>
          <span className="ef-breadcrumb__sep" aria-hidden>
            {'›'}
          </span>
          <span className="ef-breadcrumb__current">Energon</span>
        </nav>
      </div>

      {/* ── Form body ───────────────────────────────────────── */}
      <div className="ef-body-wrap">
        <div className="ef-page">
          {/* Back button + header */}
          <div className="ef-header">
            <button
              className="ef-back-btn"
              onClick={onBack}
              title="Back to home"
            >
              <ArrowLeftIcon />
            </button>

            <div className="ef-header-center">
              <div className="ef-logo-wrap">
                <div className="ef-logo-glow" />
                <div className="ef-logo-icon">
                  <BoltIcon />
                </div>
              </div>
              <p className="ef-eyebrow ef-eyebrow--large">Energon</p>
              <p className="ef-subtitle">
                Get automated insights on comms engagement and content
                effectiveness
              </p>
            </div>
          </div>

          {/* Selection card */}
          <div className="ef-card">
            <DynamicStep
              stepNumber={1}
              label="Country"
              options={countries}
              activeValue={formData.country}
              isLocked={false}
              isLoading={productMappingLoading}
              onSelect={(val) => {
                onFormChange('country', val);
                onFormChange('vertical', '');
                onFormChange('productOffering', '');
              }}
              renderOption={(opt) => (
                <span className="ef-option-flag">
                  {COUNTRY_FLAGS[opt] && <span>{COUNTRY_FLAGS[opt]}</span>}
                  {opt}
                </span>
              )}
            />

            <div className="ef-divider" />

            <DynamicStep
              stepNumber={2}
              label="Vertical"
              options={verticals}
              activeValue={formData.vertical}
              isLocked={!formData.country}
              onSelect={(val) => {
                onFormChange('vertical', val);
                onFormChange('productOffering', '');
              }}
            />

            <div className="ef-divider" />

            <DynamicStep
              stepNumber={3}
              label="Product Offering"
              options={productOfferings}
              activeValue={formData.productOffering}
              isLocked={!formData.vertical}
              onSelect={(val) => onFormChange('productOffering', val)}
            />
          </div>

          {reportError && (
            <Alert
              type="error"
              message={reportError}
              className="mb-4 dark:bg-red-950/40 dark:text-red-100 dark:border-red-800 [&_.ant-alert-message]:dark:text-red-100 [&_.ant-alert-description]:dark:text-red-100"
              showIcon
              icon={<ExclamationTriangleIcon className="w-5 h-5" />}
            />
          )}

          {/* Actions */}
          <div className="ef-actions">
            <div className="ef-actions__row">
              <Button
                icon={<ArrowPathIcon className="w-4 h-4" />}
                onClick={() => {
                  onFormChange('country', '');
                  onFormChange('vertical', '');
                  onFormChange('productOffering', '');
                }}
                disabled={
                  !formData.country &&
                  !formData.vertical &&
                  !formData.productOffering
                }
                style={{ minWidth: '100px' }}
              >
                Reset
              </Button>
              <Button
                type="primary"
                icon={<BoltIcon className="w-4 h-4" />}
                onClick={onGenerateReport}
                disabled={beginAnalysisDisabled}
                style={{ minWidth: '140px' }}
              >
                Begin Analysis
              </Button>
            </div>
            <p className="ef-caveat">
              Analysis covers the last 6 months of campaign data
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
