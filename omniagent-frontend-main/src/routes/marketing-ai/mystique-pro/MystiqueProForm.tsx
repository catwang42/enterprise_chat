import React from 'react';
import {
  Card,
  Select,
  Input,
  Button,
  Space,
  Radio,
  Divider,
  Typography,
} from '@duxton-web/ui';
import {
  ArrowLeftIcon,
  ArrowPathIcon,
  ArrowRightIcon,
  BoltIcon,
  ChartBarIcon,
} from '@heroicons/react/24/outline';
import type { FormData } from '../types';

const { TextArea } = Input;
const { Title, Text } = Typography;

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
    <div className="max-w-4xl mx-auto">
      {/* Header */}
      <div className="text-center mb-8">
        <div className="inline-flex items-center justify-center w-16 h-16 bg-[color:color-mix(in_srgb,var(--ma-brand)_10%,transparent)] rounded-2xl mb-4">
          <BoltIcon className="w-8 h-8 text-[color:var(--ma-brand)]" />
        </div>
        <Title level={2} className="mb-2">
          Mystique Pro
        </Title>
        <Text className="text-gray-600 dark:text-gray-400">
          Generate AI-powered push notifications tailored for your campaign
        </Text>
      </div>

      {/* Form Card */}
      <Card className="mb-6">
        <Space direction="vertical" size="large" className="w-full">
          {/* Country */}
          <div>
            <label className="block text-sm font-medium mb-2">
              Country <span className="text-red-500">*</span>
            </label>
            <Select
              value={formData.country}
              onChange={(value) => {
                onFormChange('country', value);
                onFormChange('vertical', '');
                onFormChange('productOffering', '');
              }}
              placeholder={
                productMappingLoading
                  ? 'Loading countries…'
                  : 'Select country...'
              }
              className="w-full"
              loading={productMappingLoading}
              disabled={productMappingLoading}
              options={countries.map((c) => ({ label: c, value: c }))}
            />
          </div>

          {/* Vertical */}
          <div>
            <label className="block text-sm font-medium mb-2">
              Vertical <span className="text-red-500">*</span>
            </label>
            <Select
              value={formData.vertical}
              onChange={(value) => {
                onFormChange('vertical', value);
                onFormChange('productOffering', '');
              }}
              placeholder="Select vertical..."
              className="w-full"
              disabled={!formData.country}
              options={verticals.map((v) => ({ label: v, value: v }))}
            />
          </div>

          {/* Product Offering */}
          <div>
            <label className="block text-sm font-medium mb-2">
              Product Offering <span className="text-red-500">*</span>
            </label>
            <Select
              value={formData.productOffering}
              onChange={(value) => onFormChange('productOffering', value)}
              placeholder="Select product offering..."
              className="w-full"
              disabled={!formData.vertical}
              options={productOfferings.map((p) => ({ label: p, value: p }))}
            />
          </div>

          <Divider />

          {/* Campaign Objective */}
          <div>
            <label className="block text-sm font-medium mb-2">
              Campaign Objective <span className="text-red-500">*</span>
            </label>
            <TextArea
              value={formData.campaignObjective}
              onChange={(e) =>
                onFormChange('campaignObjective', e.target.value)
              }
              placeholder="Provide meaningful and detailed context about your campaign objective. Examples: 'Increase app opens during weekend', 'Drive orders for new product launch', 'Re-engage dormant users'"
              rows={3}
              className="w-full"
            />
          </div>

          {/* Promo Mechanics */}
          <div>
            <label className="block text-sm font-medium mb-2">
              Promo Mechanics <span className="text-red-500">*</span>
            </label>
            <TextArea
              value={formData.promoMechanics}
              onChange={(e) => onFormChange('promoMechanics', e.target.value)}
              placeholder="E.g., Use code LOWLOWLOW to get 30% off between 8.00am and 10.59am. If no promo is involved, please indicate 'N/A'."
              rows={2}
              className="w-full"
            />
          </div>

          {/* Additional Context */}
          <div>
            <label className="block text-sm font-medium mb-2">
              Additional Context <span className="text-red-500">*</span>
            </label>
            <TextArea
              value={formData.additionalContext}
              onChange={(e) =>
                onFormChange('additionalContext', e.target.value)
              }
              placeholder="Provide context about your campaign, target audience, messaging goals, or special requirements. For example, 'Weekend promotion targeting families with kids. Focus on convenience and playful messaging'."
              rows={3}
              className="w-full"
            />
          </div>

          <Divider />

          {/* Mode Selection */}
          <div>
            <label className="block text-sm font-medium mb-4">
              Content Generation Mode <span className="text-red-500">*</span>
            </label>
            <Radio.Group
              value={formData.mode}
              onChange={(e) => onFormChange('mode', e.target.value)}
              className="w-full"
            >
              <Space direction="vertical" size="middle" className="w-full">
                <Radio value="performance_based">
                  <div className="ml-2">
                    <div className="flex items-center gap-2">
                      <ChartBarIcon className="w-5 h-5 text-[color:var(--ma-brand)]" />
                      <span className="font-medium">Performance-Based</span>
                    </div>
                    <Text className="text-sm text-gray-500">
                      Use recommendations based on historical performance data
                    </Text>
                  </div>
                </Radio>
                <Radio value="manual" disabled>
                  <div className="ml-2 opacity-50">
                    <div className="flex items-center gap-2">
                      <BoltIcon className="w-5 h-5" />
                      <span className="font-medium">Manual Selection</span>
                    </div>
                    <Text className="text-sm text-gray-500">
                      Specify all labels and parameters yourself for full
                      control
                    </Text>
                  </div>
                </Radio>
              </Space>
            </Radio.Group>
          </div>
        </Space>
      </Card>

      {/* Actions */}
      <div className="flex justify-between items-center">
        <Button icon={<ArrowLeftIcon className="w-4 h-4" />} onClick={onBack}>
          Back
        </Button>
        <Space>
          <Button
            icon={<ArrowPathIcon className="w-4 h-4" />}
            onClick={onReset}
            disabled={!formData.country && !formData.vertical}
          >
            Reset
          </Button>
          <Button
            type="primary"
            icon={<ArrowRightIcon className="w-4 h-4" />}
            onClick={onProceed}
            disabled={!formValid}
            className="bg-[color:var(--ma-brand)] hover:bg-[color:var(--ma-brand-hover)]"
          >
            Proceed
          </Button>
        </Space>
      </div>
    </div>
  );
}
