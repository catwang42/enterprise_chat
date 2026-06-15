import { ReconConfig } from '../types';

/**
 * Preset configurations for common reconciliation scenarios.
 * Users can select these as starting points and customize as needed.
 */
export const PRESET_CONFIGS: Record<string, Partial<ReconConfig>> = {
  report_21_gl: {
    reportName: 'GL Transaction Details Report',
    sourceA: {
      name: 'Source A',
      joinKeys: ['JE_HEADER_ID', 'JE_LINE_NUM'],
      amountCol: 'ACCOUNTED_DR',
      summaryCol: 'LEDGER_NAME',
    },
    sourceB: {
      name: 'Source B',
      joinKeys: ['Journal Header ID', 'Journal Line Number'],
      amountCol: 'Accounted Debit',
      summaryCol: 'Ledger Name',
    },
    tolerance: 0.01,
    standardizeKeys: true,
    standardizeDates: true,
  },
  supplier_master_2025: {
    reportName: 'Supplier Master Data 2025',
    sourceA: {
      name: 'Source A',
      joinKeys: ['VENDOR_ID'],
      amountCol: 'SUPPLIER_COUNT', // Placeholder if no amount
      summaryCol: 'VENDOR_TYPE_LOOKUP_CODE',
    },
    sourceB: {
      name: 'Source B',
      joinKeys: ['Supplier ID'],
      amountCol: 'Supplier Count',
      summaryCol: 'Supplier Type',
    },
    tolerance: 0,
    standardizeKeys: true,
  },
  report_32_p2p: {
    reportName: 'P2P Detailed Report V2',
    sourceA: {
      name: 'Source A',
      joinKeys: ['PO_HEADER_ID', 'LINE_NUM', 'DISTRIBUTION_NUM'],
      amountCol: 'AMOUNT_ORDERED',
      summaryCol: 'PRC_BU_NAME',
    },
    sourceB: {
      name: 'Source B',
      joinKeys: ['PO Header ID', 'Line Number', 'Distribution Number'],
      amountCol: 'Amount Ordered',
      summaryCol: 'Procurement Business Unit',
    },
    tolerance: 0.01,
    standardizeKeys: true,
  },
  grab_2023_enhanced_cmd: {
    reportName: 'Enhanced Customer Master Data',
    sourceA: {
      name: 'Source A',
      joinKeys: ['CUST_ACCOUNT_ID'],
      amountCol: 'CUSTOMER_COUNT',
      summaryCol: 'ACCOUNT_CLASS',
    },
    sourceB: {
      name: 'Source B',
      joinKeys: ['Customer Account ID'],
      amountCol: 'Customer Count',
      summaryCol: 'Account Class',
    },
    tolerance: 0,
    standardizeKeys: true,
  },
  grab_ar_aging: {
    reportName: 'AR Aging Report',
    sourceA: {
      name: 'Source A',
      joinKeys: ['CUSTOMER_ID', 'TRX_NUMBER'],
      amountCol: 'AMOUNT_DUE_REMAINING',
      summaryCol: 'ORG_ID',
    },
    sourceB: {
      name: 'Source B',
      joinKeys: ['Customer ID', 'Transaction Number'],
      amountCol: 'Amount Due Remaining',
      summaryCol: 'Organization ID',
    },
    tolerance: 0.01,
    standardizeKeys: true,
  },
  grab_cmd_credit_collections: {
    reportName: 'Credit Collections Report',
    sourceA: {
      name: 'Source A',
      joinKeys: ['CUST_ACCOUNT_ID'],
      amountCol: 'CREDIT_LIMIT',
      summaryCol: 'COLLECTOR_NAME',
    },
    sourceB: {
      name: 'Source B',
      joinKeys: ['Customer Account ID'],
      amountCol: 'Credit Limit',
      summaryCol: 'Collector Name',
    },
    tolerance: 0.01,
    standardizeKeys: true,
  },
  report_35_pl_expense: {
    reportName: 'P&L Expense Report',
    sourceA: {
      name: 'Source A',
      joinKeys: ['CODE_COMBINATION_ID', 'PERIOD_NAME'],
      amountCol: 'PERIOD_NET_DR',
      summaryCol: 'ACCOUNT_TYPE',
    },
    sourceB: {
      name: 'Source B',
      joinKeys: ['Code Combination ID', 'Period Name'],
      amountCol: 'Period Net Debit',
      summaryCol: 'Account Type',
    },
    tolerance: 0.01,
    standardizeKeys: true,
  },
  receivable_extraction: {
    reportName: 'Receivable Extraction Report',
    sourceA: {
      name: 'Source A',
      joinKeys: ['CUSTOMER_TRX_ID', 'LINE_NUMBER'],
      amountCol: 'EXTENDED_AMOUNT',
      summaryCol: 'SET_OF_BOOKS_ID',
    },
    sourceB: {
      name: 'Source B',
      joinKeys: ['Transaction ID', 'Line Number'],
      amountCol: 'Extended Amount',
      summaryCol: 'Ledger ID',
    },
    tolerance: 0.01,
    standardizeKeys: true,
  },
  okr_ap_process_accuracy: {
    reportName: 'AP Process Accuracy OKR',
    sourceA: {
      name: 'Source A',
      joinKeys: ['INVOICE_ID'],
      amountCol: 'ACCURACY_RATE',
      summaryCol: 'OPERATING_UNIT',
    },
    sourceB: {
      name: 'Source B',
      joinKeys: ['Invoice ID'],
      amountCol: 'Accuracy Rate',
      summaryCol: 'Operating Unit',
    },
    tolerance: 0.001,
    standardizeKeys: true,
  },
  ap_payment_list_v2: {
    reportName: 'AP Payment List V2',
    sourceA: {
      name: 'Source A',
      joinKeys: ['CHECK_ID', 'INVOICE_ID'],
      amountCol: 'AMOUNT',
      summaryCol: 'VENDOR_NAME',
    },
    sourceB: {
      name: 'Source B',
      joinKeys: ['Check ID', 'Invoice ID'],
      amountCol: 'Amount',
      summaryCol: 'Supplier Name',
    },
    tolerance: 0.01,
    standardizeKeys: true,
  },
  grab_client_statement: {
    reportName: 'Client Statement Report',
    sourceA: {
      name: 'Source A',
      joinKeys: ['CUSTOMER_ID', 'TRX_NUMBER'],
      amountCol: 'AMOUNT_DUE_ORIGINAL',
      summaryCol: 'CLASS',
    },
    sourceB: {
      name: 'Source B',
      joinKeys: ['Customer ID', 'Transaction Number'],
      amountCol: 'Amount Due Original',
      summaryCol: 'Class',
    },
    tolerance: 0.01,
    standardizeKeys: true,
  },
  ar_transaction_movement: {
    reportName: 'AR Transaction Movement Report',
    sourceA: {
      name: 'Source A',
      joinKeys: ['CUSTOMER_TRX_ID'],
      amountCol: 'TRX_AMOUNT',
      summaryCol: 'TRX_DATE',
    },
    sourceB: {
      name: 'Source B',
      joinKeys: ['Transaction ID'],
      amountCol: 'Transaction Amount',
      summaryCol: 'Transaction Date',
    },
    tolerance: 0.01,
    standardizeKeys: true,
  },
  report_16_trial_balance: {
    reportName: 'Trial Balance Report',
    sourceA: {
      name: 'Source A',
      joinKeys: ['CODE_COMBINATION_ID'],
      amountCol: 'BEGIN_BALANCE_DR',
      summaryCol: 'LEDGER_ID',
    },
    sourceB: {
      name: 'Source B',
      joinKeys: ['Code Combination ID'],
      amountCol: 'Beginning Balance Debit',
      summaryCol: 'Ledger ID',
    },
    tolerance: 0.01,
    standardizeKeys: true,
  },
  report_12_exchange_rates: {
    reportName: 'Exchange Rates Report',
    sourceA: {
      name: 'Source A',
      joinKeys: ['FROM_CURRENCY', 'TO_CURRENCY', 'CONVERSION_DATE'],
      amountCol: 'CONVERSION_RATE',
      summaryCol: 'CONVERSION_TYPE',
    },
    sourceB: {
      name: 'Source B',
      joinKeys: ['From Currency', 'To Currency', 'Conversion Date'],
      amountCol: 'Conversion Rate',
      summaryCol: 'Conversion Type',
    },
    tolerance: 0.000001,
    standardizeKeys: true,
  },
  custom: {
    reportName: 'Custom Validation',
    sourceA: {
      name: 'Source A',
      joinKeys: [],
      amountCol: '',
      summaryCol: '',
    },
    sourceB: {
      name: 'Source B',
      joinKeys: [],
      amountCol: '',
      summaryCol: '',
    },
    tolerance: 0.01,
    standardizeKeys: true,
    standardizeDates: false,
  },
};

export const PRESET_OPTIONS = [
  { value: 'report_21_gl', label: 'GL Transaction Details Report' },
  { value: 'supplier_master_2025', label: 'Supplier Master Data 2025' },
  { value: 'report_32_p2p', label: 'P2P Detailed Report V2' },
  { value: 'grab_2023_enhanced_cmd', label: 'Enhanced Customer Master Data' },
  { value: 'grab_ar_aging', label: 'AR Aging Report' },
  { value: 'grab_cmd_credit_collections', label: 'Credit Collections Report' },
  { value: 'report_35_pl_expense', label: 'P&L Expense Report' },
  { value: 'receivable_extraction', label: 'Receivable Extraction Report' },
  { value: 'okr_ap_process_accuracy', label: 'AP Process Accuracy OKR' },
  { value: 'ap_payment_list_v2', label: 'AP Payment List V2' },
  { value: 'grab_client_statement', label: 'Client Statement Report' },
  { value: 'ar_transaction_movement', label: 'AR Transaction Movement Report' },
  { value: 'report_16_trial_balance', label: 'Trial Balance Report' },
  { value: 'report_12_exchange_rates', label: 'Exchange Rates Report' },
  { value: 'custom', label: 'Custom Configuration' },
];
