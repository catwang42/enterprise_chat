import { Modal } from '@duxton-web/ui';
import { AggregationConfig, AggregationField } from '../types';
import { AggregationConfig as AggregationConfigComponent } from './AggregationConfig';

interface AggregationConfigModalProps {
  visible: boolean;
  availableFields: AggregationField[];
  currentConfig: AggregationConfig;
  onConfigChange: (config: AggregationConfig) => void;
  onApply: (config: AggregationConfig) => void;
  onCancel: () => void;
}

export function AggregationConfigModal({
  visible,
  availableFields,
  currentConfig,
  onConfigChange,
  onApply,
  onCancel,
}: AggregationConfigModalProps) {
  const handleApply = () => {
    onApply(currentConfig);
    onCancel();
  };

  return (
    <Modal
      title="Configure Data Aggregation"
      open={visible}
      onCancel={onCancel}
      width={700}
      footer={null}
      styles={{ body: { maxHeight: '70vh', overflowY: 'auto' } }}
    >
      <AggregationConfigComponent
        availableFields={availableFields}
        currentConfig={currentConfig}
        onConfigChange={onConfigChange}
        onApply={handleApply}
      />
    </Modal>
  );
}
