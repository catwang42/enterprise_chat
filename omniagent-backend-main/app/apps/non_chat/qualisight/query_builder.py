"""
QualiSight data-source SQL builder.

Builds combined booking-level feedback queries with source joins,
staying MCP-Hubble compatible.
"""

from __future__ import annotations

from enum import Enum
from typing import Any


class ServiceType(str, Enum):
    TRANSPORT = "TRANSPORT"
    FOOD = "FOOD"
    MART_ECOMMERCE = "MART_ECOMMERCE"
    OMNI_COMMERCE = "OMNI_COMMERCE"


TRANSPORT_SOURCE_SET = {"CHAT", "PAX_FEEDBACK", "DAX_FEEDBACK", "SUPPORT_TICKETS"}
FOOD_SOURCE_SET = {"FOOD_CHAT", "MEX_CHAT", "PAX_FEEDBACK_FOR_MERCHANT", "PAX_FEEDBACK", "DAX_FEEDBACK", "FOOD_SUPPORT"}
MART_ECOMMERCE_SOURCE_SET = FOOD_SOURCE_SET
# OmniCommerce: Only sources with actual data - CHOPE_NOTES and FOOD_SUPPORT
# (PPD orders don't have PAX/DAX feedback, FOOD_CHAT, or PAX_FEEDBACK_FOR_MERCHANT)
OMNI_COMMERCE_SOURCE_SET = {"CHOPE_NOTES", "FOOD_SUPPORT"}

# Service types that share Food's base table (hive.ocd_adw.f_food_metrics)
FOOD_LIKE_TYPES = {ServiceType.FOOD.value, ServiceType.MART_ECOMMERCE.value}

# Default max rows for QualiSight queries (used by both SQL LIMIT and Hubble MCP max_rows)
DEFAULT_MAX_RECORDS = 10000

# OmniCommerce uses omni_chope.reservations_analytics with country names (not IDs)
OMNI_COUNTRY_MAP = {
    "SG": "Singapore",
    "MY": "Malaysia",
    "PH": "Philippines",
    "TH": "Thailand",
    "VN": "Vietnam",
    "ID": "Indonesia",
    "MM": "Myanmar",
    "KH": "Cambodia",
}


def _escape_sql(value: str) -> str:
    return value.replace("'", "''")


def get_transport_product_filter_condition(filter_name: str, table_alias: str = "b") -> str:
    mapping = {
        "AB": f"contains({table_alias}.winner_sub_services, 'Scheduled')",
        "AB Airport PU": f"{table_alias}.is_ab_airport_pu = true",
        "QuickAB": f"contains({table_alias}.winner_sub_services, 'QuickAB')",
        "Enterprise Share": (
            f"(contains({table_alias}.winner_sub_services, 'Share') "
            f"OR contains({table_alias}.winner_sub_services, 'Share Fallback'))"
        ),
        "Rent": f"contains({table_alias}.winner_sub_services, 'Rent')",
        "AnyRide": f"contains({table_alias}.winner_sub_services, 'AnyRide')",
        "Intercity": f"contains({table_alias}.winner_sub_services, 'InterCity')",
        "Multistop Rides": f"{table_alias}.is_multi_stop_ride = true",
        "Hitch": f"contains({table_alias}.winner_sub_services, 'Hitch')",
        "High quality fleet": f"contains({table_alias}.winner_sub_services, 'High quality fleet')",
        "Group Ride": f"contains({table_alias}.winner_sub_services, 'GroupRide')",
    }
    if filter_name not in mapping:
        raise KeyError(filter_name)
    return mapping[filter_name]


def get_food_product_filter_condition(filter_name: str, table_alias: str = "o") -> str:
    mapping = {
        "Meal For One": f"{table_alias}.is_meal_for_one = true",
        "Group Order": f"CARDINALITY({table_alias}.member_user_ids) >= 2",
        "Saver": f"lower({table_alias}.eta_delivery_option) = 'saver'",
        "Standard": f"lower({table_alias}.eta_delivery_option) IN ('standard', 'default')",
        "Priority": f"lower({table_alias}.eta_delivery_option) = 'priority'",
        "Drone Delivery": f"{table_alias}.is_drone_delivery = true",
    }
    if filter_name not in mapping:
        raise KeyError(filter_name)
    return mapping[filter_name]


def get_transport_product_filter_names() -> list[str]:
    return [
        "AB",
        "AB Airport PU",
        "QuickAB",
        "Enterprise Share",
        "Rent",
        "AnyRide",
        "Intercity",
        "Multistop Rides",
        "Hitch",
        "High quality fleet",
        "Group Ride",
    ]


def get_food_product_filter_names() -> list[str]:
    return [
        "Meal For One",
        "Group Order",
        "Saver",
        "Standard",
        "Priority",
        "Drone Delivery",
    ]


def get_mart_product_filter_condition(filter_name: str, table_alias: str = "o") -> str:
    """Mart/eCommerce products share delivery-option conditions with Food."""
    mapping = {
        "Saver": f"lower({table_alias}.eta_delivery_option) = 'saver'",
        "Standard": f"lower({table_alias}.eta_delivery_option) IN ('standard', 'default')",
        "Priority": f"lower({table_alias}.eta_delivery_option) = 'priority'",
    }
    if filter_name not in mapping:
        raise KeyError(filter_name)
    return mapping[filter_name]


def get_mart_product_filter_names() -> list[str]:
    return ["Saver", "Standard", "Priority"]


# Products sourced from ocd_adw.f_food_prepurchased_deals
PPD_PRODUCT_NAMES: frozenset[str] = frozenset({
    "Instant Deals (All)",
    "Bundling (Claim)",
    "Bundling (Consent)",
    "PPD (All)",
    "PPD (Paybill)",
    "PPD (QR)",
})

# Products sourced from omni_chope.reservations_analytics
CHOPE_PRODUCT_NAMES: frozenset[str] = frozenset({
    "Dined Reservations",
    "Online Reservations",
    "Chargeable Covers",
})


def get_ppd_product_filter_condition(filter_name: str, table_alias: str = "d") -> str:
    """Filter conditions applied to ocd_adw.f_food_prepurchased_deals."""
    a = table_alias
    mapping = {
        "Instant Deals (All)": f"{a}.deal_type = 'Instant Deal'",
        "Bundling (Claim)": f"{a}.bundling_type IS NOT NULL AND {a}.bundling_type <> 'None'",
        "Bundling (Consent)": f"{a}.bundling_type IS NOT NULL AND {a}.bundling_type <> 'None'",
        "PPD (All)": f"{a}.deal_type IN ('Cash Voucher', 'Item Voucher')",
        "PPD (Paybill)": (
            f"(({a}.deal_type IN ('Cash Voucher', 'Item Voucher') AND {a}.is_paybill_voucher = TRUE)"
            f" OR ({a}.deal_type = 'Pay Bill' AND CARDINALITY({a}.array_linked_order_id) > 0))"
        ),
        "PPD (QR)": (
            f"({a}.deal_type IN ('Cash Voucher', 'Item Voucher') AND {a}.is_paybill_voucher = FALSE)"
        ),
    }
    if filter_name not in mapping:
        raise KeyError(filter_name)
    return mapping[filter_name]


def get_chope_product_filter_condition(filter_name: str, table_alias: str = "r") -> str:
    """Filter conditions applied to omni_chope.reservations_analytics."""
    a = table_alias
    mapping = {
        "Dined Reservations": f"{a}.reservation_status = 'Dined'",
        "Online Reservations": (
            f"{a}.online_offline_group <> 'Offline'"
            f" AND {a}.source_type <> '(Online) Competitor'"
        ),
        "Chargeable Covers": f"{a}.is_chargeable = 'true'",
    }
    if filter_name not in mapping:
        raise KeyError(filter_name)
    return mapping[filter_name]


def get_omni_product_filter_condition(filter_name: str, table_alias: str = "d") -> str:
    """Route to the correct sub-table filter based on the product name."""
    if filter_name in PPD_PRODUCT_NAMES:
        return get_ppd_product_filter_condition(filter_name, table_alias)
    if filter_name in CHOPE_PRODUCT_NAMES:
        return get_chope_product_filter_condition(filter_name, table_alias)
    raise KeyError(filter_name)


def get_omni_product_filter_names() -> list[str]:
    return [
        "Instant Deals (All)",
        "Bundling (Claim)",
        "Bundling (Consent)",
        "PPD (All)",
        "PPD (Paybill)",
        "PPD (QR)",
        "Dined Reservations",
        "Online Reservations",
        "Chargeable Covers",
    ]


def _build_chope_sub_query(
    *,
    filters: dict[str, Any],
    chope_product_conditions: list[str],
) -> str:
    """Query omni_chope.reservations_analytics; feedback is embedded (note_by_din/note_by_res)."""
    start_date = filters["start_date"]
    end_date = filters["end_date"]
    a = "r"

    where_clauses = [
        f"{a}.partition_date >= DATE('{start_date}')",
        f"{a}.partition_date <= DATE('{end_date}')",
    ]

    country_values = filters.get("country") or filters.get("country_codes") or []
    if country_values:
        country_names = [OMNI_COUNTRY_MAP.get(v.upper(), v) for v in country_values]
        in_values = ", ".join([f"'{_escape_sql(n)}'" for n in country_names])
        where_clauses.append(f"{a}.restaurant_country IN ({in_values})")

    rez_ids = filters.get("booking_code") or filters.get("booking_codes") or []
    if rez_ids:
        in_values = ", ".join([f"'{_escape_sql(v)}'" for v in rez_ids])
        where_clauses.append(f"{a}.rez_id IN ({in_values})")

    if chope_product_conditions:
        where_clauses.append(f"({' OR '.join(chope_product_conditions)})")

    custom_sql = (filters.get("custom_sql_conditions") or "").strip()
    if custom_sql:
        normalized = custom_sql[4:] if custom_sql.upper().startswith("AND ") else custom_sql
        where_clauses.append(f"({normalized})")

    where_clauses.append(
        f"(TRIM(COALESCE({a}.note_by_din, '')) != ''"
        f" OR TRIM(COALESCE({a}.note_by_res, '')) != '')"
    )

    where_sql = " AND ".join(where_clauses)
    limit = int(filters.get("max_records") or DEFAULT_MAX_RECORDS)

    message_expr = (
        f"TRIM(ARRAY_JOIN(FILTER(ARRAY["
        f"CASE WHEN {a}.note_by_din IS NOT NULL AND TRIM({a}.note_by_din) != '' "
        f"     THEN CONCAT('[DINER_NOTES\U0001f4dd] ', {a}.note_by_din) ELSE '' END, "
        f"CASE WHEN {a}.note_by_res IS NOT NULL AND TRIM({a}.note_by_res) != '' "
        f"     THEN CONCAT('[RESTAURANT_NOTES\U0001f3e8] ', {a}.note_by_res) ELSE '' END"
        f"], x -> LENGTH(TRIM(x)) > 0), ' ;; '))"
    )
    sources_expr = (
        f"ARRAY_JOIN(FILTER(ARRAY["
        f"CASE WHEN {a}.note_by_din IS NOT NULL AND TRIM({a}.note_by_din) != '' "
        f"     THEN 'DINER_NOTES' ELSE NULL END, "
        f"CASE WHEN {a}.note_by_res IS NOT NULL AND TRIM({a}.note_by_res) != '' "
        f"     THEN 'RESTAURANT_NOTES' ELSE NULL END"
        f"], x -> x IS NOT NULL), ', ')"
    )

    return f"""
SELECT
    {a}.rez_id AS booking_code,
    {message_expr} AS message,
    {sources_expr} AS feedback_sources_present,
    CAST({a}.reservation_timestamp_local AS VARCHAR) AS created_at,
    {a}.restaurant_country AS country_id,
    {a}.restaurant_city AS city_name,
    'COMBINED' AS feedback_source
FROM omni_chope.reservations_analytics {a}
WHERE {where_sql}
ORDER BY {a}.reservation_timestamp_local DESC
LIMIT {limit}
""".strip()


def _build_ppd_feedback_query(
    *,
    filters: dict[str, Any],
    feedback_sources: list[str],
    ppd_product_conditions: list[str],
    city_ids: list[str] | None = None,
) -> str:
    """
    Query ocd_adw.f_food_prepurchased_deals as the booking base, then join FOOD
    feedback sources (FOOD_CHAT, PAX_FEEDBACK_FOR_MERCHANT, PAX_FEEDBACK,
    DAX_FEEDBACK, FOOD_SUPPORT) via booking_code.

    date_id needs a 3-month lookback because the partition is on creation date
    while vouchers may be redeemed months later.
    """
    start_date = filters["start_date"]
    end_date = filters["end_date"]
    start_date_id = start_date.replace("-", "")
    end_date_id = end_date.replace("-", "")
    a = "d"

    ppd_where = [
        f"date_id >= CAST(date_format(date('{start_date}') - interval '3' month, '%Y%m%d') AS BIGINT)",
        f"date_id <= CAST(date_format(date('{end_date}'), '%Y%m%d') AS BIGINT)",
        f"date(updated_at_local) BETWEEN date('{start_date}') AND date('{end_date}')",
    ]

    country_values = filters.get("country") or filters.get("country_codes") or []
    if country_values:
        country_map = {"SG": 4, "MY": 1, "PH": 2, "TH": 3, "VN": 5, "ID": 6, "MM": 9, "KH": 10}
        mapped = [str(country_map.get(v.upper(), v)) for v in country_values]
        ppd_where.append(f"country_id IN ({', '.join(mapped)})")

    if city_ids:
        ppd_where.append(f"city_id IN ({', '.join(city_ids)})")

    booking_codes = filters.get("booking_code") or filters.get("booking_codes") or []
    if booking_codes:
        in_values = ", ".join([f"'{_escape_sql(v)}'" for v in booking_codes])
        ppd_where.append(f"(booking_code IN ({in_values}) OR order_id IN ({in_values}))")

    if ppd_product_conditions:
        ppd_where.append(f"({' OR '.join(ppd_product_conditions)})")

    custom_sql = (filters.get("custom_sql_conditions") or "").strip()
    if custom_sql:
        normalized = custom_sql[4:] if custom_sql.upper().startswith("AND ") else custom_sql
        ppd_where.append(f"({normalized})")

    ppd_where_sql = " AND ".join(ppd_where)

    base_cte = f"""filtered_bookings AS (
            SELECT DISTINCT
                {a}.booking_code,
                {a}.order_id,
                {a}.created_at_local,
                {a}.country_id,
                {a}.city_id,
                city.city_name AS city_name,
                {a}.merchant_id
            FROM ocd_adw.f_food_prepurchased_deals {a}
            LEFT JOIN hive.ocd_adw.d_city city ON city.city_id = {a}.city_id
            WHERE {ppd_where_sql}
        )"""

    selected_sources = [s.upper() for s in feedback_sources]
    active_sources = [s for s in selected_sources if s in OMNI_COMMERCE_SOURCE_SET]
    if not active_sources:
        active_sources = sorted(OMNI_COMMERCE_SOURCE_SET)

    chat_severity_sql_fbi = _build_chat_severity_filter(filters.get("chat_severity"), "fbi")

    ctes = [base_cte]
    joins: list[str] = []
    message_parts: list[str] = []
    source_parts: list[str] = []
    final_selects: list[str] = []

    if "FOOD_CHAT" in active_sources:
        # DAX-PAX chat interactions (MEX_PAX_interaction = FALSE)
        ctes.append(f"""chat_feedback AS (
                SELECT
                    fbi.booking_code,
                    ARRAY_JOIN(ARRAY_AGG(DISTINCT ARRAY_JOIN(fbi.message_content, ' ')), ' ;; ') AS chat_messages,
                    MAX(COALESCE(fbi.PAX_chat_count, 0) + COALESCE(fbi.DAX_chat_count, 0)) AS chat_count,
                    MAX(COALESCE(fbi.PAX_call_count, 0) + COALESCE(fbi.DAX_call_count, 0)) AS call_count
                FROM hive.comms_pa.f_bookings_interactions fbi
                INNER JOIN filtered_bookings fb ON fbi.booking_code = fb.booking_code
                WHERE fbi.date >= DATE('{start_date}') - INTERVAL '1' DAY
                  AND fbi.date <= DATE('{end_date}') + INTERVAL '1' DAY
                  AND fbi.product = 'Food'
                  AND fbi.MEX_PAX_interaction = FALSE
                  AND CARDINALITY(fbi.message_content) > 0
                  AND fbi.message_content IS NOT NULL
                  {chat_severity_sql_fbi}
                GROUP BY fbi.booking_code
            )""")
        joins.append(f"LEFT JOIN chat_feedback cf ON {a}.booking_code = cf.booking_code")
        message_parts.append("CASE WHEN cf.chat_messages IS NOT NULL THEN CONCAT('[FOOD_CHAT💬] ', cf.chat_messages) ELSE '' END")
        source_parts.append("CASE WHEN cf.chat_messages IS NOT NULL THEN 'FOOD_CHAT' ELSE NULL END")
        final_selects.extend(["cf.chat_messages AS chat_source_content", "cf.chat_count", "cf.call_count"])

    # Note: MEX_CHAT not supported for OmniCommerce - PPD/Chope don't have merchant chat sessions

    if "PAX_FEEDBACK_FOR_MERCHANT" in active_sources:
        ctes.append(f"""pax_feedback_for_merchant AS (
                SELECT
                    ff.booking_code,
                    MAX_BY(ff.pax_feedback_for_merchant, ff.date_ts_utc) AS feedback_text
                FROM hive.ocd_adw.f_feedback ff
                INNER JOIN filtered_bookings fb ON ff.booking_code = fb.booking_code
                WHERE ff.date_id >= {start_date_id}
                  AND ff.date_id <= {end_date_id}
                  AND ff.merchant_id IS NOT NULL
                  AND ff.pax_feedback_for_merchant IS NOT NULL
                  AND TRIM(ff.pax_feedback_for_merchant) != ''
                GROUP BY ff.booking_code
            )""")
        joins.append(f"LEFT JOIN pax_feedback_for_merchant pfm ON {a}.booking_code = pfm.booking_code")
        message_parts.append("CASE WHEN pfm.feedback_text IS NOT NULL THEN CONCAT('[PAX_FEEDBACK_FOR_MERCHANT🗣️] ', pfm.feedback_text) ELSE '' END")
        source_parts.append("CASE WHEN pfm.feedback_text IS NOT NULL THEN 'PAX_FEEDBACK_FOR_MERCHANT' ELSE NULL END")
        final_selects.append("pfm.feedback_text AS pax_feedback_for_merchant_content")

    if "PAX_FEEDBACK" in active_sources:
        ctes.append(f"""pax_feedback AS (
                SELECT
                    ff.booking_code,
                    MAX_BY(ff.pax_feedback, ff.date_ts_utc) AS feedback_text
                FROM hive.ocd_adw.f_feedback ff
                INNER JOIN filtered_bookings fb ON ff.booking_code = fb.booking_code
                WHERE ff.date_id >= {start_date_id}
                  AND ff.date_id <= {end_date_id}
                  AND ff.merchant_id IS NOT NULL
                  AND ff.pax_feedback IS NOT NULL
                  AND TRIM(ff.pax_feedback) != ''
                GROUP BY ff.booking_code
            )""")
        joins.append(f"LEFT JOIN pax_feedback pf ON {a}.booking_code = pf.booking_code")
        message_parts.append("CASE WHEN pf.feedback_text IS NOT NULL THEN CONCAT('[PAX_FEEDBACK🗣️] ', pf.feedback_text) ELSE '' END")
        source_parts.append("CASE WHEN pf.feedback_text IS NOT NULL THEN 'PAX_FEEDBACK' ELSE NULL END")
        final_selects.append("pf.feedback_text AS pax_feedback_content")

    if "DAX_FEEDBACK" in active_sources:
        ctes.append(f"""dax_feedback AS (
                SELECT
                    ff.booking_code,
                    MAX_BY(ff.dax_feedback, ff.date_ts_utc) AS feedback_text
                FROM hive.ocd_adw.f_feedback ff
                INNER JOIN filtered_bookings fb ON ff.booking_code = fb.booking_code
                WHERE ff.date_id >= {start_date_id}
                  AND ff.date_id <= {end_date_id}
                  AND ff.merchant_id IS NOT NULL
                  AND ff.dax_feedback IS NOT NULL
                  AND TRIM(ff.dax_feedback) != ''
                GROUP BY ff.booking_code
            )""")
        joins.append(f"LEFT JOIN dax_feedback df ON {a}.booking_code = df.booking_code")
        message_parts.append("CASE WHEN df.feedback_text IS NOT NULL THEN CONCAT('[DAX_FEEDBACK🗣️] ', df.feedback_text) ELSE '' END")
        source_parts.append("CASE WHEN df.feedback_text IS NOT NULL THEN 'DAX_FEEDBACK' ELSE NULL END")
        final_selects.append("df.feedback_text AS dax_feedback_content")

    if "FOOD_SUPPORT" in active_sources:
        ctes.append(f"""support_feedback AS (
                SELECT
                    gs.booking_code,
                    ARRAY_JOIN(ARRAY_AGG(COALESCE(
                        JSON_EXTRACT_SCALAR(gs.form_data, '$.description'),
                        JSON_EXTRACT_SCALAR(gs.form_data, '$.feedback')
                    )), ' ;; ') AS support_descriptions,
                    COUNT(*) AS support_ticket_count,
                    MIN(gs.created_date) AS first_ticket_date,
                    MAX(gs.created_date) AS last_ticket_date
                FROM gstf_analytics.gs_incidents gs
                INNER JOIN filtered_bookings fb ON gs.booking_code = fb.booking_code
                WHERE gs.business = 'Food'
                  AND gs.customer_type = 'Passenger'
                  AND gs.booking_code IS NOT NULL
                  AND gs.created_date >= DATE('{start_date}') - INTERVAL '1' DAY
                  AND gs.created_date <= DATE('{end_date}') + INTERVAL '7' DAY
                  AND COALESCE(
                        JSON_EXTRACT_SCALAR(gs.form_data, '$.description'),
                        JSON_EXTRACT_SCALAR(gs.form_data, '$.feedback')
                  ) IS NOT NULL
                  AND COALESCE(
                        JSON_EXTRACT_SCALAR(gs.form_data, '$.description'),
                        JSON_EXTRACT_SCALAR(gs.form_data, '$.feedback')
                  ) != ''
                GROUP BY gs.booking_code
            )""")
        joins.append(f"LEFT JOIN support_feedback sf ON {a}.booking_code = sf.booking_code")
        message_parts.append("CASE WHEN sf.support_descriptions IS NOT NULL THEN CONCAT('[FOOD_SUPPORT🎫] ', sf.support_descriptions) ELSE '' END")
        source_parts.append("CASE WHEN sf.support_descriptions IS NOT NULL THEN 'FOOD_SUPPORT' ELSE NULL END")
        final_selects.extend(["sf.support_descriptions AS support_source_content", "sf.support_ticket_count", "sf.first_ticket_date", "sf.last_ticket_date"])

    if not joins:
        raise ValueError("No valid feedback sources selected for PPD OmniCommerce query")

    combined_message = f"TRIM(ARRAY_JOIN(FILTER(ARRAY[{', '.join(message_parts)}], x -> LENGTH(TRIM(x)) > 0), ' ;; '))"
    sources_summary = f"ARRAY_JOIN(FILTER(ARRAY[{', '.join(source_parts)}], x -> x IS NOT NULL), ', ')"
    limit = int(filters.get("max_records") or DEFAULT_MAX_RECORDS)

    return f"""WITH
{','.join(ctes)}
SELECT
    {a}.booking_code,
    {combined_message} AS message,
    {sources_summary} AS feedback_sources_present,
    CAST({a}.created_at_local AS VARCHAR) AS created_at,
    CAST({a}.country_id AS VARCHAR) AS country_id,
    {a}.city_name,
    'COMBINED' AS feedback_source
    {", " + ", ".join(final_selects) if final_selects else ""}
FROM filtered_bookings {a}
{" ".join(joins)}
WHERE {combined_message} IS NOT NULL
  AND {combined_message} != ''
  AND LENGTH(TRIM({combined_message})) > 0
ORDER BY {a}.created_at_local DESC
LIMIT {limit}""".strip()


def build_omni_commerce_query(
    *,
    filters: dict[str, Any],
    feedback_sources: list[str] | None = None,
    city_ids: list[str] | None = None,
) -> str:
    """
    Route OmniCommerce queries to the correct sub-table(s).

    Products from PPD_PRODUCT_NAMES → ocd_adw.f_food_prepurchased_deals
    Products from CHOPE_PRODUCT_NAMES → omni_chope.reservations_analytics

    Sources:
    - CHOPE_NOTES: Diner/restaurant notes from Chope reservations
    - Other sources (FOOD_CHAT, PAX_FEEDBACK, etc.): Join to PPD orders

    Mixed selection → UNION ALL of both sub-queries.
    """
    selected_products = set(filters.get("omni_product_filters") or [])
    effective_sources = [s.upper() for s in (feedback_sources or [])]

    ppd_selected = selected_products & PPD_PRODUCT_NAMES
    chope_selected = selected_products & CHOPE_PRODUCT_NAMES

    # Check if CHOPE_NOTES is in selected sources
    chope_notes_selected = "CHOPE_NOTES" in effective_sources
    # PPD sources are all sources except CHOPE_NOTES
    ppd_sources = [s for s in effective_sources if s != "CHOPE_NOTES"]

    # Unrecognised or no selection → default to PPD table (no product filter)
    if not selected_products or (not ppd_selected and not chope_selected):
        ppd_selected = set()
        chope_selected = set()

    limit = int(filters.get("max_records") or DEFAULT_MAX_RECORDS)

    ppd_conditions: list[str] = []
    for prod in ppd_selected:
        try:
            ppd_conditions.append(get_ppd_product_filter_condition(prod, "d"))
        except KeyError:
            continue

    chope_conditions: list[str] = []
    for prod in chope_selected:
        try:
            chope_conditions.append(get_chope_product_filter_condition(prod, "r"))
        except KeyError:
            continue

    # Build PPD query if: PPD products selected OR (no products selected AND PPD sources selected)
    build_ppd = (bool(ppd_selected) or not selected_products) and bool(ppd_sources)
    # Build Chope query if: (Chope products selected OR no products selected) AND CHOPE_NOTES source selected
    build_chope = (bool(chope_selected) or not selected_products) and chope_notes_selected

    ppd_sql = (
        _build_ppd_feedback_query(
            filters=filters,
            feedback_sources=ppd_sources,
            ppd_product_conditions=ppd_conditions,
            city_ids=city_ids,
        )
        if build_ppd
        else None
    )
    chope_sql = (
        _build_chope_sub_query(filters=filters, chope_product_conditions=chope_conditions)
        if build_chope
        else None
    )

    if ppd_sql and chope_sql:
        # Normalize columns for UNION ALL: only keep the common set
        return f"""
SELECT booking_code, message, feedback_sources_present, created_at, country_id, city_name, feedback_source
FROM ({ppd_sql}) _ppd
UNION ALL
SELECT booking_code, message, feedback_sources_present, created_at, country_id, city_name, feedback_source
FROM ({chope_sql}) _chope
LIMIT {limit}
""".strip()

    if not ppd_sql and not chope_sql:
        raise ValueError("No valid feedback sources selected for OmniCommerce query")

    return (ppd_sql or chope_sql)  # type: ignore[return-value]


def _build_chat_severity_filter(chat_severity: list[str] | None, table_prefix: str = "") -> str:
    if not chat_severity:
        return ""
    p = f"{table_prefix}." if table_prefix else ""
    conditions: list[str] = []
    for severity in chat_severity:
        if severity == "no_comms":
            conditions.append(f"((COALESCE({p}PAX_chat_count, 0) + COALESCE({p}DAX_chat_count, 0)) = 0 AND (COALESCE({p}PAX_call_count, 0) + COALESCE({p}DAX_call_count, 0)) = 0)")
        elif severity == "call_only":
            conditions.append(f"((COALESCE({p}PAX_chat_count, 0) + COALESCE({p}DAX_chat_count, 0)) = 0 AND (COALESCE({p}PAX_call_count, 0) + COALESCE({p}DAX_call_count, 0)) >= 1)")
        elif severity == "handshake":
            conditions.append(f"((COALESCE({p}PAX_chat_count, 0) + COALESCE({p}DAX_chat_count, 0)) BETWEEN 1 AND 4)")
        elif severity == "low":
            conditions.append(f"((COALESCE({p}PAX_chat_count, 0) + COALESCE({p}DAX_chat_count, 0)) BETWEEN 5 AND 7)")
        elif severity == "mid":
            conditions.append(f"((COALESCE({p}PAX_chat_count, 0) + COALESCE({p}DAX_chat_count, 0)) BETWEEN 8 AND 12)")
        elif severity == "high":
            conditions.append(f"((COALESCE({p}PAX_chat_count, 0) + COALESCE({p}DAX_chat_count, 0)) BETWEEN 13 AND 16)")
        elif severity == "very_high":
            conditions.append(f"((COALESCE({p}PAX_chat_count, 0) + COALESCE({p}DAX_chat_count, 0)) >= 17)")
    if not conditions:
        return ""
    return f"AND ({' OR '.join(conditions)})"


def build_combined_query(
    *,
    filters: dict[str, Any],
    feedback_sources: list[str],
    city_ids: list[str] | None = None,
) -> str:
    service_type = (filters.get("service_type") or ServiceType.TRANSPORT.value).upper()

    # OmniCommerce uses a completely different source table — delegate immediately.
    if service_type == ServiceType.OMNI_COMMERCE.value:
        return build_omni_commerce_query(
            filters=filters,
            feedback_sources=feedback_sources,
            city_ids=city_ids,
        )

    start_date = filters["start_date"]
    end_date = filters["end_date"]
    start_date_id = start_date.replace("-", "")
    end_date_id = end_date.replace("-", "")
    selected_sources = [s.upper() for s in feedback_sources]

    if service_type in FOOD_LIKE_TYPES:
        alias = "o"
        base_table = "hive.ocd_adw.f_food_metrics"
        source_set = FOOD_SOURCE_SET
        select_columns = """
            o.booking_code,
            o.order_id,
            o.created_at_local,
            o.country_id,
            o.city_id,
            city.city_name as city_name,
            o.booking_state_simple,
            o.passenger_id as pax_id,
            o.driver_id,
            o.merchant_id
        """
    else:
        alias = "b"
        base_table = "hive.ocd_adw.f_transport_metrics"
        source_set = TRANSPORT_SOURCE_SET
        select_columns = """
            b.booking_code,
            b.created_at_local,
            b.country_id,
            b.city_id,
            city.city_name as city_name,
            b.taxi_type_id,
            b.booking_state_simple,
            b.passenger_id,
            b.driver_id
        """

    active_sources = [s for s in selected_sources if s in source_set]
    if not active_sources:
        active_sources = sorted(source_set)

    where_clauses = [f"{alias}.date_id >= {start_date_id}", f"{alias}.date_id <= {end_date_id}"]

    country_values = filters.get("country") or filters.get("country_codes") or []
    if country_values:
        country_map = {"SG": 4, "MY": 1, "PH": 2, "TH": 3, "VN": 5, "ID": 6, "MM": 9, "KH": 10}
        mapped = [str(country_map.get(value.upper(), value)) for value in country_values]
        where_clauses.append(f"{alias}.country_id IN ({', '.join(mapped)})")

    if city_ids:
        where_clauses.append(f"{alias}.city_id IN ({', '.join(city_ids)})")

    booking_codes = filters.get("booking_code") or filters.get("booking_codes") or []
    if booking_codes:
        in_values = ", ".join([f"'{_escape_sql(value)}'" for value in booking_codes])
        if service_type in FOOD_LIKE_TYPES:
            where_clauses.append(
                f"({alias}.booking_code IN ({in_values}) OR {alias}.order_id IN ({in_values}))"
            )
        else:
            where_clauses.append(f"{alias}.booking_code IN ({in_values})")

    if service_type == ServiceType.TRANSPORT.value:
        taxi_types = filters.get("taxi_types") or []
        if taxi_types:
            # taxi_type_id is an integer column - don't quote values
            in_values = ", ".join([str(int(value)) for value in taxi_types if str(value).isdigit()])
            if in_values:
                where_clauses.append(f"{alias}.taxi_type_id IN ({in_values})")

        status_filters = filters.get("status_filters") or []
        if status_filters:
            status_values = [item if isinstance(item, str) else item.get("value", "") for item in status_filters]
            in_values = ", ".join([f"'{_escape_sql(value)}'" for value in status_values if value])
            if in_values:
                where_clauses.append(f"{alias}.booking_state_simple IN ({in_values})")

        transport_product_filters = filters.get("transport_product_filters") or []
        product_conditions: list[str] = []
        for item in transport_product_filters:
            try:
                product_conditions.append(get_transport_product_filter_condition(item, alias))
            except KeyError:
                continue
        if product_conditions:
            where_clauses.append(f"({' OR '.join(product_conditions)})")
    else:
        order_status = filters.get("order_status") or []
        if order_status:
            in_values = ", ".join([f"'{_escape_sql(value)}'" for value in order_status])
            where_clauses.append(f"{alias}.booking_state_simple IN ({in_values})")

        merchant_ids = filters.get("merchant_ids") or []
        if merchant_ids:
            in_values = ", ".join([f"'{_escape_sql(value)}'" for value in merchant_ids])
            where_clauses.append(f"{alias}.merchant_id IN ({in_values})")

        if service_type == ServiceType.MART_ECOMMERCE.value:
            mart_product_filters = filters.get("mart_product_filters") or []
            product_conditions = []
            for item in mart_product_filters:
                try:
                    product_conditions.append(get_mart_product_filter_condition(item, alias))
                except KeyError:
                    continue
            if product_conditions:
                where_clauses.append(f"({' OR '.join(product_conditions)})")
        elif service_type == ServiceType.OMNI_COMMERCE.value:
            omni_product_filters = filters.get("omni_product_filters") or []
            product_conditions = []
            for item in omni_product_filters:
                try:
                    product_conditions.append(get_omni_product_filter_condition(item, alias))
                except KeyError:
                    continue
            if product_conditions:
                where_clauses.append(f"({' OR '.join(product_conditions)})")
        else:
            food_product_filters = filters.get("food_product_filters") or []
            product_conditions = []
            for item in food_product_filters:
                try:
                    product_conditions.append(get_food_product_filter_condition(item, alias))
                except KeyError:
                    continue
            if product_conditions:
                where_clauses.append(f"({' OR '.join(product_conditions)})")

    custom_sql = (filters.get("custom_sql_conditions") or "").strip()
    if custom_sql:
        normalized = custom_sql
        if normalized.upper().startswith("AND "):
            normalized = normalized[4:]
        where_clauses.append(f"({normalized})")

    where_sql = " AND ".join(where_clauses)
    chat_severity_sql_fbi = _build_chat_severity_filter(filters.get("chat_severity"), "fbi")

    ctes = [f"""
        filtered_bookings AS (
            SELECT {select_columns}
            FROM {base_table} {alias}
            LEFT JOIN hive.ocd_adw.d_city city ON city.city_id = {alias}.city_id
            WHERE {where_sql}
        )
    """.strip()]
    joins: list[str] = []
    message_parts: list[str] = []
    source_parts: list[str] = []
    final_selects: list[str] = []

    if "CHAT" in active_sources or "FOOD_CHAT" in active_sources:
        product = "Food" if service_type in FOOD_LIKE_TYPES else "Transport"
        chat_source_label = "FOOD_CHAT" if service_type in FOOD_LIKE_TYPES else "CHAT"
        # For Food/Mart, explicitly filter DAX-PAX interactions (MEX_PAX_interaction = FALSE)
        mex_pax_filter = "AND fbi.MEX_PAX_interaction = FALSE" if service_type in FOOD_LIKE_TYPES else ""
        ctes.append(f"""
            chat_feedback AS (
                SELECT
                    fbi.booking_code,
                    ARRAY_JOIN(ARRAY_AGG(DISTINCT ARRAY_JOIN(fbi.message_content, ' ')), ' ;; ') as chat_messages,
                    MAX(COALESCE(fbi.PAX_chat_count, 0) + COALESCE(fbi.DAX_chat_count, 0)) as chat_count,
                    MAX(COALESCE(fbi.PAX_call_count, 0) + COALESCE(fbi.DAX_call_count, 0)) as call_count
                FROM hive.comms_pa.f_bookings_interactions fbi
                INNER JOIN filtered_bookings fb ON fbi.booking_code = fb.booking_code
                WHERE fbi.date >= DATE('{start_date}') - INTERVAL '1' DAY
                  AND fbi.date <= DATE('{end_date}') + INTERVAL '1' DAY
                  AND fbi.product = '{product}'
                  AND CARDINALITY(fbi.message_content) > 0
                  AND fbi.message_content IS NOT NULL
                  {mex_pax_filter}
                  {chat_severity_sql_fbi}
                GROUP BY fbi.booking_code
            )
        """.strip())
        joins.append(f"LEFT JOIN chat_feedback cf ON {alias}.booking_code = cf.booking_code")
        message_parts.append("CASE WHEN cf.chat_messages IS NOT NULL THEN CONCAT('[CHAT💬] ', cf.chat_messages) ELSE '' END")
        source_parts.append(f"CASE WHEN cf.chat_messages IS NOT NULL THEN '{chat_source_label}' ELSE NULL END")
        final_selects.extend(
            [
                "cf.chat_messages as chat_source_content",
                "cf.chat_count",
                "cf.call_count",
            ]
        )

    if "MEX_CHAT" in active_sources and service_type in FOOD_LIKE_TYPES:
        # MEX_CHAT: Merchant-to-Passenger chat interactions (MEX_PAX_interaction = TRUE)
        # Joins on order_id since MEX-PAX interactions use order_id as primary identifier
        product = "Food" if service_type == ServiceType.FOOD.value else "Mart"
        ctes.append(f"""
            mex_chat_feedback AS (
                SELECT
                    fbi.order_id,
                    ARRAY_JOIN(ARRAY_AGG(DISTINCT ARRAY_JOIN(fbi.message_content, ' ')), ' ;; ') as mex_chat_messages,
                    MAX(COALESCE(fbi.mex_chat_count, 0)) as mex_chat_count,
                    MAX(COALESCE(fbi.PAX_chat_count, 0)) as pax_chat_count
                FROM hive.comms_pa.f_bookings_interactions fbi
                INNER JOIN filtered_bookings fb ON fbi.order_id = fb.order_id
                WHERE fbi.date >= DATE('{start_date}') - INTERVAL '1' DAY
                  AND fbi.date <= DATE('{end_date}') + INTERVAL '1' DAY
                  AND fbi.product IN ('Food', 'Mart')
                  AND fbi.MEX_PAX_interaction = TRUE
                  AND CARDINALITY(fbi.message_content) > 0
                  AND fbi.message_content IS NOT NULL
                GROUP BY fbi.order_id
            )
        """.strip())
        joins.append(f"LEFT JOIN mex_chat_feedback mcf ON {alias}.order_id = mcf.order_id")
        message_parts.append("CASE WHEN mcf.mex_chat_messages IS NOT NULL THEN CONCAT('[MEX_CHAT🏪] ', mcf.mex_chat_messages) ELSE '' END")
        source_parts.append("CASE WHEN mcf.mex_chat_messages IS NOT NULL THEN 'MEX_CHAT' ELSE NULL END")
        final_selects.extend(
            [
                "mcf.mex_chat_messages as mex_chat_source_content",
                "mcf.mex_chat_count",
                "mcf.pax_chat_count as mex_pax_chat_count",
            ]
        )

    if "PAX_FEEDBACK_FOR_MERCHANT" in active_sources and service_type in FOOD_LIKE_TYPES:
        ctes.append(f"""
            pax_feedback_for_merchant AS (
                SELECT
                    ff.booking_code,
                    MAX_BY(ff.pax_feedback_for_merchant, ff.date_ts_utc) as feedback_text
                FROM hive.ocd_adw.f_feedback ff
                INNER JOIN filtered_bookings fb ON ff.booking_code = fb.booking_code
                WHERE ff.date_id >= {start_date_id}
                  AND ff.date_id <= {end_date_id}
                  AND ff.merchant_id IS NOT NULL
                  AND ff.pax_feedback_for_merchant IS NOT NULL
                  AND TRIM(ff.pax_feedback_for_merchant) != ''
                GROUP BY ff.booking_code
            )
        """.strip())
        joins.append(f"LEFT JOIN pax_feedback_for_merchant pfm ON {alias}.booking_code = pfm.booking_code")
        message_parts.append("CASE WHEN pfm.feedback_text IS NOT NULL THEN CONCAT('[PAX_FEEDBACK_FOR_MERCHANT🗣️] ', pfm.feedback_text) ELSE '' END")
        source_parts.append("CASE WHEN pfm.feedback_text IS NOT NULL THEN 'PAX_FEEDBACK_FOR_MERCHANT' ELSE NULL END")
        final_selects.append("pfm.feedback_text as pax_feedback_for_merchant_content")

    if "PAX_FEEDBACK" in active_sources:
        merchant_filter = "ff.merchant_id IS NOT NULL" if service_type in FOOD_LIKE_TYPES else "ff.merchant_id IS NULL"
        ctes.append(f"""
            pax_feedback AS (
                SELECT
                    ff.booking_code,
                    MAX_BY(ff.pax_feedback, ff.date_ts_utc) as feedback_text
                FROM hive.ocd_adw.f_feedback ff
                INNER JOIN filtered_bookings fb ON ff.booking_code = fb.booking_code
                WHERE ff.date_id >= {start_date_id}
                  AND ff.date_id <= {end_date_id}
                  AND {merchant_filter}
                  AND ff.pax_feedback IS NOT NULL
                  AND TRIM(ff.pax_feedback) != ''
                GROUP BY ff.booking_code
            )
        """.strip())
        joins.append(f"LEFT JOIN pax_feedback pf ON {alias}.booking_code = pf.booking_code")
        message_parts.append("CASE WHEN pf.feedback_text IS NOT NULL THEN CONCAT('[PAX_FEEDBACK🗣️] ', pf.feedback_text) ELSE '' END")
        source_parts.append("CASE WHEN pf.feedback_text IS NOT NULL THEN 'PAX_FEEDBACK' ELSE NULL END")
        final_selects.append("pf.feedback_text as pax_feedback_content")

    if "DAX_FEEDBACK" in active_sources:
        merchant_filter = "ff.merchant_id IS NOT NULL" if service_type in FOOD_LIKE_TYPES else "ff.merchant_id IS NULL"
        ctes.append(f"""
            dax_feedback AS (
                SELECT
                    ff.booking_code,
                    MAX_BY(ff.dax_feedback, ff.date_ts_utc) as feedback_text
                FROM hive.ocd_adw.f_feedback ff
                INNER JOIN filtered_bookings fb ON ff.booking_code = fb.booking_code
                WHERE ff.date_id >= {start_date_id}
                  AND ff.date_id <= {end_date_id}
                  AND {merchant_filter}
                  AND ff.dax_feedback IS NOT NULL
                  AND TRIM(ff.dax_feedback) != ''
                GROUP BY ff.booking_code
            )
        """.strip())
        joins.append(f"LEFT JOIN dax_feedback df ON {alias}.booking_code = df.booking_code")
        message_parts.append("CASE WHEN df.feedback_text IS NOT NULL THEN CONCAT('[DAX_FEEDBACK🗣️] ', df.feedback_text) ELSE '' END")
        source_parts.append("CASE WHEN df.feedback_text IS NOT NULL THEN 'DAX_FEEDBACK' ELSE NULL END")
        final_selects.append("df.feedback_text as dax_feedback_content")

    if "SUPPORT_TICKETS" in active_sources or "FOOD_SUPPORT" in active_sources:
        business = "Food" if service_type in FOOD_LIKE_TYPES else "Transport"
        source_label = "FOOD_SUPPORT" if service_type in FOOD_LIKE_TYPES else "SUPPORT_TICKETS"
        vertical = "Food" if service_type in FOOD_LIKE_TYPES else "Transport"

        # Support data filters
        support_data_types = filters.get("support_data_types") or []
        support_user_types = filters.get("support_user_types") or []

        # Determine what to include (empty = include all)
        include_form = not support_data_types or "form_content" in support_data_types
        include_support_chat = not support_data_types or "support_chat" in support_data_types
        include_csat = not support_data_types or "csat_comment" in support_data_types

        # Build user type filters (empty = include all)
        if support_user_types:
            user_type_map = {"passenger": "Passenger", "driver": "Driver", "merchant": "Merchant"}
            gs_user_types = [user_type_map.get(u.lower(), u.title()) for u in support_user_types]
            gs_user_filter = f"gs.customer_type IN ({', '.join([repr(u) for u in gs_user_types])})"

            arc_user_type_map = {"passenger": "PASSENGER", "driver": "DRIVER", "merchant": "MERCHANT"}
            arc_user_types = [arc_user_type_map.get(u.lower(), u.upper()) for u in support_user_types]
            arc_user_filter = f"arc.user_type IN ({', '.join([repr(u) for u in arc_user_types])})"
        else:
            # Default: include all user types
            gs_user_filter = "gs.customer_type IN ('Passenger', 'Driver', 'Merchant')"
            arc_user_filter = "arc.user_type IN ('PASSENGER', 'DRIVER', 'MERCHANT')"

        # Form content CTE (gs_incidents)
        if include_form:
            ctes.append(f"""
                support_feedback AS (
                    SELECT
                        gs.booking_code,
                        ARRAY_JOIN(
                            ARRAY_AGG(COALESCE(
                                JSON_EXTRACT_SCALAR(gs.form_data, '$.description'),
                                JSON_EXTRACT_SCALAR(gs.form_data, '$.feedback')
                            )),
                            ' ;; '
                        ) as support_descriptions,
                        ARRAY_JOIN(ARRAY_AGG(DISTINCT gs.customer_type), '/') as form_user_types,
                        COUNT(*) as support_ticket_count,
                        MIN(gs.created_date) as first_ticket_date,
                        MAX(gs.created_date) as last_ticket_date
                    FROM gstf_analytics.gs_incidents gs
                    INNER JOIN filtered_bookings fb ON gs.booking_code = fb.booking_code
                    WHERE gs.business = '{business}'
                      AND {gs_user_filter}
                      AND gs.booking_code IS NOT NULL
                      AND gs.created_date >= DATE('{start_date}') - INTERVAL '1' DAY
                      AND gs.created_date <= DATE('{end_date}') + INTERVAL '7' DAY
                      AND COALESCE(
                            JSON_EXTRACT_SCALAR(gs.form_data, '$.description'),
                            JSON_EXTRACT_SCALAR(gs.form_data, '$.feedback')
                      ) IS NOT NULL
                      AND COALESCE(
                            JSON_EXTRACT_SCALAR(gs.form_data, '$.description'),
                            JSON_EXTRACT_SCALAR(gs.form_data, '$.feedback')
                      ) != ''
                    GROUP BY gs.booking_code
                )
            """.strip())
            joins.append(f"LEFT JOIN support_feedback sf ON {alias}.booking_code = sf.booking_code")
            message_parts.append("CASE WHEN sf.support_descriptions IS NOT NULL THEN CONCAT('[FORM🎫 ', COALESCE(sf.form_user_types, ''), '] ', sf.support_descriptions) ELSE '' END")
            source_parts.append(f"CASE WHEN sf.support_descriptions IS NOT NULL THEN '{source_label}' ELSE NULL END")
            final_selects.extend(
                [
                    "sf.support_descriptions as support_source_content",
                    "sf.support_ticket_count",
                    "sf.first_ticket_date",
                    "sf.last_ticket_date",
                ]
            )

        # ARC chat data CTE (chat_replay_data) - for support_chat and csat_comment
        if include_support_chat or include_csat:
            ctes.append(f"""
                arc_chat_feedback AS (
                    SELECT
                        arc.transaction_id AS booking_code,
                        ARRAY_JOIN(
                            FILTER(
                                ARRAY_AGG(
                                    ARRAY_JOIN(
                                        FILTER(arc.user_typed_value, x -> x IS NOT NULL AND TRIM(x) != ''),
                                        ' ;; '
                                    )
                                ),
                                x -> x IS NOT NULL AND TRIM(x) != ''
                            ),
                            ' ;; '
                        ) AS user_typed_messages,
                        ARRAY_JOIN(
                            FILTER(
                                ARRAY_AGG(
                                    ARRAY_JOIN(
                                        FILTER(arc.arc_csat_comment, x -> x IS NOT NULL AND TRIM(x) != ''),
                                        ' ;; '
                                    )
                                ),
                                x -> x IS NOT NULL AND TRIM(x) != ''
                            ),
                            ' ;; '
                        ) AS csat_comments,
                        ARRAY_JOIN(ARRAY_AGG(DISTINCT arc.user_type), '/') as arc_user_types
                    FROM gstf_analytics.chat_replay_data arc
                    INNER JOIN filtered_bookings fb ON arc.transaction_id = fb.booking_code
                    WHERE arc.date >= DATE('{start_date}') - INTERVAL '1' DAY
                      AND arc.date <= DATE('{end_date}') + INTERVAL '7' DAY
                      AND arc.vertical = '{vertical}'
                      AND {arc_user_filter}
                      AND (
                          CARDINALITY(arc.user_typed_value) > 0
                          OR CARDINALITY(arc.arc_csat_comment) > 0
                      )
                    GROUP BY arc.transaction_id
                )
            """.strip())
            joins.append(f"LEFT JOIN arc_chat_feedback acf ON {alias}.booking_code = acf.booking_code")

            if include_support_chat:
                message_parts.append(
                    "CASE WHEN acf.user_typed_messages IS NOT NULL AND acf.user_typed_messages != '' "
                    "THEN CONCAT('[SUPPORT_CHAT💭 ', COALESCE(acf.arc_user_types, ''), '] ', acf.user_typed_messages) ELSE '' END"
                )
                source_parts.append(
                    "CASE WHEN acf.user_typed_messages IS NOT NULL AND acf.user_typed_messages != '' "
                    "THEN 'SUPPORT_CHAT' ELSE NULL END"
                )
                final_selects.append("acf.user_typed_messages as support_chat_content")

            if include_csat:
                message_parts.append(
                    "CASE WHEN acf.csat_comments IS NOT NULL AND acf.csat_comments != '' "
                    "THEN CONCAT('[CSAT📝 ', COALESCE(acf.arc_user_types, ''), '] ', acf.csat_comments) ELSE '' END"
                )
                source_parts.append(
                    "CASE WHEN acf.csat_comments IS NOT NULL AND acf.csat_comments != '' "
                    "THEN 'CSAT_COMMENT' ELSE NULL END"
                )
                final_selects.append("acf.csat_comments as csat_comment_content")

    if not joins:
        raise ValueError("No valid feedback sources selected for the chosen service type")

    combined_message = f"TRIM(ARRAY_JOIN(FILTER(ARRAY[{', '.join(message_parts)}], x -> LENGTH(TRIM(x)) > 0), ' ;; '))"
    sources_summary = f"ARRAY_JOIN(FILTER(ARRAY[{', '.join(source_parts)}], x -> x IS NOT NULL), ', ')"
    limit = int(filters.get("max_records") or DEFAULT_MAX_RECORDS)

    return f"""
    WITH
    {', '.join(ctes)}
    SELECT
        {alias}.booking_code,
        {combined_message} as message,
        {sources_summary} as feedback_sources_present,
        CAST({alias}.created_at_local AS VARCHAR) as created_at,
        CAST({alias}.country_id AS VARCHAR) as country_id,
        CAST({alias}.city_id AS VARCHAR) as city_id,
        city_name,
        'COMBINED' as feedback_source
        {", " + ", ".join(final_selects) if final_selects else ""}
    FROM filtered_bookings {alias}
    {' '.join(joins)}
    WHERE {combined_message} IS NOT NULL
      AND {combined_message} != ''
      AND LENGTH(TRIM({combined_message})) > 0
    ORDER BY {alias}.created_at_local DESC
    LIMIT {limit}
    """.strip()
