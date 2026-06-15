/**
 * Centralized theme overrides for the Marketing AI report iframe.
 *
 * These CSS strings are injected into the iframe's <style> tag to apply
 * dark/light mode.  They mirror the design tokens defined in the backend's
 * `report/styles/dark_overrides.css` and should be kept in sync.
 *
 * When the report migrates fully to the composer pipeline (which embeds
 * dark_overrides.css automatically), these strings can be removed.
 */

export const REPORT_DARK_OVERRIDES = `
html,body{background:#64748b!important;color:#f1f5f9!important;padding-bottom:0!important;margin-bottom:0!important}
.report-content{color:#f1f5f9!important;padding-bottom:1rem!important}
.report-content .main-header,.report-content .section-header,.report-content .subsection-header{color:#f8fafc!important}
.report-content h2,.report-content h3{color:#f8fafc!important}
.report-content .metric-card,.report-content .metric-label{background:#475569!important;color:#e2e8f0!important;border-color:#64748b!important}
.report-content .metric-value{color:#86efac!important}
.metric-card-exec{background:#475569!important;border-color:#64748b!important}
.metric-trend-cb{background:rgba(30,41,59,0.9)!important;color:#e2e8f0!important}
.metric-trend-cb.positive{color:#4ade80!important}
.metric-trend-cb.negative{color:#f87171!important}
.leaderboard-card{background:#475569!important}
.gap-card:not([style*="ffd700"]){background:#475569!important;color:#fff!important}
.gap-card:not([style*="ffd700"]) div{color:#fff!important}
.scs-card.scs-start{color:#1b5e20!important}
.scs-card.scs-continue{color:#0d47a1!important}
.scs-card.scs-stop{color:#b71c1c!important}
.scs-card .scs-title{color:#1a2332!important}
.scs-card .scs-subtitle{color:#666!important}
.scs-card .scs-list li{color:#374151!important}
.exec-summary-container div[style*="margin-top: 2rem"]>h2,.exec-summary-container div[style*="margin-top:2rem"]>h2{color:#2c3e50!important}
.report-content .leaderboard-card table tbody tr,.report-content .leaderboard-card table tbody td,
table.dataTable tbody tr,table.dataTable tbody td{background:#475569!important;color:#e2e8f0!important;border-color:#64748b!important}
table.dataTable tbody tr:hover,table.dataTable tbody tr:hover td{background:#52667a!important}
.report-content thead,.report-content th{background:#334155!important;color:#f1f5f9!important;border-color:#64748b!important}
.report-content td,.report-content tbody tr{border-color:#64748b!important;color:#e2e8f0!important}
.chart-wrapper,.scatter-chart-wrapper{background:#475569!important}
.chart-wrapper h3,.scatter-chart-wrapper h3{color:#f1f5f9!important}
.report-content .section-banner,.report-content .section-banner-compact{color:white!important}
.quadrant-tldr-box,.quadrant-tldr-oneliner,.quadrant-tldr-oneliner strong{background:#475569!important;color:#e2e8f0!important}
.quadrant-subtitle,.quadrant-insights-header{color:#f1f5f9!important;border-color:#64748b!important}
.success-pattern-card,.pattern-explanation,.pattern-examples{background:#475569!important;border-color:#64748b!important;color:#e2e8f0!important}
.pattern-name{color:#86efac!important}
.pattern-examples-header,.pattern-action-header{color:#93c5fd!important}
.pattern-action{background:#334155!important;color:#e2e8f0!important}
.quadrant-card,.quadrant-continue,.quadrant-amplify,.quadrant-boost,.quadrant-deprioritise{background:#475569!important;border-color:#64748b!important;color:#e2e8f0!important}
.dataTables_length label,.dataTables_filter label{color:#e2e8f0!important}
.exec-summary-container{margin-bottom:0.5rem!important}
.exec-summary-container>div,.exec-summary-container h2{color:#f1f5f9!important}
.report-content [style*="margin-bottom:3rem"],.report-content [style*="margin-bottom: 3rem"]{margin-bottom:1rem!important}
.report-content [style*="margin-bottom:2rem"],.report-content [style*="margin-bottom: 2rem"]{margin-bottom:1rem!important}
.scs-insights-container{margin-bottom:0.5rem!important}
div[style*="background:#fef3c7"],div[style*="background: #fef3c7"],
div[style*="background-color:#fef3c7"],div[style*="background-color: #fef3c7"],
div[style*="background:#fff3cd"],div[style*="background: #fff3cd"],
div[style*="background-color:#fff3cd"],div[style*="background-color: #fff3cd"],
div[style*="background:#fffbeb"],div[style*="background: #fffbeb"],
div[style*="background:#ffd700"],div[style*="background: #ffd700"]
{color:#1a1a1a!important;background:#fbbf24!important;border-left:4px solid #d97706!important;}
div[style*="background:#fef3c7"] *,div[style*="background: #fef3c7"] *,
div[style*="background:#fff3cd"] *,div[style*="background: #fff3cd"] *,
div[style*="background:#fffbeb"] *,div[style*="background: #fffbeb"] *,
div[style*="background:#ffd700"] *,div[style*="background: #ffd700"] *,
div[style*="background-color:#fef3c7"] *,div[style*="background-color: #fef3c7"] *
{color:#1a1a1a!important;}
.note-box,.disclaimer,.ai-disclaimer,.warning-box,.note,.note-banner
{color:#1a1a1a!important;background:#fbbf24!important;border-left:4px solid #d97706!important;}
.note-box *,.disclaimer *,.ai-disclaimer *,.warning-box *,.note *,.note-banner *
{color:#1a1a1a!important;}
`;

export const REPORT_LIGHT_OVERRIDES = `
html,body{background:#fff!important;color:#333!important}
div[style*="background:#fef3c7"],div[style*="background: #fef3c7"],
div[style*="background-color:#fef3c7"],div[style*="background-color: #fef3c7"],
div[style*="background:#fff3cd"],div[style*="background: #fff3cd"],
div[style*="background-color:#fff3cd"],div[style*="background-color: #fff3cd"],
div[style*="background:#fffbeb"],div[style*="background: #fffbeb"],
div[style*="background:#ffd700"],div[style*="background: #ffd700"],
div[style*="background-color:yellow"],div[style*="background-color: yellow"]
{color:#1a1a1a!important;border-left:4px solid #d97706!important;}
div[style*="background:#fef3c7"] *,div[style*="background: #fef3c7"] *,
div[style*="background-color:#fef3c7"] *,div[style*="background-color: #fef3c7"] *,
div[style*="background:#fff3cd"] *,div[style*="background: #fff3cd"] *,
div[style*="background-color:#fff3cd"] *,div[style*="background-color: #fff3cd"] *,
div[style*="background:#fffbeb"] *,div[style*="background: #fffbeb"] *,
div[style*="background:#ffd700"] *,div[style*="background: #ffd700"] *
{color:#1a1a1a!important;}
.note-box,.disclaimer,.ai-disclaimer,.warning-box,.note,.note-banner
{color:#1a1a1a!important;border-left:4px solid #d97706!important;}
.note-box *,.disclaimer *,.ai-disclaimer *,.warning-box *,.note *,.note-banner *
{color:#1a1a1a!important;}
`;

/**
 * Shorter dark overrides for the sample/preview iframe (fewer rules needed).
 */
export const REPORT_DARK_OVERRIDES_COMPACT = `
html,body{background:#64748b!important;color:#f1f5f9!important;padding-bottom:0!important;margin-bottom:0!important}
.report-content{color:#f1f5f9!important;padding-bottom:1rem!important}
.report-content .main-header,.report-content .section-header,.report-content .subsection-header{color:#f8fafc!important}
.report-content h2,.report-content h3{color:#f8fafc!important}
.report-content .metric-card,.report-content .metric-label{background:#475569!important;color:#e2e8f0!important;border-color:#64748b!important}
.report-content .metric-value{color:#86efac!important}
.leaderboard-card{background:#475569!important}
.gap-card:not([style*="ffd700"]){background:#475569!important;color:#fff!important}
.chart-wrapper,.scatter-chart-wrapper{background:#475569!important}
.quadrant-card,.quadrant-continue,.quadrant-amplify,.quadrant-boost,.quadrant-deprioritise{background:#475569!important}
`;
