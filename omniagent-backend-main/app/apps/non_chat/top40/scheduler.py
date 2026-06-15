"""
TopX background scheduler tasks.

Contains all periodic scheduling logic for TopX:
- Midas metrics refresh (11 AM, 6 PM, 11 PM SGT)
- Automated snapshot creation (3:00 AM SGT on snapshot days)
- Monthly data refresh / health flag clearing (2:00 AM SGT on Refresh Day)
- Deadline reminder notifications (9:00 AM SGT daily)

All loops use PostgreSQL advisory locks to ensure only one pod executes
in Kubernetes multi-replica deployments.

Entry point for server.py:
    from app.apps.non_chat.top40.scheduler import create_topx_scheduler_tasks
    _topx_tasks = create_topx_scheduler_tasks()
"""

import asyncio
import logging
from typing import List

from sqlalchemy import text

logger = logging.getLogger(__name__)


# ==================== Scheduled Midas Refresh ====================

def _is_refresh_time_sgt() -> bool:
    """
    Check if current time is a scheduled refresh time.
    Refresh times: 11:00, 18:00, 23:00 SGT (UTC+8)

    We allow a 5-minute window after each scheduled time.
    """
    import pytz
    from datetime import datetime as dt

    sgt = pytz.timezone('Asia/Singapore')
    now_sgt = dt.now(sgt)

    scheduled_hours = [11, 18, 23]

    for hour in scheduled_hours:
        # Check if within 5 minutes after scheduled time
        if now_sgt.hour == hour and now_sgt.minute < 5:
            logger.debug(f"✓ [TopX] Midas refresh triggered at {now_sgt.hour}:{now_sgt.minute:02d} SGT")
            return True

    return False


async def refresh_midas_metrics() -> dict:
    """
    Refresh all Top40 metrics that have a valid Midas URL.
    Called at scheduled times (11 AM, 6 PM, 11 PM SGT).
    """
    from app.storage.connection import SessionLocal
    from app.storage.top40_repository import Top40Repository
    from app.routes.top40 import Top40Service, MidasMetricRequest, compute_cycle_periods
    from app.apps.non_chat.top40.service import parse_midas_dimensions
    from app.apps.non_chat.top40 import compute_last_complete_period, format_metric_value
    from datetime import datetime as dt

    logger.info("[TopX] Starting scheduled Midas metrics refresh...")

    result = {
        "refreshed": 0,
        "errors": 0,
        "error_message": None
    }

    try:
        # Get a database session
        session = SessionLocal()

        try:
            repo = Top40Repository(session)

            # Get all metrics with Midas URLs
            metrics = repo.get_metrics_with_midas_url()
            logger.info(f"[TopX] Found {len(metrics)} metrics with Midas URLs to refresh")

            if not metrics:
                return result

            # Group by Midas URL to avoid duplicate API calls
            url_to_metrics = {}
            for metric in metrics:
                url = metric.midas_metric_url
                if url not in url_to_metrics:
                    url_to_metrics[url] = []
                url_to_metrics[url].append(metric)

            # Get active reporting cycle to compute periods
            cycle = repo.get_active_reporting_cycle()
            if not cycle:
                logger.warning("[TopX] No active reporting cycle found - skipping scheduled Midas refresh")
                result["error_message"] = "No active reporting cycle"
                return result

            # Query monthly_refresh_day configuration with default fallback
            from app.storage.models import DataCycleConfig
            config = repo.session.query(DataCycleConfig).filter(DataCycleConfig.id == 1).first()
            monthly_refresh_day = config.monthly_refresh_day if config else 6

            # Compute lastCompletePeriod respecting monthly_refresh_day
            # Before refresh day: show 2 months back, On/after: show 1 month back
            from datetime import datetime
            today = datetime.now()
            last_complete = compute_last_complete_period(today, monthly_refresh_day)

            # Fetch data up to lastCompletePeriod (respects refresh day boundary)
            periods = compute_cycle_periods(cycle.start_month, last_complete)
            logger.info(f"[TopX] Refreshing for cycle '{cycle.name}' with periods up to {last_complete}: {periods} (refresh_day={monthly_refresh_day}, today={today.day})")

            # Prepare batch request with dimension support (Phase 3: support dual URLs)
            batch_requests = []
            request_metadata = {}  # Maps batch request index to {metric_id, url_type}

            for url, metrics_list in url_to_metrics.items():
                first_m = metrics_list[0]

                # Check if metric supports dual URLs
                if getattr(first_m, "allow_multiple_midas_urls", False) and getattr(first_m, "midas_secondary_url", None):
                    # Phase 3: Dual-URL case - fetch from both primary and secondary
                    per_url_config = getattr(first_m, "midas_dimensions_per_url", None) or {}

                    for metric in metrics_list:
                        # PRIMARY URL
                        primary_config = per_url_config.get("primary", {})
                        if isinstance(primary_config, dict):
                            primary_dims_list = primary_config.get("dimensions", [])
                            primary_filters = primary_config.get("dimensionFilters", {})
                        else:
                            primary_dims_list = []
                            primary_filters = {}

                        path_b_dims_p, path_b_filters_p, path_a_items_p, path_a_kv_p = parse_midas_dimensions(
                            {"dimensions": primary_dims_list, "dimensionFilters": primary_filters} if primary_dims_list else None
                        )

                        request_idx_primary = len(batch_requests)
                        batch_requests.append(
                            MidasMetricRequest(
                                metricUrl=metric.midas_metric_url,
                                periods=periods,
                                dimensions=path_b_dims_p,
                                filters=path_b_filters_p,
                                path_a_items=path_a_items_p,
                                path_a_filters=path_a_kv_p,
                                path_a_unit_type=getattr(metric, "unit_type", None),
                            )
                        )
                        request_metadata[request_idx_primary] = {
                            "metric_id": metric.id,
                            "url_type": "primary",
                            "metric": metric,
                        }

                        # SECONDARY URL
                        secondary_config = per_url_config.get("secondary", {})
                        if isinstance(secondary_config, dict):
                            secondary_dims_list = secondary_config.get("dimensions", [])
                            secondary_filters = secondary_config.get("dimensionFilters", {})
                        else:
                            secondary_dims_list = []
                            secondary_filters = {}

                        path_b_dims_s, path_b_filters_s, path_a_items_s, path_a_kv_s = parse_midas_dimensions(
                            {"dimensions": secondary_dims_list, "dimensionFilters": secondary_filters} if secondary_dims_list else None
                        )

                        request_idx_secondary = len(batch_requests)
                        batch_requests.append(
                            MidasMetricRequest(
                                metricUrl=metric.midas_secondary_url,
                                periods=periods,
                                dimensions=path_b_dims_s,
                                filters=path_b_filters_s,
                                path_a_items=path_a_items_s,
                                path_a_filters=path_a_kv_s,
                                path_a_unit_type=getattr(metric, "unit_type", None),
                            )
                        )
                        request_metadata[request_idx_secondary] = {
                            "metric_id": metric.id,
                            "url_type": "secondary",
                            "metric": metric,
                        }
                else:
                    # Single-URL case: use old logic (backward compatible)
                    first_m = metrics_list[0]
                    raw_dims = getattr(first_m, "midas_dimensions", None)
                    path_b_dims, path_b_filters, path_a_items, path_a_kv = parse_midas_dimensions(raw_dims)

                    request_idx = len(batch_requests)
                    batch_requests.append(
                        MidasMetricRequest(
                            metricUrl=url,
                            periods=periods,
                            dimensions=path_b_dims,
                            filters=path_b_filters,
                            path_a_items=path_a_items,
                            path_a_filters=path_a_kv,
                            path_a_unit_type=getattr(first_m, "unit_type", None),
                        )
                    )
                    request_metadata[request_idx] = {
                        "metric_id": first_m.id,
                        "url_type": "single",
                        "metric": first_m,
                    }

            # Fetch from Midas (no session_id for scheduled refresh)
            fetch_result = await Top40Service.fetch_metrics_batch(batch_requests, None)

            data = fetch_result.get("data", {})
            errors = fetch_result.get("errors", {})

            # Build reverse mapping: URL -> request_idx
            url_to_request_idx = {}
            for req_idx, req in enumerate(batch_requests):
                url_to_request_idx[req.metricUrl] = req_idx

            # Track dual-URL results: {metric_id: {period: {primary: data, secondary: data}}}
            dual_url_results = {}
            single_url_data = {}  # url -> period_data for single-URL metrics

            # Prepare legacy updates and new success_metrics rows
            legacy_updates = []
            success_metric_rows = []

            # First pass: Separate dual-URL results from single-URL results
            for url, period_data in data.items():
                if not isinstance(period_data, dict):
                    continue

                # Find the request index for this URL
                req_idx = url_to_request_idx.get(url)
                if req_idx is None:
                    continue

                # Check if this is a dual-URL metric result
                if req_idx in request_metadata:
                    metadata = request_metadata[req_idx]
                    url_type = metadata["url_type"]

                    # Only process dual-URL metrics (not single-URL)
                    if url_type in ("primary", "secondary"):
                        metric_id = metadata["metric_id"]

                        # Initialize dual-URL tracking for this metric
                        if metric_id not in dual_url_results:
                            dual_url_results[metric_id] = {"metric": metadata["metric"], "periods": {}}

                        # Store period data by URL type
                        for period, pd in period_data.items():
                            if period not in dual_url_results[metric_id]["periods"]:
                                dual_url_results[metric_id]["periods"][period] = {}
                            dual_url_results[metric_id]["periods"][period][url_type] = pd
                        continue  # Skip single-URL processing for this result

                # Single-URL metric - process normally
                single_url_data[url] = period_data

            # Determine baseline key
            baseline_key = cycle.baseline_month

            # Process single-URL metrics (original working code)
            for url, period_data in single_url_data.items():
                baseline_val = None
                actuals_val = None

                if baseline_key and baseline_key in period_data:
                    bl = period_data[baseline_key]
                    baseline_val = bl.get("value") or (str(bl["rawValue"]) if bl.get("rawValue") is not None else None)

                if last_complete and last_complete in period_data:
                    lc = period_data[last_complete]
                    actuals_val = (
                        lc.get("actualFormatted")
                        or lc.get("value")
                        or (str(lc["rawValue"]) if lc.get("rawValue") is not None else None)
                    )

                for metric in url_to_metrics.get(url, []):
                    legacy_updates.append({"id": metric.id, "baseline": baseline_val, "actuals_jan26": actuals_val})

                    # Write each fetched period into top40_success_metrics
                    for period, pd in period_data.items():
                        actual_fmt_override = pd.get("actualFormatted")
                        raw_value = pd.get("rawValue")
                        dim_actuals = pd.get("dimensionActuals")

                        # Path A → formatted text
                        if actual_fmt_override is not None:
                            success_metric_rows.append({
                                "initiative_id": metric.initiative_id,
                                "metric_id": metric.id,
                                "reporting_cycle_id": cycle.id,
                                "period": period,
                                "actual_value": float(raw_value) if raw_value is not None else None,
                                "actual_formatted": actual_fmt_override,
                                "dimension_actuals": dim_actuals,
                                "source": "midas",
                            })
                        elif raw_value is not None:
                            try:
                                raw_value = float(raw_value)
                            except (TypeError, ValueError):
                                continue
                            unit_type = getattr(metric, "unit_type", None)
                            success_metric_rows.append({
                                "initiative_id": metric.initiative_id,
                                "metric_id": metric.id,
                                "reporting_cycle_id": cycle.id,
                                "period": period,
                                "actual_value": raw_value,
                                "actual_formatted": format_metric_value(raw_value, unit_type),
                                "source": "midas",
                            })

            # Process dual-URL metrics
            for metric_id, result_data in dual_url_results.items():
                metric = result_data["metric"]
                periods_data = result_data["periods"]

                baseline_val = None
                actuals_val = None

                # Extract baseline and actuals from PRIMARY source for legacy updates
                if baseline_key and baseline_key in periods_data:
                    primary_baseline = periods_data[baseline_key].get("primary", {})
                    baseline_val = primary_baseline.get("value") or (str(primary_baseline["rawValue"]) if primary_baseline.get("rawValue") is not None else None)

                if last_complete and last_complete in periods_data:
                    primary_actuals = periods_data[last_complete].get("primary", {})
                    actuals_val = (
                        primary_actuals.get("actualFormatted")
                        or primary_actuals.get("value")
                        or (str(primary_actuals["rawValue"]) if primary_actuals.get("rawValue") is not None else None)
                    )

                legacy_updates.append({"id": metric.id, "baseline": baseline_val, "actuals_jan26": actuals_val})

                # Write each period with dual-URL dimension actuals
                for period, url_data in periods_data.items():
                    primary_data = url_data.get("primary", {})
                    secondary_data = url_data.get("secondary", {})

                    # Use primary for main actual_value/formatted
                    actual_fmt_override = primary_data.get("actualFormatted")
                    raw_value = primary_data.get("rawValue")
                    dim_actuals_primary = primary_data.get("dimensionActuals")

                    # Build dimension_actuals_per_url structure
                    dimension_actuals_per_url = {
                        "primary": dim_actuals_primary,
                        "secondary": secondary_data.get("dimensionActuals"),
                    }

                    # Path A → formatted text
                    if actual_fmt_override is not None:
                        success_metric_rows.append({
                            "initiative_id": metric.initiative_id,
                            "metric_id": metric.id,
                            "reporting_cycle_id": cycle.id,
                            "period": period,
                            "actual_value": float(raw_value) if raw_value is not None else None,
                            "actual_formatted": actual_fmt_override,
                            "dimension_actuals": dim_actuals_primary,
                            "dimension_actuals_per_url": dimension_actuals_per_url,
                            "source": "midas",
                        })
                    elif raw_value is not None:
                        try:
                            raw_value = float(raw_value)
                        except (TypeError, ValueError):
                            continue
                        unit_type = getattr(metric, "unit_type", None)
                        success_metric_rows.append({
                            "initiative_id": metric.initiative_id,
                            "metric_id": metric.id,
                            "reporting_cycle_id": cycle.id,
                            "period": period,
                            "actual_value": raw_value,
                            "actual_formatted": format_metric_value(raw_value, unit_type),
                            "dimension_actuals": dim_actuals_primary,
                            "dimension_actuals_per_url": dimension_actuals_per_url,
                            "source": "midas",
                        })

            # Bulk update legacy fields and new success_metrics
            refreshed_count = repo.bulk_update_midas_live_data(legacy_updates) if legacy_updates else 0
            if success_metric_rows:
                repo.upsert_success_metrics_bulk(success_metric_rows)

            logger.info(
                f"[TopX] Scheduled Midas refresh completed: "
                f"refreshed={refreshed_count}, failed={len(errors)}, "
                f"success_metrics_stored={len(success_metric_rows)}"
            )

            if errors:
                logger.warning(f"[TopX] Failed to fetch {len(errors)} metrics:")
                for url, error in list(errors.items())[:5]:  # Log first 5 errors
                    logger.warning(f"[TopX]   - {url}: {error}")
                if len(errors) > 5:
                    logger.warning(f"[TopX]   ... and {len(errors) - 5} more errors")

            result["refreshed"] = refreshed_count
            result["errors"] = len(errors)

        finally:
            session.close()

    except Exception as e:
        logger.error(f"[TopX] Error in scheduled Midas refresh: {e}", exc_info=True)
        result["error_message"] = str(e)

    return result


async def periodic_midas_refresh_loop():
    """
    Main Midas refresh loop that checks at the START of every hour for scheduled refresh times.
    Scheduled times: 11 AM, 6 PM, 11 PM SGT (with 5-minute window: 00-04 minutes of each hour)

    Strategy:
    1. On startup, immediately check if we're in a refresh window (11:00-11:04, 18:00-18:04, or 23:00-23:04)
    2. Then sleep until the top of the next hour
    3. Repeat hourly checks

    This guarantees we never miss a refresh window regardless of when the app starts.
    Example: if app starts at 10:55, we check immediately (not in window), then check at 11:00 (catches window).

    In Kubernetes with multiple replicas, a database advisory lock ensures only ONE pod executes the refresh.
    """
    import pytz
    from datetime import datetime as dt
    from app.storage.connection import SessionLocal

    sgt = pytz.timezone('Asia/Singapore')
    last_refresh_hour = None
    lock_id = 12345  # Fixed ID for midas refresh lock

    while True:
        try:
            # Check if it's time to refresh RIGHT NOW (catches startup edge case)
            if _is_refresh_time_sgt():
                current_hour = dt.now(sgt).hour
                if last_refresh_hour != current_hour:
                    # Acquire database advisory lock (non-blocking)
                    session = SessionLocal()
                    try:
                        # PostgreSQL advisory lock - only one pod can hold it
                        # pg_try_advisory_lock returns true/false (non-blocking)
                        result = session.execute(
                            text(f"SELECT pg_try_advisory_lock({lock_id})")
                        ).scalar()

                        if result:
                            try:
                                logger.info("🔒 [TopX] Acquired lock for Midas refresh")
                                logger.info("[TopX] Scheduled Midas refresh time reached")
                                await refresh_midas_metrics()
                                last_refresh_hour = current_hour
                            finally:
                                # Release the lock
                                session.execute(
                                    text(f"SELECT pg_advisory_unlock({lock_id})")
                                )
                                session.commit()
                                logger.info("🔓 [TopX] Released lock for Midas refresh")
                        else:
                            logger.debug("🔒 [TopX] Another pod has the lock, skipping refresh this cycle")
                    finally:
                        session.close()

            # Calculate sleep duration to align with the top of the NEXT hour
            now_sgt = dt.now(sgt)
            minutes_until_next_hour = 60 - now_sgt.minute
            seconds_until_next_hour = minutes_until_next_hour * 60 - now_sgt.second

            logger.debug(f"[TopX] Next Midas refresh check in {seconds_until_next_hour} seconds")
            await asyncio.sleep(seconds_until_next_hour)

        except asyncio.CancelledError:
            logger.info("[TopX] Midas refresh task cancelled")
            break
        except Exception as e:
            logger.error(f"[TopX] Midas refresh loop error: {e}")
            # Wait 30 minutes before retry on error
            await asyncio.sleep(1800)


# ==================== Scheduled Snapshot Creation ====================

def _is_snapshot_day_sgt() -> bool:
    """
    Check if today is a scheduled snapshot day based on notification config.

    Returns True if today matches one of:
    - Day 2 (early month checkpoint)
    - Day 16 (mid-month checkpoint)
    - Day 28 (end month checkpoint)
    - Day (monthlyRefreshDay - 1) - before refresh
    - Day (deadlineDay + 1) - after deadline
    """
    import pytz
    from datetime import datetime as dt
    from calendar import monthrange
    from app.storage.connection import SessionLocal
    from app.storage.top40_repository import Top40Repository

    sgt = pytz.timezone('Asia/Singapore')
    now_sgt = dt.now(sgt)
    current_day = now_sgt.day
    current_year = now_sgt.year
    current_month = now_sgt.month

    # Fixed checkpoint days
    snapshot_days = {2, 16, 28}

    # Try to get dynamic days from notification config
    try:
        session = SessionLocal()
        try:
            repo = Top40Repository(session)
            config = repo.get_notification_config()

            if config:
                days_in_month = monthrange(current_year, current_month)[1]

                # Dynamic days
                before_refresh = config.monthly_refresh_day - 1
                after_deadline = config.deadline_day + 1

                if 1 <= before_refresh <= days_in_month:
                    snapshot_days.add(before_refresh)
                if 1 <= after_deadline <= days_in_month:
                    snapshot_days.add(after_deadline)
        finally:
            session.close()
    except Exception as e:
        logger.warning(f"[TopX] Failed to get notification config for snapshot scheduling: {e}")
        # Continue with just fixed days

    # Filter valid days for current month
    days_in_month = monthrange(current_year, current_month)[1]
    valid_days = [d for d in snapshot_days if d <= days_in_month]

    is_snapshot_day = current_day in valid_days
    if is_snapshot_day:
        logger.debug(f"✓ [TopX] Today (day {current_day}) is a snapshot day")

    return is_snapshot_day


async def create_automated_snapshot() -> dict:
    """
    Create automated snapshot for current reporting cycle.
    Called daily at 3:00 AM SGT if today is a snapshot day.
    """
    from app.storage.connection import SessionLocal
    from app.storage.top40_repository import Top40Repository
    from app.routes.top40 import format_initiative, compute_last_complete_period
    from datetime import datetime as dt, date

    logger.info("[TopX] Starting automated snapshot creation...")

    result = {
        "created": False,
        "snapshot_id": None,
        "error_message": None
    }

    try:
        session = SessionLocal()

        try:
            repo = Top40Repository(session)

            # Get active reporting cycle
            cycle = repo.get_active_reporting_cycle()
            if not cycle:
                logger.warning("[TopX] No active reporting cycle found - skipping snapshot")
                result["error_message"] = "No active reporting cycle"
                return result

            cycle_id = cycle.id
            logger.info(f"[TopX] Using active reporting cycle: {cycle_id}")

            # Dedup check: skip if an automated snapshot was already created today
            # (guards against multiple pods creating snapshots sequentially after lock release)
            import pytz as _pytz
            _sgt_tz = _pytz.timezone('Asia/Singapore')
            today_date = dt.now(_sgt_tz).date()
            existing_today = next(
                (s for s in repo.get_snapshots(cycle_id)
                 if s.snapshot_date == today_date and s.taken_by is None),
                None
            )
            if existing_today:
                logger.info(
                    f"[TopX] Automated snapshot already exists for today "
                    f"(id={existing_today.id}, type={existing_today.snapshot_type}), skipping"
                )
                result["created"] = False
                result["snapshot_id"] = existing_today.id
                return result

            # Determine snapshot type
            config = repo.get_notification_config()
            import pytz
            _sgt = pytz.timezone('Asia/Singapore')
            current_day = dt.now(_sgt).day

            if not config:
                # Fallback snapshot type determination
                if current_day == 2:
                    snapshot_type = 'early_month'
                elif current_day == 16:
                    snapshot_type = 'mid_month'
                elif current_day == 28:
                    snapshot_type = 'end_month'
                else:
                    snapshot_type = 'automated'
            else:
                before_refresh = config.monthly_refresh_day - 1
                after_deadline = config.deadline_day + 1

                if current_day == before_refresh and before_refresh not in [2, 16, 28]:
                    snapshot_type = 'before_refresh'
                elif current_day == after_deadline and after_deadline not in [2, 16, 28]:
                    snapshot_type = 'after_deadline'
                elif current_day == 2:
                    snapshot_type = 'early_month'
                elif current_day == 16:
                    snapshot_type = 'mid_month'
                elif current_day == 28:
                    snapshot_type = 'end_month'
                else:
                    snapshot_type = 'automated'

            # Build full snapshot payload
            logger.info("[TopX] Fetching initiatives and metrics data...")
            initiatives = repo.get_all_initiatives(cycle_id=cycle_id)
            initiative_ids = [i.id for i in initiatives]
            logger.info(f"[TopX] Found {len(initiatives)} initiatives")

            actuals_map = repo.get_monthly_actuals_bulk(initiative_ids, cycle_id) if initiative_ids else {}

            snapshot_data = []
            for initiative in initiatives:
                metrics = repo.get_metrics_for_initiative(initiative.id)
                snapshot_data.append(
                    format_initiative(
                        initiative,
                        metrics,
                        monthly_actuals_map=actuals_map.get(initiative.id, {}),
                    )
                )

            # Determine period for this snapshot respecting monthly_refresh_day
            if cycle:
                # Query monthly_refresh_day configuration
                from app.storage.models import DataCycleConfig
                config = repo.session.query(DataCycleConfig).filter(DataCycleConfig.id == 1).first()
                monthly_refresh_day = config.monthly_refresh_day if config else 6

                today = dt.now()
                snapshot_period = compute_last_complete_period(today, monthly_refresh_day)
            else:
                snapshot_period = None

            # Create snapshot
            logger.info(f"[TopX] Creating snapshot with type={snapshot_type}, period={snapshot_period}")
            snapshot = repo.create_snapshot(
                reporting_cycle_id=cycle_id,
                snapshot_type=snapshot_type,
                data={
                    "initiatives": snapshot_data,
                    "capturedAt": dt.utcnow().isoformat() + "Z",
                    "period": snapshot_period,
                },
                taken_by=None,  # None indicates automated/scheduled
            )

            logger.info(
                f"[TopX] Automated snapshot created successfully: "
                f"id={snapshot.id}, type={snapshot_type}, date={snapshot.snapshot_date}"
            )

            result["created"] = True
            result["snapshot_id"] = snapshot.id

        finally:
            session.close()

    except Exception as e:
        logger.error(f"[TopX] Error in automated snapshot creation: {e}", exc_info=True)
        result["error_message"] = str(e)

    return result


async def periodic_snapshot_scheduler_loop():
    """
    Daily snapshot scheduler that checks at 3:00 AM SGT if today is a snapshot day.

    Strategy:
    1. Sleep until 3:00 AM SGT
    2. Check if today is a snapshot day
    3. If yes, create snapshot (with advisory lock for multi-replica safety)
    4. Repeat daily

    Uses PostgreSQL advisory lock to ensure only ONE pod executes in Kubernetes multi-replica setups.
    """
    import pytz
    from datetime import datetime as dt, time as dt_time
    from app.storage.connection import SessionLocal

    sgt = pytz.timezone('Asia/Singapore')
    last_snapshot_date = None
    lock_id = 12346  # Unique ID for snapshot scheduler lock (different from Midas)

    while True:
        try:
            # Calculate sleep duration to 3:00 AM SGT
            now_sgt = dt.now(sgt)
            target_time = dt_time(3, 0)  # 3:00 AM

            # If we're past 3:00 AM today, target tomorrow at 3:00 AM
            if now_sgt.time() >= target_time:
                from datetime import timedelta
                target_datetime = (now_sgt + timedelta(days=1)).replace(
                    hour=3, minute=0, second=0, microsecond=0
                )
            else:
                # Target today at 3:00 AM
                target_datetime = now_sgt.replace(
                    hour=3, minute=0, second=0, microsecond=0
                )

            sleep_seconds = (target_datetime - now_sgt).total_seconds()

            logger.debug(f"[TopX] Snapshot scheduler: sleeping for {sleep_seconds:.0f}s until {target_datetime.strftime('%Y-%m-%d %H:%M:%S')} SGT")
            await asyncio.sleep(sleep_seconds)

            # Now at 3:00 AM SGT - check if today is a snapshot day
            now_sgt = dt.now(sgt)
            current_date = now_sgt.date()

            # Avoid duplicate snapshot if we already ran today
            if last_snapshot_date == current_date:
                logger.debug("[TopX] Already processed snapshot for today, skipping")
                continue

            if not _is_snapshot_day_sgt():
                logger.info(f"[TopX] Today ({current_date}) is not a snapshot day, skipping")
                last_snapshot_date = current_date
                continue

            logger.info(f"[TopX] Today ({current_date}) IS a snapshot day, proceeding with snapshot creation")

            # Acquire database advisory lock (non-blocking)
            session = SessionLocal()
            try:
                # PostgreSQL advisory lock - only one pod can hold it
                result = session.execute(
                    text(f"SELECT pg_try_advisory_lock({lock_id})")
                ).scalar()

                if result:
                    try:
                        logger.info("🔒 [TopX] Acquired lock for snapshot creation")
                        await create_automated_snapshot()
                        last_snapshot_date = current_date
                    finally:
                        # Release the lock
                        session.execute(
                            text(f"SELECT pg_advisory_unlock({lock_id})")
                        )
                        session.commit()
                        logger.info("🔓 [TopX] Released lock for snapshot creation")
                else:
                    logger.debug("🔒 [TopX] Another pod has the lock, skipping snapshot this cycle")
            finally:
                session.close()

        except asyncio.CancelledError:
            logger.info("[TopX] Snapshot scheduler task cancelled")
            break
        except Exception as e:
            logger.error(f"[TopX] Snapshot scheduler loop error: {e}", exc_info=True)
            # Wait 1 hour before retry on error
            await asyncio.sleep(3600)


# ==================== Monthly Data Refresh ====================

async def clear_impact_health_and_summary_with_safety_check() -> dict:
    """
    Clear Impact Health Flags and Summaries for launched initiatives in current reporting cycle.

    Behavior:
    - EXCLUDES "Not Launched" initiatives - they preserve health flag and summary until launch
    - Clears health flags and summaries for all other initiatives
    - Does NOT clear actuals - they are stored by period, so new period naturally has no data

    Safety: Only clears if Day-1 snapshot exists. If snapshot missing,
    blocks clearing and requires manual admin intervention.

    Returns dict with status: 'success', 'blocked', or 'error'
    """
    from app.storage.connection import SessionLocal
    from app.storage.top40_repository import Top40Repository
    from datetime import date, timedelta

    logger.info("[TopX] Starting monthly refresh: clearing Impact Health Flags and Summaries")

    result = {
        "status": "error",
        "cleared": False,
        "reason": None,
        "snapshot_id": None,
    }

    try:
        session = SessionLocal()
        try:
            repo = Top40Repository(session)

            # Get active reporting cycle
            cycle = repo.get_active_reporting_cycle()
            if not cycle:
                logger.warning("[TopX] No active reporting cycle found - skipping monthly refresh")
                result["status"] = "error"
                result["reason"] = "No active reporting cycle"
                return result

            cycle_id = cycle.id
            logger.info(f"[TopX] Using active reporting cycle: {cycle_id}")

            # Safety check: Verify Day-1 snapshot exists (use SGT to match snapshot_date storage)
            import pytz as _pytz
            _sgt = _pytz.timezone('Asia/Singapore')
            from datetime import datetime as _dt
            yesterday = (_dt.now(_sgt) - timedelta(days=1)).date()
            yesterday_day = yesterday.day
            yesterday_month = yesterday.month
            yesterday_year = yesterday.year

            logger.info(f"[TopX] Safety check: Looking for automated snapshot from day {yesterday_day} ({yesterday})")

            snapshots = repo.get_snapshots(cycle_id)
            yesterday_snapshot = next(
                (s for s in snapshots
                 if s.snapshot_date.day == yesterday_day
                 and s.snapshot_date.month == yesterday_month
                 and s.snapshot_date.year == yesterday_year
                 and s.taken_by is None),  # Only automated snapshots
                None
            )

            if not yesterday_snapshot:
                # CRITICAL: No Day-1 snapshot found - block clearing
                logger.critical(
                    f"🚨 [TopX] SAFETY CHECK FAILED: No automated snapshot found for {yesterday} (day {yesterday_day}). "
                    f"Blocking monthly refresh to prevent data loss. "
                    f"Admin must manually take snapshot before advancing period."
                )
                result["status"] = "blocked"
                result["reason"] = f"No automated snapshot found for day {yesterday_day}"
                return result

            # Safety check passed - snapshot exists
            logger.info(
                f"[TopX] ✅ Safety check passed: Found snapshot id={yesterday_snapshot.id} "
                f"for day {yesterday_day} (type={yesterday_snapshot.snapshot_type})"
            )

            # Clear Impact Health Flags and Summaries (excluding "Not Launched" initiatives)
            cleared_count = repo.reset_initiative_health_flags(cycle_id)

            logger.info(
                f"[TopX] ✅ Monthly refresh completed: Cleared Impact Health Flags and Summaries "
                f"for {cleared_count} launched initiatives (excluded 'Not Launched' initiatives). "
                f"Actuals preserved - new period naturally has no data until fetched/entered. "
                f"Backed by snapshot id={yesterday_snapshot.id}"
            )

            result["status"] = "success"
            result["cleared"] = True
            result["cleared_count"] = cleared_count
            result["snapshot_id"] = yesterday_snapshot.id

        finally:
            session.close()

    except Exception as e:
        logger.error(f"[TopX] Error in monthly refresh: {e}", exc_info=True)
        result["status"] = "error"
        result["reason"] = str(e)

    return result


async def periodic_monthly_refresh_loop():
    """
    Monthly data refresh scheduler that clears Impact Health Flags and Summaries
    on Monthly Refresh Day.

    Strategy:
    1. Sleep until 2:00 AM SGT on Refresh Day
    2. Check if Day-1 snapshot exists (safety check)
    3. If snapshot exists, clear health flags/summaries
    4. If snapshot missing, block and alert (admin manual intervention required)
    5. Repeat monthly

    Uses PostgreSQL advisory lock to ensure only ONE pod executes in Kubernetes.
    """
    import pytz
    from datetime import datetime as dt, time as dt_time, timedelta
    from app.storage.connection import SessionLocal
    from app.storage.top40_repository import Top40Repository

    sgt = pytz.timezone('Asia/Singapore')
    last_refresh_date = None
    lock_id = 12347  # Unique ID for monthly refresh lock

    while True:
        try:
            # Get current time in SGT
            now_sgt = dt.now(sgt)
            current_date = now_sgt.date()

            # Get refresh day from config
            try:
                session = SessionLocal()
                try:
                    repo = Top40Repository(session)
                    config = repo.get_notification_config()
                    refresh_day = config.monthly_refresh_day if config else 6
                finally:
                    session.close()
            except Exception as e:
                logger.warning(f"[TopX] Failed to get notification config for monthly refresh: {e}")
                refresh_day = 6  # Default fallback

            current_day = now_sgt.day

            # Check if today is Refresh Day
            is_refresh_day = (current_day == refresh_day)

            # If it's Refresh Day and we're past 2:00 AM, check if already processed
            if is_refresh_day and now_sgt.time() >= dt_time(2, 0):
                if last_refresh_date == current_date:
                    logger.debug("[TopX] Monthly refresh already processed today, waiting for next month")
                    # Sleep until next day
                    next_day = (now_sgt + timedelta(days=1)).replace(hour=2, minute=0, second=0, microsecond=0)
                    sleep_seconds = (next_day - now_sgt).total_seconds()
                    await asyncio.sleep(sleep_seconds)
                    continue

                # It's Refresh Day at 2:00 AM or later, and not yet processed
                logger.info(f"[TopX] Today (day {current_day}) is Monthly Refresh Day, proceeding with data clearing")

                # Acquire database advisory lock
                session = SessionLocal()
                try:
                    result = session.execute(
                        text(f"SELECT pg_try_advisory_lock({lock_id})")
                    ).scalar()

                    if result:
                        try:
                            logger.info("🔒 [TopX] Acquired lock for monthly refresh")
                            refresh_result = await clear_impact_health_and_summary_with_safety_check()

                            if refresh_result["status"] == "success":
                                logger.info("[TopX] ✅ Monthly refresh completed successfully")
                                last_refresh_date = current_date
                            elif refresh_result["status"] == "blocked":
                                logger.critical(
                                    f"🚨 [TopX] Monthly refresh BLOCKED: {refresh_result['reason']}. "
                                    f"Manual admin intervention required."
                                )
                                # Don't update last_refresh_date - retry tomorrow
                            else:
                                logger.error(f"[TopX] ❌ Monthly refresh failed: {refresh_result.get('reason', 'Unknown error')}")

                        finally:
                            session.execute(text(f"SELECT pg_advisory_unlock({lock_id})"))
                            session.commit()
                            logger.info("🔓 [TopX] Released lock for monthly refresh")
                    else:
                        logger.debug("🔒 [TopX] Another pod has the lock, skipping monthly refresh this cycle")
                finally:
                    session.close()

                # Sleep until next day
                next_day = (now_sgt + timedelta(days=1)).replace(hour=2, minute=0, second=0, microsecond=0)
                sleep_seconds = (next_day - now_sgt).total_seconds()
                logger.debug(f"[TopX] Monthly refresh check complete, sleeping until {next_day.strftime('%Y-%m-%d %H:%M:%S')} SGT")
                await asyncio.sleep(sleep_seconds)

            else:
                # Not Refresh Day, sleep until 2:00 AM SGT
                if now_sgt.time() >= dt_time(2, 0):
                    # Past 2 AM today, target tomorrow
                    target_datetime = (now_sgt + timedelta(days=1)).replace(hour=2, minute=0, second=0, microsecond=0)
                else:
                    # Before 2 AM today, target today
                    target_datetime = now_sgt.replace(hour=2, minute=0, second=0, microsecond=0)

                sleep_seconds = (target_datetime - now_sgt).total_seconds()
                logger.debug(f"[TopX] Monthly refresh: sleeping until {target_datetime.strftime('%Y-%m-%d %H:%M:%S')} SGT")
                await asyncio.sleep(sleep_seconds)

        except asyncio.CancelledError:
            logger.info("[TopX] Monthly refresh task cancelled")
            break
        except Exception as e:
            logger.error(f"[TopX] Monthly refresh loop error: {e}", exc_info=True)
            # Wait 1 hour before retry on error
            await asyncio.sleep(3600)


# ==================== Deadline Reminder ====================

async def periodic_topx_reminder_loop():
    """
    Periodic task to check and send TopX deadline reminders.
    Runs daily at 9:00 AM SGT.
    Uses PostgreSQL advisory lock to prevent duplicate sends across pods.
    """
    import pytz
    from datetime import datetime as dt
    from app.storage.connection import SessionLocal
    from app.apps.non_chat.top40.service import send_scheduled_reminder

    sgt = pytz.timezone('Asia/Singapore')
    last_check_date = None
    lock_id = 12348  # Fixed ID for reminder lock (different from monthly refresh)

    while True:
        try:
            now_sgt = dt.now(sgt)
            current_date = now_sgt.date()
            current_hour = now_sgt.hour

            # Check at 9:00 AM SGT
            if current_hour == 9 and last_check_date != current_date:
                # Acquire database advisory lock
                session = SessionLocal()
                try:
                    result = session.execute(
                        text(f"SELECT pg_try_advisory_lock({lock_id})")
                    ).scalar()

                    if result:
                        try:
                            logger.info("🔒 [TopX] Acquired lock for reminder check")
                            await send_scheduled_reminder()
                            last_check_date = current_date
                        finally:
                            session.execute(
                                text(f"SELECT pg_advisory_unlock({lock_id})")
                            )
                            session.commit()
                            logger.info("🔓 [TopX] Released lock for reminder check")
                    else:
                        logger.debug("🔒 [TopX] Another pod has the reminder lock - marking as checked to prevent retry")
                        last_check_date = current_date  # Prevent this pod from retrying if lock frees up mid-hour
                finally:
                    session.close()

            # Sleep until next hour
            minutes_until_next_hour = 60 - now_sgt.minute
            seconds_until_next_hour = minutes_until_next_hour * 60 - now_sgt.second
            await asyncio.sleep(seconds_until_next_hour)

        except Exception as e:
            logger.error(f"[TopX] Error in reminder loop: {e}", exc_info=True)
            await asyncio.sleep(3600)  # Sleep 1 hour on error


# ==================== Re-knew Knowledge Document Refresh ====================

async def periodic_topx_knowledge_refresh_loop() -> None:
    """
    Hourly loop that re-fetches stale Re-knew knowledge documents from Google Drive.

    Uses advisory lock 12350 to ensure only one pod executes per hour in
    Kubernetes multi-replica deployments.

    On first startup any doc with last_fetched_at IS NULL is fetched immediately
    before entering the hourly sleep cycle.
    """
    from app.storage.connection import SessionLocal
    from app.apps.non_chat.top40.knowledge_fetcher import fetch_all_stale_docs

    lock_id = 12350  # Distinct from existing lock IDs (12345–12349)

    # Fetch never-fetched docs immediately on startup (don't wait for first hour)
    session = SessionLocal()
    try:
        result = session.execute(
            text(f"SELECT pg_try_advisory_lock({lock_id})")
        ).scalar()
        if result:
            try:
                logger.info("[TopX] Running initial knowledge doc fetch on startup…")
                await fetch_all_stale_docs()
            finally:
                session.execute(text(f"SELECT pg_advisory_unlock({lock_id})"))
                session.commit()
    except Exception as exc:
        logger.error("[TopX] Error during initial knowledge doc fetch: %s", exc, exc_info=True)
    finally:
        session.close()

    while True:
        try:
            import pytz
            from datetime import datetime as dt

            sgt = pytz.timezone("Asia/Singapore")
            now_sgt = dt.now(sgt)
            minutes_until_next_hour = 60 - now_sgt.minute
            seconds_until_next_hour = minutes_until_next_hour * 60 - now_sgt.second
            await asyncio.sleep(seconds_until_next_hour)

            session = SessionLocal()
            try:
                result = session.execute(
                    text(f"SELECT pg_try_advisory_lock({lock_id})")
                ).scalar()
                if result:
                    try:
                        logger.info("[TopX] Hourly knowledge doc refresh triggered")
                        await fetch_all_stale_docs()
                    finally:
                        session.execute(text(f"SELECT pg_advisory_unlock({lock_id})"))
                        session.commit()
                else:
                    logger.debug("[TopX] Another pod holds the knowledge doc refresh lock — skipping")
            finally:
                session.close()

        except Exception as exc:
            logger.error("[TopX] Error in knowledge refresh loop: %s", exc, exc_info=True)
            await asyncio.sleep(3600)


# ==================== Entry Point ====================

def create_topx_scheduler_tasks() -> List[asyncio.Task]:
    """
    Create and return all TopX background scheduler tasks.
    Called once at application startup; returns tasks so server.py can cancel them on shutdown.
    """
    return [
        asyncio.create_task(periodic_midas_refresh_loop()),
        asyncio.create_task(periodic_snapshot_scheduler_loop()),
        asyncio.create_task(periodic_monthly_refresh_loop()),
        asyncio.create_task(periodic_topx_reminder_loop()),
        asyncio.create_task(periodic_topx_knowledge_refresh_loop()),
    ]
