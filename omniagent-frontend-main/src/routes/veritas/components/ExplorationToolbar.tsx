import { Space, Select, Input, Button, Tag, Typography, Spin } from '@duxton-web/ui';
import { TrashCanOutlined, SearchUniversal } from '@duxton-web/icons';

const { Text } = Typography;

interface ExplorationToolbarProps {
  selectedStatuses: string[];
  onStatusChange: (statuses: string[]) => void;
  minVariance: number | null;
  maxVariance: number | null;
  onVarianceChange: (min: number | null, max: number | null) => void;
  searchTerm: string;
  onSearchChange: (term: string) => void;
  sortBy: string;
  onSortChange: (sort: string) => void;
  groupBy: 'type' | 'flat';
  onGroupChange: (group: 'type' | 'flat') => void;
  onClearFilters: () => void;
  resultCount: number;
  /** When true, shows a subtle spinner next to the count — server query running in background. */
  serverLoading?: boolean;
  onConfigureAggregation?: () => void;
}

const STATUS_OPTIONS = [
  { label: 'Mismatch', value: 'Data Mismatch' },
  { label: 'Amount Mismatch', value: 'Amount Mismatch' },
  { label: 'Missing in Source B', value: 'Missing in Source B' },
  { label: 'Missing in Source A', value: 'Missing in Source A' },
  { label: 'Within Tolerance', value: 'Within Tolerance' },
  { label: 'Match', value: 'Match' },
];

const SORT_OPTIONS = [
  { label: 'Variance: High → Low', value: 'variance-desc' },
  { label: 'Variance: Low → High', value: 'variance-asc' },
  { label: 'By Issue Type', value: 'type' },
];

export function ExplorationToolbar({
  selectedStatuses,
  onStatusChange,
  searchTerm,
  onSearchChange,
  sortBy,
  onSortChange,
  onClearFilters,
  resultCount,
  serverLoading = false,
  // retained for API compatibility but unused in new layout:
  minVariance, maxVariance, onVarianceChange, groupBy, onGroupChange, onConfigureAggregation,
}: ExplorationToolbarProps) {
  const hasActiveFilters = selectedStatuses.length > 0 || searchTerm !== '';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {/* Main filter row */}
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
        <Input
          placeholder="Search any field..."
          prefix={<SearchUniversal style={{ color: '#bfbfbf' }} />}
          value={searchTerm}
          onChange={(e) => onSearchChange(e.target.value)}
          allowClear
          style={{ flex: '1 1 220px', minWidth: 180, maxWidth: 340 }}
        />
        <Select
          mode="multiple"
          placeholder="Filter by Status"
          value={selectedStatuses}
          onChange={onStatusChange}
          options={STATUS_OPTIONS}
          maxTagCount={2}
          style={{ flex: '1 1 200px', minWidth: 180 }}
        />
        <Select
          value={sortBy}
          onChange={onSortChange}
          options={SORT_OPTIONS}
          style={{ flex: '0 0 190px' }}
        />
        {hasActiveFilters && (
          <Button
            icon={<TrashCanOutlined />}
            onClick={onClearFilters}
            size="middle"
          >
            Clear
          </Button>
        )}
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginLeft: 'auto', whiteSpace: 'nowrap' }}>
          {serverLoading && <Spin size="small" />}
          <Text type="secondary" style={{ fontSize: 13 }}>
            {resultCount === 0 && hasActiveFilters && !serverLoading
              ? 'No matches for current filters'
              : <><strong style={{ color: '#262626' }}>{resultCount.toLocaleString()}</strong> {serverLoading ? 'shown…' : 'records'}</>
            }
          </Text>
        </div>
      </div>

      {/* Active filter chips */}
      {hasActiveFilters && (
        <Space wrap size={[6, 6]}>
          {selectedStatuses.map(status => {
            const opt = STATUS_OPTIONS.find(o => o.value === status);
            return (
              <Tag
                key={status}
                closable
                onClose={() => onStatusChange(selectedStatuses.filter(s => s !== status))}
                style={{ borderRadius: 12 }}
              >
                {opt?.label ?? status}
              </Tag>
            );
          })}
          {searchTerm && (
            <Tag
              closable
              onClose={() => onSearchChange('')}
              style={{ borderRadius: 12 }}
            >
              "{searchTerm}"
            </Tag>
          )}
        </Space>
      )}
    </div>
  );
}
