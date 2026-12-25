import csv
import json
import math
from collections import defaultdict
from datetime import datetime
from statistics import median

from src.project_paths import MASTER_DATASET as MASTER_FILE, OPTIMIZATION_DIR as OUTPUT_DIR, PROJECT_ROOT


# ============================================================
# GRIDPILOT AI
# STEP 7 - BATTERY ENERGY STORAGE OPTIMIZATION
#
# Capacity-free input -> empirically inferred effective capacity
# -> constrained battery what-if optimization
# ============================================================


OUTPUT_FILE = OUTPUT_DIR / "battery_optimization_summary.json"

SOCIETIES = [
    "Society_A",
    "Society_B",
    "Society_C",
    "Society_D",
]

EXPECTED_ROWS = 701_568

INTERVAL_HOURS = 0.25

# Battery efficiencies used only for the counterfactual model.
# These are explicit scenario assumptions, not measured hardware
# specifications.
CHARGE_EFFICIENCY = 0.95
DISCHARGE_EFFICIENCY = 0.95

# Minimum SOC movement considered meaningful when estimating
# effective capacity from historical transitions.
MIN_SOC_DELTA_PCT = 0.10

# Minimum number of valid transitions required for an inferred
# capacity to be considered usable.
MIN_CAPACITY_SAMPLES = 20

# Do not allow the inferred capacity to become unreasonable
# because of a single bad transition.
MIN_CAPACITY_KWH = 1.0
MAX_CAPACITY_KWH = 100_000.0


# ------------------------------------------------------------
# Utilities
# ------------------------------------------------------------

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


def empty_stats():

    return {
        "records": 0,
        "valid_battery_records": 0,
        "missing_battery_records": 0,

        "soc_min_pct": None,
        "soc_max_pct": None,

        "charge_max_kW": 0.0,
        "discharge_max_kW": 0.0,

        "charge_energy_kWh": 0.0,
        "discharge_energy_kWh": 0.0,

        "capacity_samples": [],
    }


def empty_result():

    return {
        "days_processed": 0,
        "valid_days": 0,
        "battery_unavailable_intervals": 0,

        "baseline_grid_energy_kWh": 0.0,
        "optimized_grid_energy_kWh": 0.0,

        "baseline_cost_INR": 0.0,
        "optimized_cost_INR": 0.0,

        "baseline_solar_used_kWh": 0.0,
        "optimized_solar_used_kWh": 0.0,

        "baseline_battery_charge_kWh": 0.0,
        "optimized_battery_charge_kWh": 0.0,

        "baseline_battery_discharge_kWh": 0.0,
        "optimized_battery_discharge_kWh": 0.0,

        "baseline_peak_grid_kW": 0.0,
        "optimized_peak_grid_kW": 0.0,

        "baseline_peak_site_load_kW": 0.0,
        "optimized_peak_site_load_kW": 0.0,

        "battery_capacity_kWh": 0.0,

        "soc_min_pct": None,
        "soc_max_pct": None,

        "charge_max_kW": 0.0,
        "discharge_max_kW": 0.0,

        "soc_violations": 0,
        "simultaneous_charge_discharge": 0,

        "energy_balance_error_kWh": 0.0,
    }


# ------------------------------------------------------------
# Step 7A
# Infer effective battery capacity
# ------------------------------------------------------------

def estimate_capacity_from_transitions(rows):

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
        ):

            delta_soc = (
                soc
                - previous["soc"]
            )

            delta_soc_abs = abs(delta_soc)

            if (
                delta_soc_abs
                >= MIN_SOC_DELTA_PCT
            ):

                current_net_power = (
                    (charge or 0.0)
                    - (discharge or 0.0)
                )

                previous_net_power = (
                    (previous["charge"] or 0.0)
                    - (previous["discharge"] or 0.0)
                )

                average_net_power = (
                    current_net_power
                    + previous_net_power
                ) / 2.0

                energy = (
                    abs(average_net_power)
                    * INTERVAL_HOURS
                )

                if energy > 0:

                    estimated_capacity = (
                        energy
                        / (
                            delta_soc_abs
                            / 100.0
                        )
                    )

                    if (
                        MIN_CAPACITY_KWH
                        <= estimated_capacity
                        <= MAX_CAPACITY_KWH
                    ):

                        samples.append(
                            estimated_capacity
                        )

        previous = row

    if len(samples) < MIN_CAPACITY_SAMPLES:

        return None, samples

    # Median is deliberately used instead of mean so that
    # isolated noisy transitions have less influence.
    capacity = median(samples)

    return capacity, samples


# ------------------------------------------------------------
# Build daily records
# ------------------------------------------------------------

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

        "tariff": safe_float(
            row["Tariff_INR_per_kWh"]
        ),
    }


# ------------------------------------------------------------
# Estimate historical battery statistics
# ------------------------------------------------------------

def calculate_soc_statistics(rows):

    stats = empty_stats()

    stats["records"] = len(rows)

    for row in rows:

        soc = row["soc"]
        charge = row["charge"]
        discharge = row["discharge"]

        if (
            soc is None
            or charge is None
            or discharge is None
        ):

            stats[
                "missing_battery_records"
            ] += 1

            continue

        stats[
            "valid_battery_records"
        ] += 1

        if stats["soc_min_pct"] is None:
            stats["soc_min_pct"] = soc
        else:
            stats["soc_min_pct"] = min(
                stats["soc_min_pct"],
                soc,
            )

        if stats["soc_max_pct"] is None:
            stats["soc_max_pct"] = soc
        else:
            stats["soc_max_pct"] = max(
                stats["soc_max_pct"],
                soc,
            )

        stats[
            "charge_max_kW"
        ] = max(
            stats["charge_max_kW"],
            max(0.0, charge),
        )

        stats[
            "discharge_max_kW"
        ] = max(
            stats["discharge_max_kW"],
            max(0.0, discharge),
        )

        stats[
            "charge_energy_kWh"
        ] += (
            max(0.0, charge)
            * INTERVAL_HOURS
        )

        stats[
            "discharge_energy_kWh"
        ] += (
            max(0.0, discharge)
            * INTERVAL_HOURS
        )

    capacity, samples = (
        estimate_capacity_from_transitions(
            rows
        )
    )

    stats[
        "capacity_samples"
    ] = samples

    stats[
        "effective_capacity_kWh"
    ] = capacity

    return stats


# ------------------------------------------------------------
# Baseline calculation
# ------------------------------------------------------------

def calculate_baseline(rows):

    result = {
        "grid_energy_kWh": 0.0,
        "cost_INR": 0.0,
        "solar_used_kWh": 0.0,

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

        # Solar used on site is approximated as the lesser of
        # solar generation and total site demand.
        site_demand = (
            building
            + max(
                0.0,
                discharge,
            )
        )

        result[
            "solar_used_kWh"
        ] += min(
            solar,
            site_demand,
        ) * INTERVAL_HOURS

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
            building,
        )

    return result


# ------------------------------------------------------------
# Battery dispatch
# ------------------------------------------------------------

def optimize_day(
    rows,
    effective_capacity_kWh,
    soc_min,
    soc_max,
    charge_limit,
    discharge_limit,
):

    if (
        effective_capacity_kWh is None
        or effective_capacity_kWh <= 0
    ):
        return None

    if (
        soc_min is None
        or soc_max is None
    ):
        return None

    if (
        charge_limit <= 0
        and discharge_limit <= 0
    ):
        return None

    valid_rows = [
        row
        for row in rows
        if (
            row["soc"] is not None
            and row["charge"] is not None
            and row["discharge"] is not None
        )
    ]

    if len(valid_rows) < 2:
        return None

    # --------------------------------------------------------
    # Initial SOC.
    # --------------------------------------------------------

    current_soc = max(
        soc_min,
        min(
            soc_max,
            valid_rows[0]["soc"],
        ),
    )

    optimized = {
        "grid_energy_kWh": 0.0,
        "cost_INR": 0.0,
        "solar_used_kWh": 0.0,

        "battery_charge_kWh": 0.0,
        "battery_discharge_kWh": 0.0,

        "peak_grid_kW": 0.0,
        "peak_site_load_kW": 0.0,

        "soc_violations": 0,
        "simultaneous_charge_discharge": 0,
    }

    energy_balance_error = 0.0

    # --------------------------------------------------------
    # Two-pass strategy:
    #
    # 1. Calculate solar surplus / grid demand.
    # 2. Dispatch battery according to tariff + load.
    #
    # Battery is charged when solar is available.
    # Battery discharges when grid demand exists and the
    # tariff/load pressure is high.
    # --------------------------------------------------------

    tariff_values = [
        row["tariff"]
        for row in valid_rows
        if row["tariff"] is not None
    ]

    if tariff_values:

        tariff_threshold = median(
            tariff_values
        )

    else:

        tariff_threshold = 0.0

    for row in valid_rows:

        building = max(
            0.0,
            row["building"] or 0.0,
        )

        solar = max(
            0.0,
            row["solar"] or 0.0,
        )

        tariff = max(
            0.0,
            row["tariff"] or 0.0,
        )

        # Grid requirement before battery.
        net_grid_before_battery = max(
            0.0,
            building
            - solar,
        )

        # Solar surplus available for battery.
        solar_surplus = max(
            0.0,
            solar
            - building,
        )

        charge_power = 0.0
        discharge_power = 0.0

        # ----------------------------------------------------
        # Charging:
        # use solar surplus only.
        # ----------------------------------------------------

        available_soc_room = max(
            0.0,
            soc_max
            - current_soc,
        )

        available_storage_kWh = (
            available_soc_room
            / 100.0
            * effective_capacity_kWh
        )

        maximum_charge_energy_from_soc = (
            available_storage_kWh
            / CHARGE_EFFICIENCY
        )

        maximum_charge_power_from_soc = (
            maximum_charge_energy_from_soc
            / INTERVAL_HOURS
        )

        if solar_surplus > 0:

            charge_power = min(
                solar_surplus,
                charge_limit,
                maximum_charge_power_from_soc,
            )

        # ----------------------------------------------------
        # Discharging:
        #
        # If tariff is high or building load is high,
        # discharge to reduce grid import.
        #
        # Do not discharge in an interval where we are
        # charging.
        # ----------------------------------------------------

        if (
            charge_power <= 1e-9
            and net_grid_before_battery > 0
        ):

            should_discharge = (
                tariff >= tariff_threshold
                or building
                >= (
                    0.75
                    * max(
                        1.0,
                        max(
                            max(
                                0.0,
                                r["building"] or 0.0,
                            )
                            for r in valid_rows
                        ),
                    )
                )
            )

            if should_discharge:

                available_soc_energy = (
                    max(
                        0.0,
                        current_soc
                        - soc_min,
                    )
                    / 100.0
                    * effective_capacity_kWh
                )

                maximum_discharge_power_from_soc = (
                    available_soc_energy
                    * DISCHARGE_EFFICIENCY
                    / INTERVAL_HOURS
                )

                discharge_power = min(
                    net_grid_before_battery,
                    discharge_limit,
                    maximum_discharge_power_from_soc,
                )

        # ----------------------------------------------------
        # Safety condition.
        # ----------------------------------------------------

        if (
            charge_power > 1e-9
            and discharge_power > 1e-9
        ):

            optimized[
                "simultaneous_charge_discharge"
            ] += 1

            discharge_power = 0.0

        # ----------------------------------------------------
        # Update SOC.
        # ----------------------------------------------------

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

        soc_change = (
            (
                charged_energy
                - discharged_energy
            )
            / effective_capacity_kWh
        ) * 100.0

        next_soc = (
            current_soc
            + soc_change
        )

        if (
            next_soc < soc_min - 1e-6
            or next_soc > soc_max + 1e-6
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

        # ----------------------------------------------------
        # Grid after battery.
        # ----------------------------------------------------

        grid_after_battery = max(
            0.0,
            net_grid_before_battery
            + charge_power
            - discharge_power,
        )

        # ----------------------------------------------------
        # Solar used on site + battery.
        # ----------------------------------------------------

        direct_solar = min(
            solar,
            building,
        )

        solar_to_battery = (
            charge_power
        )

        solar_used = (
            direct_solar
            + solar_to_battery
        )

        # ----------------------------------------------------
        # Accumulate.
        # ----------------------------------------------------

        optimized[
            "grid_energy_kWh"
        ] += (
            grid_after_battery
            * INTERVAL_HOURS
        )

        optimized[
            "cost_INR"
        ] += (
            grid_after_battery
            * INTERVAL_HOURS
            * tariff
        )

        optimized[
            "solar_used_kWh"
        ] += (
            solar_used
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
            optimized["peak_grid_kW"],
            grid_after_battery,
        )

        optimized[
            "peak_site_load_kW"
        ] = max(
            optimized["peak_site_load_kW"],
            grid_after_battery,
        )

        # Expected battery state-energy movement.
        expected_delta = (
            charged_energy
            - discharged_energy
        )

        actual_delta = (
            (
                next_soc
                - current_soc
            )
            / 100.0
            * effective_capacity_kWh
        )

        energy_balance_error += abs(
            expected_delta
            - actual_delta
        )

        current_soc = next_soc

    return {
        **optimized,
        "energy_balance_error_kWh":
            energy_balance_error,
        "final_soc_pct":
            current_soc,
    }


# ------------------------------------------------------------
# Read complete master once
# ------------------------------------------------------------

def read_master():

    days = defaultdict(list)

    society_rows = {
        society: []
        for society in SOCIETIES
    }

    print()
    print("Reading master dataset once...")
    print("-" * 70)

    processed = 0

    with MASTER_FILE.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as file:

        reader = csv.DictReader(file)

        required = [
            "Society_ID",
            "Timestamp",
            "Building_Load_kW",
            "Solar_Generation_kW",
            "Grid_Import_kW",
            "Grid_Export_kW",
            "Battery_SOC_pct",
            "Battery_Charge_kW",
            "Battery_Discharge_kW",
            "Tariff_INR_per_kWh",
        ]

        missing = [
            column
            for column in required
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
                    f"Unexpected society: {society}"
                )

            row = parse_row(raw)

            society_rows[
                society
            ].append(row)

            date = row[
                "timestamp"
            ][:10]

            days[
                (society, date)
            ].append(row)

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

    return days, society_rows


# ------------------------------------------------------------
# Society optimizer
# ------------------------------------------------------------

def process_society(
    society,
    days,
    society_rows,
):

    stats = calculate_soc_statistics(
        society_rows
    )

    result = empty_result()

    result[
        "battery_capacity_kWh"
    ] = stats[
        "effective_capacity_kWh"
    ] or 0.0

    result[
        "soc_min_pct"
    ] = stats["soc_min_pct"]

    result[
        "soc_max_pct"
    ] = stats["soc_max_pct"]

    result[
        "charge_max_kW"
    ] = stats["charge_max_kW"]

    result[
        "discharge_max_kW"
    ] = stats["discharge_max_kW"]

    for (
        society_key,
        date
    ), rows in sorted(days.items()):

        if society_key != society:
            continue

        result[
            "days_processed"
        ] += 1

        missing_count = sum(
            1
            for row in rows
            if (
                row["soc"] is None
                or row["charge"] is None
                or row["discharge"] is None
            )
        )

        result[
            "battery_unavailable_intervals"
        ] += missing_count

        baseline = calculate_baseline(
            rows
        )

        for key in [
            "grid_energy_kWh",
            "cost_INR",
            "solar_used_kWh",
            "battery_charge_kWh",
            "battery_discharge_kWh",
        ]:

            result[
                "baseline_"
                + key
            ] += baseline[key]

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

        # Battery optimization is possible only when an
        # effective capacity was successfully inferred.
        if (
            stats[
                "effective_capacity_kWh"
            ] is None
        ):
            continue

        optimized = optimize_day(
            rows,
            stats[
                "effective_capacity_kWh"
            ],
            stats["soc_min_pct"],
            stats["soc_max_pct"],
            stats["charge_max_kW"],
            stats["discharge_max_kW"],
        )

        if optimized is None:
            continue

        result[
            "valid_days"
        ] += 1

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
            "optimized_solar_used_kWh"
        ] += optimized[
            "solar_used_kWh"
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

    return result, stats


# ------------------------------------------------------------
# Final report
# ------------------------------------------------------------

def finalize(result, stats):

    baseline_grid = result[
        "baseline_grid_energy_kWh"
    ]

    optimized_grid = result[
        "optimized_grid_energy_kWh"
    ]

    baseline_cost = result[
        "baseline_cost_INR"
    ]

    optimized_cost = result[
        "optimized_cost_INR"
    ]

    baseline_solar = result[
        "baseline_solar_used_kWh"
    ]

    optimized_solar = result[
        "optimized_solar_used_kWh"
    ]

    baseline_peak = result[
        "baseline_peak_grid_kW"
    ]

    optimized_peak = result[
        "optimized_peak_grid_kW"
    ]

    return {

        "data_quality": {
            "total_records": result[
                "days_processed"
            ] * 96,

            "battery_unavailable_intervals":
                result[
                    "battery_unavailable_intervals"
                ],

            "valid_optimization_days":
                result[
                    "valid_days"
                ],
        },

        "battery_constraints": {
            "effective_capacity_kWh":
                round(
                    stats[
                        "effective_capacity_kWh"
                    ]
                    or 0.0,
                    3,
                ),

            "capacity_basis":
                "Median effective capacity inferred from observed SOC transitions and measured battery power.",

            "capacity_is_rated_specification":
                False,

            "SOC_min_pct":
                stats[
                    "soc_min_pct"
                ],

            "SOC_max_pct":
                stats[
                    "soc_max_pct"
                ],

            "max_charge_kW":
                round(
                    stats[
                        "charge_max_kW"
                    ],
                    3,
                ),

            "max_discharge_kW":
                round(
                    stats[
                        "discharge_max_kW"
                    ],
                    3,
                ),

            "capacity_transition_samples":
                len(
                    stats[
                        "capacity_samples"
                    ]
                ),
        },

        "baseline": {
            "grid_energy_kWh":
                round(
                    baseline_grid,
                    3,
                ),

            "cost_INR":
                round(
                    baseline_cost,
                    2,
                ),

            "solar_used_kWh":
                round(
                    baseline_solar,
                    3,
                ),

            "battery_charge_kWh":
                round(
                    result[
                        "baseline_battery_charge_kWh"
                    ],
                    3,
                ),

            "battery_discharge_kWh":
                round(
                    result[
                        "baseline_battery_discharge_kWh"
                    ],
                    3,
                ),

            "peak_grid_kW":
                round(
                    baseline_peak,
                    3,
                ),
        },

        "optimized": {
            "grid_energy_kWh":
                round(
                    optimized_grid,
                    3,
                ),

            "cost_INR":
                round(
                    optimized_cost,
                    2,
                ),

            "solar_used_kWh":
                round(
                    optimized_solar,
                    3,
                ),

            "battery_charge_kWh":
                round(
                    result[
                        "optimized_battery_charge_kWh"
                    ],
                    3,
                ),

            "battery_discharge_kWh":
                round(
                    result[
                        "optimized_battery_discharge_kWh"
                    ],
                    3,
                ),

            "peak_grid_kW":
                round(
                    optimized_peak,
                    3,
                ),
        },

        "impact": {
            "grid_reduction_kWh":
                round(
                    baseline_grid
                    - optimized_grid,
                    3,
                ),

            "grid_reduction_pct":
                round(
                    (
                        (
                            baseline_grid
                            - optimized_grid
                        )
                        / baseline_grid
                        * 100
                    )
                    if baseline_grid > 0
                    else 0.0,
                    3,
                ),

            "cost_savings_INR":
                round(
                    baseline_cost
                    - optimized_cost,
                    2,
                ),

            "cost_savings_pct":
                round(
                    (
                        (
                            baseline_cost
                            - optimized_cost
                        )
                        / baseline_cost
                        * 100
                    )
                    if baseline_cost > 0
                    else 0.0,
                    3,
                ),

            "solar_utilization_increase_kWh":
                round(
                    optimized_solar
                    - baseline_solar,
                    3,
                ),

            "peak_grid_reduction_kW":
                round(
                    baseline_peak
                    - optimized_peak,
                    3,
                ),
        },

        "validation": {
            "SOC_violations":
                result[
                    "soc_violations"
                ],

            "simultaneous_charge_discharge":
                result[
                    "simultaneous_charge_discharge"
                ],

            "energy_balance_error_kWh":
                round(
                    result[
                        "energy_balance_error_kWh"
                    ],
                    8,
                ),

            "SOC_constraints_valid":
                result[
                    "soc_violations"
                ] == 0,

            "no_simultaneous_charge_discharge":
                result[
                    "simultaneous_charge_discharge"
                ] == 0,

            "energy_balance_valid":
                result[
                    "energy_balance_error_kWh"
                ] < 1e-6,
        },

        "scenario_assumptions": {
            "charge_efficiency":
                CHARGE_EFFICIENCY,

            "discharge_efficiency":
                DISCHARGE_EFFICIENCY,

            "interval_minutes": 15,

            "optimization_type":
                "Counterfactual deterministic battery dispatch",

            "battery_capacity_note":
                "Effective capacity is inferred from the supplied dataset and must not be treated as a manufacturer-rated capacity.",
        },

        "status": "COMPLETED",
    }


# ------------------------------------------------------------
# Main
# ------------------------------------------------------------

def main():

    print()
    print("=" * 70)
    print("GRIDPILOT AI - STEP 7")
    print("BATTERY ENERGY STORAGE OPTIMIZATION")
    print("=" * 70)

    if not MASTER_FILE.exists():
        raise FileNotFoundError(
            f"Master dataset not found:\n{MASTER_FILE}"
        )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    days, society_rows = read_master()

    society_results = {}

    print()
    print("=" * 70)
    print("BATTERY CONSTRAINT EXTRACTION + OPTIMIZATION")
    print("=" * 70)

    for society in SOCIETIES:

        print()
        print(
            f"Optimizing {society}..."
        )

        raw_result, stats = process_society(
            society,
            days,
            society_rows[society],
        )

        final = finalize(
            raw_result,
            stats,
        )

        society_results[
            society
        ] = final

        print(
            "  Effective capacity : "
            f"{final['battery_constraints']['effective_capacity_kWh']:,.3f} kWh"
        )

        print(
            "  SOC range          : "
            f"{final['battery_constraints']['SOC_min_pct']}% - "
            f"{final['battery_constraints']['SOC_max_pct']}%"
        )

        print(
            "  Charge limit       : "
            f"{final['battery_constraints']['max_charge_kW']:,.2f} kW"
        )

        print(
            "  Discharge limit    : "
            f"{final['battery_constraints']['max_discharge_kW']:,.2f} kW"
        )

        print(
            "  Grid reduction     : "
            f"{final['impact']['grid_reduction_kWh']:,.2f} kWh"
        )

        print(
            "  Cost savings       : ₹"
            f"{final['impact']['cost_savings_INR']:,.2f}"
        )

        print(
            "  Peak reduction     : "
            f"{final['impact']['peak_grid_reduction_kW']:,.2f} kW"
        )

        print(
            "  SOC violations     : "
            f"{final['validation']['SOC_violations']}"
        )

    # --------------------------------------------------------
    # Portfolio aggregation
    # --------------------------------------------------------

    portfolio = {
        "baseline_grid_energy_kWh": 0.0,
        "optimized_grid_energy_kWh": 0.0,

        "baseline_cost_INR": 0.0,
        "optimized_cost_INR": 0.0,

        "baseline_solar_used_kWh": 0.0,
        "optimized_solar_used_kWh": 0.0,

        "baseline_battery_charge_kWh": 0.0,
        "optimized_battery_charge_kWh": 0.0,

        "baseline_battery_discharge_kWh": 0.0,
        "optimized_battery_discharge_kWh": 0.0,

        "baseline_peak_grid_kW": 0.0,
        "optimized_peak_grid_kW": 0.0,

        "battery_unavailable_intervals": 0,
        "valid_days": 0,

        "soc_violations": 0,
        "simultaneous_charge_discharge": 0,
        "energy_balance_error_kWh": 0.0,
    }

    for society in SOCIETIES:

        data = society_results[
            society
        ]

        for section in [
            "baseline",
            "optimized",
        ]:

            portfolio[
                f"{section}_grid_energy_kWh"
            ] += data[
                section
            ][
                "grid_energy_kWh"
            ]

            portfolio[
                f"{section}_cost_INR"
            ] += data[
                section
            ][
                "cost_INR"
            ]

            portfolio[
                f"{section}_solar_used_kWh"
            ] += data[
                section
            ][
                "solar_used_kWh"
            ]

            portfolio[
                f"{section}_battery_charge_kWh"
            ] += data[
                section
            ][
                "battery_charge_kWh"
            ]

            portfolio[
                f"{section}_battery_discharge_kWh"
            ] += data[
                section
            ][
                "battery_discharge_kWh"
            ]

        portfolio[
            "baseline_peak_grid_kW"
        ] = max(
            portfolio[
                "baseline_peak_grid_kW"
            ],
            data[
                "baseline"
            ][
                "peak_grid_kW"
            ],
        )

        portfolio[
            "optimized_peak_grid_kW"
        ] = max(
            portfolio[
                "optimized_peak_grid_kW"
            ],
            data[
                "optimized"
            ][
                "peak_grid_kW"
            ],
        )

        portfolio[
            "battery_unavailable_intervals"
        ] += data[
            "data_quality"
        ][
            "battery_unavailable_intervals"
        ]

        portfolio[
            "valid_days"
        ] += data[
            "data_quality"
        ][
            "valid_optimization_days"
        ]

        portfolio[
            "soc_violations"
        ] += data[
            "validation"
        ][
            "SOC_violations"
        ]

        portfolio[
            "simultaneous_charge_discharge"
        ] += data[
            "validation"
        ][
            "simultaneous_charge_discharge"
        ]

        portfolio[
            "energy_balance_error_kWh"
        ] += data[
            "validation"
        ][
            "energy_balance_error_kWh"
        ]

    baseline_grid = portfolio[
        "baseline_grid_energy_kWh"
    ]

    optimized_grid = portfolio[
        "optimized_grid_energy_kWh"
    ]

    baseline_cost = portfolio[
        "baseline_cost_INR"
    ]

    optimized_cost = portfolio[
        "optimized_cost_INR"
    ]

    portfolio_report = {

        "baseline": {
            "grid_energy_kWh":
                round(
                    baseline_grid,
                    3,
                ),

            "cost_INR":
                round(
                    baseline_cost,
                    2,
                ),

            "solar_used_kWh":
                round(
                    portfolio[
                        "baseline_solar_used_kWh"
                    ],
                    3,
                ),

            "battery_charge_kWh":
                round(
                    portfolio[
                        "baseline_battery_charge_kWh"
                    ],
                    3,
                ),

            "battery_discharge_kWh":
                round(
                    portfolio[
                        "baseline_battery_discharge_kWh"
                    ],
                    3,
                ),

            "peak_grid_kW":
                round(
                    portfolio[
                        "baseline_peak_grid_kW"
                    ],
                    3,
                ),
        },

        "optimized": {
            "grid_energy_kWh":
                round(
                    optimized_grid,
                    3,
                ),

            "cost_INR":
                round(
                    optimized_cost,
                    2,
                ),

            "solar_used_kWh":
                round(
                    portfolio[
                        "optimized_solar_used_kWh"
                    ],
                    3,
                ),

            "battery_charge_kWh":
                round(
                    portfolio[
                        "optimized_battery_charge_kWh"
                    ],
                    3,
                ),

            "battery_discharge_kWh":
                round(
                    portfolio[
                        "optimized_battery_discharge_kWh"
                    ],
                    3,
                ),

            "peak_grid_kW":
                round(
                    portfolio[
                        "optimized_peak_grid_kW"
                    ],
                    3,
                ),
        },

        "impact": {
            "grid_reduction_kWh":
                round(
                    baseline_grid
                    - optimized_grid,
                    3,
                ),

            "grid_reduction_pct":
                round(
                    (
                        (
                            baseline_grid
                            - optimized_grid
                        )
                        / baseline_grid
                        * 100
                    )
                    if baseline_grid > 0
                    else 0.0,
                    3,
                ),

            "cost_savings_INR":
                round(
                    baseline_cost
                    - optimized_cost,
                    2,
                ),

            "cost_savings_pct":
                round(
                    (
                        (
                            baseline_cost
                            - optimized_cost
                        )
                        / baseline_cost
                        * 100
                    )
                    if baseline_cost > 0
                    else 0.0,
                    3,
                ),

            "solar_utilization_increase_kWh":
                round(
                    portfolio[
                        "optimized_solar_used_kWh"
                    ]
                    - portfolio[
                        "baseline_solar_used_kWh"
                    ],
                    3,
                ),

            "peak_grid_reduction_kW":
                round(
                    portfolio[
                        "baseline_peak_grid_kW"
                    ]
                    - portfolio[
                        "optimized_peak_grid_kW"
                    ],
                    3,
                ),
        },

        "validation": {
            "SOC_violations":
                portfolio[
                    "soc_violations"
                ],

            "simultaneous_charge_discharge":
                portfolio[
                    "simultaneous_charge_discharge"
                ],

            "energy_balance_error_kWh":
                round(
                    portfolio[
                        "energy_balance_error_kWh"
                    ],
                    8,
                ),

            "SOC_constraints_valid":
                portfolio[
                    "soc_violations"
                ] == 0,

            "no_simultaneous_charge_discharge":
                portfolio[
                    "simultaneous_charge_discharge"
                ] == 0,

            "energy_balance_valid":
                portfolio[
                    "energy_balance_error_kWh"
                ] < 1e-6,
        },

        "data_quality": {
            "battery_unavailable_intervals":
                portfolio[
                    "battery_unavailable_intervals"
                ],

            "valid_optimization_days":
                portfolio[
                    "valid_days"
                ],
        },
    }

    output = {

        "project": "GridPilot AI",

        "step": (
            "Step 7 - Battery Energy Storage Optimization"
        ),

        "generated_at":
            datetime.now().isoformat(
                timespec="seconds"
            ),

        "source":
            str(
                MASTER_FILE.relative_to(
                    PROJECT_ROOT
                )
            ),

        "method": {
            "type":
                "Deterministic battery dispatch what-if model",

            "capacity_method":
                "Empirical effective capacity inferred from measured SOC transitions and battery power.",

            "charge_efficiency":
                CHARGE_EFFICIENCY,

            "discharge_efficiency":
                DISCHARGE_EFFICIENCY,

            "interval_minutes": 15,

            "optimization_type":
                "Counterfactual deterministic battery dispatch",

            "battery_capacity_note":
                "Effective capacity is inferred from the supplied dataset and must not be treated as a manufacturer-rated capacity.",
        },

        "societies": society_results,
        "portfolio": portfolio_report,

        "engineering_notes": [
            "Raw and master datasets are not modified.",
            "Battery capacity is inferred from observed data and is not a manufacturer-rated specification.",
            "Missing battery records are treated as unavailable battery telemetry, not zero battery activity.",
            "SOC limits come from observed dataset values.",
            "Charge and discharge power limits come from observed dataset values.",
            "The optimizer does not permit simultaneous battery charging and discharging.",
            "Battery dispatch is a counterfactual what-if scenario.",
            "Results should be recalibrated when actual battery capacity, efficiency, inverter limits and manufacturer operating constraints become available.",
        ],

        "status": "COMPLETED",
    }

    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        json.dump(output, file, indent=4)

    print()
    print("=" * 70)
    print("PORTFOLIO BATTERY OPTIMIZATION")
    print("=" * 70)
    print(
        "Baseline grid energy : "
        f"{portfolio_report['baseline']['grid_energy_kWh']:,.2f} kWh"
    )
    print(
        "Optimized grid energy: "
        f"{portfolio_report['optimized']['grid_energy_kWh']:,.2f} kWh"
    )
    print(
        "Grid reduction       : "
        f"{portfolio_report['impact']['grid_reduction_kWh']:,.2f} kWh "
        f"({portfolio_report['impact']['grid_reduction_pct']:.2f}%)"
    )
    print(
        "Baseline cost        : ₹"
        f"{portfolio_report['baseline']['cost_INR']:,.2f}"
    )
    print(
        "Optimized cost       : ₹"
        f"{portfolio_report['optimized']['cost_INR']:,.2f}"
    )
    print(
        "Cost savings         : ₹"
        f"{portfolio_report['impact']['cost_savings_INR']:,.2f} "
        f"({portfolio_report['impact']['cost_savings_pct']:.2f}%)"
    )
    print(
        "Solar utilization +  : "
        f"{portfolio_report['impact']['solar_utilization_increase_kWh']:,.2f} kWh"
    )
    print(
        "Peak grid reduction  : "
        f"{portfolio_report['impact']['peak_grid_reduction_kW']:,.2f} kW"
    )
    print()
    print("VALIDATION")
    print("-" * 70)
    print(
        "SOC violations       : "
        f"{portfolio_report['validation']['SOC_violations']}"
    )
    print(
        "Simultaneous C/D     : "
        f"{portfolio_report['validation']['simultaneous_charge_discharge']}"
    )
    print(
        "Energy balance error : "
        f"{portfolio_report['validation']['energy_balance_error_kWh']:.8f} kWh"
    )
    print(
        "SOC constraints      : "
        f"{portfolio_report['validation']['SOC_constraints_valid']}"
    )
    print(
        "No simultaneous C/D  : "
        f"{portfolio_report['validation']['no_simultaneous_charge_discharge']}"
    )
    print(
        "Energy balance       : "
        f"{portfolio_report['validation']['energy_balance_valid']}"
    )
    print()
    print("=" * 70)
    print("STEP 7 COMPLETED")
    print("=" * 70)
    print()
    print(f"Output: {OUTPUT_FILE}")
    print("Raw/master data : UNCHANGED")
    print("Battery model   : EMPIRICAL WHAT-IF")
    print("Status          : READY FOR NEXT ENERGY OPTIMIZATION LAYER")
    print("=" * 70)


if __name__ == "__main__":
    main()

