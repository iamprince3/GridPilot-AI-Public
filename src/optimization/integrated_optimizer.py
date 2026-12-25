import csv
import json
import math
from collections import defaultdict
from datetime import datetime
from statistics import median

from src.project_paths import MASTER_DATASET as MASTER_FILE, OPTIMIZATION_DIR as OUTPUT_DIR, PROJECT_ROOT


# ============================================================
# GRIDPILOT AI
# STEP 8 - INTEGRATED ENERGY OPTIMIZATION
#
# Coordinated:
#   Solar + Building + EV + Battery + Grid + Tariff
#
# IMPORTANT:
# This is a deterministic counterfactual what-if model.
# Steps 6 and 7 are NOT combined directly.
# The original master dataset is used as the baseline.
# ============================================================


OUTPUT_FILE = OUTPUT_DIR / "integrated_optimization_summary.json"

SOCIETIES = [
    "Society_A",
    "Society_B",
    "Society_C",
    "Society_D",
]

EXPECTED_ROWS = 701_568

INTERVAL_HOURS = 0.25

# ------------------------------------------------------------
# EV parameters
# ------------------------------------------------------------

FLEXIBLE_EV_FRACTION = 0.30

# ------------------------------------------------------------
# Battery scenario parameters
# ------------------------------------------------------------

CHARGE_EFFICIENCY = 0.95
DISCHARGE_EFFICIENCY = 0.95

MIN_SOC_DELTA_PCT = 0.10
MIN_CAPACITY_SAMPLES = 20

MIN_CAPACITY_KWH = 1.0
MAX_CAPACITY_KWH = 100_000.0

# ------------------------------------------------------------
# Numerical tolerances
# ------------------------------------------------------------

EPS = 1e-9
VALIDATION_TOLERANCE = 1e-6


# ============================================================
# Utility functions
# ============================================================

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


def empty_result():

    return {
        "days_processed": 0,
        "valid_optimization_days": 0,

        "battery_unavailable_intervals": 0,

        "baseline_site_energy_kWh": 0.0,
        "optimized_site_energy_kWh": 0.0,

        "baseline_EV_energy_kWh": 0.0,
        "optimized_EV_energy_kWh": 0.0,

        "baseline_grid_energy_kWh": 0.0,
        "optimized_grid_energy_kWh": 0.0,

        "baseline_cost_INR": 0.0,
        "optimized_cost_INR": 0.0,

        "baseline_solar_direct_kWh": 0.0,
        "optimized_solar_direct_kWh": 0.0,

        "baseline_solar_to_EV_kWh": 0.0,
        "optimized_solar_to_EV_kWh": 0.0,

        "baseline_battery_charge_kWh": 0.0,
        "optimized_battery_charge_kWh": 0.0,

        "baseline_battery_discharge_kWh": 0.0,
        "optimized_battery_discharge_kWh": 0.0,

        "baseline_peak_grid_kW": 0.0,
        "optimized_peak_grid_kW": 0.0,

        "baseline_peak_site_load_kW": 0.0,
        "optimized_peak_site_load_kW": 0.0,

        "soc_violations": 0,
        "simultaneous_charge_discharge": 0,

        "energy_balance_error_kWh": 0.0,

        "ev_energy_conservation_error_kWh": 0.0,
    }


def parse_row(row):

    return {
        "timestamp": row["Timestamp"],

        "building": safe_float(
            row["Building_Load_kW"]
        ),

        "solar": safe_float(
            row["Solar_Generation_kW"]
        ),

        "grid_import": safe_float(
            row["Grid_Import_kW"]
        ),

        "grid_export": safe_float(
            row["Grid_Export_kW"]
        ),

        "soc": safe_float(
            row["Battery_SOC_pct"]
        ),

        "charge": safe_float(
            row["Battery_Charge_kW"]
        ),

        "discharge": safe_float(
            row["Battery_Discharge_kW"]
        ),

        "ev": safe_float(
            row["EV_Charging_kW"]
        ),

        "tariff": safe_float(
            row["Tariff_INR_per_kWh"]
        ),
    }


# ============================================================
# Battery capacity inference
# ============================================================

def estimate_capacity(rows):

    samples = []

    previous = None

    for row in rows:

        soc = row["soc"]

        charge = row["charge"]

        discharge = row["discharge"]

        if (
            previous is not None
            and soc is not None
            and previous["soc"] is not None
            and charge is not None
            and discharge is not None
            and previous["charge"] is not None
            and previous["discharge"] is not None
        ):

            delta_soc = (
                soc
                - previous["soc"]
            )

            if abs(delta_soc) >= MIN_SOC_DELTA_PCT:

                current_net = (
                    charge
                    - discharge
                )

                previous_net = (
                    previous["charge"]
                    - previous["discharge"]
                )

                average_power = (
                    current_net
                    + previous_net
                ) / 2.0

                energy = (
                    abs(average_power)
                    * INTERVAL_HOURS
                )

                if energy > EPS:

                    capacity = (
                        energy
                        / (
                            abs(delta_soc)
                            / 100.0
                        )
                    )

                    if (
                        MIN_CAPACITY_KWH
                        <= capacity
                        <= MAX_CAPACITY_KWH
                    ):

                        samples.append(
                            capacity
                        )

        previous = row

    if len(samples) < MIN_CAPACITY_SAMPLES:

        return None, samples

    return median(samples), samples


# ============================================================
# Battery statistics
# ============================================================

def battery_statistics(rows):

    soc_values = []

    charge_values = []

    discharge_values = []

    missing = 0

    charge_energy = 0.0
    discharge_energy = 0.0

    for row in rows:

        if (
            row["soc"] is None
            or row["charge"] is None
            or row["discharge"] is None
        ):

            missing += 1

            continue

        soc_values.append(
            row["soc"]
        )

        charge = max(
            0.0,
            row["charge"],
        )

        discharge = max(
            0.0,
            row["discharge"],
        )

        charge_values.append(
            charge
        )

        discharge_values.append(
            discharge
        )

        charge_energy += (
            charge
            * INTERVAL_HOURS
        )

        discharge_energy += (
            discharge
            * INTERVAL_HOURS
        )

    capacity, samples = estimate_capacity(
        rows
    )

    return {
        "soc_min": (
            min(soc_values)
            if soc_values
            else None
        ),

        "soc_max": (
            max(soc_values)
            if soc_values
            else None
        ),

        "charge_limit": (
            max(charge_values)
            if charge_values
            else 0.0
        ),

        "discharge_limit": (
            max(discharge_values)
            if discharge_values
            else 0.0
        ),

        "charge_energy_kWh":
            charge_energy,

        "discharge_energy_kWh":
            discharge_energy,

        "missing_intervals":
            missing,

        "effective_capacity_kWh":
            capacity,

        "capacity_samples":
            len(samples),
    }


# ============================================================
# Baseline integrated energy calculation
# ============================================================

def baseline_day(rows):

    result = {
        "site_energy_kWh": 0.0,

        "EV_energy_kWh": 0.0,

        "grid_energy_kWh": 0.0,

        "cost_INR": 0.0,

        "solar_direct_kWh": 0.0,

        "solar_to_EV_kWh": 0.0,

        "battery_charge_kWh": 0.0,

        "battery_discharge_kWh": 0.0,

        "peak_grid_kW": 0.0,

        "peak_site_load_kW": 0.0,
    }

    for row in rows:

        building = max(
            0.0,
            row["building"] or 0.0,
        )

        solar = max(
            0.0,
            row["solar"] or 0.0,
        )

        ev = max(
            0.0,
            row["ev"] or 0.0,
        )

        grid = max(
            0.0,
            row["grid_import"] or 0.0,
        )

        tariff = max(
            0.0,
            row["tariff"] or 0.0,
        )

        charge = max(
            0.0,
            row["charge"] or 0.0,
        )

        discharge = max(
            0.0,
            row["discharge"] or 0.0,
        )

        site_energy = (
            building
            + ev
        )

        result[
            "site_energy_kWh"
        ] += (
            site_energy
            * INTERVAL_HOURS
        )

        result[
            "EV_energy_kWh"
        ] += (
            ev
            * INTERVAL_HOURS
        )

        result[
            "grid_energy_kWh"
        ] += (
            grid
            * INTERVAL_HOURS
        )

        result[
            "cost_INR"
        ] += (
            grid
            * INTERVAL_HOURS
            * tariff
        )

        # Direct solar serving building load.
        direct_solar = min(
            solar,
            building,
        )

        result[
            "solar_direct_kWh"
        ] += (
            direct_solar
            * INTERVAL_HOURS
        )

        # Historical EV solar allocation.
        solar_to_ev = min(
            max(
                0.0,
                solar
                - direct_solar,
            ),
            ev,
        )

        result[
            "solar_to_EV_kWh"
        ] += (
            solar_to_ev
            * INTERVAL_HOURS
        )

        result[
            "battery_charge_kWh"
        ] += (
            charge
            * INTERVAL_HOURS
        )

        result[
            "battery_discharge_kWh"
        ] += (
            discharge
            * INTERVAL_HOURS
        )

        result[
            "peak_grid_kW"
        ] = max(
            result["peak_grid_kW"],
            grid,
        )

        result[
            "peak_site_load_kW"
        ] = max(
            result["peak_site_load_kW"],
            site_energy,
        )

    return result


# ============================================================
# Integrated daily optimization
# ============================================================

def optimize_day(
    rows,
    battery_capacity,
    soc_min,
    soc_max,
    charge_limit,
    discharge_limit,
):

    if not rows:
        return None

    baseline = baseline_day(
        rows
    )

    # --------------------------------------------------------
    # EV baseline
    # --------------------------------------------------------

    baseline_ev_power = [
        max(
            0.0,
            row["ev"] or 0.0,
        )
        for row in rows
    ]

    total_ev_energy = (
        sum(baseline_ev_power)
        * INTERVAL_HOURS
    )

    # --------------------------------------------------------
    # Battery availability
    # --------------------------------------------------------

    battery_available = (
        battery_capacity is not None
        and battery_capacity > 0
        and soc_min is not None
        and soc_max is not None
        and (
            charge_limit > 0
            or discharge_limit > 0
        )
    )

    valid_battery_rows = [
        row
        for row in rows
        if (
            row["soc"] is not None
            and row["charge"] is not None
            and row["discharge"] is not None
        )
    ]

    if (
        battery_available
        and len(valid_battery_rows) < 2
    ):

        battery_available = False

    if battery_available:

        current_soc = max(
            soc_min,
            min(
                soc_max,
                valid_battery_rows[0]["soc"],
            ),
        )

    else:

        current_soc = None

    # --------------------------------------------------------
    # Flexible EV scheduling
    #
    # Fixed portion remains at its original interval.
    # Flexible portion is allocated to intervals that combine:
    #   - low tariff
    #   - high solar
    #   - low building demand
    # --------------------------------------------------------

    fixed_ev_power = [
        power
        * (
            1.0
            - FLEXIBLE_EV_FRACTION
        )
        for power in baseline_ev_power
    ]

    flexible_energy = (
        total_ev_energy
        * FLEXIBLE_EV_FRACTION
    )

    optimized_ev_energy = [
        power
        * INTERVAL_HOURS
        for power in fixed_ev_power
    ]

    max_ev_power = max(
        baseline_ev_power
    ) if baseline_ev_power else 0.0

    if max_ev_power > 0:

        tariff_values = [
            row["tariff"]
            for row in rows
            if row["tariff"] is not None
        ]

        tariff_min = (
            min(tariff_values)
            if tariff_values
            else 0.0
        )

        tariff_max = (
            max(tariff_values)
            if tariff_values
            else 0.0
        )

        solar_values = [
            max(
                0.0,
                row["solar"] or 0.0,
            )
            for row in rows
        ]

        solar_max = max(
            solar_values
        ) if solar_values else 0.0

        building_values = [
            max(
                0.0,
                row["building"] or 0.0,
            )
            for row in rows
        ]

        building_max = max(
            building_values
        ) if building_values else 0.0

        candidates = []

        for index, row in enumerate(rows):

            tariff = max(
                0.0,
                row["tariff"] or 0.0,
            )

            solar = max(
                0.0,
                row["solar"] or 0.0,
            )

            building = max(
                0.0,
                row["building"] or 0.0,
            )

            tariff_score = (
                1.0
                - (
                    (
                        tariff
                        - tariff_min
                    )
                    / (
                        tariff_max
                        - tariff_min
                    )
                )
                if tariff_max > tariff_min
                else 0.0
            )

            solar_score = (
                solar
                / solar_max
                if solar_max > 0
                else 0.0
            )

            building_score = (
                1.0
                - (
                    building
                    / building_max
                )
                if building_max > 0
                else 0.0
            )

            score = (
                0.50 * tariff_score
                + 0.35 * solar_score
                + 0.15 * building_score
            )

            candidates.append(
                (
                    index,
                    score,
                )
            )

        candidates.sort(
            key=lambda x: x[1],
            reverse=True,
        )

        remaining = flexible_energy

        max_interval_energy = (
            max_ev_power
            * INTERVAL_HOURS
        )

        for index, _ in candidates:

            if remaining <= EPS:
                break

            available = max(
                0.0,
                max_interval_energy
                - optimized_ev_energy[index],
            )

            if available <= EPS:
                continue

            allocation = min(
                available,
                remaining,
            )

            optimized_ev_energy[
                index
            ] += allocation

            remaining -= allocation

        # If the observed charger capacity cannot absorb the
        # flexible portion, restore the original EV profile.
        if remaining > VALIDATION_TOLERANCE:

            optimized_ev_energy = [
                power
                * INTERVAL_HOURS
                for power in baseline_ev_power
            ]

    optimized_ev_power = [
        energy
        / INTERVAL_HOURS
        for energy in optimized_ev_energy
    ]

    # --------------------------------------------------------
    # Tariff threshold
    # --------------------------------------------------------

    tariffs = [
        row["tariff"]
        for row in rows
        if row["tariff"] is not None
    ]

    tariff_threshold = (
        median(tariffs)
        if tariffs
        else 0.0
    )

    # --------------------------------------------------------
    # Building peak reference
    # --------------------------------------------------------

    max_building = max(
        [
            max(
                0.0,
                row["building"] or 0.0,
            )
            for row in rows
        ]
        or [0.0]
    )

    # --------------------------------------------------------
    # Optimized result
    # --------------------------------------------------------

    optimized = {
        "site_energy_kWh": 0.0,

        "EV_energy_kWh": sum(
            optimized_ev_power
        ) * INTERVAL_HOURS,

        "grid_energy_kWh": 0.0,

        "cost_INR": 0.0,

        "solar_direct_kWh": 0.0,

        "solar_to_EV_kWh": 0.0,

        "battery_charge_kWh": 0.0,

        "battery_discharge_kWh": 0.0,

        "peak_grid_kW": 0.0,

        "peak_site_load_kW": 0.0,

        "soc_violations": 0,

        "simultaneous_charge_discharge": 0,

        "energy_balance_error_kWh": 0.0,
    }

    # --------------------------------------------------------
    # Timestamp-level coordinated dispatch
    # --------------------------------------------------------

    for index, row in enumerate(rows):

        building = max(
            0.0,
            row["building"] or 0.0,
        )

        solar = max(
            0.0,
            row["solar"] or 0.0,
        )

        ev = max(
            0.0,
            optimized_ev_power[index],
        )

        tariff = max(
            0.0,
            row["tariff"] or 0.0,
        )

        # ----------------------------------------------------
        # Priority 1:
        # Solar serves building load.
        # ----------------------------------------------------

        direct_solar = min(
            solar,
            building,
        )

        remaining_solar = max(
            0.0,
            solar
            - direct_solar,
        )

        remaining_building = max(
            0.0,
            building
            - direct_solar,
        )

        # ----------------------------------------------------
        # Priority 2:
        # Remaining solar serves EV.
        # ----------------------------------------------------

        solar_to_ev = min(
            remaining_solar,
            ev,
        )

        remaining_solar = max(
            0.0,
            remaining_solar
            - solar_to_ev,
        )

        remaining_ev = max(
            0.0,
            ev
            - solar_to_ev,
        )

        # ----------------------------------------------------
        # Battery dispatch.
        #
        # Solar surplus charges battery.
        # Battery discharges against remaining building/EV grid
        # demand during high-value intervals.
        # ----------------------------------------------------

        charge_power = 0.0
        discharge_power = 0.0

        grid_demand_before_battery = (
            remaining_building
            + remaining_ev
        )

        if battery_available:

            # ----------------------------------------------
            # Charge from solar surplus.
            # ----------------------------------------------

            available_soc_room = max(
                0.0,
                soc_max
                - current_soc,
            )

            available_storage_kWh = (
                available_soc_room
                / 100.0
                * battery_capacity
            )

            max_charge_energy = (
                available_storage_kWh
                / CHARGE_EFFICIENCY
            )

            max_charge_power_soc = (
                max_charge_energy
                / INTERVAL_HOURS
            )

            if remaining_solar > EPS:

                charge_power = min(
                    remaining_solar,
                    charge_limit,
                    max_charge_power_soc,
                )

            # ----------------------------------------------
            # If no charging, consider discharge.
            # ----------------------------------------------

            if (
                charge_power <= EPS
                and grid_demand_before_battery > EPS
            ):

                high_tariff = (
                    tariff
                    >= tariff_threshold
                )

                high_load = (
                    building
                    >= (
                        0.75
                        * max_building
                    )
                    if max_building > 0
                    else False
                )

                if high_tariff or high_load:

                    available_soc_energy = (
                        max(
                            0.0,
                            current_soc
                            - soc_min,
                        )
                        / 100.0
                        * battery_capacity
                    )

                    max_discharge_power_soc = (
                        available_soc_energy
                        * DISCHARGE_EFFICIENCY
                        / INTERVAL_HOURS
                    )

                    discharge_power = min(
                        grid_demand_before_battery,
                        discharge_limit,
                        max_discharge_power_soc,
                    )

            if (
                charge_power > EPS
                and discharge_power > EPS
            ):

                optimized[
                    "simultaneous_charge_discharge"
                ] += 1

                discharge_power = 0.0

        # ----------------------------------------------------
        # Battery SOC update
        # ----------------------------------------------------

        if battery_available:

            charged_energy = (
                charge_power
                * INTERVAL_HOURS
                * CHARGE_EFFICIENCY
            )

            discharged_energy = (
                discharge_power
                * INTERVAL_HOURS
                / DISCHARGE_EFFICIENCY
            )

            expected_soc_change = (
                (
                    charged_energy
                    - discharged_energy
                )
                / battery_capacity
                * 100.0
            )

            next_soc = (
                current_soc
                + expected_soc_change
            )

            if (
                next_soc
                < soc_min
                - VALIDATION_TOLERANCE
                or next_soc
                > soc_max
                + VALIDATION_TOLERANCE
            ):

                optimized[
                    "soc_violations"
                ] += 1

                next_soc = max(
                    soc_min,
                    min(
                        soc_max,
                        next_soc,
                    ),
                )

            actual_soc_energy_change = (
                (
                    next_soc
                    - current_soc
                )
                / 100.0
                * battery_capacity
            )

            optimized[
                "energy_balance_error_kWh"
            ] += abs(
                actual_soc_energy_change
                - (
                    charged_energy
                    - discharged_energy
                )
            )

            current_soc = next_soc

        # ----------------------------------------------------
        # Remaining solar after EV and battery.
        # This becomes export.
        # ----------------------------------------------------

        solar_export = max(
            0.0,
            remaining_solar
            - charge_power,
        )

        # ----------------------------------------------------
        # Grid import.
        # ----------------------------------------------------

        grid_import = max(
            0.0,
            grid_demand_before_battery
            + charge_power
            - discharge_power,
        )

        # ----------------------------------------------------
        # Site load.
        # ----------------------------------------------------

        site_load = (
            building
            + ev
        )

        optimized[
            "site_energy_kWh"
        ] += (
            site_load
            * INTERVAL_HOURS
        )

        optimized[
            "grid_energy_kWh"
        ] += (
            grid_import
            * INTERVAL_HOURS
        )

        optimized[
            "cost_INR"
        ] += (
            grid_import
            * INTERVAL_HOURS
            * tariff
        )

        optimized[
            "solar_direct_kWh"
        ] += (
            direct_solar
            * INTERVAL_HOURS
        )

        optimized[
            "solar_to_EV_kWh"
        ] += (
            solar_to_ev
            * INTERVAL_HOURS
        )

        optimized[
            "battery_charge_kWh"
        ] += (
            charge_power
            * INTERVAL_HOURS
        )

        optimized[
            "battery_discharge_kWh"
        ] += (
            discharge_power
            * INTERVAL_HOURS
        )

        optimized[
            "peak_grid_kW"
        ] = max(
            optimized[
                "peak_grid_kW"
            ],
            grid_import,
        )

        optimized[
            "peak_site_load_kW"
        ] = max(
            optimized[
                "peak_site_load_kW"
            ],
            site_load,
        )

    # --------------------------------------------------------
    # EV conservation
    # --------------------------------------------------------

    optimized[
        "EV_energy_conservation_error_kWh"
    ] = (
        optimized[
            "EV_energy_kWh"
        ]
        - total_ev_energy
    )

    return (
        baseline,
        optimized,
    )


# ============================================================
# Read master dataset
# ============================================================

def read_master():

    days = defaultdict(list)

    society_rows = {
        society: []
        for society in SOCIETIES
    }

    processed = 0

    print()
    print("Reading master dataset once...")
    print("-" * 70)

    with MASTER_FILE.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as file:

        reader = csv.DictReader(
            file
        )

        required_columns = [
            "Society_ID",
            "Timestamp",
            "Building_Load_kW",
            "Solar_Generation_kW",
            "Grid_Import_kW",
            "Grid_Export_kW",
            "Battery_SOC_pct",
            "Battery_Charge_kW",
            "Battery_Discharge_kW",
            "EV_Charging_kW",
            "Tariff_INR_per_kWh",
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

        for raw in reader:

            society = str(
                raw["Society_ID"]
            ).strip()

            if society not in SOCIETIES:

                raise ValueError(
                    f"Unexpected Society_ID: {society}"
                )

            row = parse_row(
                raw
            )

            timestamp = row[
                "timestamp"
            ]

            date = timestamp[:10]

            days[
                (
                    society,
                    date,
                )
            ].append(
                row
            )

            society_rows[
                society
            ].append(
                row
            )

            processed += 1

    if processed != EXPECTED_ROWS:

        raise ValueError(
            f"Expected {EXPECTED_ROWS:,} rows, "
            f"read {processed:,}."
        )

    print(
        f"Master records read: "
        f"{processed:,}"
    )

    print(
        f"Daily groups: "
        f"{len(days):,}"
    )

    return (
        days,
        society_rows,
    )


# ============================================================
# Society processing
# ============================================================

def process_society(
    society,
    days,
    rows,
):

    result = empty_result()

    stats = battery_statistics(
        rows
    )

    result[
        "battery_unavailable_intervals"
    ] = stats[
        "missing_intervals"
    ]

    for (
        society_id,
        date,
    ), day_rows in sorted(
        days.items()
    ):

        if society_id != society:
            continue

        result[
            "days_processed"
        ] += 1

        battery_missing = sum(
            1
            for row in day_rows
            if (
                row["soc"] is None
                or row["charge"] is None
                or row["discharge"] is None
            )
        )

        # A day can still be optimized without battery if
        # battery telemetry is unavailable, but this implementation
        # requires valid battery data for the battery component.
        if battery_missing > 0:

            continue

        if (
            stats[
                "effective_capacity_kWh"
            ] is None
        ):

            continue

        baseline, optimized = optimize_day(
            day_rows,

            stats[
                "effective_capacity_kWh"
            ],

            stats["soc_min"],
            stats["soc_max"],

            stats["charge_limit"],
            stats["discharge_limit"],
        )

        result[
            "valid_optimization_days"
        ] += 1

        # ----------------------------------------------------
        # Baseline accumulation
        # ----------------------------------------------------

        result[
            "baseline_site_energy_kWh"
        ] += baseline[
            "site_energy_kWh"
        ]

        result[
            "baseline_EV_energy_kWh"
        ] += baseline[
            "EV_energy_kWh"
        ]

        result[
            "baseline_grid_energy_kWh"
        ] += baseline[
            "grid_energy_kWh"
        ]

        result[
            "baseline_cost_INR"
        ] += baseline[
            "cost_INR"
        ]

        result[
            "baseline_solar_direct_kWh"
        ] += baseline[
            "solar_direct_kWh"
        ]

        result[
            "baseline_solar_to_EV_kWh"
        ] += baseline[
            "solar_to_EV_kWh"
        ]

        result[
            "baseline_battery_charge_kWh"
        ] += baseline[
            "battery_charge_kWh"
        ]

        result[
            "baseline_battery_discharge_kWh"
        ] += baseline[
            "battery_discharge_kWh"
        ]

        result[
            "baseline_peak_grid_kW"
        ] = max(
            result[
                "baseline_peak_grid_kW"
            ],
            baseline[
                "peak_grid_kW"
            ],
        )

        result[
            "baseline_peak_site_load_kW"
        ] = max(
            result[
                "baseline_peak_site_load_kW"
            ],
            baseline[
                "peak_site_load_kW"
            ],
        )

        # ----------------------------------------------------
        # Optimized accumulation
        # ----------------------------------------------------

        result[
            "optimized_site_energy_kWh"
        ] += optimized[
            "site_energy_kWh"
        ]

        result[
            "optimized_EV_energy_kWh"
        ] += optimized[
            "EV_energy_kWh"
        ]

        result[
            "optimized_grid_energy_kWh"
        ] += optimized[
            "grid_energy_kWh"
        ]

        result[
            "optimized_cost_INR"
        ] += optimized[
            "cost_INR"
        ]

        result[
            "optimized_solar_direct_kWh"
        ] += optimized[
            "solar_direct_kWh"
        ]

        result[
            "optimized_solar_to_EV_kWh"
        ] += optimized[
            "solar_to_EV_kWh"
        ]

        result[
            "optimized_battery_charge_kWh"
        ] += optimized[
            "battery_charge_kWh"
        ]

        result[
            "optimized_battery_discharge_kWh"
        ] += optimized[
            "battery_discharge_kWh"
        ]

        result[
            "optimized_peak_grid_kW"
        ] = max(
            result[
                "optimized_peak_grid_kW"
            ],
            optimized[
                "peak_grid_kW"
            ],
        )

        result[
            "optimized_peak_site_load_kW"
        ] = max(
            result[
                "optimized_peak_site_load_kW"
            ],
            optimized[
                "peak_site_load_kW"
            ],
        )

        result[
            "soc_violations"
        ] += optimized[
            "soc_violations"
        ]

        result[
            "simultaneous_charge_discharge"
        ] += optimized[
            "simultaneous_charge_discharge"
        ]

        result[
            "energy_balance_error_kWh"
        ] += optimized[
            "energy_balance_error_kWh"
        ]

        result[
            "ev_energy_conservation_error_kWh"
        ] += abs(
            optimized[
                "EV_energy_conservation_error_kWh"
            ]
        )

    return (
        result,
        stats,
    )


# ============================================================
# Final society report
# ============================================================

def finalize_society(result, stats):
    """Build a dashboard-compatible report for one society or uploaded dataset."""
    baseline_grid = result["baseline_grid_energy_kWh"]
    optimized_grid = result["optimized_grid_energy_kWh"]
    baseline_cost = result["baseline_cost_INR"]
    optimized_cost = result["optimized_cost_INR"]
    baseline_ev = result["baseline_EV_energy_kWh"]
    optimized_ev = result["optimized_EV_energy_kWh"]
    baseline_peak = result["baseline_peak_grid_kW"]
    optimized_peak = result["optimized_peak_grid_kW"]

    baseline = {
        "site_energy_kWh": round(result["baseline_site_energy_kWh"], 3),
        "EV_energy_kWh": round(baseline_ev, 3),
        "grid_energy_kWh": round(baseline_grid, 3),
        "cost_INR": round(baseline_cost, 2),
        "solar_direct_kWh": round(result["baseline_solar_direct_kWh"], 3),
        "solar_to_EV_kWh": round(result["baseline_solar_to_EV_kWh"], 3),
        "battery_charge_kWh": round(result["baseline_battery_charge_kWh"], 3),
        "battery_discharge_kWh": round(result["baseline_battery_discharge_kWh"], 3),
        "peak_grid_kW": round(baseline_peak, 3),
        "peak_site_load_kW": round(result["baseline_peak_site_load_kW"], 3),
    }
    optimized = {
        "site_energy_kWh": round(result["optimized_site_energy_kWh"], 3),
        "EV_energy_kWh": round(optimized_ev, 3),
        "grid_energy_kWh": round(optimized_grid, 3),
        "cost_INR": round(optimized_cost, 2),
        "solar_direct_kWh": round(result["optimized_solar_direct_kWh"], 3),
        "solar_to_EV_kWh": round(result["optimized_solar_to_EV_kWh"], 3),
        "battery_charge_kWh": round(result["optimized_battery_charge_kWh"], 3),
        "battery_discharge_kWh": round(result["optimized_battery_discharge_kWh"], 3),
        "peak_grid_kW": round(optimized_peak, 3),
        "peak_site_load_kW": round(result["optimized_peak_site_load_kW"], 3),
    }
    grid_reduction = baseline_grid - optimized_grid
    cost_savings = baseline_cost - optimized_cost
    return {
        "data_quality": {
            "days_processed": result["days_processed"],
            "valid_optimization_days": result["valid_optimization_days"],
            "battery_unavailable_intervals": result["battery_unavailable_intervals"],
        },
        "battery_constraints": {
            "effective_capacity_kWh": round(stats["effective_capacity_kWh"] or 0.0, 3),
            "capacity_is_rated_specification": False,
            "capacity_basis": "Median effective capacity inferred from measured SOC transitions and battery power.",
            "SOC_min_pct": stats["soc_min"],
            "SOC_max_pct": stats["soc_max"],
            "charge_limit_kW": round(stats["charge_limit"], 3),
            "discharge_limit_kW": round(stats["discharge_limit"], 3),
            "capacity_transition_samples": stats["capacity_samples"],
        },
        "baseline": baseline,
        "optimized": optimized,
        "impact": {
            "grid_reduction_kWh": round(grid_reduction, 3),
            "grid_reduction_pct": round(grid_reduction / baseline_grid * 100, 3) if baseline_grid > 0 else 0.0,
            "cost_savings_INR": round(cost_savings, 2),
            "cost_savings_pct": round(cost_savings / baseline_cost * 100, 3) if baseline_cost > 0 else 0.0,
            "solar_to_EV_increase_kWh": round(result["optimized_solar_to_EV_kWh"] - result["baseline_solar_to_EV_kWh"], 3),
            "battery_discharge_change_kWh": round(result["optimized_battery_discharge_kWh"] - result["baseline_battery_discharge_kWh"], 3),
            "peak_grid_reduction_kW": round(baseline_peak - optimized_peak, 3),
        },
        "validation": {
            "EV_energy_conservation_error_kWh": round(result["ev_energy_conservation_error_kWh"], 8),
            "EV_energy_conserved": result["ev_energy_conservation_error_kWh"] < VALIDATION_TOLERANCE,
            "SOC_violations": result["soc_violations"],
            "SOC_constraints_valid": result["soc_violations"] == 0,
            "simultaneous_charge_discharge": result["simultaneous_charge_discharge"],
            "no_simultaneous_charge_discharge": result["simultaneous_charge_discharge"] == 0,
            "battery_energy_balance_error_kWh": round(result["energy_balance_error_kWh"], 8),
            "battery_energy_balance_valid": result["energy_balance_error_kWh"] < VALIDATION_TOLERANCE,
            "optimized_grid_nonnegative": optimized_grid >= -EPS,
            "optimized_cost_nonnegative": optimized_cost >= -EPS,
        },
        "status": "COMPLETED",
    }


# ============================================================
# Main execution
# ============================================================

def main():
    print()
    print("=" * 70)
    print("GRIDPILOT AI - STEP 8")
    print("INTEGRATED ENERGY OPTIMIZATION")
    print("=" * 70)

    if not MASTER_FILE.exists():
        raise FileNotFoundError("Master dataset not found:\n" + str(MASTER_FILE))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    days, society_rows = read_master()
    society_results = {}
    raw_results = {}

    print()
    print("=" * 70)
    print("INTEGRATED COORDINATED OPTIMIZATION")
    print("=" * 70)
    for society in SOCIETIES:
        print()
        print(f"Optimizing {society}...")
        result, stats = process_society(society, days, society_rows[society])
        raw_results[society] = result
        final = finalize_society(result, stats)
        society_results[society] = final
        print(f"  Effective capacity : {final['battery_constraints']['effective_capacity_kWh']:,.3f} kWh")
        print(f"  Valid days         : {final['data_quality']['valid_optimization_days']:,}")
        print(f"  Grid reduction     : {final['impact']['grid_reduction_kWh']:,.2f} kWh ({final['impact']['grid_reduction_pct']:.2f}%)")
        print(f"  Cost savings       : ₹{final['impact']['cost_savings_INR']:,.2f} ({final['impact']['cost_savings_pct']:.2f}%)")
        print(f"  EV energy error    : {final['validation']['EV_energy_conservation_error_kWh']:.8f} kWh")
        print(f"  SOC violations     : {final['validation']['SOC_violations']}")
        print(f"  Simultaneous C/D   : {final['validation']['simultaneous_charge_discharge']}")
        print(f"  Battery balance    : {final['validation']['battery_energy_balance_error_kWh']:.8f} kWh")

    portfolio = empty_result()
    sum_keys = (
        "days_processed", "valid_optimization_days", "battery_unavailable_intervals",
        "baseline_site_energy_kWh", "optimized_site_energy_kWh",
        "baseline_EV_energy_kWh", "optimized_EV_energy_kWh",
        "baseline_grid_energy_kWh", "optimized_grid_energy_kWh",
        "baseline_cost_INR", "optimized_cost_INR",
        "baseline_solar_direct_kWh", "optimized_solar_direct_kWh",
        "baseline_solar_to_EV_kWh", "optimized_solar_to_EV_kWh",
        "baseline_battery_charge_kWh", "optimized_battery_charge_kWh",
        "baseline_battery_discharge_kWh", "optimized_battery_discharge_kWh",
        "soc_violations", "simultaneous_charge_discharge",
        "energy_balance_error_kWh", "ev_energy_conservation_error_kWh",
    )
    peak_keys = (
        "baseline_peak_grid_kW", "optimized_peak_grid_kW",
        "baseline_peak_site_load_kW", "optimized_peak_site_load_kW",
    )
    for result in raw_results.values():
        for key in sum_keys:
            portfolio[key] += result[key]
        for key in peak_keys:
            portfolio[key] = max(portfolio[key], result[key])

    baseline_grid = portfolio["baseline_grid_energy_kWh"]
    optimized_grid = portfolio["optimized_grid_energy_kWh"]
    baseline_cost = portfolio["baseline_cost_INR"]
    optimized_cost = portfolio["optimized_cost_INR"]
    portfolio_baseline = {
        "site_energy_kWh": round(portfolio["baseline_site_energy_kWh"], 3),
        "EV_energy_kWh": round(portfolio["baseline_EV_energy_kWh"], 3),
        "grid_energy_kWh": round(baseline_grid, 3),
        "cost_INR": round(baseline_cost, 2),
        "solar_direct_kWh": round(portfolio["baseline_solar_direct_kWh"], 3),
        "solar_to_EV_kWh": round(portfolio["baseline_solar_to_EV_kWh"], 3),
        "battery_charge_kWh": round(portfolio["baseline_battery_charge_kWh"], 3),
        "battery_discharge_kWh": round(portfolio["baseline_battery_discharge_kWh"], 3),
        "peak_grid_kW": round(portfolio["baseline_peak_grid_kW"], 3),
        "peak_site_load_kW": round(portfolio["baseline_peak_site_load_kW"], 3),
    }
    portfolio_optimized = {
        "site_energy_kWh": round(portfolio["optimized_site_energy_kWh"], 3),
        "EV_energy_kWh": round(portfolio["optimized_EV_energy_kWh"], 3),
        "grid_energy_kWh": round(optimized_grid, 3),
        "cost_INR": round(optimized_cost, 2),
        "solar_direct_kWh": round(portfolio["optimized_solar_direct_kWh"], 3),
        "solar_to_EV_kWh": round(portfolio["optimized_solar_to_EV_kWh"], 3),
        "battery_charge_kWh": round(portfolio["optimized_battery_charge_kWh"], 3),
        "battery_discharge_kWh": round(portfolio["optimized_battery_discharge_kWh"], 3),
        "peak_grid_kW": round(portfolio["optimized_peak_grid_kW"], 3),
        "peak_site_load_kW": round(portfolio["optimized_peak_site_load_kW"], 3),
    }
    grid_reduction = baseline_grid - optimized_grid
    cost_savings = baseline_cost - optimized_cost
    portfolio_report = {
        "baseline": portfolio_baseline,
        "optimized": portfolio_optimized,
        "impact": {
            "grid_reduction_kWh": round(grid_reduction, 3),
            "grid_reduction_pct": round(grid_reduction / baseline_grid * 100, 3) if baseline_grid > 0 else 0.0,
            "cost_savings_INR": round(cost_savings, 2),
            "cost_savings_pct": round(cost_savings / baseline_cost * 100, 3) if baseline_cost > 0 else 0.0,
            "solar_to_EV_increase_kWh": round(portfolio["optimized_solar_to_EV_kWh"] - portfolio["baseline_solar_to_EV_kWh"], 3),
            "battery_discharge_change_kWh": round(portfolio["optimized_battery_discharge_kWh"] - portfolio["baseline_battery_discharge_kWh"], 3),
            "peak_grid_reduction_kW": round(portfolio["baseline_peak_grid_kW"] - portfolio["optimized_peak_grid_kW"], 3),
        },
        "validation": {
            "EV_energy_conservation_error_kWh": round(portfolio["ev_energy_conservation_error_kWh"], 8),
            "EV_energy_conserved": portfolio["ev_energy_conservation_error_kWh"] < VALIDATION_TOLERANCE,
            "SOC_violations": portfolio["soc_violations"],
            "SOC_constraints_valid": portfolio["soc_violations"] == 0,
            "simultaneous_charge_discharge": portfolio["simultaneous_charge_discharge"],
            "no_simultaneous_charge_discharge": portfolio["simultaneous_charge_discharge"] == 0,
            "battery_energy_balance_error_kWh": round(portfolio["energy_balance_error_kWh"], 8),
            "battery_energy_balance_valid": portfolio["energy_balance_error_kWh"] < VALIDATION_TOLERANCE,
            "optimized_grid_nonnegative": optimized_grid >= -EPS,
            "optimized_cost_nonnegative": optimized_cost >= -EPS,
        },
        "data_quality": {
            "valid_optimization_days": portfolio["valid_optimization_days"],
            "battery_unavailable_intervals": portfolio["battery_unavailable_intervals"],
        },
    }

    output = {
        "project": "GridPilot AI",
        "step": "Step 8 - Integrated Energy Optimization",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": str(MASTER_FILE.relative_to(PROJECT_ROOT)),
        "architecture": {
            "inputs": ["Building load", "Solar generation", "EV charging", "Battery SOC", "Battery charge power", "Battery discharge power", "Grid import", "Grid tariff"],
            "coordinated_components": ["Solar allocation", "EV charging scheduling", "Battery charging", "Battery discharging", "Grid import", "Tariff-aware dispatch"],
            "optimization_type": "Deterministic timestamp-level counterfactual dispatch",
        },
        "model_parameters": {
            "interval_minutes": 15,
            "flexible_EV_fraction": FLEXIBLE_EV_FRACTION,
            "charge_efficiency": CHARGE_EFFICIENCY,
            "discharge_efficiency": DISCHARGE_EFFICIENCY,
        },
        "societies": society_results,
        "portfolio": portfolio_report,
        "engineering_notes": [
            "The original master dataset is used as the baseline.",
            "Step 6 and Step 7 outputs are not added together, preventing direct double counting.",
            "EV energy is conserved during optimization.",
            "Battery SOC and power constraints are enforced.",
            "Battery capacity is empirically inferred from measured SOC transitions and is not a manufacturer-rated specification.",
            "Missing battery telemetry is treated as unavailable data rather than zero battery activity.",
            "Solar is allocated first to building load, then EV charging, then battery charging.",
            "Remaining demand is supplied by the grid after battery discharge.",
            "This is a counterfactual what-if model and does not claim that the optimized dispatch historically occurred.",
            "Actual deployment requires verified battery capacity, inverter limits, efficiencies, tariff structure and operational constraints.",
        ],
        "status": "COMPLETED",
    }
    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        json.dump(output, file, indent=4)

    print()
    print("=" * 70)
    print("PORTFOLIO INTEGRATED OPTIMIZATION")
    print("=" * 70)
    print(f"Baseline site energy : {portfolio_baseline['site_energy_kWh']:,.2f} kWh")
    print(f"Optimized site energy: {portfolio_optimized['site_energy_kWh']:,.2f} kWh")
    print(f"Baseline EV energy   : {portfolio_baseline['EV_energy_kWh']:,.2f} kWh")
    print(f"Optimized EV energy  : {portfolio_optimized['EV_energy_kWh']:,.2f} kWh")
    print(f"Baseline grid energy : {baseline_grid:,.2f} kWh")
    print(f"Optimized grid energy: {optimized_grid:,.2f} kWh")
    print(f"Grid reduction       : {portfolio_report['impact']['grid_reduction_kWh']:,.2f} kWh ({portfolio_report['impact']['grid_reduction_pct']:.2f}%)")
    print(f"Baseline cost        : ₹{baseline_cost:,.2f}")
    print(f"Optimized cost       : ₹{optimized_cost:,.2f}")
    print(f"Cost savings         : ₹{portfolio_report['impact']['cost_savings_INR']:,.2f} ({portfolio_report['impact']['cost_savings_pct']:.2f}%)")
    print(f"Solar → EV increase  : {portfolio_report['impact']['solar_to_EV_increase_kWh']:,.2f} kWh")
    print(f"Battery discharge Δ  : {portfolio_report['impact']['battery_discharge_change_kWh']:,.2f} kWh")
    print(f"Peak grid reduction  : {portfolio_report['impact']['peak_grid_reduction_kW']:,.2f} kW")
    print()
    print("=" * 70)
    print("VALIDATION")
    print("=" * 70)
    print(f"EV energy conserved       : {portfolio_report['validation']['EV_energy_conserved']}")
    print(f"SOC constraints           : {portfolio_report['validation']['SOC_constraints_valid']}")
    print(f"Simultaneous C/D          : {portfolio_report['validation']['simultaneous_charge_discharge']}")
    print(f"No simultaneous C/D       : {portfolio_report['validation']['no_simultaneous_charge_discharge']}")
    print(f"Battery energy balance    : {portfolio_report['validation']['battery_energy_balance_valid']}")
    print(f"Energy balance error      : {portfolio_report['validation']['battery_energy_balance_error_kWh']:.8f} kWh")
    print(f"Grid non-negative         : {portfolio_report['validation']['optimized_grid_nonnegative']}")
    print()
    print("=" * 70)
    print("STEP 8 COMPLETED")
    print("=" * 70)
    print()
    print(f"Output: {OUTPUT_FILE}")
    print("Master dataset : UNCHANGED")
    print("Optimization   : INTEGRATED")
    print("EV + Battery   : COORDINATED")
    print("Status         : COMPLETED")
    print("=" * 70)


if __name__ == "__main__":
    main()
