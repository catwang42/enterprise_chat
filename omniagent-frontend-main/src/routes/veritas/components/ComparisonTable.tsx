import { Table, Tag, Tooltip, Typography, Spin } from '@duxton-web/ui';
import { TickMarkFilled } from '@duxton-web/icons';
import React, { useState, useEffect, useMemo } from 'react';
import { MicroVariance, ColumnMapping } from '../types';

const { Text } = Typography;

interface ComparisonTableProps {
  records: MicroVariance[];
  columnMappings: ColumnMapping[];
  joinKeyNames: string[];
  sourceAName: string;
  sourceBName: string;
  hasActiveFilters?: boolean;
  searchTerm?: string;
  /** When true, suppress the "no results" empty state — server is still scanning. */
  serverLoading?: boolean;
}

/** Wraps occurrences of `term` in `text` with a yellow highlight span. */
function highlightText(text: string, term: string): React.ReactNode {
  if (!term || !text) return text;
  const escapedTerm = term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const parts = text.split(new RegExp(`(${escapedTerm})`, 'gi'));
  if (parts.length === 1) return text;
  return (
    <>
      {parts.map((part, i) =>
        part.toLowerCase() === term.toLowerCase()
          ? <mark key={i} style={{ background: '#ffe58f', padding: 0, borderRadius: 2 }}>{part}</mark>
          : part
      )}
    </>
  );
}

const STATUS_TAG: Record<string, { color: string; label: string }> = {
  'Match': { color: 'success', label: 'Match' },
  'Within Tolerance': { color: 'processing', label: 'Within Tolerance' },
  'Data Mismatch': { color: 'warning', label: 'Mismatch' },
  'Amount Mismatch': { color: 'warning', label: 'Mismatch' },
  'Missing in GDL': { color: 'error', label: 'Missing in Source B' },
  'Missing in Source B': { color: 'error', label: 'Missing in Source B' },
  'Missing in BIP': { color: 'default', label: 'Missing in Source A' },
  'Missing in Source A': { color: 'default', label: 'Missing in Source A' },
};

/** Returns true if the string looks like a date (MM/DD/YYYY, YYYY-MM-DD, etc.) */
function isDateLike(s: string): boolean {
  return /^\d{1,4}[-/]\d{1,2}[-/]\d/.test(s);
}

function valuesAreDifferent(a: unknown, b: unknown): boolean {
  if (a === undefined || a === null || b === undefined || b === null) return false;
  const strA = String(a).trim();
  const strB = String(b).trim();
  if (strA === strB) return false;
  // Numeric comparison to avoid "480349.26" vs "480349.260" false positives.
  // Use Number() (strict) not parseFloat() — parseFloat('2013-02-17...') = 2013 which
  // causes date fields differing only after the leading year to be missed.
  const numA = Number(strA.replace(/,/g, ''));
  const numB = Number(strB.replace(/,/g, ''));
  if (!Number.isNaN(numA) && !Number.isNaN(numB) && strA.trim() !== '' && strB.trim() !== '') return Math.abs(numA - numB) > 0.001;
  return strA.toLowerCase() !== strB.toLowerCase();
}

export function ComparisonTable({
  records,
  columnMappings,
  joinKeyNames,
  sourceAName: _sourceAName,
  sourceBName,
  hasActiveFilters = false,
  searchTerm = '',
  serverLoading = false,
}: ComparisonTableProps) {
  // BIP col → GDL col lookup
  const colMap: Record<string, string> = {};
  columnMappings.forEach(m => { if (m.sourceBCol) colMap[m.sourceACol] = m.sourceBCol; });

  // Only show Δ delta for columns explicitly marked as amount columns.
  // Numeric IDs (document_number, line_number, etc.) parse as numbers but
  // their arithmetic difference is meaningless — e.g. 520018 − 512560 = +7,458
  // looks like an amount variance but is just a document ID mismatch.
  const amountColSet = new Set(
    columnMappings.filter(m => m.isAmount).map(m => m.sourceACol)
  );

  const [pageSize, setPageSize] = useState(50);
  const [currentPage, setCurrentPage] = useState(1);

  // Reset to page 1 whenever the record set changes (filter applied)
  useEffect(() => { setCurrentPage(1); }, [records.length]);

  const joinKeySet = new Set(joinKeyNames);

  // Derive BIP column order from first record that has sourceAValues
  const bipCols: string[] = (() => {
    const first = records.find(r => r.sourceAValues && Object.keys(r.sourceAValues).length > 0);
    if (first?.sourceAValues) return Object.keys(first.sourceAValues);
    return columnMappings.map(m => m.sourceACol);
  })();

  const columns = [
    {
      title: 'Status',
      key: '__status',
      fixed: 'left' as const,
      width: 150,
      sorter: (a: MicroVariance, b: MicroVariance) => a.statusReason.localeCompare(b.statusReason),
      render: (_: unknown, record: MicroVariance & { key: number }) => {
        const tag = STATUS_TAG[record.statusReason] || { color: 'default', label: record.statusReason };
        return <Tag color={tag.color}>{tag.label}</Tag>;
      },
    },
    ...bipCols.map(col => {
      const isKey = joinKeySet.has(col);
      return {
        title: (
          <Tooltip title={col}>
            <div style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {col}
              {isKey && (
                <span style={{ marginLeft: 4, fontSize: 10, color: '#722ed1', background: '#f9f0ff', padding: '1px 4px', borderRadius: 3, verticalAlign: 'middle' }}>
                  key
                </span>
              )}
            </div>
          </Tooltip>
        ),
        key: col,
        width: 180,
        sorter: (a: MicroVariance, b: MicroVariance) => {
          const valA = a.sourceAValues?.[col] ?? a.sourceBValues?.[col] ?? '';
          const valB = b.sourceAValues?.[col] ?? b.sourceBValues?.[col] ?? '';
          
          if (typeof valA === 'number' && typeof valB === 'number') return valA - valB;
          return String(valA).localeCompare(String(valB));
        },
        onHeaderCell: () => ({
          style: { background: isKey ? '#f9f0ff' : undefined, overflow: 'hidden' },
        }),
        render: (_: unknown, record: MicroVariance & { key: number }) => {
          const isMissingInBip =
            record.statusReason === 'Missing in BIP' ||
            record.statusReason === 'Missing in Source A';
          const isMissingInGdl =
            record.statusReason === 'Missing in GDL' ||
            record.statusReason === 'Missing in Source B';

          if (isMissingInBip) {
            // Row exists only in GDL — show GDL value in muted style
            const gdlCol = colMap[col];
            const gdlVal = gdlCol ? record.sourceBValues?.[gdlCol] : undefined;
            const display = gdlVal !== undefined && gdlVal !== '' ? String(gdlVal) : '—';
            return (
              <span style={{ color: '#8c8c8c', fontStyle: 'italic' }}>
                {highlightText(display, searchTerm)}
              </span>
            );
          }

          const bipVal = record.sourceAValues?.[col];
          const bipStr = bipVal !== undefined && bipVal !== null ? String(bipVal) : '';

          if (isMissingInGdl) {
            return <span>{highlightText(bipStr, searchTerm)}</span>;
          }

          const gdlCol = colMap[col];
          const gdlVal = gdlCol ? record.sourceBValues?.[gdlCol] : undefined;
          const isDiff = gdlVal !== undefined && valuesAreDifferent(bipVal, gdlVal);

          if (isDiff) {
            const numBip = Number(bipStr.replace(/,/g, ''));
            const numGdl = Number(String(gdlVal).replace(/,/g, ''));
            const hasNumericVariance = amountColSet.has(col)
              && !Number.isNaN(numBip) && !Number.isNaN(numGdl)
              && bipStr.trim() !== '' && String(gdlVal).trim() !== ''
              && !isDateLike(bipStr) && !isDateLike(String(gdlVal));
            const varNum = hasNumericVariance ? numBip - numGdl : null;
            const varStr = varNum !== null
              ? `${varNum > 0 ? '+' : ''}${varNum.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
              : null;

            return (
              <div>
                <div style={{ color: 'inherit', fontWeight: 600 }}>{highlightText(bipStr, searchTerm)}</div>
                <div style={{ fontSize: 11, color: '#cf1322', marginTop: 1 }}>
                  {sourceBName}: {highlightText(String(gdlVal), searchTerm)}
                </div>
                {varStr && (
                  <div style={{ fontSize: 11, color: varNum! > 0 ? '#d46b08' : '#096dd9', marginTop: 1, fontWeight: 500 }}>
                    Δ {varStr}
                  </div>
                )}
              </div>
            );
          }

          return <span>{highlightText(bipStr, searchTerm)}</span>;
        },
      };
    }),
  ];

  const rowClassName = (record: MicroVariance) => {
    if (record.statusReason === 'Data Mismatch' || record.statusReason === 'Amount Mismatch') {
      return 'recon-row-mismatch';
    }
    if (record.statusReason === 'Missing in GDL' || record.statusReason === 'Missing in Source B') {
      return 'recon-row-missing-gdl';
    }
    if (record.statusReason === 'Missing in BIP' || record.statusReason === 'Missing in Source A') {
      return 'recon-row-missing-bip';
    }
    return '';
  };

  // Memoize dataSource to avoid remapping on every parent re-render.
  // Key is stable index — safe since records order only changes when filters change
  // (which resets currentPage via the useEffect above).
  const dataSource = useMemo(
    () => records.map((r, i) => ({ ...r, key: i })),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [records]
  );

  return (
    <>
      <style>{`
        .recon-row-mismatch td { background: #fff7e6 !important; }
        .recon-row-missing-gdl td { background: #fff1f0 !important; }
        .recon-row-missing-bip td { background: #fafafa !important; color: #8c8c8c; }
      `}</style>
      <Table
        dataSource={dataSource}
        columns={columns}
        size="small"
        virtual
        scroll={{ x: 150 + bipCols.length * 180, y: 560 }}
        locale={{
          emptyText: serverLoading ? (
            <div style={{ padding: '48px 0', textAlign: 'center' }}>
              <Spin size="default" />
              <Text type="secondary" style={{ display: 'block', marginTop: 12 }}>
                Scanning full dataset…
              </Text>
            </div>
          ) : hasActiveFilters ? (
            <div style={{ padding: '48px 0', textAlign: 'center' }}>
              <div style={{ fontSize: 16, fontWeight: 600, color: '#8c8c8c' }}>No results</div>
              <Text type="secondary" style={{ display: 'block', marginTop: 4 }}>
                No records match the current search or filter
              </Text>
            </div>
          ) : (
            <div style={{ padding: '48px 0', textAlign: 'center' }}>
              <TickMarkFilled style={{ fontSize: 40, color: '#52c41a' }} />
              <div style={{ marginTop: 12, fontSize: 16, fontWeight: 600, color: '#52c41a' }}>
                All records match
              </div>
              <Text type="secondary" style={{ display: 'block', marginTop: 4 }}>
                No variances found
              </Text>
            </div>
          ),
        }}
        pagination={{
          current: currentPage,
          pageSize,
          pageSizeOptions: [25, 50, 100, 200],
          showSizeChanger: true,
          position: ['topRight'],
          showTotal: (total, range) => `${range[0]}–${range[1]} of ${total.toLocaleString()} records`,
          onChange: (page, size) => {
            setCurrentPage(page);
            setPageSize(size);
          },
        }}
        rowClassName={rowClassName}
      />
    </>
  );
}
