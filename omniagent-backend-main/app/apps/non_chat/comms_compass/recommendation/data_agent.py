from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from app.apps.non_chat.comms_compass.config import DataAgentConfig, ScatterPlotConfig
from app.apps.non_chat.comms_compass.recommendation.analysis_agent import AnalysisAgent

logger = logging.getLogger(__name__)


class DataAgent:
    def __init__(
        self,
        session_id: str | None,
        country: str,
        vertical: str,
        product_offering: str,
        analysis_start_date: str | None = None,
        analysis_end_date: str | None = None,
    ):
        self.session_id = session_id
        self.country = country
        self.vertical = vertical
        self.product_offering = product_offering
        self.analysis_start_date = analysis_start_date
        self.analysis_end_date = analysis_end_date

    async def execute_query(self, query: str) -> pd.DataFrame:
        from app.routes.comms_compass import execute_presto_query_for_data

        return await execute_presto_query_for_data(query, self.session_id)

    def _filter_to_last_two_months(self, df: pd.DataFrame) -> pd.DataFrame:
        if self.analysis_end_date is None or df.empty:
            return df

        end_date = pd.to_datetime(self.analysis_end_date)
        analysis_month = end_date.replace(day=1)
        prev_month = (analysis_month - pd.DateOffset(months=1)).replace(day=1)
        months_of_interest = {(analysis_month.year, analysis_month.month), (prev_month.year, prev_month.month)}

        if not pd.api.types.is_datetime64_any_dtype(df["trigger_date"]):
            df = df.copy()
            df["trigger_date"] = pd.to_datetime(df["trigger_date"])

        df_months = df["trigger_date"].dt.to_period("M")
        mask = df_months.apply(lambda x: (x.year, x.month)).isin(months_of_interest)
        return df.loc[mask].copy()

    def calculate_country_benchmarks(
        self, all_countries_data: pd.DataFrame
    ) -> dict[str, Any]:
        analysis_agent = AnalysisAgent(country=self.country)
        return analysis_agent.calculate_country_benchmarks(all_countries_data)

    async def _get_content_date_range_from_table(self) -> str:
        try:
            query = f"""
            SELECT MIN(trigger_date) as min_date, MAX(trigger_date) as max_date
            FROM commstf.l6m_template_funnel_metrics
            WHERE sent_count > 0
            AND lower(campaign_country) = lower('{self.country}')
            AND lower(campaign_vertical) = lower('{self.vertical}')
            AND is_smartcomms = 'smartcomms'
            """
            result_df = await self.execute_query(query)
            if not result_df.empty and "min_date" in result_df.columns and "max_date" in result_df.columns:
                min_date = pd.to_datetime(result_df.iloc[0]["min_date"])
                max_date = pd.to_datetime(result_df.iloc[0]["max_date"])
                if pd.notna(min_date) and pd.notna(max_date):
                    return f"{min_date.strftime('%B %Y')} to {max_date.strftime('%B %Y')}"
            return "the available period"
        except Exception:
            return "the available period"

    async def _get_content_dates_raw(self) -> tuple[str | None, str | None]:
        """Return (min_trigger_date, max_trigger_date) as ISO strings from l6m_template_funnel_metrics."""
        try:
            query = f"""
            SELECT MIN(trigger_date) as min_date, MAX(trigger_date) as max_date
            FROM commstf.l6m_template_funnel_metrics
            WHERE sent_count > 0
            AND lower(campaign_country) = lower('{self.country}')
            AND lower(campaign_vertical) = lower('{self.vertical}')
            AND is_smartcomms = 'smartcomms'
            """
            result_df = await self.execute_query(query)
            if not result_df.empty and "min_date" in result_df.columns and "max_date" in result_df.columns:
                min_date = pd.to_datetime(result_df.iloc[0]["min_date"])
                max_date = pd.to_datetime(result_df.iloc[0]["max_date"])
                if pd.notna(min_date) and pd.notna(max_date):
                    return min_date.strftime("%Y-%m-%d"), max_date.strftime("%Y-%m-%d")
            return None, None
        except Exception:
            return None, None

    async def _get_content_base_data(self) -> pd.DataFrame:
        query = f"""
        WITH base_df AS (
            SELECT * FROM commstf.l6m_template_funnel_metrics
            WHERE sent_count > 0
            AND LOWER(campaign_country) = LOWER('{self.country}')
            AND LOWER(campaign_vertical) = LOWER('{self.vertical}')
            AND is_smartcomms = 'smartcomms'
            AND LOWER(TRIM(value_proposition)) NOT IN ('others', 'none')
        ),
        segmented_data AS (
            SELECT 
                template_id, template_language, campaign_name, campaign_product_offering,
                push_title, push_message, value_proposition, primary_tone, promo_type,
                attempted_count, sent_count, opened_count,
                u.user_segment_type
            FROM base_df
            CROSS JOIN UNNEST(ARRAY[
                'All',
                IF(student_segment = 'Student', 'Student', NULL),
                IF(household_segment = 'household_with_kid', 'Household with Kids', NULL),
                IF(household_segment = 'household_without_kid', 'Household without Kids', NULL),
                IF(household_segment = 'solo_user', 'Solo User', NULL),
                IF(office_worker_segment = 'Office Worker', 'Office Worker', NULL),
                IF(traveller_segment IN ('New International Traveller', 'Existing International Traveller', 'Existing SEA Traveller'), 'Traveller', NULL)
            ]) AS u(user_segment_type)
            WHERE u.user_segment_type IS NOT NULL
        )
        SELECT 
            template_id, 
            template_language, 
            campaign_name, 
            campaign_product_offering,
            push_title, 
            push_message, 
            value_proposition, 
            primary_tone, 
            promo_type,
            user_segment_type,
            SUM(attempted_count) AS attempted_count, 
            SUM(sent_count) AS sent_count, 
            SUM(opened_count) AS opened_count,
            CAST(SUM(opened_count) AS DOUBLE) / NULLIF(CAST(SUM(sent_count) AS DOUBLE), 0) AS open_rate
        FROM segmented_data
        GROUP BY 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
        """
        return await self.execute_query(query)

    def _extract_quadrant_content(self, quadrant_analysis_df: pd.DataFrame) -> dict[str, pd.DataFrame]:
        if quadrant_analysis_df.empty:
            return {"amplify": pd.DataFrame(), "boost": pd.DataFrame(), "continue": pd.DataFrame(), "deprioritise": pd.DataFrame()}

        return {
            "amplify": quadrant_analysis_df[quadrant_analysis_df["quadrant"] == "Amplify"].reset_index(drop=True),
            "boost": quadrant_analysis_df[quadrant_analysis_df["quadrant"] == "Boost"].reset_index(drop=True),
            "continue": quadrant_analysis_df[quadrant_analysis_df["quadrant"] == "Continue"].reset_index(drop=True),
            "deprioritise": quadrant_analysis_df[quadrant_analysis_df["quadrant"] == "Deprioritise"].reset_index(drop=True),
        }

    def _process_amplify_recommendations(self, amplify_content: pd.DataFrame) -> pd.DataFrame:
        if amplify_content.empty:
            return pd.DataFrame()
        return amplify_content.sort_values(by=["open_rate"], ascending=[False]).reset_index(drop=True)

    def _process_boost_recommendations(self, boost_content: pd.DataFrame, content_base_df: pd.DataFrame) -> pd.DataFrame:
        if boost_content.empty or content_base_df.empty:
            return pd.DataFrame()

        user_segment_df = content_base_df[content_base_df["user_segment_type"] != "All"].copy()
        user_segment_df["push_title"] = user_segment_df["push_title"].str.replace(r"\s+", " ", regex=True).str.strip()
        user_segment_df["push_message"] = user_segment_df["push_message"].str.replace(r"\s+", " ", regex=True).str.strip()

        user_segment_vertical_metrics = user_segment_df.groupby(["user_segment_type", "push_title", "push_message"]).agg({
            "template_id": lambda x: ", ".join(x.astype(str).unique()),
            "campaign_name": lambda x: ", ".join(x.astype(str).unique()),
            "campaign_product_offering": lambda x: user_segment_df.loc[user_segment_df.loc[x.index, "sent_count"].idxmax(), "campaign_product_offering"],
            "value_proposition": lambda x: user_segment_df.loc[user_segment_df.loc[x.index, "sent_count"].idxmax(), "value_proposition"],
            "primary_tone": lambda x: user_segment_df.loc[user_segment_df.loc[x.index, "sent_count"].idxmax(), "primary_tone"],
            "promo_type": lambda x: user_segment_df.loc[user_segment_df.loc[x.index, "sent_count"].idxmax(), "promo_type"],
            "attempted_count": "sum",
            "sent_count": "sum",
            "opened_count": "sum",
        }).reset_index()

        user_segment_vertical_metrics["open_rate"] = (
            user_segment_vertical_metrics["opened_count"] / user_segment_vertical_metrics["sent_count"].replace(0, float("nan"))
        )
        user_segment_vertical_metrics = user_segment_vertical_metrics[user_segment_vertical_metrics["open_rate"].notna()].copy()

        boost_content_df = user_segment_vertical_metrics.merge(
            boost_content[["push_title", "push_message"]].drop_duplicates(), on=["push_title", "push_message"], how="inner"
        )
        boost_content_df["quadrant"] = "Boost"
        boost_content_df = boost_content_df.groupby(
            by=["quadrant", "user_segment_type", "value_proposition", "primary_tone", "promo_type"]
        ).agg({"sent_count": "sum", "opened_count": "sum"}).reset_index()
        boost_content_df["open_rate"] = boost_content_df["opened_count"] / boost_content_df["sent_count"]

        return boost_content_df.sort_values(by=["user_segment_type", "open_rate"], ascending=[True, False]).reset_index(drop=True)

    def _process_continue_recommendations(self, continue_content: pd.DataFrame) -> pd.DataFrame:
        if continue_content.empty:
            return pd.DataFrame()
        continue_content_df = continue_content.groupby(
            by=["quadrant", "value_proposition", "primary_tone", "promo_type"]
        ).agg({"sent_count": "sum", "opened_count": "sum"}).reset_index()
        continue_content_df["open_rate"] = continue_content_df["opened_count"] / continue_content_df["sent_count"]
        continue_content_df.sort_values(by="open_rate", ascending=False, inplace=True)
        return continue_content_df.reset_index(drop=True)

    def _process_deprioritise_recommendations(self, deprioritise_content: pd.DataFrame) -> pd.DataFrame:
        if deprioritise_content.empty:
            return pd.DataFrame()
        return deprioritise_content.sort_values(by=["open_rate"], ascending=[True]).reset_index(drop=True)

    def _get_recommended_labels(
        self, quadrant_analysis_df: pd.DataFrame, content_base_df: pd.DataFrame
    ) -> tuple:
        quadrant_content = self._extract_quadrant_content(quadrant_analysis_df)
        amplify_recommendations = self._process_amplify_recommendations(quadrant_content["amplify"])
        boost_recommendations = self._process_boost_recommendations(quadrant_content["boost"], content_base_df)
        continue_recommendations = self._process_continue_recommendations(quadrant_content["continue"])
        deprioritise_recommendations = self._process_deprioritise_recommendations(quadrant_content["deprioritise"])

        return (
            quadrant_content["amplify"], quadrant_content["boost"], quadrant_content["continue"], quadrant_content["deprioritise"],
            amplify_recommendations, boost_recommendations, continue_recommendations, deprioritise_recommendations,
        )

    def _get_quadrant_analysis(self, content_base_df: pd.DataFrame) -> pd.DataFrame:
        all_segment_df = content_base_df[content_base_df["user_segment_type"] == "All"].copy()
        all_segment_df["push_title"] = all_segment_df["push_title"].str.replace(r"\s+", " ", regex=True).str.strip()
        all_segment_df["push_message"] = all_segment_df["push_message"].str.replace(r"\s+", " ", regex=True).str.strip()

        vertical_metrics = all_segment_df.groupby(["push_title", "push_message"]).agg({
            "template_id": lambda x: ", ".join(x.astype(str).unique()),
            "campaign_name": lambda x: ", ".join(x.astype(str).unique()),
            "campaign_product_offering": lambda x: all_segment_df.loc[all_segment_df.loc[x.index, "sent_count"].idxmax(), "campaign_product_offering"],
            "value_proposition": lambda x: all_segment_df.loc[all_segment_df.loc[x.index, "sent_count"].idxmax(), "value_proposition"],
            "primary_tone": lambda x: all_segment_df.loc[all_segment_df.loc[x.index, "sent_count"].idxmax(), "primary_tone"],
            "promo_type": lambda x: all_segment_df.loc[all_segment_df.loc[x.index, "sent_count"].idxmax(), "promo_type"],
            "attempted_count": "sum",
            "sent_count": "sum",
            "opened_count": "sum",
        }).reset_index()

        vertical_metrics["open_rate"] = vertical_metrics["opened_count"] / vertical_metrics["sent_count"].replace(0, float("nan"))
        vertical_metrics = vertical_metrics[vertical_metrics["open_rate"].notna()].copy()

        # Step 1: Calculate initial percentiles to determine minimum cutoff thresholds
        analysis_agent = AnalysisAgent()
        initial_thresholds = analysis_agent.calculate_quadrant_thresholds(vertical_metrics)
        p10_sent = initial_thresholds["p10_sent"]
        p10_opened = initial_thresholds.get("p10_opened", initial_thresholds["p10_sent"] * 0.01)

        # Apply scatter plot filter config
        min_sent = self._resolve_threshold(ScatterPlotConfig.MIN_SENT_VOLUME, p10_sent)
        min_opened = self._resolve_threshold(ScatterPlotConfig.MIN_OPENED_VOLUME, p10_opened)

        logger.debug(
            "⚡ [Marketing AI - Energon] scatter plot thresholds: min_sent=%s (config: %s) min_opened=%s (config: %s)",
            min_sent, ScatterPlotConfig.MIN_SENT_VOLUME, min_opened, ScatterPlotConfig.MIN_OPENED_VOLUME,
        )

        po_series = vertical_metrics["campaign_product_offering"].astype(str).str.strip().str.lower()
        po_match = po_series == str(self.product_offering).strip().lower()
        filtered_metrics = vertical_metrics[po_match].reset_index(drop=True)
        if filtered_metrics.empty and not vertical_metrics.empty:
            filtered_metrics = vertical_metrics.reset_index(drop=True)

        items_before_filter = len(filtered_metrics)

        # Step 2: Apply both sent and opened volume filters
        filtered_metrics = filtered_metrics[filtered_metrics["sent_count"] >= min_sent].reset_index(drop=True)
        filtered_metrics = filtered_metrics[filtered_metrics["opened_count"] >= min_opened].reset_index(drop=True)

        items_after_filter = len(filtered_metrics)
        excluded_pct = 100 * (items_before_filter - items_after_filter) / max(items_before_filter, 1)
        logger.debug(
            "⚡ [Marketing AI - Energon] scatter plot filtering: before=%d after=%d excluded=%.1f%%",
            items_before_filter, items_after_filter, excluded_pct,
        )

        # Step 3: Calculate quadrant thresholds on FILTERED data only
        if not filtered_metrics.empty:
            filtered_thresholds = analysis_agent.calculate_quadrant_thresholds(filtered_metrics)
            median_sent = filtered_thresholds["median_sent"]
            overall_open_rate = filtered_thresholds["overall_open_rate"]
            logger.debug(
                "⚡ [Marketing AI - Energon] quadrant thresholds: median_sent=%s open_rate=%.2f%%",
                median_sent, overall_open_rate * 100,
            )
        else:
            # Fallback if filtering removes all items
            median_sent = p10_sent
            overall_open_rate = 0.0
            logger.warning("⚡ [Marketing AI - Energon] No items after filtering; using fallback thresholds")

        filtered_metrics["min_sent_threshold"] = min_sent
        filtered_metrics["min_opened_threshold"] = min_opened
        filtered_metrics["sent_threshold"] = median_sent
        filtered_metrics["open_rate_threshold"] = overall_open_rate

        def assign_quadrant(row):
            high_sent = row["sent_count"] >= row["sent_threshold"]
            high_open_rate = row["open_rate"] >= row["open_rate_threshold"]
            if high_sent and high_open_rate:
                return "Continue"
            if not high_sent and high_open_rate:
                return "Amplify"
            if high_sent and not high_open_rate:
                return "Boost"
            return "Deprioritise"

        filtered_metrics["quadrant"] = filtered_metrics.apply(assign_quadrant, axis=1)
        return filtered_metrics

    def _resolve_threshold(self, config_value: str | float, percentile_value: float) -> float:
        """``p10`` → percentile; otherwise numeric (int/float or numeric string)."""
        if isinstance(config_value, str) and config_value.strip().lower() == "p10":
            return percentile_value
        try:
            return float(config_value)
        except (TypeError, ValueError):
            logger.warning(
                "⚡ [Marketing AI - Energon] invalid scatter plot threshold %r; using %s",
                config_value,
                percentile_value,
            )
            return percentile_value

    async def get_content_insights_data(self) -> dict[str, Any]:
        empty_result = {
            "quadrant_analysis_df": pd.DataFrame(),
            "content_base_df": pd.DataFrame(),
            "content_date_range": "the available period",
            "content_min_date": None,
            "content_max_date": None,
            "a_content": pd.DataFrame(), "b_content": pd.DataFrame(),
            "c_content": pd.DataFrame(), "d_content": pd.DataFrame(),
            "a_rec_df": pd.DataFrame(), "b_rec_df": pd.DataFrame(),
            "c_rec_df": pd.DataFrame(), "d_rec_df": pd.DataFrame(),
        }
        try:
            content_base_df = await self._get_content_base_data()
            if content_base_df.empty:
                return empty_result

            quadrant_analysis_df = self._get_quadrant_analysis(content_base_df)
            a_content, b_content, c_content, d_content, a_rec_df, b_rec_df, c_rec_df, d_rec_df = self._get_recommended_labels(
                quadrant_analysis_df, content_base_df
            )
            content_date_range = await self._get_content_date_range_from_table()
            content_min_date, content_max_date = await self._get_content_dates_raw()

            return {
                "quadrant_analysis_df": quadrant_analysis_df,
                "content_base_df": content_base_df,
                "content_date_range": content_date_range,
                "content_min_date": content_min_date,
                "content_max_date": content_max_date,
                "a_content": a_content, "b_content": b_content, "c_content": c_content, "d_content": d_content,
                "a_rec_df": a_rec_df, "b_rec_df": b_rec_df, "c_rec_df": c_rec_df, "d_rec_df": d_rec_df,
            }
        except Exception as e:
            from fastapi import HTTPException

            if isinstance(e, (HTTPException, ValueError)):
                raise
            logger.exception("⚡ [Marketing AI - Energon] Error in get_content_insights_data: %s", e)
            try:
                content_date_range = await self._get_content_date_range_from_table()
            except Exception:
                content_date_range = "the available period"
            return {**empty_result, "content_date_range": content_date_range}
