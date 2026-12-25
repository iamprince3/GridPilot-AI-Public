from __future__ import annotations

from typing import Any
import csv
import json
import math
import re

import openpyxl

from src.project_paths import CLEANED_DIR as CLEANED_DATA_DIR, LOG_DIR, PROJECT_ROOT, RAW_DATA_DIR, relative_path


# ============================================================
# GRIDPILOT AI
# STEP 3 - CLEANING & NORMALIZATION ENGINE
# ============================================================
#
# Raw data:
#   data/raw/*.xlsx
#
# Processed data:
#   processed/cleaned/*.csv
#
# IMPORTANT:
#   - Raw Excel files are never modified.
#   - Missing values are NOT blindly replaced with zero.
#   - Data_Status is preserved.
#   - Society_ID is added.
#   - Timestamp is normalized.
#   - Numeric values are normalized.
#   - A cleaning log is generated.
#
# ============================================================


ENERGY_SHEET = "Energy_Data"


# ------------------------------------------------------------
# Expected source schema
# ------------------------------------------------------------

ENERGY_SHEET = "Energy_Data"


# ------------------------------------------------------------
# Expected source schema
# ------------------------------------------------------------

REQUIRED_COLUMNS = [
    "Timestamp",
    "Building_Load_kW",
    "Solar_Generation_kW",
    "Grid_Import_kW",
    "Grid_Export_kW",
    "Grid_Net_kW",
    "Battery_SOC_pct",
    "Battery_Charge_kW",
    "Battery_Discharge_kW",
    "EV_Charging_kW",
    "EV_Count_Charging",
    "EV_Fleet_Size",
    "Tariff_INR_per_kWh",
    "Temperature_degC",
    "Solar_Irradiance_W_m2",
    "Occupancy_pct",
    "Daily_Energy_kWh",
    "Peak_Demand_kW",
    "CO2_Emissions_kg",
    "Power_Factor",
    "Data_Status",
]


# ------------------------------------------------------------
# Numeric columns
# ------------------------------------------------------------

NUMERIC_COLUMNS = [
    "Building_Load_kW",
    "Solar_Generation_kW",
    "Grid_Import_kW",
    "Grid_Export_kW",
    "Grid_Net_kW",
    "Battery_SOC_pct",
    "Battery_Charge_kW",
    "Battery_Discharge_kW",
    "EV_Charging_kW",
    "EV_Count_Charging",
    "EV_Fleet_Size",
    "Tariff_INR_per_kWh",
    "Temperature_degC",
    "Solar_Irradiance_W_m2",
    "Occupancy_pct",
    "Daily_Energy_kWh",
    "Peak_Demand_kW",
    "CO2_Emissions_kg",
    "Power_Factor",
]


# ------------------------------------------------------------
# Columns that must not normally be negative
# ------------------------------------------------------------

NON_NEGATIVE_COLUMNS = [
    "Building_Load_kW",
    "Solar_Generation_kW",
    "Grid_Import_kW",
    "Grid_Export_kW",
    "Battery_Charge_kW",
    "Battery_Discharge_kW",
    "EV_Charging_kW",
    "EV_Count_Charging",
    "EV_Fleet_Size",
    "Tariff_INR_per_kWh",
    "Solar_Irradiance_W_m2",
    "Daily_Energy_kWh",
    "Peak_Demand_kW",
    "CO2_Emissions_kg",
]


# ------------------------------------------------------------
# Output schema
#
# Society_ID is added by GridPilot.
# ------------------------------------------------------------

OUTPUT_COLUMNS = [
    "Society_ID",
    *REQUIRED_COLUMNS,
]


def discover_files() -> list[Path]:
    """Find all source Excel files."""

    if not RAW_DATA_DIR.exists():
        raise FileNotFoundError(
            f"Raw data directory not found: {RAW_DATA_DIR}"
        )

    files = sorted(RAW_DATA_DIR.glob("*.xlsx"))

    if not files:
        raise FileNotFoundError(
            f"No Excel files found in: {RAW_DATA_DIR}"
        )

    return files


def detect_society_id(file_path: Path) -> str:
    """Extract Society_A/B/C/D from filename."""

    match = re.search(
        r"(Society_[A-Za-z0-9]+)",
        file_path.stem,
        re.IGNORECASE,
    )

    if match:
        return match.group(1)

    return file_path.stem


def is_missing(value: Any) -> bool:
    """Check whether a value is missing."""

    if value is None:
        return True

    if isinstance(value, float):
        if math.isnan(value):
            return True

    if isinstance(value, str):
        if not value.strip():
            return True

    return False


def normalize_number(value: Any) -> Any:
    """
    Convert numeric values to clean Python numbers.

    Missing values remain empty.

    We do NOT convert missing values to zero.
    """

    if is_missing(value):
        return ""

    if isinstance(value, bool):
        return int(value)

    if isinstance(value, (int, float)):
        if isinstance(value, float):
            if math.isnan(value) or math.isinf(value):
                return ""

        return value

    if isinstance(value, str):

        text = value.strip()

        if not text:
            return ""

        try:
            number = float(text)

            if math.isnan(number) or math.isinf(number):
                return ""

            # Store integer-looking values as integers.
            if number.is_integer():
                return int(number)

            return number

        except ValueError:
            return text

    return value


def normalize_timestamp(value: Any) -> str:
    """
    Convert datetime values into ISO-like strings.

    Example:
        2020-01-01 00:00:00
        ->
        2020-01-01T00:00:00
    """

    if is_missing(value):
        return ""

    if hasattr(value, "isoformat"):

        return value.isoformat(
            timespec="seconds"
        )

    return str(value).strip()


def normalize_status(value: Any) -> str:
    """Normalize Data_Status text."""

    if is_missing(value):
        return "Missing"

    return str(value).strip().capitalize()


def validate_row(
    row: list[Any],
    header_index: dict[str, int],
) -> dict[str, int]:
    """
    Identify issues in one row.

    This function does NOT modify the row.
    """

    issues = {
        "missing_cells": 0,
        "invalid_numeric": 0,
        "negative_values": 0,
        "range_errors": 0,
    }

    for column in REQUIRED_COLUMNS:

        index = header_index[column]

        value = row[index] if index < len(row) else None

        if is_missing(value):
            issues["missing_cells"] += 1

    # Numeric validation
    for column in NUMERIC_COLUMNS:

        index = header_index[column]

        value = row[index] if index < len(row) else None

        if is_missing(value):
            continue

        normalized = normalize_number(value)

        if isinstance(normalized, str):

            try:
                float(normalized)

            except ValueError:
                issues["invalid_numeric"] += 1

    # Negative checks
    for column in NON_NEGATIVE_COLUMNS:

        index = header_index[column]

        value = row[index] if index < len(row) else None

        number = normalize_number(value)

        if isinstance(number, (int, float)):

            if number < 0:
                issues["negative_values"] += 1

    # Battery SOC
    soc = normalize_number(
        row[header_index["Battery_SOC_pct"]]
    )

    if isinstance(soc, (int, float)):

        if not 0 <= soc <= 100:
            issues["range_errors"] += 1

    # Occupancy
    occupancy = normalize_number(
        row[header_index["Occupancy_pct"]]
    )

    if isinstance(occupancy, (int, float)):

        if not 0 <= occupancy <= 100:
            issues["range_errors"] += 1

    # Power factor
    power_factor = normalize_number(
        row[header_index["Power_Factor"]]
    )

    if isinstance(power_factor, (int, float)):

        if not 0 <= power_factor <= 1:
            issues["range_errors"] += 1

    return issues


def clean_row(
    row: list[Any],
    header_index: dict[str, int],
    society_id: str,
) -> list[Any]:
    """
    Convert one raw row into the standardized GridPilot row.
    """

    output = [society_id]

    for column in REQUIRED_COLUMNS:

        index = header_index[column]

        value = (
            row[index]
            if index < len(row)
            else None
        )

        if column == "Timestamp":

            cleaned_value = normalize_timestamp(value)

        elif column == "Data_Status":

            cleaned_value = normalize_status(value)

        elif column in NUMERIC_COLUMNS:

            cleaned_value = normalize_number(value)

        else:

            if is_missing(value):
                cleaned_value = ""
            else:
                cleaned_value = str(value).strip()

        output.append(cleaned_value)

    return output


def clean_workbook(file_path: Path) -> dict:
    """
    Clean one society workbook and write a CSV.

    The source workbook is never modified.
    """

    society_id = detect_society_id(file_path)

    print("\n" + "=" * 70)
    print(f"CLEANING: {file_path.name}")
    print(f"SOCIETY:  {society_id}")
    print("=" * 70)

    workbook = openpyxl.load_workbook(
        filename=file_path,
        read_only=True,
        data_only=True,
    )

    try:

        if ENERGY_SHEET not in workbook.sheetnames:
            raise ValueError(
                f"Missing sheet: {ENERGY_SHEET}"
            )

        sheet = workbook[ENERGY_SHEET]

        rows = sheet.iter_rows(values_only=True)

        try:
            header_row = next(rows)

        except StopIteration:
            raise ValueError(
                "Energy_Data sheet is empty."
            )

        headers = [
            str(value).strip()
            if value is not None
            else ""
            for value in header_row
        ]

        header_index = {
            column: index
            for index, column in enumerate(headers)
        }

        missing_columns = [
            column
            for column in REQUIRED_COLUMNS
            if column not in header_index
        ]

        if missing_columns:

            raise ValueError(
                "Missing required columns: "
                + ", ".join(missing_columns)
            )

        CLEANED_DATA_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        output_file = (
            CLEANED_DATA_DIR
            / f"{society_id}_cleaned.csv"
        )

        # ----------------------------------------------------
        # Statistics
        # ----------------------------------------------------

        total_rows = 0

        missing_cells = 0
        invalid_numeric = 0
        negative_values = 0
        range_errors = 0

        status_counts: dict[str, int] = {}

        # ----------------------------------------------------
        # Write processed CSV
        # ----------------------------------------------------

        with output_file.open(
            "w",
            newline="",
            encoding="utf-8-sig",
        ) as csv_file:

            writer = csv.writer(csv_file)

            writer.writerow(
                OUTPUT_COLUMNS
            )

            for raw_row in rows:

                row = list(raw_row)

                # Ensure row length is sufficient.
                if len(row) < len(headers):

                    row.extend(
                        [None]
                        * (
                            len(headers)
                            - len(row)
                        )
                    )

                # --------------------------------------------
                # Validate before cleaning
                # --------------------------------------------

                issues = validate_row(
                    row,
                    header_index,
                )

                missing_cells += issues[
                    "missing_cells"
                ]

                invalid_numeric += issues[
                    "invalid_numeric"
                ]

                negative_values += issues[
                    "negative_values"
                ]

                range_errors += issues[
                    "range_errors"
                ]

                # --------------------------------------------
                # Clean row
                # --------------------------------------------

                cleaned = clean_row(
                    row,
                    header_index,
                    society_id,
                )

                writer.writerow(cleaned)

                total_rows += 1

                # --------------------------------------------
                # Status statistics
                # --------------------------------------------

                status = cleaned[
                    OUTPUT_COLUMNS.index(
                        "Data_Status"
                    )
                ]

                status_counts[status] = (
                    status_counts.get(status, 0)
                    + 1
                )

                # --------------------------------------------
                # Progress indicator
                # --------------------------------------------

                if total_rows % 25000 == 0:

                    print(
                        f"Processed rows: "
                        f"{total_rows:,}"
                    )

        report = {
            "society_id": society_id,
            "source_file": file_path.name,
            "output_file": relative_path(output_file),
            "rows_processed": total_rows,
            "output_columns": len(
                OUTPUT_COLUMNS
            ),
            "issues_detected": {
                "missing_cells": missing_cells,
                "invalid_numeric": invalid_numeric,
                "negative_values": negative_values,
                "range_errors": range_errors,
            },
            "data_status_distribution": status_counts,
        }

        print(
            f"\nRows processed: {total_rows:,}"
        )

        print(
            f"Output: {output_file}"
        )

        print(
            f"Missing cells detected: "
            f"{missing_cells:,}"
        )

        print(
            f"Invalid numeric values: "
            f"{invalid_numeric:,}"
        )

        print(
            f"Negative-value issues: "
            f"{negative_values:,}"
        )

        print(
            f"Range issues: "
            f"{range_errors:,}"
        )

        return report

    finally:

        workbook.close()


def save_log(
    reports: list[dict],
) -> Path:
    """Save cleaning summary."""

    LOG_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    total_rows = sum(
        report["rows_processed"]
        for report in reports
    )

    total_missing = sum(
        report["issues_detected"][
            "missing_cells"
        ]
        for report in reports
    )

    total_invalid_numeric = sum(
        report["issues_detected"][
            "invalid_numeric"
        ]
        for report in reports
    )

    total_negative = sum(
        report["issues_detected"][
            "negative_values"
        ]
        for report in reports
    )

    total_range_errors = sum(
        report["issues_detected"][
            "range_errors"
        ]
        for report in reports
    )

    summary = {
        "project": "GridPilot AI",
        "step": "Cleaning and Normalization",
        "societies_processed": len(
            reports
        ),
        "total_rows_processed": total_rows,
        "total_issues_detected": {
            "missing_cells": total_missing,
            "invalid_numeric": (
                total_invalid_numeric
            ),
            "negative_values": total_negative,
            "range_errors": total_range_errors,
        },
        "societies": reports,
    }

    log_file = (
        LOG_DIR
        / "cleaning_summary.json"
    )

    with log_file.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            summary,
            file,
            indent=2,
            ensure_ascii=False,
        )

    return log_file


def main() -> None:

    print("=" * 70)
    print(
        "GRIDPILOT AI - CLEANING & NORMALIZATION"
    )
    print("=" * 70)

    files = discover_files()

    print(
        f"\nSource files discovered: "
        f"{len(files)}"
    )

    reports = []

    for file_path in files:

        report = clean_workbook(
            file_path
        )

        reports.append(report)

    log_file = save_log(
        reports
    )

    total_rows = sum(
        report["rows_processed"]
        for report in reports
    )

    print("\n" + "=" * 70)
    print("CLEANING COMPLETE")
    print("=" * 70)

    print(
        f"Societies processed: "
        f"{len(reports)}"
    )

    print(
        f"Total rows processed: "
        f"{total_rows:,}"
    )

    print(
        "\nProcessed files:"
    )

    for report in reports:

        print(
            f"  - {report['output_file']}"
        )

    print(
        f"\nCleaning log:"
        f"\n  {log_file}"
    )

    print("=" * 70)


if __name__ == "__main__":
    main()
