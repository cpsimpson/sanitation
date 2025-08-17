import argparse
import csv
from dataclasses import dataclass
from typing import List, Optional, Tuple

import pandas as pd


"""
qualtrics_column_dictionary.py

Generate a human-readable column dictionary for a Qualtrics CSV export.

Qualtrics CSVs typically have two header rows:
- Row 1: Variable names / short labels
- Row 2: Question text or more descriptive labels

This script attempts to read those two rows and, for each data column, produce:
- column_name: the variable/short name (from header row 1)
- header_text: the long label/question text (from header row 2, if present)
- inferred_type: best-guess field type based on known Qualtrics metadata fields,
                 column name patterns, question text, and sample values
- description: a human-readable description of what the field contains

Usage:
    python qualtrics_column_dictionary.py --input results.csv --output dictionary.csv
"""


META_FIELD_MAP = {
    # Common Qualtrics system/metadata fields
    "StartDate": ("datetime", "Timestamp when the respondent started the survey."),
    "EndDate": ("datetime", "Timestamp when the respondent finished the survey."),
    "Status": ("categorical", "Qualtrics response status (e.g., 0=Preview, 1=Complete, etc.)."),
    "IPAddress": ("text", "IP address captured by Qualtrics (if enabled)."),
    "Progress": ("numeric", "Percent completion at the time of submission."),
    "Duration (in seconds)": ("duration_seconds", "Time the survey was open for the respondent, in seconds."),
    "Finished": ("boolean", "Whether the respondent finished the survey."),
    "RecordedDate": ("datetime", "Timestamp when the response was recorded by Qualtrics."),
    "ResponseId": ("text", "Qualtrics-assigned unique response identifier."),
    "RecipientLastName": ("text", "Recipient last name (distribution metadata)."),
    "RecipientFirstName": ("text", "Recipient first name (distribution metadata)."),
    "RecipientEmail": ("text", "Recipient email (distribution metadata)."),
    "ExternalReference": ("text", "External reference or link ID if distribution used one."),
    "LocationLatitude": ("numeric", "Latitude of respondent location (if location capture enabled)."),
    "LocationLongitude": ("numeric", "Longitude of respondent location (if location capture enabled)."),
    "DistributionChannel": ("categorical", "How the response was collected (e.g., anonymous link, email)."),
    "UserLanguage": ("categorical", "Respondent language setting."),
}


@dataclass
class ColumnInfo:
    column_name: str
    header_text: str
    inferred_type: str
    description: str


def _safe_str(x) -> str:
    if x is None:
        return ""
    return str(x)


def read_qualtrics_headers(path: str) -> Tuple[List[str], List[str], pd.DataFrame]:
    """
    Attempt to read a Qualtrics CSV with two header rows.
    Returns (row1_names, row2_labels, data_df)
    - row1_names: first header row values (variable/short names)
    - row2_labels: second header row values (long labels/question texts), may be empty strings if not present
    - data_df: dataframe of the data rows (with simple single-level columns using row1_names)
    """
    # First try: MultiIndex header with two rows
    try:
        df_multi = pd.read_csv(path, header=[0, 1])
        # Columns is a MultiIndex of tuples (row1, row2)
        row1 = [c[0] for c in df_multi.columns]
        row2 = [c[1] for c in df_multi.columns]
        # Simplify to single-level columns using row1
        df = pd.DataFrame(df_multi)
        df.columns = row1
        return row1, row2, df
    except Exception:
        # Fallback 1: read no header, then manually split first two rows
        df_raw = pd.read_csv(path, header=None)
        if len(df_raw) >= 2:
            row1 = [_safe_str(v) for v in list(df_raw.iloc[0])]
            row2 = [_safe_str(v) for v in list(df_raw.iloc[1])]
            # Build data from row 3 onward, using row1 as column names
            data = df_raw.iloc[2:].reset_index(drop=True)
            data.columns = row1
            return row1, row2, data
        else:
            # Fallback 2: standard single header
            df = pd.read_csv(path)
            row1 = list(df.columns)
            row2 = [""] * len(row1)
            return row1, row2, df


def parse_header_context(header_text: str) -> Tuple[str, Optional[str]]:
    """
    Try to split a Qualtrics header/label like:
      "Q1 - Satisfaction with product - Very satisfied"
    into (question_stem, choice_label)
    If no " - " delimiter, return (header_text, None).
    """
    if not header_text:
        return "", None
    parts = [p.strip() for p in header_text.split(" - ") if p is not None]
    if len(parts) >= 2:
        stem = parts[0]
        choice = " - ".join(parts[1:]) if len(parts) > 1 else None
        return stem, (choice or None)
    return header_text.strip(), None


def infer_type(col_name: str, header_text: str, series: pd.Series) -> str:
    # Direct metadata mapping by exact match on header_text or column_name
    if header_text in META_FIELD_MAP:
        return META_FIELD_MAP[header_text][0]
    if col_name in META_FIELD_MAP:
        return META_FIELD_MAP[col_name][0]

    name_l = col_name.lower()
    head_l = (header_text or "").lower()

    # Text-entry suffix/patterns used by Qualtrics
    if name_l.endswith("_text") or "open text" in head_l or "text entry" in head_l:
        return "text"

    # Likely datetime
    if "date" in name_l or "date" in head_l:
        return "datetime"

    # Duration
    if "duration" in name_l or "duration" in head_l:
        return "duration_seconds"

    # Geo
    if "latitude" in name_l or "longitude" in name_l:
        return "numeric"

    # Boolean detection from values
    try:
        unique_vals = set([str(v).strip().lower() for v in series.dropna().unique()])
    except Exception:
        unique_vals = set()
    bool_like = {"true", "false", "0", "1", "yes", "no"}
    if unique_vals and unique_vals.issubset(bool_like):
        return "boolean"

    # Numeric detection
    if pd.api.types.is_numeric_dtype(series):
        # If few distinct integers, might be categorical codes
        try:
            nunique = series.dropna().nunique()
        except Exception:
            nunique = None
        if nunique is not None and nunique <= 10:
            return "categorical_code"
        return "numeric"

    # Categorical vs text: if few unique values, categorical; else text
    try:
        nunique = series.dropna().nunique()
        if nunique <= 10:
            return "categorical"
    except Exception:
        pass

    # Default
    return "text"


def build_description(col_name: str, header_text: str, inferred_type: str) -> str:
    # If metadata known, return predefined description
    if header_text in META_FIELD_MAP:
        return META_FIELD_MAP[header_text][1]
    if col_name in META_FIELD_MAP:
        return META_FIELD_MAP[col_name][1]

    stem, choice = parse_header_context(header_text or col_name)

    # Tailored descriptions by type
    if inferred_type == "boolean" and choice:
        return f"Indicator (True/False) for the choice '{choice}' for question '{stem}'."
    if inferred_type in {"categorical", "categorical_code"} and choice:
        return f"Response for question '{stem}': selected choice '{choice}'."
    if inferred_type == "duration_seconds":
        return f"Duration in seconds for '{stem}'."
    if inferred_type == "datetime":
        return f"Date/time value for '{stem}'."
    if inferred_type == "numeric" and choice:
        return f"Numeric response for '{stem}' (choice '{choice}')."
    if inferred_type == "numeric":
        return f"Numeric response for '{stem}'."
    if inferred_type == "text" and col_name.lower().endswith("_text"):
        return f"Free-text entry associated with question '{stem}'."
    if inferred_type == "text":
        return f"Free-text or string response for '{stem}'."

    # Fallback
    if choice:
        return f"Response for question '{stem}' (choice '{choice}')."
    return f"Response for question '{stem}'."


def build_dictionary(input_csv: str) -> List[ColumnInfo]:
    row1, row2, df = read_qualtrics_headers(input_csv)

    # Ensure equal length
    if len(row2) < len(row1):
        row2 = row2 + [""] * (len(row1) - len(row2))

    infos: List[ColumnInfo] = []
    for idx, col_name in enumerate(row1):
        header_text = _safe_str(row2[idx]) if idx < len(row2) else ""
        # Some Qualtrics exports may leave header_text empty; in that case, use col_name
        if not header_text:
            header_text = _safe_str(col_name)

        # Use positional access to avoid ambiguity if duplicate column names exist
        series = df.iloc[:, idx] if idx < df.shape[1] else pd.Series(dtype=object)
        inferred = infer_type(_safe_str(col_name), _safe_str(header_text), series)
        desc = build_description(_safe_str(col_name), _safe_str(header_text), inferred)

        infos.append(ColumnInfo(
            column_name=_safe_str(col_name),
            header_text=_safe_str(header_text),
            inferred_type=inferred,
            description=desc,
        ))

    return infos


def write_dictionary(infos: List[ColumnInfo], output_csv: str) -> None:
    with open(output_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["column_name", "header_text", "inferred_type", "description"])
        for info in infos:
            w.writerow([info.column_name, info.header_text, info.inferred_type, info.description])


def main():
    ap = argparse.ArgumentParser(description="Generate a column dictionary from a Qualtrics CSV export.")
    ap.add_argument("--input", required=True, help="Path to Qualtrics CSV export")
    ap.add_argument("--output", required=True, help="Path to write the dictionary CSV")
    args = ap.parse_args()

    infos = build_dictionary(args.input)
    write_dictionary(infos, args.output)
    print(f"Wrote column dictionary to: {args.output}")


if __name__ == "__main__":
    main()
