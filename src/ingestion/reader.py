from __future__ import annotations

from pathlib import Path
from typing import Dict, List

import openpyxl

from src.project_paths import RAW_DATA_DIR


# ---------------------------------------------------------
# GridPilot AI - Dataset Reader
# ---------------------------------------------------------
# Purpose:
#   1. Automatically discover Society Excel files.
#   2. Verify required workbook/sheet structure.
#   3. Read headers without loading the entire dataset.
#   4. Report row counts and basic dataset information.
#
# Important:
#   - Raw Excel files are NEVER modified.
#   - The complete 175k+ row datasets are NOT loaded into RAM.
#   - This module is only responsible for ingestion/inspection.
# ---------------------------------------------------------

ENERGY_SHEET = "Energy_Data"
METADATA_SHEET = "Metadata"


# These are the columns expected in our current GridPilot dataset.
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


def discover_excel_files(raw_directory: Path) -> List[Path]:
    """
    Find all Excel workbooks inside the raw data directory.

    Only .xlsx files are considered.
    Files are returned in alphabetical order.
    """

    if not raw_directory.exists():
        raise FileNotFoundError(
            f"Raw data directory does not exist: {raw_directory}"
        )

    if not raw_directory.is_dir():
        raise NotADirectoryError(
            f"Expected a directory but found: {raw_directory}"
        )

    files = sorted(raw_directory.glob("*.xlsx"))

    if not files:
        raise FileNotFoundError(
            f"No .xlsx files found in: {raw_directory}"
        )

    return files


def detect_society_id(file_path: Path) -> str:
    """
    Extract society identifier from filename.

    Example:
        Society_A_Energy_2020_2024.xlsx
        -> Society_A

    The function deliberately uses the filename only.
    """

    filename = file_path.stem

    parts = filename.split("_")

    if len(parts) >= 2 and parts[0].lower() == "society":
        return f"Society_{parts[1]}"

    # Fallback for an unexpected filename.
    return filename


def read_sheet_headers(
    workbook: openpyxl.Workbook,
    sheet_name: str,
) -> List[str]:
    """
    Read only the first row of a worksheet.

    This avoids loading the complete 175k-row dataset.
    """

    if sheet_name not in workbook.sheetnames:
        raise ValueError(
            f"Required sheet '{sheet_name}' not found. "
            f"Available sheets: {workbook.sheetnames}"
        )

    worksheet = workbook[sheet_name]

    header_row = next(
        worksheet.iter_rows(
            min_row=1,
            max_row=1,
            values_only=True,
        )
    )

    headers = [
        str(value).strip()
        for value in header_row
        if value is not None
    ]

    return headers


def validate_energy_columns(
    actual_columns: List[str],
) -> Dict[str, List[str]]:
    """
    Compare workbook columns with the GridPilot expected schema.
    """

    actual_set = set(actual_columns)
    required_set = set(REQUIRED_COLUMNS)

    missing = [
        column
        for column in REQUIRED_COLUMNS
        if column not in actual_set
    ]

    unexpected = [
        column
        for column in actual_columns
        if column not in required_set
    ]

    return {
        "missing": missing,
        "unexpected": unexpected,
    }


def inspect_workbook(file_path: Path) -> Dict:
    """
    Inspect one society workbook.

    Returns a compact dictionary containing:
        - filename
        - society ID
        - available sheets
        - row count
        - column count
        - column names
        - schema validation result
    """

    society_id = detect_society_id(file_path)

    print(f"\n{'=' * 70}")
    print(f"Inspecting: {file_path.name}")
    print(f"Society ID: {society_id}")
    print(f"{'=' * 70}")

    workbook = openpyxl.load_workbook(
        filename=file_path,
        read_only=True,
        data_only=True,
    )

    try:
        sheets = workbook.sheetnames

        print(f"Sheets: {', '.join(sheets)}")

        if ENERGY_SHEET not in sheets:
            raise ValueError(
                f"'{ENERGY_SHEET}' sheet missing in {file_path.name}"
            )

        energy_sheet = workbook[ENERGY_SHEET]

        headers = read_sheet_headers(
            workbook,
            ENERGY_SHEET,
        )

        validation = validate_energy_columns(headers)

        # max_row includes the header row.
        data_rows = max(energy_sheet.max_row - 1, 0)

        result = {
            "filename": file_path.name,
            "society_id": society_id,
            "sheets": sheets,
            "data_rows": data_rows,
            "column_count": len(headers),
            "columns": headers,
            "missing_columns": validation["missing"],
            "unexpected_columns": validation["unexpected"],
            "schema_valid": not validation["missing"],
        }

        print(f"Energy data rows: {data_rows:,}")
        print(f"Columns: {len(headers)}")

        if validation["missing"]:
            print("\nERROR: Missing required columns:")
            for column in validation["missing"]:
                print(f"  - {column}")

        if validation["unexpected"]:
            print("\nINFO: Additional columns found:")
            for column in validation["unexpected"]:
                print(f"  - {column}")

        if result["schema_valid"]:
            print("Schema status: VALID")
        else:
            print("Schema status: INVALID")

        return result

    finally:
        workbook.close()


def inspect_all_societies() -> List[Dict]:
    """
    Discover and inspect every Excel workbook in data/raw.
    """

    print("\n" + "=" * 70)
    print("GRIDPILOT AI - DATASET INGESTION CHECK")
    print("=" * 70)

    print(f"Raw data directory:")
    print(f"  {RAW_DATA_DIR}")

    files = discover_excel_files(RAW_DATA_DIR)

    print(f"\nExcel files discovered: {len(files)}")

    for file_path in files:
        print(f"  - {file_path.name}")

    results = []

    for file_path in files:
        result = inspect_workbook(file_path)
        results.append(result)

    return results


def print_summary(results: List[Dict]) -> None:
    """
    Print final ingestion summary.
    """

    print("\n" + "=" * 70)
    print("GRIDPILOT DATASET SUMMARY")
    print("=" * 70)

    total_rows = 0
    all_valid = True

    for result in results:
        status = "VALID" if result["schema_valid"] else "INVALID"

        print(
            f"{result['society_id']:<12}"
            f" | Rows: {result['data_rows']:>8,}"
            f" | Columns: {result['column_count']:>2}"
            f" | Schema: {status}"
        )

        total_rows += result["data_rows"]

        if not result["schema_valid"]:
            all_valid = False

    print("-" * 70)
    print(f"Total society rows: {total_rows:,}")

    if all_valid:
        print("Overall dataset status: READY FOR NEXT STEP")
    else:
        print("Overall dataset status: REQUIRES SCHEMA REVIEW")

    print("=" * 70)


if __name__ == "__main__":
    dataset_results = inspect_all_societies()
    print_summary(dataset_results)
