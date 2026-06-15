from __future__ import annotations

from typing import Any

import pandas as pd


class AnalysisAgent:
    def __init__(self, country: str | None = None):
        self.country = country

    def calculate_quadrant_thresholds(self, vertical_metrics: pd.DataFrame) -> dict[str, Any]:
        try:
            p10_sent = round(vertical_metrics["sent_count"].quantile(0.10), 0)
            p10_opened = round(vertical_metrics["opened_count"].quantile(0.10), 0)
            median_sent = round(vertical_metrics["sent_count"].median(), 0)
            total_sent_sum = vertical_metrics["sent_count"].sum()
            total_opened_sum = vertical_metrics["opened_count"].sum()
            overall_open_rate = total_opened_sum / total_sent_sum if total_sent_sum > 0 else 0

            return {
                "p10_sent": p10_sent,
                "p10_opened": p10_opened,
                "median_sent": median_sent,
                "overall_open_rate": overall_open_rate,
            }
        except Exception:
            return {"p10_sent": 0, "p10_opened": 0, "median_sent": 0, "overall_open_rate": 0.0}

    def calculate_country_benchmarks(
        self, all_countries_data: pd.DataFrame
    ) -> dict[str, Any]:
        try:
            if all_countries_data.empty:
                return {}

            monthly_data = all_countries_data[
                all_countries_data["granularity"] == "Month"
            ].copy()
            if monthly_data.empty:
                return {}

            latest_date = monthly_data["trigger_date"].max()
            latest_month_data = monthly_data[
                (monthly_data["trigger_date"] == latest_date)
                & (monthly_data["country"] != "<Regional>")
            ].copy()
            unique_countries = latest_month_data["country"].nunique()

            rankings = self._calculate_rankings(latest_month_data)
            latest_month_data = rankings["ranked_data"]
            or_changes, stc_changes = self._calculate_ranking_changes(
                monthly_data, latest_date, latest_month_data
            )

            regional = monthly_data[
                (monthly_data["trigger_date"] == latest_date)
                & (monthly_data["country"] == "<Regional>")
            ]
            regional_avg_or = float(regional["openrate"].mean() if not regional.empty else 0)
            regional_avg_stc = float(regional["stc"].mean() if not regional.empty else 0)

            if not self.country:
                return {}
            your_data = latest_month_data[
                latest_month_data["country"] == self.country
            ]
            if your_data.empty:
                return {}

            your_row = your_data.iloc[0]
            your_rank = int(your_row["rank"])
            your_or = float(your_row["openrate"])
            your_stc = float(your_row["stc"])

            leader_row = latest_month_data.iloc[0]
            leader_country = leader_row["country"]
            leader_or = float(leader_row["openrate"])
            leader_stc = float(leader_row["stc"])

            gaps = {
                "to_leader_open_rate": your_or - leader_or,
                "to_avg_open_rate": your_or - regional_avg_or,
                "to_leader_stc": your_stc - leader_stc,
                "to_avg_stc": your_stc - regional_avg_stc,
            }

            leaderboard = self._build_leaderboard(
                latest_month_data, or_changes, stc_changes
            )

            return {
                "your_country": self.country,
                "your_rank": your_rank,
                "total_countries": unique_countries,
                "your_metrics": {
                    "open_rate": your_or,
                    "stc": your_stc,
                    "open_rate_growth": float(your_row.get("openrate_growth", 0)),
                    "stc_growth": float(your_row.get("stc_growth", 0)),
                },
                "leader": {
                    "country": leader_country,
                    "open_rate": leader_or,
                    "stc": leader_stc,
                },
                "regional_avg": {
                    "open_rate": regional_avg_or,
                    "stc": regional_avg_stc,
                },
                "gaps": gaps,
                "leaderboard": leaderboard,
                "latest_date": str(latest_date),
                "all_countries": [
                    {"country": r["country"], "open_rate": r["openrate"], "stc": r["stc"]}
                    for _, r in latest_month_data.iterrows()
                ],
            }
        except Exception:
            return {}

    def _calculate_rankings(self, data: pd.DataFrame) -> dict[str, Any]:
        ranked = data.copy()
        ranked = ranked.sort_values("openrate", ascending=False).reset_index(drop=True)
        ranked["rank"] = range(1, len(ranked) + 1)
        ranked["or_rank"] = range(1, len(ranked) + 1)
        stc_sorted = ranked.sort_values("stc", ascending=False).reset_index(drop=True)
        stc_ranks = {row["country"]: idx + 1 for idx, row in stc_sorted.iterrows()}
        ranked["stc_rank"] = ranked["country"].map(stc_ranks)
        return {"ranked_data": ranked}

    def _calculate_ranking_changes(
        self,
        monthly_data: pd.DataFrame,
        latest_date: pd.Timestamp,
        latest_month_data: pd.DataFrame,
    ) -> tuple[dict[str, int], dict[str, int]]:
        or_changes = {}
        stc_changes = {}
        all_dates = sorted(monthly_data["trigger_date"].unique(), reverse=True)
        if len(all_dates) > 1:
            prev_date = all_dates[1]
            prev_data = monthly_data[
                (monthly_data["trigger_date"] == prev_date)
                & (monthly_data["country"] != "<Regional>")
            ].copy()
            if not prev_data.empty:
                prev_or = prev_data.sort_values("openrate", ascending=False)
                prev_or_ranks = {
                    row["country"]: idx + 1 for idx, row in prev_or.reset_index(drop=True).iterrows()
                }
                prev_stc = prev_data.sort_values("stc", ascending=False)
                prev_stc_ranks = {
                    row["country"]: idx + 1 for idx, row in prev_stc.reset_index(drop=True).iterrows()
                }
                for country in latest_month_data["country"]:
                    cur_or = latest_month_data[latest_month_data["country"] == country]["or_rank"].values[0]
                    prev_or_r = prev_or_ranks.get(country)
                    or_changes[country] = cur_or - prev_or_r if prev_or_r else 0
                    cur_stc = latest_month_data[latest_month_data["country"] == country]["stc_rank"].values[0]
                    prev_stc_r = prev_stc_ranks.get(country)
                    stc_changes[country] = cur_stc - prev_stc_r if prev_stc_r else 0
        return or_changes, stc_changes

    def _build_leaderboard(
        self,
        latest_month_data: pd.DataFrame,
        or_changes: dict[str, int],
        stc_changes: dict[str, int],
    ) -> list[dict[str, Any]]:
        out = []
        for _, row in latest_month_data.iterrows():
            out.append({
                "rank": int(row["rank"]),
                "country": row["country"],
                "open_rate": float(row["openrate"]),
                "stc": float(row["stc"]),
                "open_rate_growth": float(row.get("openrate_growth", 0)),
                "stc_growth": float(row.get("stc_growth", 0)),
                "total_sent": float(row.get("total_sent", 0)),
                "or_rank_change": or_changes.get(row["country"], 0),
                "stc_rank_change": stc_changes.get(row["country"], 0),
                "is_you": row["country"] == self.country,
            })
        return out
