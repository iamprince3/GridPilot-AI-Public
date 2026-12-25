from pathlib import Path
import csv
import json
from datetime import datetime

from src.project_paths import CLEANED_DIR, MASTER_DIR, MASTER_FILE, PROJECT_ROOT


# ============================================================
# GridPilot AI - Step 4
# Master Dataset Builder / Data Adapter
# ============================================================

SUMMARY_FILE = MASTER_DIR / "master_summary.json"

EXPECTED_SOCIETIES = [
    "Society_A",
    "Society_B",
    "Society_C",
    "Society_D",
]

EXPECTED_ROWS_PER_SOCIETY = 175_392
EXPECTED_TOTAL_ROWS = 701_568

# Canonical GridPilot master schema.
# Society_ID is placed first because it identifies
# the source entity for every record.
EXPECTED_COLUMNS = [
    "Society_ID",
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


def print_line():
    print("-" * 70)


def get_input_files():
    return [
        CLEANED_DIR / f"{society}_cleaned.csv"
        for society in EXPECTED_SOCIETIES
    ]


def validate_input_file(path):
    if not path.exists():
        raise FileNotFoundError(f"Missing input file: {path}")

    if path.stat().st_size == 0:
        raise ValueError(f"Input file is empty: {path}")

    with path.open(
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        reader = csv.reader(file)
        header = next(reader, None)

        if header is None:
            raise ValueError(f"No header found in: {path}")

        if header != EXPECTED_COLUMNS:
            raise ValueError(
                f"Header mismatch in {path.name}\n"
                f"Expected: {EXPECTED_COLUMNS}\n"
                f"Found:    {header}"
            )

        row_count = sum(1 for _ in reader)

    return row_count


def build_master_dataset():

    MASTER_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    input_files = get_input_files()

    print()
    print("=" * 70)
    print("GRIDPILOT AI - STEP 4")
    print("MASTER DATASET BUILDER")
    print("=" * 70)

    # --------------------------------------------------------
    # 1. Validate cleaned files
    # --------------------------------------------------------

    print()
    print("Checking cleaned input files...")
    print_line()

    validation_results = {}

    for path in input_files:

        row_count = validate_input_file(path)

        society = path.stem.replace("_cleaned", "")

        valid = row_count == EXPECTED_ROWS_PER_SOCIETY

        validation_results[society] = {
            "file": str(path.relative_to(PROJECT_ROOT)),
            "rows": row_count,
            "expected_rows": EXPECTED_ROWS_PER_SOCIETY,
            "row_count_valid": valid,
            "header_valid": True,
        }

        print(
            f"{society:<12} | "
            f"Rows: {row_count:,} | "
            f"Expected: {EXPECTED_ROWS_PER_SOCIETY:,} | "
            f"{'VALID' if valid else 'INVALID'}"
        )

    print_line()

    invalid_inputs = [
        society
        for society, result in validation_results.items()
        if not result["row_count_valid"]
    ]

    if invalid_inputs:
        raise ValueError(
            "Input validation failed for: "
            + ", ".join(invalid_inputs)
        )

    # --------------------------------------------------------
    # 2. Build master dataset
    # --------------------------------------------------------

    print()
    print("Building master dataset...")
    print(f"Output: {MASTER_FILE}")
    print_line()

    total_rows = 0
    society_counts = {}

    with MASTER_FILE.open(
        "w",
        encoding="utf-8",
        newline=""
    ) as master_file:

        writer = csv.writer(master_file)

        # Canonical master header
        writer.writerow(EXPECTED_COLUMNS)

        for path in input_files:

            society = path.stem.replace("_cleaned", "")
            society_rows = 0

            print(f"Appending {society}...")

            with path.open(
                "r",
                encoding="utf-8-sig",
                newline=""
            ) as source_file:

                reader = csv.DictReader(source_file)

                for row in reader:

                    output_row = [
                        row[column]
                        for column in EXPECTED_COLUMNS
                    ]

                    writer.writerow(output_row)

                    society_rows += 1
                    total_rows += 1

            society_counts[society] = society_rows

            print(
                f"  {society}: "
                f"{society_rows:,} rows added"
            )

    print_line()

    # --------------------------------------------------------
    # 3. Verify master dataset
    # --------------------------------------------------------

    print()
    print("Running master dataset verification...")
    print_line()

    verified_total_rows = 0

    verified_society_counts = {
        society: 0
        for society in EXPECTED_SOCIETIES
    }

    with MASTER_FILE.open(
        "r",
        encoding="utf-8",
        newline=""
    ) as master_file:

        reader = csv.DictReader(master_file)

        if reader.fieldnames != EXPECTED_COLUMNS:
            raise ValueError(
                "Master dataset header verification failed."
            )

        for row in reader:

            verified_total_rows += 1

            society = row["Society_ID"]

            if society not in verified_society_counts:
                raise ValueError(
                    f"Unexpected Society_ID found: {society}"
                )

            verified_society_counts[society] += 1

    total_valid = (
        verified_total_rows == EXPECTED_TOTAL_ROWS
    )

    society_validation = all(
        verified_society_counts[society]
        == EXPECTED_ROWS_PER_SOCIETY
        for society in EXPECTED_SOCIETIES
    )

    print(
        f"Master rows:       "
        f"{verified_total_rows:,} / "
        f"{EXPECTED_TOTAL_ROWS:,}"
    )

    print(
        f"Master row count:  "
        f"{'VALID' if total_valid else 'INVALID'}"
    )

    print()

    for society in EXPECTED_SOCIETIES:

        count = verified_society_counts[society]

        print(
            f"{society:<12} | "
            f"{count:,} rows | "
            f"{'VALID' if count == EXPECTED_ROWS_PER_SOCIETY else 'INVALID'}"
        )

    print_line()

    if not total_valid:
        raise ValueError(
            f"Master dataset contains "
            f"{verified_total_rows:,} rows. "
            f"Expected {EXPECTED_TOTAL_ROWS:,}."
        )

    if not society_validation:
        raise ValueError(
            "Society distribution verification failed."
        )

    # --------------------------------------------------------
    # 4. Create summary
    # --------------------------------------------------------

    master_size_mb = (
        MASTER_FILE.stat().st_size
        / (1024 * 1024)
    )

    summary = {
        "project": "GridPilot AI",
        "step": "Step 4 - Master Dataset + Data Adapter",
        "generated_at": datetime.now().isoformat(
            timespec="seconds"
        ),
        "source_directory": str(
            CLEANED_DIR.relative_to(PROJECT_ROOT)
        ),
        "master_dataset": str(
            MASTER_FILE.relative_to(PROJECT_ROOT)
        ),
        "schema": {
            "column_count": len(EXPECTED_COLUMNS),
            "columns": EXPECTED_COLUMNS,
        },
        "source_validation": validation_results,
        "master_validation": {
            "expected_total_rows": EXPECTED_TOTAL_ROWS,
            "actual_total_rows": verified_total_rows,
            "total_rows_valid": total_valid,
            "society_distribution": verified_society_counts,
            "society_distribution_valid": society_validation,
            "header_valid": True,
        },
        "master_file_size_mb": round(
            master_size_mb,
            2
        ),
        "raw_data_modified": False,
        "cleaned_data_modified": False,
        "missing_values_filled": False,
        "status": (
            "READY FOR ENERGY ENGINE"
            if total_valid and society_validation
            else "VALIDATION FAILED"
        ),
    }

    with SUMMARY_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            summary,
            file,
            indent=4
        )

    # --------------------------------------------------------
    # 5. Final result
    # --------------------------------------------------------

    print()
    print("=" * 70)
    print("STEP 4 COMPLETED")
    print("=" * 70)

    print()
    print(f"Master dataset : {MASTER_FILE}")
    print(f"Summary file   : {SUMMARY_FILE}")
    print(f"Total rows     : {verified_total_rows:,}")
    print(f"File size      : {master_size_mb:.2f} MB")
    print()
    print("Raw Excel files      : UNCHANGED")
    print("Cleaned CSV files    : UNCHANGED")
    print("Missing values       : PRESERVED")
    print("Society distribution : VALID")
    print("Schema               : VALID")
    print()
    print("STATUS: READY FOR ENERGY ENGINE")
    print("=" * 70)


if __name__ == "__main__":
    build_master_dataset()
