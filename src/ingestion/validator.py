from __future__ import annotations

from pathlib import Path
from typing import Any
import json
import math
import re

import openpyxl

from src.project_paths import PROJECT_ROOT, RAW_DATA_DIR, VALIDATION_DIR


# ============================================================
# GRIDPILOT AI - DATA QUALITY VALIDATOR
# ============================================================
# Purpose:
#   Validate large Society energy datasets without modifying
#   the original Excel files.
#
# Checks:
#   1. Required sheet
#   2. Required columns
#   3. Missing values
#   4. Duplicate timestamps
#   5. Invalid timestamps
#   6. Timestamp gaps
#   7. Numeric value validity
#   8. Battery SOC range
#   9. Power factor range
#  10. Data_Status distribution
#  11. Basic energy consistency checks
#
# Output:
#   processed/validation/
#       Society_A_validation.json
#       Society_B_validation.json
#       Society_C_validation.json
#       Society_D_validation.json
#       validation_summary.json
#
# IMPORTANT:
#   Raw files are READ ONLY.
# ============================================================

ENERGY_SHEET = "Energy_Data"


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


def discover_excel_files() -> list[Path]:
    """Find all Excel files in the raw data directory."""

    if not RAW_DATA_DIR.exists():
        raise FileNotFoundError(
            f"Raw data directory does not exist: {RAW_DATA_DIR}"
        )

    files = sorted(RAW_DATA_DIR.glob("*.xlsx"))

    if not files:
        raise FileNotFoundError(
            f"No .xlsx files found in {RAW_DATA_DIR}"
        )

    return files


def detect_society_id(file_path: Path) -> str:
    """Extract Society_A, Society_B, etc. from the filename."""

    match = re.search(
        r"(Society_[A-Za-z0-9]+)",
        file_path.stem,
        re.IGNORECASE,
    )

    if match:
        return match.group(1)

    return file_path.stem


def is_missing(value: Any) -> bool:
    """Return True for empty/NaN values."""

    if value is None:
        return True

    if isinstance(value, float) and math.isnan(value):
        return True

    if isinstance(value, str) and not value.strip():
        return True

    return False


def to_float(value: Any) -> float | None:
    """Safely convert a value to float."""

    if is_missing(value):
        return None

    try:
        number = float(value)

        if math.isnan(number) or math.isinf(number):
            return None

        return number

    except (TypeError, ValueError):
        return None


def validate_workbook(file_path: Path) -> dict:
    """
    Validate one society workbook.

    The workbook is opened in read-only mode so the complete
    dataset does not have to be loaded into memory.
    """

    society_id = detect_society_id(file_path)

    print("\n" + "=" * 70)
    print(f"VALIDATING: {file_path.name}")
    print(f"SOCIETY:    {society_id}")
    print("=" * 70)

    workbook = openpyxl.load_workbook(
        filename=file_path,
        read_only=True,
        data_only=True,
    )

    try:
        if ENERGY_SHEET not in workbook.sheetnames:
            raise ValueError(
                f"Missing required sheet: {ENERGY_SHEET}"
            )

        sheet = workbook[ENERGY_SHEET]

        rows = sheet.iter_rows(values_only=True)

        try:
            header_row = next(rows)
        except StopIteration:
            raise ValueError("Energy_Data sheet is empty.")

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
                "Required columns are missing: "
                + ", ".join(missing_columns)
            )

        # ----------------------------------------------------
        # Counters
        # ----------------------------------------------------

        total_rows = 0
        invalid_timestamp_count = 0
        duplicate_timestamp_count = 0
        timestamp_gap_count = 0

        missing_counts = {
            column: 0
            for column in REQUIRED_COLUMNS
        }

        invalid_numeric_counts = {
            column: 0
            for column in NUMERIC_COLUMNS
        }

        negative_counts = {
            column: 0
            for column in NON_NEGATIVE_COLUMNS
        }

        soc_out_of_range = 0
        occupancy_out_of_range = 0
        power_factor_out_of_range = 0

        grid_balance_warning_count = 0

        data_status_counts: dict[str, int] = {}

        unique_timestamps: set = set()

        previous_timestamp = None

        min_timestamp = None
        max_timestamp = None

        # ----------------------------------------------------
        # Row-by-row validation
        # ----------------------------------------------------

        for row in rows:

            total_rows += 1

            # Ensure row length matches headers.
            row_values = list(row)

            if len(row_values) < len(headers):
                row_values.extend(
                    [None] * (len(headers) - len(row_values))
                )

            # -----------------------------------------------
            # Missing value checks
            # -----------------------------------------------

            for column in REQUIRED_COLUMNS:

                index = header_index[column]

                value = row_values[index]

                if is_missing(value):
                    missing_counts[column] += 1

            # -----------------------------------------------
            # Timestamp validation
            # -----------------------------------------------

            timestamp = row_values[
                header_index["Timestamp"]
            ]

            if is_missing(timestamp):

                invalid_timestamp_count += 1

            else:

                # Excel/openpyxl normally returns datetime.
                if hasattr(timestamp, "year"):

                    if timestamp in unique_timestamps:
                        duplicate_timestamp_count += 1

                    unique_timestamps.add(timestamp)

                    if (
                        min_timestamp is None
                        or timestamp < min_timestamp
                    ):
                        min_timestamp = timestamp

                    if (
                        max_timestamp is None
                        or timestamp > max_timestamp
                    ):
                        max_timestamp = timestamp

                    # Expected interval = 15 minutes.
                    if previous_timestamp is not None:

                        difference = (
                            timestamp - previous_timestamp
                        ).total_seconds()

                        if difference != 900:
                            timestamp_gap_count += 1

                    previous_timestamp = timestamp

                else:

                    invalid_timestamp_count += 1

            # -----------------------------------------------
            # Numeric validation
            # -----------------------------------------------

            numeric_values: dict[str, float | None] = {}

            for column in NUMERIC_COLUMNS:

                value = row_values[
                    header_index[column]
                ]

                number = to_float(value)

                numeric_values[column] = number

                if not is_missing(value) and number is None:
                    invalid_numeric_counts[column] += 1

            # -----------------------------------------------
            # Negative-value checks
            # -----------------------------------------------

            for column in NON_NEGATIVE_COLUMNS:

                number = numeric_values.get(column)

                if number is not None and number < 0:
                    negative_counts[column] += 1

            # -----------------------------------------------
            # Battery SOC
            # -----------------------------------------------

            soc = numeric_values.get("Battery_SOC_pct")

            if soc is not None and not 0 <= soc <= 100:
                soc_out_of_range += 1

            # -----------------------------------------------
            # Occupancy
            # -----------------------------------------------

            occupancy = numeric_values.get("Occupancy_pct")

            if occupancy is not None and not 0 <= occupancy <= 100:
                occupancy_out_of_range += 1

            # -----------------------------------------------
            # Power factor
            # -----------------------------------------------

            power_factor = numeric_values.get("Power_Factor")

            if power_factor is not None and not 0 <= power_factor <= 1:
                power_factor_out_of_range += 1

            # -----------------------------------------------
            # Data status
            # -----------------------------------------------

            status = row_values[
                header_index["Data_Status"]
            ]

            if is_missing(status):
                status_key = "MISSING"
            else:
                status_key = str(status).strip()

            data_status_counts[status_key] = (
                data_status_counts.get(status_key, 0) + 1
            )

            # -----------------------------------------------
            # Basic grid balance warning
            #
            # Approximate relationship:
            #
            # Grid_Net =
            #     Grid_Import - Grid_Export
            #
            # This is a warning, not an automatic error,
            # because source datasets may use different
            # sign/rounding conventions.
            # -----------------------------------------------

            grid_import = numeric_values.get("Grid_Import_kW")
            grid_export = numeric_values.get("Grid_Export_kW")
            grid_net = numeric_values.get("Grid_Net_kW")

            if (
                grid_import is not None
                and grid_export is not None
                and grid_net is not None
            ):

                expected_net = grid_import - grid_export

                if abs(expected_net - grid_net) > 0.05:
                    grid_balance_warning_count += 1

        # ----------------------------------------------------
        # Build report
        # ----------------------------------------------------

        report = {
            "society_id": society_id,
            "filename": file_path.name,
            "sheet": ENERGY_SHEET,
            "total_rows": total_rows,
            "column_count": len(headers),
            "columns": headers,
            "time_range": {
                "start": (
                    min_timestamp.isoformat()
                    if min_timestamp is not None
                    else None
                ),
                "end": (
                    max_timestamp.isoformat()
                    if max_timestamp is not None
                    else None
                ),
            },
            "missing_values": missing_counts,
            "timestamp": {
                "invalid": invalid_timestamp_count,
                "duplicates": duplicate_timestamp_count,
                "interval_gaps": timestamp_gap_count,
                "expected_interval_minutes": 15,
            },
            "numeric_validation": {
                "invalid_values": invalid_numeric_counts,
                "negative_values": negative_counts,
            },
            "range_validation": {
                "battery_soc_out_of_range": soc_out_of_range,
                "occupancy_out_of_range": occupancy_out_of_range,
                "power_factor_out_of_range": power_factor_out_of_range,
            },
            "data_status_distribution": data_status_counts,
            "energy_consistency": {
                "grid_balance_warnings": grid_balance_warning_count,
                "formula": "Grid_Net_kW ≈ Grid_Import_kW - Grid_Export_kW",
                "tolerance_kW": 0.05,
            },
        }

        return report

    finally:
        workbook.close()


def calculate_quality_score(report: dict) -> float:
    """
    Calculate a simple data-quality score.

    This score is NOT an engineering performance score.
    It only summarizes data integrity.

    100 = no detected quality issues.
    """

    total_rows = report["total_rows"]

    if total_rows == 0:
        return 0.0

    issue_count = 0

    issue_count += sum(
        report["missing_values"].values()
    )

    issue_count += report["timestamp"]["invalid"]
    issue_count += report["timestamp"]["duplicates"]
    issue_count += report["timestamp"]["interval_gaps"]

    issue_count += sum(
        report["numeric_validation"]["invalid_values"].values()
    )

    issue_count += sum(
        report["numeric_validation"]["negative_values"].values()
    )

    issue_count += report["range_validation"][
        "battery_soc_out_of_range"
    ]

    issue_count += report["range_validation"][
        "occupancy_out_of_range"
    ]

    issue_count += report["range_validation"][
        "power_factor_out_of_range"
    ]

    # Grid balance warnings are treated separately with
    # lower weight because they may result from rounding.
    issue_count += int(
        report["energy_consistency"]["grid_balance_warnings"]
        * 0.25
    )

    issue_rate = issue_count / total_rows

    score = max(
        0.0,
        100.0 * (1.0 - issue_rate),
    )

    return round(score, 2)


def save_report(report: dict) -> Path:
    """Save one society validation report as JSON."""

    VALIDATION_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = (
        VALIDATION_DIR
        / f"{report['society_id']}_validation.json"
    )

    report["quality_score"] = calculate_quality_score(report)

    with output_path.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            report,
            file,
            indent=2,
            ensure_ascii=False,
        )

    return output_path


def print_report_summary(report: dict) -> None:
    """Print a readable summary."""

    print(f"\nSociety: {report['society_id']}")
    print(f"Rows: {report['total_rows']:,}")

    print(
        f"Time range: "
        f"{report['time_range']['start']} "
        f"→ "
        f"{report['time_range']['end']}"
    )

    print("\nMissing values:")

    total_missing = sum(
        report["missing_values"].values()
    )

    print(f"  Total missing cells: {total_missing:,}")

    print("\nTimestamp checks:")

    print(
        f"  Invalid: "
        f"{report['timestamp']['invalid']:,}"
    )

    print(
        f"  Duplicates: "
        f"{report['timestamp']['duplicates']:,}"
    )

    print(
        f"  Interval gaps: "
        f"{report['timestamp']['interval_gaps']:,}"
    )

    print("\nRange checks:")

    print(
        f"  Battery SOC errors: "
        f"{report['range_validation']['battery_soc_out_of_range']:,}"
    )

    print(
        f"  Occupancy errors: "
        f"{report['range_validation']['occupancy_out_of_range']:,}"
    )

    print(
        f"  Power factor errors: "
        f"{report['range_validation']['power_factor_out_of_range']:,}"
    )

    print("\nData status:")

    for status, count in sorted(
        report["data_status_distribution"].items()
    ):
        print(f"  {status}: {count:,}")

    print(
        "\nGrid balance warnings: "
        f"{report['energy_consistency']['grid_balance_warnings']:,}"
    )

    print(
        f"Quality score: "
        f"{report['quality_score']:.2f}/100"
    )


def main() -> None:
    """Run validation for every society."""

    print("=" * 70)
    print("GRIDPILOT AI - DATA QUALITY VALIDATION")
    print("=" * 70)

    files = discover_excel_files()

    print(
        f"\nDiscovered {len(files)} Excel files."
    )

    reports = []

    for file_path in files:

        report = validate_workbook(file_path)

        report_path = save_report(report)

        print_report_summary(report)

        print(
            f"\nReport saved: {report_path}"
        )

        reports.append(report)

    # --------------------------------------------------------
    # Overall summary
    # --------------------------------------------------------

    total_rows = sum(
        report["total_rows"]
        for report in reports
    )

    average_quality = (
        sum(
            report["quality_score"]
            for report in reports
        )
        / len(reports)
        if reports
        else 0.0
    )

    summary = {
        "project": "GridPilot AI",
        "societies_validated": len(reports),
        "total_rows": total_rows,
        "average_quality_score": round(
            average_quality,
            2,
        ),
        "societies": [
            {
                "society_id": report["society_id"],
                "rows": report["total_rows"],
                "quality_score": report["quality_score"],
                "missing_cells": sum(
                    report["missing_values"].values()
                ),
                "duplicate_timestamps": report[
                    "timestamp"
                ]["duplicates"],
                "timestamp_gaps": report[
                    "timestamp"
                ]["interval_gaps"],
            }
            for report in reports
        ],
    }

    summary_path = (
        VALIDATION_DIR
        / "validation_summary.json"
    )

    with summary_path.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            summary,
            file,
            indent=2,
            ensure_ascii=False,
        )

    print("\n" + "=" * 70)
    print("VALIDATION COMPLETE")
    print("=" * 70)

    print(
        f"Societies validated: {len(reports)}"
    )

    print(
        f"Total rows checked: {total_rows:,}"
    )

    print(
        f"Average quality score: "
        f"{average_quality:.2f}/100"
    )

    print(
        f"\nSummary saved to:"
        f"\n{summary_path}"
    )

    print("=" * 70)


if __name__ == "__main__":
    main()
