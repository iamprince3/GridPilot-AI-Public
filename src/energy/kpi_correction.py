import csv
import json
import math
from datetime import datetime

from src.project_paths import ENERGY_DIR as OUTPUT_DIR, MASTER_DATASET as MASTER_FILE, PROJECT_ROOT


# ============================================================
# GridPilot AI - Step 5.1
# Engineering KPI Correction Layer
# ============================================================

OUTPUT_FILE = OUTPUT_DIR / "corrected_energy_summary.json"

EXPECTED_SOCIETIES = [
    "Society_A",
    "Society_B",
    "Society_C",
    "Society_D",
]

EXPECTED_ROWS = 701_568
INTERVAL_HOURS = 0.25
CHUNK_SIZE = 25_000


def safe_float(value):
    if value is None:
        return None

    value = str(value).strip()

    if not value:
        return None

    try:
        number = float(value)

        if not math.isfinite(number):
            return None

        return number

    except (ValueError, TypeError):
        return None


def create_stats():
    return {
        "records": 0,

        "building_power_sum": 0.0,
        "building_valid": 0,

        "ev_power_sum": 0.0,
        "ev_valid": 0,

        "solar_power_sum": 0.0,
        "solar_valid": 0,

        "grid_import_power_sum": 0.0,
        "grid_import_valid": 0,

        "grid_export_power_sum": 0.0,
        "grid_export_valid": 0,

        "battery_charge_power_sum": 0.0,
        "battery_charge_valid": 0,

        "battery_discharge_power_sum": 0.0,
        "battery_discharge_valid": 0,

        "battery_soc_sum": 0.0,
        "battery_soc_valid": 0,

        "tariff_sum": 0.0,
        "tariff_valid": 0,

        "co2_sum": 0.0,
        "co2_valid": 0,

        "power_factor_sum": 0.0,
        "power_factor_valid": 0,

        "peak_building_load": None,
        "peak_ev_load": None,
        "peak_total_site_load": None,

        "status_counts": {},
    }


def add(stats, sum_key, count_key, value):
    number = safe_float(value)

    if number is not None:
        stats[sum_key] += number
        stats[count_key] += 1


def update_peak(stats, key, value):
    number = safe_float(value)

    if number is None:
        return

    if stats[key] is None or number > stats[key]:
        stats[key] = number


def process_row(stats, row):

    stats["records"] += 1

    building = safe_float(row["Building_Load_kW"])
    ev = safe_float(row["EV_Charging_kW"])

    add(
        stats,
        "building_power_sum",
        "building_valid",
        row["Building_Load_kW"],
    )

    add(
        stats,
        "ev_power_sum",
        "ev_valid",
        row["EV_Charging_kW"],
    )

    add(
        stats,
        "solar_power_sum",
        "solar_valid",
        row["Solar_Generation_kW"],
    )

    add(
        stats,
        "grid_import_power_sum",
        "grid_import_valid",
        row["Grid_Import_kW"],
    )

    add(
        stats,
        "grid_export_power_sum",
        "grid_export_valid",
        row["Grid_Export_kW"],
    )

    add(
        stats,
        "battery_charge_power_sum",
        "battery_charge_valid",
        row["Battery_Charge_kW"],
    )

    add(
        stats,
        "battery_discharge_power_sum",
        "battery_discharge_valid",
        row["Battery_Discharge_kW"],
    )

    add(
        stats,
        "battery_soc_sum",
        "battery_soc_valid",
        row["Battery_SOC_pct"],
    )

    add(
        stats,
        "tariff_sum",
        "tariff_valid",
        row["Tariff_INR_per_kWh"],
    )

    add(
        stats,
        "co2_sum",
        "co2_valid",
        row["CO2_Emissions_kg"],
    )

    add(
        stats,
        "power_factor_sum",
        "power_factor_valid",
        row["Power_Factor"],
    )

    if building is not None:
        update_peak(
            stats,
            "peak_building_load",
            building,
        )

    if ev is not None:
        update_peak(
            stats,
            "peak_ev_load",
            ev,
        )

    if building is not None and ev is not None:
        total_site_load = building + ev

        update_peak(
            stats,
            "peak_total_site_load",
            total_site_load,
        )

    status = str(
        row.get("Data_Status", "")
    ).strip()

    if status:
        stats["status_counts"][status] = (
            stats["status_counts"].get(status, 0) + 1
        )


def average(stats, sum_key, count_key):
    count = stats[count_key]

    if count == 0:
        return None

    return stats[sum_key] / count


def finalize(stats):

    building_energy = (
        stats["building_power_sum"]
        * INTERVAL_HOURS
    )

    ev_energy = (
        stats["ev_power_sum"]
        * INTERVAL_HOURS
    )

    solar_energy = (
        stats["solar_power_sum"]
        * INTERVAL_HOURS
    )

    grid_import_energy = (
        stats["grid_import_power_sum"]
        * INTERVAL_HOURS
    )

    grid_export_energy = (
        stats["grid_export_power_sum"]
        * INTERVAL_HOURS
    )

    battery_charge_energy = (
        stats["battery_charge_power_sum"]
        * INTERVAL_HOURS
    )

    battery_discharge_energy = (
        stats["battery_discharge_power_sum"]
        * INTERVAL_HOURS
    )

    total_site_energy = (
        building_energy + ev_energy
    )

    # --------------------------------------------------------
    # Grid import includes electricity that may be used for
    # battery charging. Therefore we expose both:
    #
    # 1. Gross grid-import ratio
    # 2. Grid-import ratio excluding battery charging
    #
    # The second metric is used as the operational
    # "grid dependency" KPI.
    # --------------------------------------------------------

    gross_grid_ratio = None
    operational_grid_dependency = None

    if total_site_energy > 0:

        gross_grid_ratio = (
            grid_import_energy
            / total_site_energy
            * 100
        )

        grid_for_site_after_battery_charge = max(
            0.0,
            grid_import_energy
            - battery_charge_energy,
        )

        operational_grid_dependency = (
            grid_for_site_after_battery_charge
            / total_site_energy
            * 100
        )

    # --------------------------------------------------------
    # Solar contribution to site load
    # --------------------------------------------------------

    solar_contribution = None

    if total_site_energy > 0:
        solar_contribution = (
            solar_energy
            / total_site_energy
            * 100
        )

    # --------------------------------------------------------
    # EV share
    # --------------------------------------------------------

    ev_share = None

    if total_site_energy > 0:
        ev_share = (
            ev_energy
            / total_site_energy
            * 100
        )

    # --------------------------------------------------------
    # Solar export ratio
    # --------------------------------------------------------

    solar_export_ratio = None
    solar_utilization = None

    if solar_energy > 0:

        solar_export_ratio = (
            grid_export_energy
            / solar_energy
            * 100
        )

        solar_utilization = max(
            0.0,
            min(
                100.0,
                100.0 - solar_export_ratio,
            ),
        )

    # --------------------------------------------------------
    # Average tariff and baseline cost
    # --------------------------------------------------------

    avg_tariff = average(
        stats,
        "tariff_sum",
        "tariff_valid",
    )

    estimated_grid_cost = None

    if avg_tariff is not None:
        estimated_grid_cost = (
            grid_import_energy
            * avg_tariff
        )

    return {
        "record_count": stats["records"],

        "energy_kWh": {
            "building_load": round(
                building_energy,
                3,
            ),
            "EV_charging": round(
                ev_energy,
                3,
            ),
            "total_site_load": round(
                total_site_energy,
                3,
            ),
            "solar_generation": round(
                solar_energy,
                3,
            ),
            "grid_import": round(
                grid_import_energy,
                3,
            ),
            "grid_export": round(
                grid_export_energy,
                3,
            ),
            "battery_charge": round(
                battery_charge_energy,
                3,
            ),
            "battery_discharge": round(
                battery_discharge_energy,
                3,
            ),
        },

        "demand_kW": {
            "peak_building_load": (
                round(
                    stats["peak_building_load"],
                    3,
                )
                if stats["peak_building_load"] is not None
                else None
            ),
            "peak_EV_charging": (
                round(
                    stats["peak_ev_load"],
                    3,
                )
                if stats["peak_ev_load"] is not None
                else None
            ),
            "peak_total_site_load": (
                round(
                    stats["peak_total_site_load"],
                    3,
                )
                if stats["peak_total_site_load"] is not None
                else None
            ),
        },

        "averages": {
            "battery_SOC_pct": (
                round(
                    average(
                        stats,
                        "battery_soc_sum",
                        "battery_soc_valid",
                    ),
                    4,
                )
                if stats["battery_soc_valid"] > 0
                else None
            ),
            "tariff_INR_per_kWh": (
                round(
                    avg_tariff,
                    4,
                )
                if avg_tariff is not None
                else None
            ),
            "power_factor": (
                round(
                    average(
                        stats,
                        "power_factor_sum",
                        "power_factor_valid",
                    ),
                    4,
                )
                if stats["power_factor_valid"] > 0
                else None
            ),
        },

        "corrected_KPIs": {
            "solar_contribution_to_site_load_pct": (
                round(
                    solar_contribution,
                    3,
                )
                if solar_contribution is not None
                else None
            ),
            "EV_share_of_site_load_pct": (
                round(
                    ev_share,
                    3,
                )
                if ev_share is not None
                else None
            ),
            "gross_grid_import_ratio_pct": (
                round(
                    gross_grid_ratio,
                    3,
                )
                if gross_grid_ratio is not None
                else None
            ),
            "operational_grid_dependency_pct": (
                round(
                    operational_grid_dependency,
                    3,
                )
                if operational_grid_dependency is not None
                else None
            ),
            "solar_utilization_pct": (
                round(
                    solar_utilization,
                    3,
                )
                if solar_utilization is not None
                else None
            ),
            "estimated_grid_cost_INR": (
                round(
                    estimated_grid_cost,
                    2,
                )
                if estimated_grid_cost is not None
                else None
            ),
            "total_CO2_emissions_kg": round(
                stats["co2_sum"],
                3,
            ),
        },

        "data_quality": {
            "status_counts": stats["status_counts"],
        },
    }


def merge(target, source):

    target["records"] += source["records"]

    pairs = [
        ("building_power_sum", "building_valid"),
        ("ev_power_sum", "ev_valid"),
        ("solar_power_sum", "solar_valid"),
        ("grid_import_power_sum", "grid_import_valid"),
        ("grid_export_power_sum", "grid_export_valid"),
        ("battery_charge_power_sum", "battery_charge_valid"),
        ("battery_discharge_power_sum", "battery_discharge_valid"),
        ("battery_soc_sum", "battery_soc_valid"),
        ("tariff_sum", "tariff_valid"),
        ("co2_sum", "co2_valid"),
        ("power_factor_sum", "power_factor_valid"),
    ]

    for sum_key, count_key in pairs:
        target[sum_key] += source[sum_key]
        target[count_key] += source[count_key]

    for peak_key in [
        "peak_building_load",
        "peak_ev_load",
        "peak_total_site_load",
    ]:

        source_value = source[peak_key]

        if source_value is None:
            continue

        if (
            target[peak_key] is None
            or source_value > target[peak_key]
        ):
            target[peak_key] = source_value

    for status, count in source["status_counts"].items():
        target["status_counts"][status] = (
            target["status_counts"].get(status, 0)
            + count
        )


def main():

    print()
    print("=" * 70)
    print("GRIDPILOT AI - STEP 5.1")
    print("ENGINEERING KPI CORRECTION")
    print("=" * 70)

    if not MASTER_FILE.exists():
        raise FileNotFoundError(
            f"Master dataset not found:\n{MASTER_FILE}"
        )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    society_stats = {
        society: create_stats()
        for society in EXPECTED_SOCIETIES
    }

    portfolio_stats = create_stats()

    processed = 0
    batch_number = 0

    print()
    print("Input:")
    print(MASTER_FILE)

    print()
    print("Processing master dataset...")
    print(f"Chunk size: {CHUNK_SIZE:,}")
    print("-" * 70)

    with MASTER_FILE.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as file:

        reader = csv.DictReader(file)

        required_columns = [
            "Society_ID",
            "Building_Load_kW",
            "EV_Charging_kW",
            "Solar_Generation_kW",
            "Grid_Import_kW",
            "Grid_Export_kW",
            "Battery_Charge_kW",
            "Battery_Discharge_kW",
            "Battery_SOC_pct",
            "Tariff_INR_per_kWh",
            "CO2_Emissions_kg",
            "Power_Factor",
            "Data_Status",
        ]

        missing = [
            column
            for column in required_columns
            if column not in reader.fieldnames
        ]

        if missing:
            raise ValueError(
                "Missing master columns: "
                + ", ".join(missing)
            )

        while True:

            batch = []

            for _ in range(CHUNK_SIZE):

                try:
                    batch.append(next(reader))
                except StopIteration:
                    break

            if not batch:
                break

            batch_number += 1

            for row in batch:

                society = str(
                    row["Society_ID"]
                ).strip()

                if society not in society_stats:
                    raise ValueError(
                        f"Unexpected Society_ID: {society}"
                    )

                process_row(
                    society_stats[society],
                    row,
                )

                process_row(
                    portfolio_stats,
                    row,
                )

            processed += len(batch)

            print(
                f"Batch {batch_number:>3}: "
                f"{processed:,} rows processed"
            )

    print("-" * 70)

    if processed != EXPECTED_ROWS:
        raise ValueError(
            f"Expected {EXPECTED_ROWS:,} records, "
            f"but processed {processed:,}."
        )

    society_results = {
        society: finalize(
            society_stats[society]
        )
        for society in EXPECTED_SOCIETIES
    }

    portfolio_result = finalize(
        portfolio_stats
    )

    result = {
        "project": "GridPilot AI",
        "step": "Step 5.1 - Engineering KPI Correction",
        "generated_at": datetime.now().isoformat(
            timespec="seconds"
        ),

        "source": str(
            MASTER_FILE.relative_to(PROJECT_ROOT)
        ),

        "records_processed": processed,

        "time_resolution": {
            "interval_minutes": 15,
            "interval_hours": INTERVAL_HOURS,
        },

        "KPI_definition": {
            "total_site_load": (
                "Building_Load_kW + EV_Charging_kW"
            ),
            "operational_grid_dependency": (
                "max(Grid Import Energy - Battery Charge Energy, 0) "
                "/ Total Site Load Energy"
            ),
            "solar_contribution": (
                "Solar Generation Energy / Total Site Load Energy"
            ),
            "EV_share": (
                "EV Charging Energy / Total Site Load Energy"
            ),
        },

        "societies": society_results,

        "portfolio": portfolio_result,

        "engineering_notes": [
            "The master dataset is unchanged.",
            "Building load and EV charging are treated as separate components of total site load.",
            "Gross grid import can exceed site load when grid electricity is also used to charge the battery.",
            "Operational grid dependency therefore subtracts battery charging energy as a transparent baseline proxy.",
            "This is a baseline KPI, not a full causal energy-flow reconstruction.",
            "The optimization engine will use timestamp-level power flows and explicit battery constraints.",
            "Missing values are preserved and excluded from averages.",
            "All calculations are deterministic and independent of AI.",
        ],

        "status": "READY FOR OPTIMIZATION",
    }

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            result,
            file,
            indent=4,
        )

    print()
    print("=" * 70)
    print("CORRECTED KPI RESULTS")
    print("=" * 70)

    for society in EXPECTED_SOCIETIES:

        data = society_results[society]

        print()
        print(society)
        print("-" * 40)

        print(
            "Building energy       : "
            f"{data['energy_kWh']['building_load']:,.2f} kWh"
        )

        print(
            "EV charging energy    : "
            f"{data['energy_kWh']['EV_charging']:,.2f} kWh"
        )

        print(
            "Total site energy     : "
            f"{data['energy_kWh']['total_site_load']:,.2f} kWh"
        )

        print(
            "Solar generation      : "
            f"{data['energy_kWh']['solar_generation']:,.2f} kWh"
        )

        print(
            "Grid import           : "
            f"{data['energy_kWh']['grid_import']:,.2f} kWh"
        )

        print(
            "Grid export           : "
            f"{data['energy_kWh']['grid_export']:,.2f} kWh"
        )

        print(
            "Solar contribution    : "
            f"{data['corrected_KPIs']['solar_contribution_to_site_load_pct']:.2f}%"
        )

        print(
            "EV share               : "
            f"{data['corrected_KPIs']['EV_share_of_site_load_pct']:.2f}%"
        )

        print(
            "Gross grid ratio      : "
            f"{data['corrected_KPIs']['gross_grid_import_ratio_pct']:.2f}%"
        )

        print(
            "Operational dependency: "
            f"{data['corrected_KPIs']['operational_grid_dependency_pct']:.2f}%"
        )

        print(
            "Peak total site load  : "
            f"{data['demand_kW']['peak_total_site_load']:.2f} kW"
        )

    print()
    print("=" * 70)
    print("PORTFOLIO")
    print("=" * 70)

    print(
        "Records               : "
        f"{portfolio_result['record_count']:,}"
    )

    print(
        "Total site energy     : "
        f"{portfolio_result['energy_kWh']['total_site_load']:,.2f} kWh"
    )

    print(
        "Solar contribution    : "
        f"{portfolio_result['corrected_KPIs']['solar_contribution_to_site_load_pct']:.2f}%"
    )

    print(
        "EV share               : "
        f"{portfolio_result['corrected_KPIs']['EV_share_of_site_load_pct']:.2f}%"
    )

    print(
        "Gross grid ratio      : "
        f"{portfolio_result['corrected_KPIs']['gross_grid_import_ratio_pct']:.2f}%"
    )

    print(
        "Operational dependency: "
        f"{portfolio_result['corrected_KPIs']['operational_grid_dependency_pct']:.2f}%"
    )

    print(
        "Peak total site load  : "
        f"{portfolio_result['demand_kW']['peak_total_site_load']:.2f} kW"
    )

    print()
    print("=" * 70)
    print("STEP 5.1 COMPLETED")
    print("=" * 70)

    print()
    print(f"Output: {OUTPUT_FILE}")
    print()
    print("Master dataset : UNCHANGED")
    print("Raw data       : UNCHANGED")
    print("Missing values : PRESERVED")
    print("AI dependency  : NONE")
    print("Status         : READY FOR OPTIMIZATION")
    print("=" * 70)


if __name__ == "__main__":
    main()
