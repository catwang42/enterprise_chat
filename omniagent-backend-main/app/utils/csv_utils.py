"""
CSV utilities for efficient handling of large CSV files.

This module provides utilities for extracting metadata and processing CSV files
in chunks to avoid loading large files entirely into memory or context.
"""

import csv
import io
import logging
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

logger = logging.getLogger(__name__)


def extract_csv_metadata(file_content: bytes, sample_size: int = 20) -> Dict[str, Any]:
    """
    Extract metadata and a small sample from a CSV file without loading it entirely.
    
    Args:
        file_content: Raw bytes of the CSV file
        sample_size: Number of rows to include in the sample (default: 20)
    
    Returns:
        Dictionary containing metadata:
        - filename: Name of the file
        - size_bytes: Size in bytes
        - size_mb: Size in MB
        - row_count: Total number of rows (approximate)
        - column_count: Number of columns
        - columns: List of column names
        - column_types: Dictionary of column name to inferred data type
        - sample_rows: List of first N rows as dictionaries
        - has_header: Whether the CSV has a header row
    """
    try:
        content_io = io.BytesIO(file_content)
        size_bytes = len(file_content)
        size_mb = size_bytes / (1024 * 1024)
        
        # Read header and small sample
        df_sample = pd.read_csv(content_io, nrows=sample_size)
        
        # Extract metadata
        columns = list(df_sample.columns)
        column_count = len(columns)
        
        # Infer data types from sample
        column_types = {}
        for col in columns:
            dtype = str(df_sample[col].dtype)
            column_types[col] = dtype
        
        # Estimate total rows by counting newlines
        content_io.seek(0)
        content_str = content_io.read().decode("utf-8", errors="ignore")
        row_count = content_str.count("\n")
        if row_count > 0:
            row_count -= 1  # Subtract header row
        
        # Get sample rows as list of dicts
        sample_rows = df_sample.head(sample_size).to_dict('records')
        
        metadata = {
            "size_bytes": size_bytes,
            "size_mb": round(size_mb, 2),
            "row_count": row_count,
            "column_count": column_count,
            "columns": columns,
            "column_types": column_types,
            "sample_rows": sample_rows,
            "has_header": True
        }
        
        logger.info(f"Extracted CSV metadata: {row_count} rows, {column_count} columns, {size_mb:.2f}MB")
        return metadata
        
    except Exception as e:
        logger.error(f"Error extracting CSV metadata: {e}")
        raise


def read_csv_chunk(
    file_content: bytes,
    start_row: int = 0,
    num_rows: int = 100,
    columns: Optional[List[str]] = None
) -> Tuple[List[Dict[str, Any]], bool]:
    """
    Read a specific chunk of rows from a CSV file.
    
    Args:
        file_content: Raw bytes of the CSV file
        start_row: Starting row index (0-based, after header)
        num_rows: Number of rows to read
        columns: Optional list of specific columns to read (None = all columns)
    
    Returns:
        Tuple of (rows as list of dicts, has_more_rows boolean)
    """
    try:
        content_io = io.BytesIO(file_content)
        
        # Read the specific chunk
        if columns:
            df_chunk = pd.read_csv(
                content_io,
                skiprows=range(1, start_row + 1) if start_row > 0 else None,
                nrows=num_rows,
                usecols=columns
            )
        else:
            df_chunk = pd.read_csv(
                content_io,
                skiprows=range(1, start_row + 1) if start_row > 0 else None,
                nrows=num_rows
            )
        
        rows = df_chunk.to_dict('records')
        
        # Check if there are more rows
        content_io.seek(0)
        # Try to read one more row beyond our chunk
        try:
            df_test = pd.read_csv(
                content_io,
                skiprows=range(1, start_row + num_rows + 1) if (start_row + num_rows) > 0 else None,
                nrows=1
            )
            has_more = len(df_test) > 0
        except Exception:
            has_more = False
        
        return rows, has_more
        
    except Exception as e:
        logger.error(f"Error reading CSV chunk (start={start_row}, num={num_rows}): {e}")
        raise


def filter_csv_rows(
    file_content: bytes,
    filter_column: str,
    filter_values: List[Any],
    max_results: int = 1000
) -> List[Dict[str, Any]]:
    """
    Filter CSV rows based on column values.
    
    Args:
        file_content: Raw bytes of the CSV file
        filter_column: Column name to filter on
        filter_values: List of values to match
        max_results: Maximum number of results to return
    
    Returns:
        List of matching rows as dictionaries
    """
    try:
        content_io = io.BytesIO(file_content)
        
        # Read CSV in chunks to avoid loading everything
        chunk_size = 5000
        matching_rows = []
        
        for chunk in pd.read_csv(content_io, chunksize=chunk_size):
            if filter_column not in chunk.columns:
                raise ValueError(f"Column '{filter_column}' not found in CSV")
            
            # Filter rows
            filtered = chunk[chunk[filter_column].isin(filter_values)]
            matching_rows.extend(filtered.to_dict('records'))
            
            # Stop if we have enough results
            if len(matching_rows) >= max_results:
                matching_rows = matching_rows[:max_results]
                break
        
        logger.info(f"Filtered CSV: found {len(matching_rows)} matching rows")
        return matching_rows
        
    except Exception as e:
        logger.error(f"Error filtering CSV rows: {e}")
        raise


def get_csv_columns_summary(file_content: bytes) -> Dict[str, Any]:
    """
    Get a summary of CSV columns including unique values and statistics.
    
    Args:
        file_content: Raw bytes of the CSV file
    
    Returns:
        Dictionary with column summaries
    """
    try:
        content_io = io.BytesIO(file_content)
        
        # Read a sample for analysis
        df = pd.read_csv(content_io, nrows=1000)
        
        summary = {}
        for col in df.columns:
            col_summary = {
                "dtype": str(df[col].dtype),
                "non_null_count": int(df[col].count()),
                "null_count": int(df[col].isnull().sum()),
            }
            
            # Add statistics based on type
            if df[col].dtype in ['int64', 'float64']:
                col_summary.update({
                    "min": float(df[col].min()) if not pd.isna(df[col].min()) else None,
                    "max": float(df[col].max()) if not pd.isna(df[col].max()) else None,
                    "mean": float(df[col].mean()) if not pd.isna(df[col].mean()) else None,
                })
            else:
                # For string/object columns
                unique_count = df[col].nunique()
                col_summary["unique_count"] = int(unique_count)
                
                # If not too many unique values, list them
                if unique_count <= 20:
                    col_summary["unique_values"] = df[col].unique().tolist()
            
            summary[col] = col_summary
        
        return summary
        
    except Exception as e:
        logger.error(f"Error getting CSV column summary: {e}")
        raise

