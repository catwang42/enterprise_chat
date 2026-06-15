import React from 'react';
import {
  ArrowLeftIcon,
  ArrowPathIcon,
  ArrowRightIcon,
  BoltIcon,
  ChartBarIcon,
} from '@heroicons/react/24/outline';
import type { FormData } from '../types';
import './MystiqueProForm.css';

interface MystiqueProFormProps {
  formData: FormData;
  countries: string[];
  verticals: string[];
  productOfferings: string[];
  productMappingLoading: boolean;
  formValid: boolean;
  onFormChange: (field: keyof FormData, value: string) => void;
  onBack: () => void;
  onProceed: () => void;
  onReset: () => void;
}

export default function MystiqueProForm({
  formData,
  countries,
  verticals,
  productOfferings,
  productMappingLoading,
  formValid,
  onFormChange,
  onBack,
  onProceed,
  onReset,
}: MystiqueProFormProps) {
  return (
    <div className="mp-form-root">
      {/* Header */}
      <div className="mp-header">
        <div className="mp-header__icon">
          <BoltIcon />
        </div>
        <h2 className="mp-header__title">Mystique Pro</h2>
        <p className="mp-header__desc">
          Generate AI-powered push notifications tailored for your campaign
        </p>
      </div>

      {/* Form Card */}
      <div className="mp-card">
        <div className="mp-section">
          {/* Country */}
          <div className="mp-field">
            <label className="mp-label">
              Country <span className="mp-label__required">*</span>
            </label>
            <select
              value={formData.country}
              onChange={(e) => {
                onFormChange('country', e.target.value);
                onFormChange('vertical', '');
                onFormChange('productOffering', '');
              }}
              className="mp-select"
              disabled={productMappingLoading}
            >
              <option value="">
                {productMappingLoading
                  ? 'Loading countries…'
                  : 'Select country...'}
              </option>
              {countries.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>

          {/* Vertical */}
          <div className="mp-field">
            <label className="mp-label">
              Vertical <span className="mp-label__required">*</span>
            </label>
            <select
              value={formData.vertical}
              onChange={(e) => {
                onFormChange('vertical', e.target.value);
                onFormChange('productOffering', '');
              }}
              className="mp-select"
              disabled={!formData.country}
            >
              <option value="">Select vertical...</option>
              {verticals.map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </select>
          </div>

          {/* Product Offering */}
          <div className="mp-field">
            <label className="mp-label">
              Product Offering <span className="mp-label__required">*</span>
            </label>
            <select
              value={formData.productOffering}
              onChange={(e) => onFormChange('productOffering', e.target.value)}
              className="mp-select"
              disabled={!formData.vertical}
            >
              <option value="">Select product offering...</option>
              {productOfferings.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>

          <div className="mp-divider" />

          {/* Campaign Objective */}
          <div className="mp-field">
            <label className="mp-label">
              Campaign Objective <span className="mp-label__required">*</span>
            </label>
            <textarea
              value={formData.campaignObjective}
              onChange={(e) =>
                onFormChange('campaignObjective', e.target.value)
              }
              placeholder="Provide meaningful and detailed context about your campaign objective. Examples: 'Increase app opens during weekend', 'Drive orders for new product launch', 'Re-engage dormant users'"
              className="mp-textarea"
              style={{ minHeight: '120px' }}
            />
          </div>

          {/* Promo Mechanics */}
          <div className="mp-field">
            <label className="mp-label">
              Promo Mechanics <span className="mp-label__required">*</span>
            </label>
            <textarea
              value={formData.promoMechanics}
              onChange={(e) => onFormChange('promoMechanics', e.target.value)}
              placeholder="E.g., Use code LOWLOWLOW to get 30% off between 8.00am and 10.59am. If no promo is involved, please indicate 'N/A'."
              className="mp-textarea"
              style={{ minHeight: '80px' }}
            />
          </div>

          {/* Additional Context */}
          <div className="mp-field">
            <label className="mp-label">
              Additional Context <span className="mp-label__required">*</span>
            </label>
            <textarea
              value={formData.additionalContext}
              onChange={(e) =>
                onFormChange('additionalContext', e.target.value)
              }
              placeholder="Provide context about your campaign, target audience, messaging goals, or special requirements. For example, 'Weekend promotion targeting families with kids. Focus on convenience and playful messaging'."
              className="mp-textarea"
              style={{ minHeight: '120px' }}
            />
          </div>

          <div className="mp-divider" />

          {/* Mode Selection */}
          <div className="mp-field">
            <label className="mp-label">
              Content Generation Mode{' '}
              <span className="mp-label__required">*</span>
            </label>
            <div className="mp-radio-group">
              <label className="mp-radio">
                <input
                  type="radio"
                  name="mode"
                  value="performance_based"
                  checked={formData.mode === 'performance_based'}
                  onChange={(e) => onFormChange('mode', e.target.value)}
                  className="mp-radio__input"
                />
                <div className="mp-radio__content">
                  <div className="mp-radio__label">
                    <ChartBarIcon />
                    <span>Performance-Based</span>
                  </div>
                  <p className="mp-radio__desc">
                    Use recommendations based on historical performance data
                  </p>
                </div>
              </label>
              <label className="mp-radio">
                <input
                  type="radio"
                  name="mode"
                  value="manual"
                  disabled
                  className="mp-radio__input"
                />
                <div className="mp-radio__content">
                  <div className="mp-radio__label">
                    <BoltIcon />
                    <span>Manual Selection</span>
                  </div>
                  <p className="mp-radio__desc">
                    Specify all labels and parameters yourself for full control
                  </p>
                </div>
              </label>
            </div>
          </div>
        </div>
      </div>

      {/* Actions */}
      <div className="mp-actions">
        <button className="mp-button" onClick={onBack}>
          <ArrowLeftIcon />
          <span>Back</span>
        </button>
        <div className="mp-actions__right">
          <button
            className="mp-button"
            onClick={onReset}
            disabled={!formData.country && !formData.vertical}
          >
            <ArrowPathIcon />
            <span>Reset</span>
          </button>
          <button
            className="mp-button mp-button--primary"
            onClick={onProceed}
            disabled={!formValid}
          >
            <ArrowRightIcon />
            <span>Proceed</span>
          </button>
        </div>
      </div>
    </div>
  );
}
