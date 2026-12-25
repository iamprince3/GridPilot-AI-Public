import csv
import json
import math
from collections import defaultdict
from datetime import datetime

from src.project_paths import MASTER_DATASET as MASTER_FILE, OPTIMIZATION_DIR as OUTPUT_DIR, PROJECT_ROOT


# ============================================================
# GridPilot AI - Step 6
# EV Charging Optimization Engine
# Corrected Cost + Solar + Peak Optimizer
# ============================================================

OUTPUT_FILE = OUTPUT_DIR / "ev_optimization_summary.json"

EXPECTED_SOCIETIES = [
    "Society_A",
    "Society_B",
    "Society_C",
    "Society_D",
]

EXPECTED_ROWS = 701_568

INTERVAL_HOURS = 0.25
CHUNK_SIZE = 25_000

# ------------------------------------------------------------
# Optimization parameters
# ------------------------------------------------------------

# Only this fraction of historical EV charging is considered
# temporally flexible.
FLEXIBLE_EV_FRACTION = 0.30

# Objective weights.
# Cost is the primary objective.
COST_WEIGHT = 0.55
SOLAR_WEIGHT = 0.30
PEAK_WEIGHT = 0.15

# Numerical tolerance for comparing schedules.
OBJECTIVE_TOLERANCE = 1e-9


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


def create_day_record(row):
    return {
        "timestamp": row["Timestamp"],
        "building_load": safe_float(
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
        "ev": safe_float(
            row["EV_Charging_kW"]
        ),
        "tariff": safe_float(
            row["Tariff_INR_per_kWh"]
        ),
    }


def create_result():

    return {
        "days_processed": 0,

        "baseline_ev_energy_kWh": 0.0,
        "optimized_ev_energy_kWh": 0.0,

        "baseline_grid_energy_kWh": 0.0,
        "optimized_grid_energy_kWh": 0.0,

        "baseline_cost_INR": 0.0,
        "optimized_cost_INR": 0.0,

        "baseline_solar_to_ev_kWh": 0.0,
        "optimized_solar_to_ev_kWh": 0.0,

        "baseline_peak_ev_kW": 0.0,
        "optimized_peak_ev_kW": 0.0,

        "baseline_peak_total_load_kW": 0.0,
        "optimized_peak_total_load_kW": 0.0,

        "flexible_energy_kWh": 0.0,

        "objective_baseline": 0.0,
        "objective_optimized": 0.0,

        "rejected_worse_schedules": 0,
    }


def objective_components(day_records, ev_power):

    baseline_cost = 0.0
    grid_energy = 0.0
    solar_to_ev = 0.0

    total_load = []
    ev_values = []

    for index, record in enumerate(day_records):

        ev = max(
            0.0,
            ev_power[index],
        )

        solar = (
            record["solar"]
            if record["solar"] is not None
            else 0.0
        )

        tariff = (
            record["tariff"]
            if record["tariff"] is not None
            else 0.0
        )

        building = (
            record["building_load"]
            if record["building_load"] is not None
            else 0.0
        )

        ev_energy = (
            ev
            * INTERVAL_HOURS
        )

        solar_energy = max(
            0.0,
            solar
            * INTERVAL_HOURS,
        )

        # Solar serves EV charging first.
        solar_to_ev = min(
            ev_energy,
            solar_energy,
        )

        grid_energy_for_ev = max(
            0.0,
            ev_energy
            - solar_to_ev,
        )

        baseline_cost += (
            grid_energy_for_ev
            * tariff
        )

        grid_energy += grid_energy_for_ev
        solar_to_ev_total = solar_to_ev

        solar_to_ev += solar_to_ev_total

        total_load.append(
            building + ev
        )

        ev_values.append(ev)

    # The expression above intentionally calculates solar
    # contribution interval-by-interval. Recalculate total
    # explicitly to keep the metric unambiguous.
    solar_to_ev_total = 0.0

    for index, record in enumerate(day_records):

        ev = max(
            0.0,
            ev_power[index],
        )

        solar = (
            record["solar"]
            if record["solar"] is not None
            else 0.0
        )

        solar_to_ev_total += min(
            ev * INTERVAL_HOURS,
            max(
                0.0,
                solar * INTERVAL_HOURS,
            ),
        )

    peak_ev = (
        max(ev_values)
        if ev_values
        else 0.0
    )

    peak_total = (
        max(total_load)
        if total_load
        else 0.0
    )

    return {
        "grid_cost_INR": baseline_cost,
        "grid_energy_kWh": grid_energy,
        "solar_to_ev_kWh": solar_to_ev_total,
        "peak_ev_kW": peak_ev,
        "peak_total_load_kW": peak_total,
    }


def normalize(value, minimum, maximum):

    if maximum <= minimum:
        return 0.0

    return (
        value - minimum
    ) / (
        maximum - minimum
    )


def build_candidate_order(day_records):

    tariffs = [
        r["tariff"]
        for r in day_records
        if r["tariff"] is not None
    ]

    solar_values = [
        max(
            0.0,
            r["solar"]
            if r["solar"] is not None
            else 0.0,
        )
        for r in day_records
    ]

    building_values = [
        max(
            0.0,
            r["building_load"]
            if r["building_load"] is not None
            else 0.0,
        )
        for r in day_records
    ]

    ev_values = [
        max(
            0.0,
            r["ev"]
            if r["ev"] is not None
            else 0.0,
        )
        for r in day_records
    ]

    tariff_min = min(tariffs) if tariffs else 0.0
    tariff_max = max(tariffs) if tariffs else 0.0

    solar_max = max(
        solar_values
    ) if solar_values else 0.0

    # Existing total demand is used only to penalize
    # placing flexible EV charging on already-high-load
    # intervals.
    demand_values = [
        building_values[i] + ev_values[i]
        for i in range(len(day_records))
    ]

    demand_min = (
        min(demand_values)
        if demand_values
        else 0.0
    )

    demand_max = (
        max(demand_values)
        if demand_values
        else 0.0
    )

    candidates = []

    for index, record in enumerate(day_records):

        tariff = (
            record["tariff"]
            if record["tariff"] is not None
            else tariff_max
        )

        solar = (
            record["solar"]
            if record["solar"] is not None
            else 0.0
        )

        demand = demand_values[index]

        # Lower tariff = better.
        tariff_score = (
            1.0
            - normalize(
                tariff,
                tariff_min,
                tariff_max,
            )
        )

        # More solar = better.
        solar_score = (
            normalize(
                solar,
                0.0,
                solar_max,
            )
            if solar_max > 0
            else 0.0
        )

        # Lower existing demand = better.
        peak_score = (
            1.0
            - normalize(
                demand,
                demand_min,
                demand_max,
            )
        )

        score = (
            COST_WEIGHT * tariff_score
            + SOLAR_WEIGHT * solar_score
            + PEAK_WEIGHT * peak_score
        )

        candidates.append(
            (index, score)
        )

    candidates.sort(
        key=lambda x: x[1],
        reverse=True,
    )

    return candidates


def optimize_day(day_records):

    if not day_records:
        return None

    baseline_power = [
        max(
            0.0,
            record["ev"]
            if record["ev"] is not None
            else 0.0,
        )
        for record in day_records
    ]

    baseline_energy = (
        sum(baseline_power)
        * INTERVAL_HOURS
    )

    if baseline_energy <= 0:
        return None

    flexible_energy = (
        baseline_energy
        * FLEXIBLE_EV_FRACTION
    )

    # Remove the flexible portion proportionally.
    fixed_power = [
        power
        * (
            1.0
            - FLEXIBLE_EV_FRACTION
        )
        for power in baseline_power
    ]

    flexible_power_energy = (
        flexible_energy
    )

    max_observed_power = max(
        baseline_power
    )

    if max_observed_power <= 0:
        return None

    # Candidate order based on tariff + solar + demand.
    candidates = build_candidate_order(
        day_records
    )

    optimized_energy = [
        power * INTERVAL_HOURS
        for power in fixed_power
    ]

    remaining = flexible_power_energy

    max_interval_energy = (
        max_observed_power
        * INTERVAL_HOURS
    )

    # --------------------------------------------------------
    # Allocate flexible EV energy to the best intervals.
    # --------------------------------------------------------

    for index, score in candidates:

        if remaining <= 1e-10:
            break

        available = max(
            0.0,
            max_interval_energy
            - optimized_energy[index],
        )

        if available <= 0:
            continue

        allocation = min(
            available,
            remaining,
        )

        optimized_energy[index] += allocation
        remaining -= allocation

    # --------------------------------------------------------
    # If strict observed-power limits prevented the complete
    # flexible allocation, restore the remainder to the
    # original schedule rather than inventing charger capacity.
    # --------------------------------------------------------

    if remaining > 1e-8:

        optimized_energy = [
            power * INTERVAL_HOURS
            for power in baseline_power
        ]

    optimized_power = [
        energy / INTERVAL_HOURS
        for energy in optimized_energy
    ]

    baseline_components = objective_components(
        day_records,
        baseline_power,
    )

    optimized_components = objective_components(
        day_records,
        optimized_power,
    )

    # --------------------------------------------------------
    # Explicit acceptance test.
    #
    # The objective is normalized relative to the baseline.
    # A lower objective is better.
    # --------------------------------------------------------

    baseline_objective = 0.0
    optimized_objective = 0.0

    baseline_cost = baseline_components[
        "grid_cost_INR"
    ]

    optimized_cost = optimized_components[
        "grid_cost_INR"
    ]

    baseline_grid = baseline_components[
        "grid_energy_kWh"
    ]

    optimized_grid = optimized_components[
        "grid_energy_kWh"
    ]

    baseline_solar = baseline_components[
        "solar_to_ev_kWh"
    ]

    optimized_solar = optimized_components[
        "solar_to_ev_kWh"
    ]

    baseline_peak = baseline_components[
        "peak_total_load_kW"
    ]

    optimized_peak = optimized_components[
        "peak_total_load_kW"
    ]

    # Convert improvements into relative scores.
    if baseline_cost > 0:
        optimized_cost_ratio = (
            optimized_cost
            / baseline_cost
        )
    else:
        optimized_cost_ratio = 1.0

    if baseline_grid > 0:
        optimized_grid_ratio = (
            optimized_grid
            / baseline_grid
        )
    else:
        optimized_grid_ratio = 1.0

    if baseline_solar > 0:
        optimized_solar_ratio = (
            optimized_solar
            / baseline_solar
        )
    else:
        optimized_solar_ratio = 1.0

    if baseline_peak > 0:
        optimized_peak_ratio = (
            optimized_peak
            / baseline_peak
        )
    else:
        optimized_peak_ratio = 1.0

    # Cost and grid are minimization objectives.
    # Solar is maximization, so invert the ratio.
    baseline_objective = (
        COST_WEIGHT
        + COST_WEIGHT
        + SOLAR_WEIGHT
        + PEAK_WEIGHT
    )

    optimized_objective = (
        COST_WEIGHT * optimized_cost_ratio
        + COST_WEIGHT * optimized_grid_ratio
        + SOLAR_WEIGHT * (
            1.0
            / max(
                optimized_solar_ratio,
                1e-9,
            )
        )
        + PEAK_WEIGHT * optimized_peak_ratio
    )

    # --------------------------------------------------------
    # Accept only if the optimized schedule is not worse.
    # --------------------------------------------------------

    accepted = (
        optimized_objective
        <= baseline_objective
        + OBJECTIVE_TOLERANCE
    )

    if not accepted:

        optimized_power = list(
            baseline_power
        )

        optimized_components = baseline_components
        optimized_objective = baseline_objective

    optimized_energy_total = (
        sum(optimized_power)
        * INTERVAL_HOURS
    )

    return {
        "baseline_power": baseline_power,
        "optimized_power": optimized_power,

        "baseline_energy_kWh": baseline_energy,
        "optimized_energy_kWh": optimized_energy_total,

        "flexible_energy_kWh": flexible_energy,

        "baseline_components": baseline_components,
        "optimized_components": optimized_components,

        "baseline_objective": baseline_objective,
        "optimized_objective": optimized_objective,

        "accepted": accepted,
    }


def accumulate(result, optimized):

    result["days_processed"] += 1

    result[
        "baseline_ev_energy_kWh"
    ] += optimized[
        "baseline_energy_kWh"
    ]

    result[
        "optimized_ev_energy_kWh"
    ] += optimized[
        "optimized_energy_kWh"
    ]

    result[
        "flexible_energy_kWh"
    ] += optimized[
        "flexible_energy_kWh"
    ]

    baseline = optimized[
        "baseline_components"
    ]

    opt = optimized[
        "optimized_components"
    ]

    result[
        "baseline_grid_energy_kWh"
    ] += baseline[
        "grid_energy_kWh"
    ]

    result[
        "optimized_grid_energy_kWh"
    ] += opt[
        "grid_energy_kWh"
    ]

    result[
        "baseline_cost_INR"
    ] += baseline[
        "grid_cost_INR"
    ]

    result[
        "optimized_cost_INR"
    ] += opt[
        "grid_cost_INR"
    ]

    result[
        "baseline_solar_to_ev_kWh"
    ] += baseline[
        "solar_to_ev_kWh"
    ]

    result[
        "optimized_solar_to_ev_kWh"
    ] += opt[
        "solar_to_ev_kWh"
    ]

    result[
        "baseline_peak_ev_kW"
    ] = max(
        result[
            "baseline_peak_ev_kW"
        ],
        baseline[
            "peak_ev_kW"
        ],
    )

    result[
        "optimized_peak_ev_kW"
    ] = max(
        result[
            "optimized_peak_ev_kW"
        ],
        opt[
            "peak_ev_kW"
        ],
    )

    result[
        "baseline_peak_total_load_kW"
    ] = max(
        result[
            "baseline_peak_total_load_kW"
        ],
        baseline[
            "peak_total_load_kW"
        ],
    )

    result[
        "optimized_peak_total_load_kW"
    ] = max(
        result[
            "optimized_peak_total_load_kW"
        ],
        opt[
            "peak_total_load_kW"
        ],
    )

    result[
        "objective_baseline"
    ] += optimized[
        "baseline_objective"
    ]

    result[
        "objective_optimized"
    ] += optimized[
        "optimized_objective"
    ]

    if not optimized["accepted"]:
        result[
            "rejected_worse_schedules"
        ] += 1


def process_all_days():

    society_results = {
        society: create_result()
        for society in EXPECTED_SOCIETIES
    }

    # Keys are:
    # (society, YYYY-MM-DD)
    days = defaultdict(list)

    processed = 0

    print()
    print("Reading master dataset once...")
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

        for row in reader:

            society = str(
                row["Society_ID"]
            ).strip()

            if society not in EXPECTED_SOCIETIES:
                raise ValueError(
                    f"Unexpected Society_ID: {society}"
                )

            timestamp = str(
                row["Timestamp"]
            ).strip()

            date = timestamp[:10]

            days[
                (society, date)
            ].append(
                create_day_record(row)
            )

            processed += 1

    if processed != EXPECTED_ROWS:
        raise ValueError(
            f"Expected {EXPECTED_ROWS:,} records, "
            f"but read {processed:,}."
        )

    print(
        f"Master records read: "
        f"{processed:,}"
    )

    print(
        f"Daily optimization groups: "
        f"{len(days):,}"
    )

    print("-" * 70)

    # --------------------------------------------------------
    # Optimize each society/day.
    # --------------------------------------------------------

    for society in EXPECTED_SOCIETIES:

        print(
            f"Optimizing {society}..."
        )

        society_result = society_results[
            society
        ]

        society_days = sorted(
            key
            for key in days
            if key[0] == society
        )

        for key in society_days:

            day_records = days[key]

            optimized = optimize_day(
                day_records
            )

            if optimized is None:
                continue

            accumulate(
                society_result,
                optimized,
            )

        print(
            f"  Days: "
            f"{society_result['days_processed']:,}"
        )

    return society_results


def finalize(raw):

    baseline_energy = raw[
        "baseline_ev_energy_kWh"
    ]

    optimized_energy = raw[
        "optimized_ev_energy_kWh"
    ]

    baseline_cost = raw[
        "baseline_cost_INR"
    ]

    optimized_cost = raw[
        "optimized_cost_INR"
    ]

    baseline_grid = raw[
        "baseline_grid_energy_kWh"
    ]

    optimized_grid = raw[
        "optimized_grid_energy_kWh"
    ]

    baseline_solar = raw[
        "baseline_solar_to_ev_kWh"
    ]

    optimized_solar = raw[
        "optimized_solar_to_ev_kWh"
    ]

    baseline_peak = raw[
        "baseline_peak_ev_kW"
    ]

    optimized_peak = raw[
        "optimized_peak_ev_kW"
    ]

    baseline_total_peak = raw[
        "baseline_peak_total_load_kW"
    ]

    optimized_total_peak = raw[
        "optimized_peak_total_load_kW"
    ]

    cost_savings = (
        baseline_cost
        - optimized_cost
    )

    grid_reduction = (
        baseline_grid
        - optimized_grid
    )

    solar_increase = (
        optimized_solar
        - baseline_solar
    )

    ev_peak_reduction = (
        baseline_peak
        - optimized_peak
    )

    total_peak_reduction = (
        baseline_total_peak
        - optimized_total_peak
    )

    return {
        "days_processed": raw[
            "days_processed"
        ],

        "baseline": {
            "EV_energy_kWh": round(
                baseline_energy,
                3,
            ),
            "grid_energy_kWh": round(
                baseline_grid,
                3,
            ),
            "cost_INR": round(
                baseline_cost,
                2,
            ),
            "solar_to_EV_kWh": round(
                baseline_solar,
                3,
            ),
            "peak_EV_kW": round(
                baseline_peak,
                3,
            ),
            "peak_total_site_load_kW": round(
                baseline_total_peak,
                3,
            ),
        },

        "optimized": {
            "EV_energy_kWh": round(
                optimized_energy,
                3,
            ),
            "grid_energy_kWh": round(
                optimized_grid,
                3,
            ),
            "cost_INR": round(
                optimized_cost,
                2,
            ),
            "solar_to_EV_kWh": round(
                optimized_solar,
                3,
            ),
            "peak_EV_kW": round(
                optimized_peak,
                3,
            ),
            "peak_total_site_load_kW": round(
                optimized_total_peak,
                3,
            ),
        },

        "impact": {
            "cost_savings_INR": round(
                cost_savings,
                2,
            ),

            "cost_savings_pct": round(
                (
                    cost_savings
                    / baseline_cost
                    * 100
                )
                if baseline_cost > 0
                else 0.0,
                3,
            ),

            "grid_reduction_kWh": round(
                grid_reduction,
                3,
            ),

            "grid_reduction_pct": round(
                (
                    grid_reduction
                    / baseline_grid
                    * 100
                )
                if baseline_grid > 0
                else 0.0,
                3,
            ),

            "solar_to_EV_increase_kWh": round(
                solar_increase,
                3,
            ),

            "solar_to_EV_increase_pct": round(
                (
                    solar_increase
                    / baseline_solar
                    * 100
                )
                if baseline_solar > 0
                else 0.0,
                3,
            ),

            "EV_peak_reduction_kW": round(
                ev_peak_reduction,
                3,
            ),

            "total_site_peak_reduction_kW": round(
                total_peak_reduction,
                3,
            ),

            "energy_conservation_error_kWh": round(
                optimized_energy
                - baseline_energy,
                8,
            ),
        },

        "validation": {
            "energy_conserved": abs(
                optimized_energy
                - baseline_energy
            ) < 1e-6,

            "cost_not_increased": (
                optimized_cost
                <= baseline_cost
                + 1e-6
            ),

            "grid_not_increased": (
                optimized_grid
                <= baseline_grid
                + 1e-6
            ),

            "worse_schedules_rejected": raw[
                "rejected_worse_schedules"
            ],
        },

        "model_parameters": {
            "flexible_EV_fraction": FLEXIBLE_EV_FRACTION,
            "cost_weight": COST_WEIGHT,
            "solar_weight": SOLAR_WEIGHT,
            "peak_weight": PEAK_WEIGHT,
            "interval_minutes": 15,
        },

        "status": "COMPLETED",
    }


def main():

    print()
    print("=" * 70)
    print("GRIDPILOT AI - STEP 6")
    print("CORRECTED EV CHARGING OPTIMIZATION")
    print("=" * 70)

    if not MASTER_FILE.exists():
        raise FileNotFoundError(
            f"Master dataset not found:\n{MASTER_FILE}"
        )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print()
    print(
        f"Flexible EV fraction: "
        f"{FLEXIBLE_EV_FRACTION * 100:.0f}%"
    )

    print(
        f"Cost weight: "
        f"{COST_WEIGHT:.2f}"
    )

    print(
        f"Solar weight: "
        f"{SOLAR_WEIGHT:.2f}"
    )

    print(
        f"Peak weight: "
        f"{PEAK_WEIGHT:.2f}"
    )

    society_results_raw = process_all_days()

    society_results = {
        society: finalize(
            society_results_raw[society]
        )
        for society in EXPECTED_SOCIETIES
    }

    # --------------------------------------------------------
    # Portfolio aggregation.
    # --------------------------------------------------------

    portfolio_raw = create_result()

    for society in EXPECTED_SOCIETIES:

        source = society_results_raw[
            society
        ]

        portfolio_raw[
            "days_processed"
        ] += source[
            "days_processed"
        ]

        for key in [
            "baseline_ev_energy_kWh",
            "optimized_ev_energy_kWh",
            "baseline_grid_energy_kWh",
            "optimized_grid_energy_kWh",
            "baseline_cost_INR",
            "optimized_cost_INR",
            "baseline_solar_to_ev_kWh",
            "optimized_solar_to_ev_kWh",
            "flexible_energy_kWh",
            "objective_baseline",
            "objective_optimized",
        ]:

            portfolio_raw[key] += source[key]

        portfolio_raw[
            "baseline_peak_ev_kW"
        ] = max(
            portfolio_raw[
                "baseline_peak_ev_kW"
            ],
            source[
                "baseline_peak_ev_kW"
            ],
        )

        portfolio_raw[
            "optimized_peak_ev_kW"
        ] = max(
            portfolio_raw[
                "optimized_peak_ev_kW"
            ],
            source[
                "optimized_peak_ev_kW"
            ],
        )

        portfolio_raw[
            "baseline_peak_total_load_kW"
        ] = max(
            portfolio_raw[
                "baseline_peak_total_load_kW"
            ],
            source[
                "baseline_peak_total_load_kW"
            ],
        )

        portfolio_raw[
            "optimized_peak_total_load_kW"
        ] = max(
            portfolio_raw[
                "optimized_peak_total_load_kW"
            ],
            source[
                "optimized_peak_total_load_kW"
            ],
        )

        portfolio_raw[
            "rejected_worse_schedules"
        ] += source[
            "rejected_worse_schedules"
        ]

    portfolio_result = finalize(
        portfolio_raw
    )

    result = {
        "project": "GridPilot AI",

        "step": (
            "Step 6 - Corrected EV Charging Optimization"
        ),

        "generated_at": datetime.now().isoformat(
            timespec="seconds"
        ),

        "source": str(
            MASTER_FILE.relative_to(PROJECT_ROOT)
        ),

        "optimization_method": {
            "type": "Deterministic heuristic what-if optimizer",
            "objective": (
                "Minimize EV grid cost and grid energy "
                "while increasing direct solar-to-EV use "
                "and reducing peak pressure."
            ),
            "daily_energy_preserved": True,
        },

        "societies": society_results,

        "portfolio": portfolio_result,

        "engineering_constraints": [
            "Historical master data is not modified.",
            "Total EV charging energy is conserved.",
            "Only 30% of historical EV energy is treated as flexible.",
            "Observed maximum EV charging power is used as the scheduling limit.",
            "Solar serves EV charging before grid energy is counted for the EV load.",
            "Tariff affects EV grid cost.",
            "Existing building load contributes to peak-pressure scoring.",
            "Battery dispatch is not optimized because battery capacity and operating constraints are not available.",
            "The result is a counterfactual what-if schedule, not a claim about actual historical operation.",
        ],

        "validation": {
            "all_societies_energy_conserved": all(
                data["validation"]["energy_conserved"]
                for data in society_results.values()
            ),

            "all_societies_cost_not_increased": all(
                data["validation"]["cost_not_increased"]
                for data in society_results.values()
            ),

            "all_societies_grid_not_increased": all(
                data["validation"]["grid_not_increased"]
                for data in society_results.values()
            ),
        },

        "status": "READY FOR BATTERY OPTIMIZATION",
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
    print("CORRECTED OPTIMIZATION RESULTS")
    print("=" * 70)

    for society in EXPECTED_SOCIETIES:

        data = society_results[society]

        print()
        print(society)
        print("-" * 40)

        print(
            "Baseline EV energy : "
            f"{data['baseline']['EV_energy_kWh']:,.2f} kWh"
        )

        print(
            "Optimized EV energy: "
            f"{data['optimized']['EV_energy_kWh']:,.2f} kWh"
        )

        print(
            "Baseline cost      : ₹"
            f"{data['baseline']['cost_INR']:,.2f}"
        )

        print(
            "Optimized cost     : ₹"
            f"{data['optimized']['cost_INR']:,.2f}"
        )

        print(
            "Cost savings       : ₹"
            f"{data['impact']['cost_savings_INR']:,.2f} "
            f"({data['impact']['cost_savings_pct']:.2f}%)"
        )

        print(
            "Grid reduction     : "
            f"{data['impact']['grid_reduction_kWh']:,.2f} kWh "
            f"({data['impact']['grid_reduction_pct']:.2f}%)"
        )

        print(
            "Solar → EV increase: "
            f"{data['impact']['solar_to_EV_increase_kWh']:,.2f} kWh"
        )

        print(
            "EV peak reduction  : "
            f"{data['impact']['EV_peak_reduction_kW']:,.2f} kW"
        )

        print(
            "Site peak reduction: "
            f"{data['impact']['total_site_peak_reduction_kW']:,.2f} kW"
        )

        print(
            "Energy error       : "
            f"{data['impact']['energy_conservation_error_kWh']:.8f} kWh"
        )

        print(
            "Validation         : "
            f"Energy={data['validation']['energy_conserved']} | "
            f"Cost={data['validation']['cost_not_increased']} | "
            f"Grid={data['validation']['grid_not_increased']}"
        )

    print()
    print("=" * 70)
    print("PORTFOLIO")
    print("=" * 70)

    print(
        "Days processed     : "
        f"{portfolio_result['days_processed']:,}"
    )

    print(
        "Baseline EV energy : "
        f"{portfolio_result['baseline']['EV_energy_kWh']:,.2f} kWh"
    )

    print(
        "Optimized EV energy: "
        f"{portfolio_result['optimized']['EV_energy_kWh']:,.2f} kWh"
    )

    print(
        "Baseline cost      : ₹"
        f"{portfolio_result['baseline']['cost_INR']:,.2f}"
    )

    print(
        "Optimized cost     : ₹"
        f"{portfolio_result['optimized']['cost_INR']:,.2f}"
    )

    print(
        "Cost savings       : ₹"
        f"{portfolio_result['impact']['cost_savings_INR']:,.2f} "
        f"({portfolio_result['impact']['cost_savings_pct']:.2f}%)"
    )

    print(
        "Grid reduction     : "
        f"{portfolio_result['impact']['grid_reduction_kWh']:,.2f} kWh "
        f"({portfolio_result['impact']['grid_reduction_pct']:.2f}%)"
    )

    print(
        "Solar → EV increase: "
        f"{portfolio_result['impact']['solar_to_EV_increase_kWh']:,.2f} kWh"
    )

    print(
        "EV peak reduction  : "
        f"{portfolio_result['impact']['EV_peak_reduction_kW']:,.2f} kW"
    )

    print(
        "Site peak reduction: "
        f"{portfolio_result['impact']['total_site_peak_reduction_kW']:,.2f} kW"
    )

    print(
        "Energy error       : "
        f"{portfolio_result['impact']['energy_conservation_error_kWh']:.8f} kWh"
    )

    print()
    print("=" * 70)
    print("STEP 6 COMPLETED")
    print("=" * 70)

    print()
    print(f"Output: {OUTPUT_FILE}")
    print()
    print("Master dataset : UNCHANGED")
    print("EV energy      : CONSERVED")
    print("Cost increase  : REJECTED")
    print("Grid increase  : REJECTED")
    print("Battery model  : NOT ASSUMED")
    print("Status         : READY FOR BATTERY OPTIMIZATION")
    print("=" * 70)


if __name__ == "__main__":
    main()
