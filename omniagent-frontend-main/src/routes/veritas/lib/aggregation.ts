import {
  MicroVariance,
  AggregationField,
  AggregationConfig,
  AggregationResult,
  AggregatedRow,
  AggregationType,
  ParsedData,
} from '../types';

/**
 * Discover numeric columns from parsed data
 */
export function getAvailableFields(sourceData: ParsedData): AggregationField[] {
  const fields: AggregationField[] = [];

  if (sourceData.data.length === 0) return fields;

  const firstRow = sourceData.data[0];
  Object.keys(firstRow).forEach((key) => {
    // Check if column contains numeric values
    if (isNumericColumn(sourceData.data, key)) {
      fields.push({
        name: key,
        type: 'sum', // Default aggregation type
        label: key,
      });
    }
  });

  return fields;
}

/**
 * Check if a column contains numeric values
 */
function isNumericColumn(data: Record<string, unknown>[], columnName: string): boolean {
  const sampleSize = Math.min(10, data.length);
  for (let i = 0; i < sampleSize; i += 1) {
    const val = data[i][columnName];
    if (val !== null && val !== '' && val !== undefined) {
      const num = parseFloat(val as string);
      if (Number.isNaN(num)) {
        return false;
      }
    }
  }
  return true;
}

/**
 * Parse numeric value safely
 */
function parseNumeric(val: unknown): number {
  if (val === null || val === '' || val === undefined) {
    return 0;
  }
  const num = parseFloat(val as string);
  return Number.isNaN(num) ? 0 : num;
}

/**
 * Get amount bucket label for a value
 */
function getBucket(value: number, bucketSize: number): string {
  const lower = Math.floor(value / bucketSize) * bucketSize;
  const upper = lower + bucketSize - 0.01;
  return `$${lower.toLocaleString()}-${upper.toLocaleString()}`;
}

/**
 * Group records by specified dimension
 */
function groupByDimension(
  records: MicroVariance[],
  config: AggregationConfig
): Map<string, MicroVariance[]> {
  const grouped = new Map<string, MicroVariance[]>();

  records.forEach((record) => {
    let groupKey: string;

    switch (config.groupBy) {
      case 'none':
        groupKey = 'All';
        break;
      case 'type':
        groupKey = record.statusReason;
        break;
      case 'summaryLevel':
        groupKey = record.summaryLevel || 'Unknown';
        break;
      case 'amountBucket':
        groupKey = getBucket(Math.abs(record.variance), config.bucketSize || 1000);
        break;
      case 'customColumn':
        groupKey = record.originalKeys?.[config.customGroupColumn || ''] || 'Unknown';
        break;
      default:
        groupKey = 'All';
    }

    if (!grouped.has(groupKey)) {
      grouped.set(groupKey, []);
    }
    grouped.get(groupKey)!.push(record);
  });

  return grouped;
}

/**
 * Apply aggregation function to values
 */
function applyAggregation(values: number[], type: AggregationType): number {
  if (values.length === 0) return 0;

  switch (type) {
    case 'sum':
      return values.reduce((a, b) => a + b, 0);
    case 'avg':
      return values.reduce((a, b) => a + b, 0) / values.length;
    case 'min':
      return Math.min(...values);
    case 'max':
      return Math.max(...values);
    case 'count':
      return values.length;
    default:
      return 0;
  }
}

/**
 * Compute aggregations for a set of records
 */
function computeAggregations(
  records: MicroVariance[],
  sourceAData: Record<string, unknown>[],
  _sourceAName: string,
  _sourceBName: string,
  fields: AggregationField[],
  joinKeyNames: string[]
): Record<string, number> {
  const res: Record<string, number> = {};

  fields.forEach((field) => {
    const values: number[] = [];

    records.forEach((rec) => {
      // Try to find the source record that matches this variance
      // Match by checking if join keys match
      const sourceRec = sourceAData.find((row) => {
        if (!rec.originalKeys) return false;
        // Only match on join keys for reliability
        return joinKeyNames.every((key) => String(row[key]) === String(rec.originalKeys![key]));
      });

      if (sourceRec) {
        const value = parseNumeric(sourceRec[field.name]);
        if (!Number.isNaN(value)) {
          values.push(value);
        }
      }
    });

    res[field.name] = applyAggregation(values, field.type);
  });

  // Always include variance
  res.variance = records.reduce((sum, r) => sum + Math.abs(r.variance), 0);

  return res;
}

/**
 * Compute totals across all groups
 */
function computeTotals(
  rows: AggregatedRow[],
  fields: AggregationField[]
): Record<string, number> {
  const totals: Record<string, number> = {};

  fields.forEach((field) => {
    // For totals, we need to re-aggregate across all records
    // Sum of sums = correct for SUM
    // But average of averages is NOT correct - need all raw values
    // For now, we'll compute totals per type

    if (field.type === 'sum') {
      totals[field.name] = rows.reduce((sum, row) => sum + (row.aggregations[field.name] || 0), 0);
    } else if (field.type === 'count') {
      totals[field.name] = rows.reduce((sum, row) => sum + row.count, 0);
    } else if (field.type === 'avg') {
      // For average, we need weighted average
      const totalSum = rows.reduce((sum, row) => sum + (row.aggregations[field.name] || 0) * row.count, 0);
      const totalCount = rows.reduce((sum, row) => sum + row.count, 0);
      totals[field.name] = totalCount > 0 ? totalSum / totalCount : 0;
    } else {
      // min/max - show the overall min/max
      const values = rows.map((row) => row.aggregations[field.name] || 0);
      totals[field.name] =
        field.type === 'min' ? Math.min(...values, 0) : Math.max(...values, 0);
    }
  });

  // Variance is always sum
  totals.variance = rows.reduce((sum, row) => sum + (row.aggregations.variance || 0), 0);

  return totals;
}

/**
 * Main aggregation function
 */
export function aggregate(
  records: MicroVariance[],
  sourceAData: Record<string, unknown>[],
  sourceBName: string,
  config: AggregationConfig,
  joinKeyNames: string[]
): AggregationResult {
  const { standardizeKeys: _standardizeKeys, standardizeDates: _standardizeDates } = { standardizeKeys: true, standardizeDates: false };
  if (config.fields.length === 0 || config.groupBy === 'none') {
    return {
      config,
      rows: [],
      totals: {},
    };
  }

  // 1. Group records by dimension
  const grouped = groupByDimension(records, config);

  // 2. For each group, compute aggregations
  const rows: AggregatedRow[] = [];
  grouped.forEach((recs, groupKey) => {
    const aggregations = computeAggregations(recs, sourceAData, 'Source A', sourceBName, config.fields, joinKeyNames);

    rows.push({
      groupKey,
      groupLabel: groupKey,
      count: recs.length,
      aggregations,
      records: recs,
    });
  });

  // 3. Compute totals
  const totals = computeTotals(rows, config.fields);

  // 4. Compute percentages
  const totalVariance = totals.variance || 1; // Avoid divide by zero
  const updatedRows = rows.map((row) => ({
    ...row,
    percentage: (Math.abs(row.aggregations.variance || 0) / totalVariance) * 100,
  }));

  return { config, rows: updatedRows, totals };
}
