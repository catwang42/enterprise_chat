"""
Midas API client for Top40 Impact Scorecard.

Provides HTTP access to the Midas Maneki API using Basic Auth
with a service account token.
"""

import datetime
import logging
from typing import Any, Dict, List, Optional

import httpx
from pydantic import BaseModel

from app.core.config import app_config

logger = logging.getLogger(__name__)


class MetricDataRequest(BaseModel):
    """Request model for a Midas metric data query."""

    metric_name: str
    query_dimensions: List[str]
    from_date: str
    to_date: str
    aggregation_timezone_type: str = ""
    filters: Optional[Dict] = None
    domain: str = ""
    time_keyword: str = ""
    order: Optional[List[Dict[str, Any]]] = None
    limit: int = 0
    origin: str = "offline"
    split_numerator_denominator: bool = False
    cache: bool = False
    sql_only: bool = False


class MidasClient:
    """HTTP client for the Midas Maneki API.

    Uses Basic Auth with a base64-encoded service account token.
    """

    def __init__(self):
        self.base_url = app_config.midas_maneki_url
        self.api_prefix = app_config.midas_api_prefix or "/maneki"
        self.token = app_config.midas_api_jwt

    async def get_metric_data(self, request: MetricDataRequest) -> Dict[str, Any]:
        """Get metric data from the Midas API."""
        try:
            logger.info(f"Getting metric data for: {request.metric_name}")

            from_date = self._validate_and_adjust_date(request.from_date)
            to_date = self._validate_and_adjust_date(request.to_date)

            dialect = self._validate_origin(request.origin) if request.origin else "pinot"

            dimensions = request.query_dimensions.copy() if request.query_dimensions else []
            if request.time_keyword:
                time_dim = self._get_time_dimension(request.time_keyword)
                if time_dim:
                    dimensions.append(time_dim)

            filters_object = self._build_filters(request.filters) if request.filters else None

            body: Dict[str, Any] = {
                "from": from_date,
                "to": to_date,
                "metrics": [request.metric_name],
                "dialect": dialect,
                "split_numerator_denominator": request.split_numerator_denominator,
            }

            if dimensions:
                body["dimensions"] = dimensions
            if request.aggregation_timezone_type:
                body["aggregation_timezone_type"] = request.aggregation_timezone_type
            if filters_object:
                body["filters"] = filters_object
            if request.order:
                body["order"] = request.order
            if request.limit:
                body["limit"] = request.limit

            custom_headers = {}
            if not request.cache:
                custom_headers["cache-control"] = "no-cache"

            endpoint = "/metrics/query/sql" if request.sql_only else "/metrics/query"

            return await self._request(
                endpoint,
                method="POST",
                body=body,
                timeout_seconds=300.0,
                headers=custom_headers or None,
            )

        except Exception as e:
            logger.exception(f"Error getting metric data: {e}")
            return {"success": False, "error_message": str(e)}

    async def _request(
        self,
        endpoint: str,
        method: str = "GET",
        params: Optional[Dict[str, Any]] = None,
        body: Optional[Dict[str, Any]] = None,
        timeout_seconds: float = 60.0,
        headers: Optional[Dict[str, str]] = None,
    ) -> Any:
        """Make an authenticated HTTP request to the Midas API."""
        url = f"{self.base_url}{self.api_prefix}{endpoint}"
        auth_headers = self._get_auth_headers()
        if headers:
            auth_headers.update(headers)

        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                if method.upper() == "GET":
                    response = await client.get(url, headers=auth_headers, params=params)
                else:
                    response = await client.request(
                        method.upper(), url, headers=auth_headers, json=body
                    )

                response.raise_for_status()
                return response.json()

        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error {e.response.status_code}: {e.response.text}")
            try:
                return e.response.json()
            except Exception:
                return {"success": False, "error_message": str(e), "details": e.response.text}
        except Exception as e:
            logger.exception(f"Request failed: {e}")
            raise

    def _get_auth_headers(self) -> Dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Basic {self.token}",
            "accept": "application/json",
        }

    def _validate_and_adjust_date(self, date_str: str) -> str:
        """Ensure the date string is in ISO 8601 format (YYYY-MM-DDTHH:MM:SSZ)."""
        try:
            datetime.datetime.strptime(date_str, "%Y-%m-%dT%H:%M:%SZ")
            return date_str
        except ValueError:
            try:
                date_obj = datetime.datetime.strptime(date_str, "%Y-%m-%d")
                return date_obj.strftime("%Y-%m-%dT00:00:00Z")
            except ValueError:
                pass
        raise ValueError(
            f"Invalid date format for {date_str}. Expected ISO format (YYYY-MM-DDTHH:MM:SSZ)"
        )

    def _get_time_dimension(self, time_keyword: str) -> str:
        """Map a time keyword to the corresponding Midas dimension name."""
        mapping = {
            "second": "metric_time_1s",
            "minute": "metric_time_1m",
            "hour": "metric_time_1h",
            "day": "metric_time_1d",
            "week": "metric_time_1w",
            "month": "metric_time_1mo",
            "quarter": "metric_time_1q",
            "year": "metric_time_1y",
        }
        return mapping.get(time_keyword, "")

    def _validate_origin(self, origin: str) -> str:
        """Map origin ('online'/'offline') to the Midas dialect ('pinot'/'trino')."""
        if origin.lower() not in ["online", "offline"]:
            raise ValueError(f"Invalid origin: {origin}. Must be 'online' or 'offline'")
        return "pinot" if origin.lower() == "online" else "trino"

    def _build_filters(self, filters: Dict[str, Any]) -> Dict[str, Any]:
        """Normalise a filters dict into the Midas API's expected structure."""
        if not filters:
            return {}

        filters_object = {}

        if "where" in filters and filters["where"]:
            if isinstance(filters["where"], dict) and "expr" in filters["where"]:
                filters_object["where"] = {"expr": filters["where"]["expr"]}
            elif isinstance(filters["where"], str):
                filters_object["where"] = {"expr": filters["where"]}

        if "having" in filters and filters["having"]:
            if isinstance(filters["having"], dict) and "expr" in filters["having"]:
                filters_object["having"] = {"expr": filters["having"]["expr"]}
            elif isinstance(filters["having"], str):
                filters_object["having"] = {"expr": filters["having"]}

        return filters_object
