"""
Summarization Configuration

Contains prompt templates and configuration for conversation summarization.
Centralized location for all summarization-related settings.
"""


def get_summarization_prompt(target_token_count: int, conversation_text: str) -> str:
    """
    Generate the summarization prompt with dynamic parameters.

    Args:
        target_token_count: Target token count for the summary
        conversation_text: Formatted conversation text to summarize

    Returns:
        Complete summarization prompt
    """
    return f"""You are creating a detailed summary of a data analysis conversation. Your goal is to preserve all important information for future reference while removing conversational fluff.

**CRITICAL: Completeness is more important than brevity. Include ALL data, results, and insights.**

Create a summary with the following sections:

## 1. Analysis Requests and Intent
- List all data analysis requests made by the user
- Include the business questions or decisions these analyses aim to inform
- Note any shifts in analysis direction or new questions that emerged

## 2. Data Sources and Queries
- List ALL data sources accessed (tables, databases, APIs, MCP servers)
- For each query executed:
  - Source system (Midas, Presto, Hubble, etc.)
  - Query parameters (date ranges, filters, segments)
  - Result summary (row counts, key findings)
- Include specific table names, schema names, and identifiers

## 3. Metrics and Data Retrieved
- List ALL metrics, KPIs, and data points retrieved
- For EACH metric include:
  - Exact metric name or ID
  - Definition or what it measures
  - Key values or ranges observed
  - Any relevant properties or metadata
- If 35 metrics were retrieved, list all 35 (group by category if needed)
- Include actual data values, not just "some data was retrieved"

## 4. Insights and Analysis Results
- Key trends, patterns, or anomalies discovered
- Statistical findings (correlations, distributions, outliers)
- Comparisons made (YoY, QoQ, segment A vs B)
- Business insights or recommendations derived from the data
- Any conclusions reached about the data

## 5. Technical Issues and Resolutions
- Solutions applied (query optimization, filter adjustments, data cleaning)
- Workarounds implemented
- Any data limitations or caveats identified

## 6. Visualizations and Reports
- Charts, graphs, or tables created
- Visualization parameters (chart type, axes, groupings)
- Export formats used (CSV, PDF, dashboard links)

## 7. Context for Future Reference
- Important definitions or business logic established
- Assumptions made about the data
- Follow-up analyses planned or suggested
- Any open questions or data gaps identified

**Format Guidelines:**
- Use bullet points and sub-bullets for clarity
- Be specific: include actual names, IDs, values, dates
- Use structured lists for multiple items
- Preserve numerical precision (e.g., "3.47% QoQ decline" not "decreased slightly")
- Group related items logically (e.g., group metrics by category)

**What to REMOVE:**
- Conversational exchanges ("User asked...", "Assistant responded...")
- Greetings, acknowledgments, pleasantries
- Redundant explanations of the same information
- Message-by-message chronological flow

**Target length:** Approximately {target_token_count} tokens. If preserving complete data requires more tokens, prioritize completeness.

**Example Structure:**

## 1. Analysis Requests and Intent
- Analyze revenue metrics for Q4 2024 to inform budget planning
- Compare user engagement across SG, ID, MY markets

## 2. Data Sources and Queries
- Midas API: Queried financial_metrics_daily table (2024-10-01 to 2024-12-31)
- Presto: grab_x.user_engagement_events (filtered by country_code, last 90 days)

## 3. Metrics and Data Retrieved
Revenue Metrics (10 metrics):
- daily_gmv: Gross Merchandise Value per day, observed range 2.3M-4.1M USD
- monthly_gmv: Monthly GMV aggregation, Q4 total: 98.7M USD
- gmv_growth_rate: QoQ growth rate, current: -3.2%
- [Continue with all 10 metrics...]

User Engagement Metrics (25 metrics):
- dau_sg: Daily Active Users Singapore, avg: 450K
- dau_id: Daily Active Users Indonesia, avg: 1.2M
- [Continue with all 25 metrics...]

## 4. Insights and Analysis Results
- GMV declined 3.2% QoQ, driven by 8% drop in Singapore market
- Indonesia market grew 12% QoQ, partially offsetting SG decline
- User retention in SG dropped from 68% to 61%, correlation with competitor launch

## 5. Technical Issues and Resolutions
- Presto query timeout on initial full table scan: added date partition filter (ingestion_date >= 2024-10-01)
- Midas API rate limit hit: implemented batch requests with 2s delay

## 6. Visualizations and Reports
- Line chart: GMV trend by country (Oct-Dec 2024), exported as PNG
- Bar chart: Top 10 metrics by growth rate

## 7. Context for Future Reference
- GMV calculation excludes cancelled orders per finance team definition
- SG market anomaly requires deeper cohort analysis
- Recommended follow-up: analyze user churn reasons in SG

**Conversation to summarize:**

{conversation_text}

**Generate the structured summary above:**"""


def format_summary_message(summary_content: str) -> str:
    """
    Format the summary content as a message to be stored in conversation history.

    Args:
        summary_content: The generated summary text

    Returns:
        Formatted message with header and footer
    """
    return (
        f"**Context Summary Generated**\n\n"
        f"{summary_content}\n\n"
        f"---\n\n"
        f"*The conversation above has been summarized to manage context length. "
        f"Key information has been preserved.*"
    )


# Summarization Constants
SUMMARY_MIN_TOKENS = 500  # Minimum tokens for a summary
SUMMARY_TOKEN_BUFFER = 100  # Buffer tokens for summary message wrapper
SUMMARY_MESSAGE_TRUNCATE_LENGTH = 1000  # Max chars per message in formatted conversation
