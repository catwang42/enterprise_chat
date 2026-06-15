"""
Plotly embed helper — extracted from ``report_writer_agent._embed_plotly_chart``.

Produces a self-contained ``<div>`` + ``<script>`` block that initialises a
Plotly chart when the page loads.
"""

from __future__ import annotations

import hashlib


def embed_plotly_chart(chart_json: str, *, height: int = 325) -> str:
    """Return an HTML snippet that renders a Plotly chart inline.

    Parameters
    ----------
    chart_json : str
        Plotly figure serialised as JSON (``fig.to_json()``).
    height : int
        Container height in pixels.
    """
    if not chart_json:
        return (
            '<div style="padding: 1rem; background: #f8f9fa; border-radius: 4px; '
            'text-align: center; color: #666;">Chart not available</div>'
        )

    chart_id = f"chart-{hashlib.md5(chart_json.encode()).hexdigest()[:8]}"

    return f"""
<div class="chart-center-wrapper">
<div id="{chart_id}" style="width: 100%; height: {height}px; min-height: {height}px;"></div>
</div>
<script type="application/json" data-chart="{chart_id}">
{chart_json}
</script>
<script>
(function() {{
    function renderChart() {{
        try {{
            if (typeof Plotly === 'undefined') {{
                setTimeout(renderChart, 100);
                return;
            }}
            var el = document.querySelector('script[data-chart="{chart_id}"]');
            if (!el) return;
            var d = JSON.parse(el.textContent);
            var container = document.getElementById('{chart_id}');
            // Let the container control dimensions instead of hardcoded values
            d.layout = d.layout || {{}};
            d.layout.autosize = true;
            delete d.layout.width;
            d.layout.height = container.style.height ? parseInt(container.style.height) : {height};
            Plotly.newPlot('{chart_id}', d.data, d.layout, {{
                responsive: true,
                displayModeBar: 'hover',
                modeBarButtonsToRemove: ['sendDataToCloud', 'editInChartStudio'],
                toImageButtonOptions: {{filename: 'energon-chart', format: 'png', scale: 2}},
                displaylogo: false,
                scrollZoom: false
            }});
            requestAnimationFrame(function() {{ Plotly.Plots.resize('{chart_id}'); }});
        }} catch (e) {{
            console.error('Chart {chart_id}:', e);
        }}
    }}
    if (document.readyState === 'loading') {{
        document.addEventListener('DOMContentLoaded', renderChart);
    }} else {{
        renderChart();
    }}
}})();
</script>
"""
