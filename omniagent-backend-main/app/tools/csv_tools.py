"""
CSV Tools for LLM Agents

These tools allow agents to efficiently work with large CSV files without
loading entire contents into context. They support chunk-based reading,
filtering, and metadata extraction.

Output size cap
---------------
read_csv_chunk and filter_csv_by_column hard-cap the serialized JSON response
at MAX_CHUNK_RESPONSE_CHARS. If the requested rows would exceed this cap,
the row list is progressively halved until it fits and a
``truncated_due_to_size`` flag is added so the agent knows to fetch the rest
in subsequent calls.

The cap is on a *single tool response*, not on what the agent can ultimately
see across multiple calls — read_csv_chunk supports ``start_row`` so the
agent can paginate through the entire file accurately. Specific lookups
(e.g. "row 1500", "rows where user_id = X") return small result sets that
fit well under the cap, so accuracy is preserved.

Why a cap exists: without it, an agent that asks for num_rows=2000 of a wide
CSV can blow past the model's context window in a single tool response, which
silently corrupts subsequent model calls.
"""

import json
import logging
from typing import Optional

from langchain_core.tools import tool

from app.storage.file_attachment_service import FileAttachmentService
from app.utils.csv_utils import (
    extract_csv_metadata,
    filter_csv_rows,
    get_csv_columns_summary,
    read_csv_chunk,
)

logger = logging.getLogger(__name__)

# Max serialized response size for chunk/filter tools. Keeps context bounded
# even if the agent asks for very large row windows on wide tables.
MAX_CHUNK_RESPONSE_CHARS = 20_000


def _truncate_rows_to_fit(response: dict, max_chars: int) -> str:
    """
    Serialize ``response`` and progressively halve ``response['rows']`` until
    the JSON output fits within ``max_chars``. Adds a clear truncation note
    when shrinking was needed so the agent knows to switch strategies.

    Returns the final JSON string (always JSON-serializable).
    """
    serialized = json.dumps(response, indent=2)
    if len(serialized) <= max_chars:
        return serialized

    original_row_count = len(response.get("rows") or [])

    rows = response.get("rows") or []
    while len(rows) > 1:
        rows = rows[: max(1, len(rows) // 2)]
        response["rows"] = rows
        if len(json.dumps(response, indent=2)) <= max_chars:
            break

    rows_kept = len(response.get("rows") or [])

    # Sync any per-tool count fields so the agent doesn't see a stale count.
    if "rows_returned" in response:
        response["rows_returned"] = rows_kept
    if "matches_returned" in response:
        response["matches_returned"] = rows_kept

    response["truncated_due_to_size"] = True

    if "start_row" in response and response.get("start_row") is not None:
        next_start = int(response["start_row"]) + rows_kept
        response["truncation_note"] = (
            f"Response was capped at ~{max_chars} chars to protect context. "
            f"Returned first {rows_kept} of {original_row_count} requested rows. "
            f"To retrieve the remaining rows accurately, call this tool again with "
            f"start_row={next_start} (pagination); repeat until has_more_rows is false. "
            "Tip: pass narrower `columns` to fit more rows per call. For specific "
            "lookups (a single row index or a small range), the cap will not trigger."
        )
    else:
        response["truncation_note"] = (
            f"Response was capped at ~{max_chars} chars to protect context. "
            f"Returned first {rows_kept} of {original_row_count} matching rows. "
            "To retrieve the remaining matches, narrow the filter (fewer values, "
            "or a more selective column), or use read_csv_chunk with start_row "
            "pagination to scan specific row ranges. For value-specific lookups "
            "with few matches, the cap will not trigger."
        )
    return json.dumps(response, indent=2)


@tool
def get_csv_metadata(file_id: str) -> str:
    """
    Get metadata and structure information for a CSV file without loading all data.
    
    This is useful for understanding a CSV file's structure before processing it.
    Returns information about columns, data types, row count, and a small sample.
    
    Args:
        file_id: The ID of the uploaded CSV file
    
    Returns:
        JSON string containing CSV metadata including columns, types, row count, and sample rows
    """
    try:
        # Retrieve file from storage
        file_data = FileAttachmentService.get_file(file_id)
        
        if not file_data:
            return json.dumps({"error": f"File with ID '{file_id}' not found"})
        
        if not (file_data.mime_type == "text/csv" or file_data.filename.lower().endswith(".csv")):
            return json.dumps({"error": f"File '{file_data.filename}' is not a CSV file"})
        
        logger.info(f"Extracting metadata for CSV: {file_data.filename}")
        
        # Extract metadata
        metadata = extract_csv_metadata(file_data.content, sample_size=20)
        metadata["filename"] = file_data.filename
        metadata["file_id"] = file_id
        
        # Format response
        response = {
            "filename": metadata["filename"],
            "file_id": file_id,
            "size_mb": metadata["size_mb"],
            "row_count": metadata["row_count"],
            "column_count": metadata["column_count"],
            "columns": metadata["columns"],
            "column_types": metadata["column_types"],
            "sample_rows": metadata["sample_rows"][:10],  # Limit to 10 rows in response
            "message": f"CSV has {metadata['row_count']} rows and {metadata['column_count']} columns. Use read_csv_chunk to read specific portions."
        }
        
        return json.dumps(response, indent=2)
        
    except Exception as e:
        logger.error(f"Error getting CSV metadata for file {file_id}: {e}")
        return json.dumps({"error": f"Error getting CSV metadata: {str(e)}"})


@tool
def read_csv_chunk(file_id: str, start_row: int = 0, num_rows: int = 100, columns: Optional[str] = None) -> str:
    """
    Read a window of rows from a CSV file by row index.

    The response is hard-capped at ~20,000 characters per call to protect the
    model's context. If the requested rows would exceed the cap, the row list
    is shrunk to fit and ``truncated_due_to_size`` + ``truncation_note`` are
    returned with the next ``start_row`` to call.

    **No data loss for specific lookups.** Asking for a single row
    (``num_rows=1``), a small range, or rows with narrow ``columns`` returns
    the exact data — the cap only kicks in on bulk reads of wide tables.
    For accurate full-file traversal, paginate with ``start_row`` until
    ``has_more_rows`` is false.

    Args:
        file_id: The ID of the uploaded CSV file.
        start_row: Starting row index (0-based, after header). Default is 0.
        num_rows: Number of rows to read. Default is 100. Larger values are
                  fine — the cap will trim and tell you the next start_row.
        columns: Optional comma-separated list of column names to read
                 (e.g., "event_name,timestamp"). Narrowing columns lets more
                 rows fit per response.

    Returns:
        JSON string containing the rows, ``has_more_rows``, ``next_start_row``,
        and (when the cap fired) a ``truncated_due_to_size`` flag with the
        ``next_start_row`` to call to continue.
    """
    try:
        file_data = FileAttachmentService.get_file(file_id)
        
        if not file_data:
            return json.dumps({"error": f"File with ID '{file_id}' not found"})
        
        if not (file_data.mime_type == "text/csv" or file_data.filename.lower().endswith(".csv")):
            return json.dumps({"error": f"File '{file_data.filename}' is not a CSV file"})
        
        column_list = None
        if columns:
            column_list = [col.strip() for col in columns.split(",")]
        
        logger.info(f"Reading CSV chunk from {file_data.filename}: rows {start_row}-{start_row + num_rows}")
        
        from app.utils.csv_utils import read_csv_chunk as read_chunk_util
        rows, has_more = read_chunk_util(
            file_data.content,
            start_row=start_row,
            num_rows=num_rows,
            columns=column_list
        )
        
        response = {
            "filename": file_data.filename,
            "file_id": file_id,
            "start_row": start_row,
            "rows_returned": len(rows),
            "has_more_rows": has_more,
            "next_start_row": start_row + num_rows if has_more else None,
            "rows": rows
        }

        return _truncate_rows_to_fit(response, MAX_CHUNK_RESPONSE_CHARS)

    except Exception as e:
        logger.error(f"Error reading CSV chunk for file {file_id}: {e}")
        return json.dumps({"error": f"Error reading CSV chunk: {str(e)}"})


@tool
def filter_csv_by_column(file_id: str, column_name: str, filter_values: str, max_results: int = 500) -> str:
    """
    Filter CSV rows where a column matches one of the supplied values.

    Use for value-based lookups — e.g. "rows where event_name is in
    ('login','signup')". The response is hard-capped at ~20,000 characters
    per call to protect the model's context. ``matches_found`` always reports
    the true count discovered up to ``max_results``, even when the row list
    is trimmed to fit the cap; ``truncated_due_to_size`` flags when trimming
    happened so the agent can narrow the query (fewer values, or call
    read_csv_chunk with specific row indices) to retrieve everything.

    **No data loss for narrow filters.** Asking for a value with a small
    number of matches returns the exact rows. The cap only kicks in when
    a single filter call would return more rows than fit.

    Args:
        file_id: The ID of the uploaded CSV file.
        column_name: Name of the column to filter on.
        filter_values: Comma-separated list of values to match
                       (e.g., "login,signup,purchase").
        max_results: Maximum number of matching rows to scan for. Default 500.

    Returns:
        JSON string with ``matches_found`` (true count up to max_results),
        ``rows`` (possibly trimmed to fit the cap), and (if trimmed) a
        ``truncated_due_to_size`` flag.
    """
    try:
        file_data = FileAttachmentService.get_file(file_id)
        
        if not file_data:
            return json.dumps({"error": f"File with ID '{file_id}' not found"})
        
        if not (file_data.mime_type == "text/csv" or file_data.filename.lower().endswith(".csv")):
            return json.dumps({"error": f"File '{file_data.filename}' is not a CSV file"})
        
        values_list = [val.strip() for val in filter_values.split(",")]
        
        logger.info(f"Filtering CSV {file_data.filename}: column={column_name}, values={values_list[:5]}")
        
        matching_rows = filter_csv_rows(
            file_data.content,
            filter_column=column_name,
            filter_values=values_list,
            max_results=max_results
        )
        
        response = {
            "filename": file_data.filename,
            "file_id": file_id,
            "filter_column": column_name,
            "filter_values": values_list,
            "matches_found": len(matching_rows),
            "matches_returned": len(matching_rows),
            "rows": matching_rows
        }

        return _truncate_rows_to_fit(response, MAX_CHUNK_RESPONSE_CHARS)

    except Exception as e:
        logger.error(f"Error filtering CSV for file {file_id}: {e}")
        return json.dumps({"error": f"Error filtering CSV: {str(e)}"})


@tool
def get_csv_column_summary(file_id: str) -> str:
    """
    Get a detailed summary of CSV columns including statistics and unique values.
    
    This provides information about each column's data type, null counts, and for
    categorical columns, the unique values. Useful for understanding data quality.
    
    Args:
        file_id: The ID of the uploaded CSV file
    
    Returns:
        JSON string containing column summaries and statistics
    """
    try:
        # Retrieve file from storage
        file_data = FileAttachmentService.get_file(file_id)
        
        if not file_data:
            return json.dumps({"error": f"File with ID '{file_id}' not found"})
        
        if not (file_data.mime_type == "text/csv" or file_data.filename.lower().endswith(".csv")):
            return json.dumps({"error": f"File '{file_data.filename}' is not a CSV file"})
        
        logger.info(f"Getting column summary for CSV: {file_data.filename}")
        
        # Get column summary using utility
        summary = get_csv_columns_summary(file_data.content)
        
        response = {
            "filename": file_data.filename,
            "file_id": file_id,
            "column_summaries": summary,
            "message": "This summary is based on a sample of the first 1000 rows"
        }
        
        return json.dumps(response, indent=2)
        
    except Exception as e:
        logger.error(f"Error getting column summary for file {file_id}: {e}")
        return json.dumps({"error": f"Error getting column summary: {str(e)}"})


@tool
def validate_instrumentation_data(
    data_file_id: str,
    spec_file_id: str,
    event_column: str = "event_name",
    param_columns: Optional[str] = None
) -> str:
    """
    Validate instrumentation data against a specification file.
    
    This tool is specifically designed for instrumentation validation use cases.
    It compares actual instrumentation data (from clickstream/analytics) against
    expected specifications to identify missing events, missing parameters, etc.
    
    Args:
        data_file_id: File ID of the instrumentation data CSV (e.g., clickstream data)
        spec_file_id: File ID of the specification CSV (defines expected events and parameters)
        event_column: Name of the column containing event names in data file. Default is "event_name".
        param_columns: Optional comma-separated list of columns to validate as parameters
    
    Returns:
        JSON string containing validation results showing matches, missing events, and issues
    """
    try:
        # Retrieve both files
        data_file = FileAttachmentService.get_file(data_file_id)
        spec_file = FileAttachmentService.get_file(spec_file_id)
        
        if not data_file:
            return json.dumps({"error": f"Data file with ID '{data_file_id}' not found"})
        if not spec_file:
            return json.dumps({"error": f"Spec file with ID '{spec_file_id}' not found"})
        
        logger.info(f"Validating instrumentation: data={data_file.filename}, spec={spec_file.filename}")
        
        # Extract metadata from both files
        data_metadata = extract_csv_metadata(data_file.content, sample_size=50)
        spec_metadata = extract_csv_metadata(spec_file.content, sample_size=None)  # Read entire spec
        
        # Get unique events from data (using chunk processing)
        from app.utils.csv_utils import read_csv_chunk as read_chunk_util
        
        unique_events_in_data = set()
        start_row = 0
        chunk_size = 1000
        
        while True:
            rows, has_more = read_chunk_util(
                data_file.content,
                start_row=start_row,
                num_rows=chunk_size,
                columns=[event_column] if event_column in data_metadata["columns"] else None
            )
            
            for row in rows:
                if event_column in row and row[event_column]:
                    unique_events_in_data.add(str(row[event_column]))
            
            if not has_more:
                break
            start_row += chunk_size
        
        # Get expected events from spec
        # Assume spec has columns like "event_name" or similar
        spec_event_column = None
        for col in spec_metadata["columns"]:
            if "event" in col.lower() and "name" in col.lower():
                spec_event_column = col
                break
        
        if not spec_event_column:
            # Try to guess
            spec_event_column = spec_metadata["columns"][0] if spec_metadata["columns"] else None
        
        expected_events = set()
        for row in spec_metadata.get("sample_rows", []):
            if spec_event_column and spec_event_column in row and row[spec_event_column]:
                expected_events.add(str(row[spec_event_column]))
        
        # Compare
        missing_events = expected_events - unique_events_in_data
        extra_events = unique_events_in_data - expected_events
        matched_events = unique_events_in_data & expected_events
        
        response = {
            "data_file": data_file.filename,
            "spec_file": spec_file.filename,
            "validation_summary": {
                "total_events_in_data": len(unique_events_in_data),
                "total_events_in_spec": len(expected_events),
                "matched_events": len(matched_events),
                "missing_from_data": len(missing_events),
                "not_in_spec": len(extra_events)
            },
            "matched_events": sorted(list(matched_events)),
            "missing_events": sorted(list(missing_events)),
            "extra_events_not_in_spec": sorted(list(extra_events)),
            "data_columns": data_metadata["columns"],
            "spec_columns": spec_metadata["columns"],
            "data_row_count": data_metadata["row_count"],
            "message": "This is a basic validation. Use get_csv_metadata and read_csv_chunk for detailed parameter validation."
        }
        
        return json.dumps(response, indent=2)
        
    except Exception as e:
        logger.error(f"Error validating instrumentation: {e}")
        return json.dumps({"error": f"Error validating instrumentation: {str(e)}"})

