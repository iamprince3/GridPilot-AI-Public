import csv
import json
import math
from datetime import datetime

from src.project_paths import ENERGY_DIR as OUTPUT_DIR, MASTER_DATASET as MASTER_FILE, PROJECT_ROOT


# ============================================================
# GridPilot AI - Step 5
# Energy Engine
# ============================================================

SUMMARY_FILE = OUTPUT_DIR / "energy_summary.json"

EXPECTED_SOCIETIES = [
    "Society_A",
    "Society_B",
    "Society_C",
    "Society_D",
]

CHUNK_SIZE = 25_000


def safe_float(value):
    if value is None:
        return None

    value = str(value).strip()

    if value == "":
        return None

    try:
        number = float(value)

        if not math.isfinite(number):
            return None

        return number

    except (ValueError, TypeError):
        return None


def add_value(stats, sum_key, count_key, value):
    """
    Add a valid numeric value to a running sum
    and increment its matching valid-value counter.
    """
    number = safe_float(value)

    if number is not None:
        stats[sum_key] += number
        stats[count_key] += 1


def create_society_stats():
    return {
        "record_count": 0,

        "building_load_kW_sum": 0.0,
        "building_load_kW_valid_count": 0,

        "solar_generation_kW_sum": 0.0,
        "solar_generation_kW_valid_count": 0,

        "grid_import_kW_sum": 0.0,
        "grid_import_kW_valid_count": 0,

        "grid_export_kW_sum": 0.0,
        "grid_export_kW_valid_count": 0,

        "grid_net_kW_sum": 0.0,
        "grid_net_kW_valid_count": 0,

        "battery_soc_pct_sum": 0.0,
        "battery_soc_pct_valid_count": 0,

        "battery_charge_kW_sum": 0.0,
        "battery_charge_kW_valid_count": 0,

        "battery_discharge_kW_sum": 0.0,
        "battery_discharge_kW_valid_count": 0,

        "ev_charging_kW_sum": 0.0,
        "ev_charging_kW_valid_count": 0,

        "ev_count_charging_sum": 0.0,
        "ev_count_charging_valid_count": 0,

        "ev_fleet_size_sum": 0.0,
        "ev_fleet_size_valid_count": 0,

        "tariff_sum": 0.0,
        "tariff_valid_count": 0,

        "temperature_sum": 0.0,
        "temperature_valid_count": 0,

        "solar_irradiance_sum": 0.0,
        "solar_irradiance_valid_count": 0,

        "occupancy_sum": 0.0,
        "occupancy_valid_count": 0,

        "daily_energy_sum": 0.0,
        "daily_energy_valid_count": 0,

        "peak_demand_sum": 0.0,
        "peak_demand_valid_count": 0,

        "co2_emissions_sum": 0.0,
        "co2_emissions_valid_count": 0,

        "power_factor_sum": 0.0,
        "power_factor_valid_count": 0,

        "peak_building_load_kW": None,
        "peak_grid_import_kW": None,
        "peak_ev_charging_kW": None,

        "status_counts": {},
    }


def update_peak(stats, key, value):
    number = safe_float(value)

    if number is None:
        return

    current = stats[key]

    if current is None or number > current:
        stats[key] = number


def process_row(stats, row):

    stats["record_count"] += 1

    add_value(
        stats,
        "building_load_kW_sum",
        "building_load_kW_valid_count",
        row["Building_Load_kW"],
    )

    add_value(
        stats,
        "solar_generation_kW_sum",
        "solar_generation_kW_valid_count",
        row["Solar_Generation_kW"],
    )

    add_value(
        stats,
        "grid_import_kW_sum",
        "grid_import_kW_valid_count",
        row["Grid_Import_kW"],
    )

    add_value(
        stats,
        "grid_export_kW_sum",
        "grid_export_kW_valid_count",
        row["Grid_Export_kW"],
    )

    add_value(
        stats,
        "grid_net_kW_sum",
        "grid_net_kW_valid_count",
        row["Grid_Net_kW"],
    )

    add_value(
        stats,
        "battery_soc_pct_sum",
        "battery_soc_pct_valid_count",
        row["Battery_SOC_pct"],
    )

    add_value(
        stats,
        "battery_charge_kW_sum",
        "battery_charge_kW_valid_count",
        row["Battery_Charge_kW"],
    )

    add_value(
        stats,
        "battery_discharge_kW_sum",
        "battery_discharge_kW_valid_count",
        row["Battery_Discharge_kW"],
    )

    add_value(
        stats,
        "ev_charging_kW_sum",
        "ev_charging_kW_valid_count",
        row["EV_Charging_kW"],
    )

    add_value(
        stats,
        "ev_count_charging_sum",
        "ev_count_charging_valid_count",
        row["EV_Count_Charging"],
    )

    add_value(
        stats,
        "ev_fleet_size_sum",
        "ev_fleet_size_valid_count",
        row["EV_Fleet_Size"],
    )

    add_value(
        stats,
        "tariff_sum",
        "tariff_valid_count",
        row["Tariff_INR_per_kWh"],
    )

    add_value(
        stats,
        "temperature_sum",
        "temperature_valid_count",
        row["Temperature_degC"],
    )

    add_value(
        stats,
        "solar_irradiance_sum",
        "solar_irradiance_valid_count",
        row["Solar_Irradiance_W_m2"],
    )

    add_value(
        stats,
        "occupancy_sum",
        "occupancy_valid_count",
        row["Occupancy_pct"],
    )

    add_value(
        stats,
        "daily_energy_sum",
        "daily_energy_valid_count",
        row["Daily_Energy_kWh"],
    )

    add_value(
        stats,
        "peak_demand_sum",
        "peak_demand_valid_count",
        row["Peak_Demand_kW"],
    )

    add_value(
        stats,
        "co2_emissions_sum",
        "co2_emissions_valid_count",
        row["CO2_Emissions_kg"],
    )

    add_value(
        stats,
        "power_factor_sum",
        "power_factor_valid_count",
        row["Power_Factor"],
    )

    update_peak(
        stats,
        "peak_building_load_kW",
        row["Building_Load_kW"],
    )

    update_peak(
        stats,
        "peak_grid_import_kW",
        row["Grid_Import_kW"],
    )

    update_peak(
        stats,
        "peak_ev_charging_kW",
        row["EV_Charging_kW"],
    )

    data_status = str(
        row.get("Data_Status", "")
    ).strip()

    if data_status:
        stats["status_counts"][data_status] = (
            stats["status_counts"].get(data_status, 0) + 1
        )


def average(stats, sum_key, count_key):
    count = stats[count_key]

    if count == 0:
        return None

    return stats[sum_key] / count


def finalize_society_stats(stats):

    interval_hours = 0.25

    total_load_energy_kWh = (
        stats["building_load_kW_sum"]
        * interval_hours
    )

    total_solar_energy_kWh = (
        stats["solar_generation_kW_sum"]
        * interval_hours
    )

    total_grid_import_energy_kWh = (
        stats["grid_import_kW_sum"]
        * interval_hours
    )

    total_grid_export_energy_kWh = (
        stats["grid_export_kW_sum"]
        * interval_hours
    )

    total_battery_charge_energy_kWh = (
        stats["battery_charge_kW_sum"]
        * interval_hours
    )

    total_battery_discharge_energy_kWh = (
        stats["battery_discharge_kW_sum"]
        * interval_hours
    )

    total_ev_energy_kWh = (
        stats["ev_charging_kW_sum"]
        * interval_hours
    )

    if total_load_energy_kWh > 0:
        solar_contribution_pct = (
            total_solar_energy_kWh
            / total_load_energy_kWh
            * 100
        )
    else:
        solar_contribution_pct = None

    if total_load_energy_kWh > 0:
        grid_dependency_pct = (
            total_grid_import_energy_kWh
            / total_load_energy_kWh
            * 100
        )
    else:
        grid_dependency_pct = None

    if total_solar_energy_kWh > 0:
        solar_export_ratio_pct = (
            total_grid_export_energy_kWh
            / total_solar_energy_kWh
            * 100
        )

        solar_utilization_pct = max(
            0.0,
            min(
                100.0,
                100.0 - solar_export_ratio_pct
            )
        )
    else:
        solar_utilization_pct = None

    average_battery_soc = average(
        stats,
        "battery_soc_pct_sum",
        "battery_soc_pct_valid_count",
    )

    average_tariff = average(
        stats,
        "tariff_sum",
        "tariff_valid_count",
    )

    average_temperature = average(
        stats,
        "temperature_sum",
        "temperature_valid_count",
    )

    average_irradiance = average(
        stats,
        "solar_irradiance_sum",
        "solar_irradiance_valid_count",
    )

    average_occupancy = average(
        stats,
        "occupancy_sum",
        "occupancy_valid_count",
    )

    average_peak_demand = average(
        stats,
        "peak_demand_sum",
        "peak_demand_valid_count",
    )

    average_co2 = average(
        stats,
        "co2_emissions_sum",
        "co2_emissions_valid_count",
    )

    average_power_factor = average(
        stats,
        "power_factor_sum",
        "power_factor_valid_count",
    )

    average_ev_count = average(
        stats,
        "ev_count_charging_sum",
        "ev_count_charging_valid_count",
    )

    average_fleet_size = average(
        stats,
        "ev_fleet_size_sum",
        "ev_fleet_size_valid_count",
    )

    if average_tariff is not None:
        estimated_grid_cost_INR = (
            total_grid_import_energy_kWh
            * average_tariff
        )
    else:
        estimated_grid_cost_INR = None

    return {
        "record_count": stats["record_count"],

        "energy_kWh": {
            "building_load": round(
                total_load_energy_kWh,
                3,
            ),
            "solar_generation": round(
                total_solar_energy_kWh,
                3,
            ),
            "grid_import": round(
                total_grid_import_energy_kWh,
                3,
            ),
            "grid_export": round(
                total_grid_export_energy_kWh,
                3,
            ),
            "battery_charge": round(
                total_battery_charge_energy_kWh,
                3,
            ),
            "battery_discharge": round(
                total_battery_discharge_energy_kWh,
                3,
            ),
            "EV_charging": round(
                total_ev_energy_kWh,
                3,
            ),
        },

        "demand_kW": {
            "peak_building_load": (
                round(
                    stats["peak_building_load_kW"],
                    3,
                )
                if stats["peak_building_load_kW"] is not None
                else None
            ),
            "peak_grid_import": (
                round(
                    stats["peak_grid_import_kW"],
                    3,
                )
                if stats["peak_grid_import_kW"] is not None
                else None
            ),
            "peak_EV_charging": (
                round(
                    stats["peak_ev_charging_kW"],
                    3,
                )
                if stats["peak_ev_charging_kW"] is not None
                else None
            ),
        },

        "averages": {
            "average_battery_SOC_pct": (
                round(average_battery_soc, 4)
                if average_battery_soc is not None
                else None
            ),
            "average_tariff_INR_per_kWh": (
                round(average_tariff, 4)
                if average_tariff is not None
                else None
            ),
            "average_temperature_degC": (
                round(average_temperature, 4)
                if average_temperature is not None
                else None
            ),
            "average_solar_irradiance_W_m2": (
                round(average_irradiance, 4)
                if average_irradiance is not None
                else None
            ),
            "average_occupancy_pct": (
                round(average_occupancy, 4)
                if average_occupancy is not None
                else None
            ),
            "average_peak_demand_kW": (
                round(average_peak_demand, 4)
                if average_peak_demand is not None
                else None
            ),
            "average_CO2_emissions_kg_per_record": (
                round(average_co2, 4)
                if average_co2 is not None
                else None
            ),
            "average_power_factor": (
                round(average_power_factor, 4)
                if average_power_factor is not None
                else None
            ),
            "average_EV_count_charging": (
                round(average_ev_count, 4)
                if average_ev_count is not None
                else None
            ),
            "average_EV_fleet_size": (
                round(average_fleet_size, 4)
                if average_fleet_size is not None
                else None
            ),
        },

        "KPIs": {
            "solar_contribution_pct": (
                round(
                    solar_contribution_pct,
                    3,
                )
                if solar_contribution_pct is not None
                else None
            ),
            "grid_dependency_pct": (
                round(
                    grid_dependency_pct,
                    3,
                )
                if grid_dependency_pct is not None
                else None
            ),
            "solar_utilization_pct": (
                round(
                    solar_utilization_pct,
                    3,
                )
                if solar_utilization_pct is not None
                else None
            ),
            "estimated_grid_cost_INR": (
                round(
                    estimated_grid_cost_INR,
                    2,
                )
                if estimated_grid_cost_INR is not None
                else None
            ),
            "total_CO2_emissions_kg": round(
                stats["co2_emissions_sum"],
                3,
            ),
        },

        "data_quality": {
            "status_counts": stats["status_counts"],
        },
    }


def merge_stats(target, source):

    target["record_count"] += source["record_count"]

    sum_count_pairs = [
        (
            "building_load_kW_sum",
            "building_load_kW_valid_count",
        ),
        (
            "solar_generation_kW_sum",
            "solar_generation_kW_valid_count",
        ),
        (
            "grid_import_kW_sum",
            "grid_import_kW_valid_count",
        ),
        (
            "grid_export_kW_sum",
            "grid_export_kW_valid_count",
        ),
        (
            "grid_net_kW_sum",
            "grid_net_kW_valid_count",
        ),
        (
            "battery_soc_pct_sum",
            "battery_soc_pct_valid_count",
        ),
        (
            "battery_charge_kW_sum",
            "battery_charge_kW_valid_count",
        ),
        (
            "battery_discharge_kW_sum",
            "battery_discharge_kW_valid_count",
        ),
        (
            "ev_charging_kW_sum",
            "ev_charging_kW_valid_count",
        ),
        (
            "ev_count_charging_sum",
            "ev_count_charging_valid_count",
        ),
        (
            "ev_fleet_size_sum",
            "ev_fleet_size_valid_count",
        ),
        (
            "tariff_sum",
            "tariff_valid_count",
        ),
        (
            "temperature_sum",
            "temperature_valid_count",
        ),
        (
            "solar_irradiance_sum",
            "solar_irradiance_valid_count",
        ),
        (
            "occupancy_sum",
            "occupancy_valid_count",
        ),
        (
            "daily_energy_sum",
            "daily_energy_valid_count",
        ),
        (
            "peak_demand_sum",
            "peak_demand_valid_count",
        ),
        (
            "co2_emissions_sum",
            "co2_emissions_valid_count",
        ),
        (
            "power_factor_sum",
            "power_factor_valid_count",
        ),
    ]

    for sum_key, count_key in sum_count_pairs:
        target[sum_key] += source[sum_key]
        target[count_key] += source[count_key]

    for key in [
        "peak_building_load_kW",
        "peak_grid_import_kW",
        "peak_ev_charging_kW",
    ]:
        source_value = source[key]

        if source_value is None:
            continue

        if (
            target[key] is None
            or source_value > target[key]
        ):
            target[key] = source_value

    for status, count in source["status_counts"].items():
        target["status_counts"][status] = (
            target["status_counts"].get(status, 0)
            + count
        )


def run_energy_engine():

    print()
    print("=" * 70)
    print("GRIDPILOT AI - STEP 5")
    print("ENERGY ENGINE")
    print("=" * 70)

    if not MASTER_FILE.exists():
        raise FileNotFoundError(
            "Master dataset not found:\n"
            f"{MASTER_FILE}"
        )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    society_stats = {
        society: create_society_stats()
        for society in EXPECTED_SOCIETIES
    }

    portfolio_stats = create_society_stats()

    total_processed = 0
    batch_number = 0

    print()
    print("Input:")
    print(MASTER_FILE)

    print()
    print("Processing master dataset...")
    print(f"Chunk size: {CHUNK_SIZE:,} rows")
    print("-" * 70)

    with MASTER_FILE.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as file:

        reader = csv.DictReader(file)

        required_columns = [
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
            "Tariff_INR_per_kWh",
            "CO2_Emissions_kg",
            "Power_Factor",
            "Data_Status",
        ]

        missing_columns = [
            column
            for column in required_columns
            if column not in reader.fieldnames
        ]

        if missing_columns:
            raise ValueError(
                "Master dataset is missing columns: "
                + ", ".join(missing_columns)
            )

        while True:

            batch = []

            for _ in range(CHUNK_SIZE):

                try:
                    row = next(reader)
                    batch.append(row)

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

            total_processed += len(batch)

            print(
                f"Batch {batch_number:>3}: "
                f"{total_processed:,} rows processed"
            )

    print("-" * 70)

    if total_processed != 701_568:
        raise ValueError(
            f"Expected 701,568 records but processed "
            f"{total_processed:,}."
        )

    society_results = {}

    for society in EXPECTED_SOCIETIES:
        society_results[society] = finalize_society_stats(
            society_stats[society]
        )

    portfolio_result = finalize_society_stats(
        portfolio_stats
    )

    result = {
        "project": "GridPilot AI",
        "step": "Step 5 - Energy Engine",

        "generated_at": datetime.now().isoformat(
            timespec="seconds"
        ),

        "source": str(
            MASTER_FILE.relative_to(PROJECT_ROOT)
        ),

        "processing": {
            "chunk_size": CHUNK_SIZE,
            "records_processed": total_processed,
        },

        "time_resolution": {
            "interval_minutes": 15,
            "interval_hours": 0.25,
        },

        "societies": society_results,

        "portfolio": portfolio_result,

        "engineering_notes": [
            "Power-to-energy conversion uses 15-minute intervals.",
            "Energy = power multiplied by 0.25 hours.",
            "Missing numeric values are excluded from averages.",
            "Missing values are not converted to zero.",
            "Core calculations are deterministic and do not use AI.",
            "Grid cost is a baseline estimate using grid-import energy and average tariff.",
            "Future optimization will use timestamp-level tariff and operating constraints.",
        ],

        "status": "READY FOR OPTIMIZATION",
    }

    with SUMMARY_FILE.open(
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
    print("ENERGY ENGINE RESULTS")
    print("=" * 70)

    for society in EXPECTED_SOCIETIES:

        data = society_results[society]

        print()
        print(society)
        print("-" * 40)

        print(
            "Building energy : "
            f"{data['energy_kWh']['building_load']:,.2f} kWh"
        )

        print(
            "Solar generation : "
            f"{data['energy_kWh']['solar_generation']:,.2f} kWh"
        )

        print(
            "Grid import      : "
            f"{data['energy_kWh']['grid_import']:,.2f} kWh"
        )

        print(
            "Grid export      : "
            f"{data['energy_kWh']['grid_export']:,.2f} kWh"
        )

        print(
            "EV charging      : "
            f"{data['energy_kWh']['EV_charging']:,.2f} kWh"
        )

        print(
            "Peak load        : "
            f"{data['demand_kW']['peak_building_load']:.2f} kW"
        )

        print(
            "Solar contribution: "
            f"{data['KPIs']['solar_contribution_pct']:.2f}%"
        )

        print(
            "Grid dependency  : "
            f"{data['KPIs']['grid_dependency_pct']:.2f}%"
        )

        print(
            "Estimated cost   : ₹"
            f"{data['KPIs']['estimated_grid_cost_INR']:,.2f}"
        )

    print()
    print("=" * 70)
    print("PORTFOLIO - ALL SOCIETIES")
    print("=" * 70)

    print(
        "Records          : "
        f"{portfolio_result['record_count']:,}"
    )

    print(
        "Building energy  : "
        f"{portfolio_result['energy_kWh']['building_load']:,.2f} kWh"
    )

    print(
        "Solar generation : "
        f"{portfolio_result['energy_kWh']['solar_generation']:,.2f} kWh"
    )

    print(
        "Grid import      : "
        f"{portfolio_result['energy_kWh']['grid_import']:,.2f} kWh"
    )

    print(
        "Grid export      : "
        f"{portfolio_result['energy_kWh']['grid_export']:,.2f} kWh"
    )

    print(
        "EV charging      : "
        f"{portfolio_result['energy_kWh']['EV_charging']:,.2f} kWh"
    )

    print(
        "Peak load        : "
        f"{portfolio_result['demand_kW']['peak_building_load']:.2f} kW"
    )

    print(
        "Solar contribution: "
        f"{portfolio_result['KPIs']['solar_contribution_pct']:.2f}%"
    )

    print(
        "Grid dependency  : "
        f"{portfolio_result['KPIs']['grid_dependency_pct']:.2f}%"
    )

    print(
        "Estimated cost   : ₹"
        f"{portfolio_result['KPIs']['estimated_grid_cost_INR']:,.2f}"
    )

    print(
        "CO2 emissions    : "
        f"{portfolio_result['KPIs']['total_CO2_emissions_kg']:,.2f} kg"
    )

    print()
    print("=" * 70)
    print("STEP 5 COMPLETED")
    print("=" * 70)

    print()
    print(f"Output: {SUMMARY_FILE}")
    print()
    print("Core calculations : DETERMINISTIC")
    print("AI dependency     : NONE")
    print("Missing values    : PRESERVED")
    print("Status            : READY FOR OPTIMIZATION")
    print("=" * 70)


if __name__ == "__main__":
    run_energy_engine()
