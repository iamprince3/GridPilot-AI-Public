"""Application services for the GridPilot Streamlit experience.

The dashboard deliberately keeps UI concerns separate from data work. This module
normalizes uploaded files into the project's canonical schema, runs transparent
quality checks, calculates summary signals, and delegates scenario work to the
existing engineering optimizers.
"""
from __future__ import annotations

from collections import defaultdict
from difflib import SequenceMatcher
from functools import lru_cache
from io import BytesIO
from typing import Any, Iterable

from src.project_paths import MASTER_DATASET

import pandas as pd

FIELD_CATALOG: dict[str, dict[str, Any]] = {
    "Timestamp": {"label": "Timestamp", "unit": "time", "group": "Core", "required": True, "aliases": ["timestamp", "datetime", "date time", "time", "date"]},
    "Building_Load_kW": {"label": "Building Load", "unit": "kW", "group": "Load", "required": False, "aliases": ["building load", "building_load", "load", "load kw", "demand", "building demand"]},
    "Solar_Generation_kW": {"label": "Solar Generation", "unit": "kW", "group": "Solar", "required": False, "aliases": ["solar generation", "solar_generation", "pv output", "pv", "solar", "solar power", "pv power"]},
    "Grid_Import_kW": {"label": "Grid Import", "unit": "kW", "group": "Grid", "required": False, "aliases": ["grid import", "grid_import", "grid in", "import", "grid power", "grid draw"]},
    "Grid_Export_kW": {"label": "Grid Export", "unit": "kW", "group": "Grid", "required": False, "aliases": ["grid export", "grid_export", "grid out", "export", "feed in", "feed-in"]},
    "Grid_Net_kW": {"label": "Grid Net", "unit": "kW", "group": "Grid", "required": False, "aliases": ["grid net", "grid_net", "net grid", "net import"]},
    "Battery_SOC_pct": {"label": "Battery SOC", "unit": "%", "group": "Battery", "required": False, "aliases": ["battery soc", "battery_soc", "soc", "state of charge", "battery state of charge"]},
    "Battery_Charge_kW": {"label": "Battery Charge", "unit": "kW", "group": "Battery", "required": False, "aliases": ["battery charge", "battery_charge", "charge power", "battery charging", "charge kw"]},
    "Battery_Discharge_kW": {"label": "Battery Discharge", "unit": "kW", "group": "Battery", "required": False, "aliases": ["battery discharge", "battery_discharge", "discharge power", "battery discharging", "discharge kw"]},
    "EV_Charging_kW": {"label": "EV Charging", "unit": "kW", "group": "EV", "required": False, "aliases": ["ev charging", "ev_charging", "ev power", "ev load", "charger load", "ev charging power"]},
    "EV_Count_Charging": {"label": "EV Count Charging", "unit": "vehicles", "group": "EV", "required": False, "aliases": ["ev count", "ev_count", "vehicles charging", "charging vehicles", "evs charging"]},
    "EV_Fleet_Size": {"label": "EV Fleet Size", "unit": "vehicles", "group": "EV", "required": False, "aliases": ["ev fleet", "ev_fleet", "fleet size", "number of evs", "ev count total"]},
    "Tariff_INR_per_kWh": {"label": "Tariff", "unit": "INR/kWh", "group": "Tariff", "required": False, "aliases": ["tariff", "tariff inr per kwh", "electricity tariff", "rate", "price", "cost per kwh"]},
    "Temperature_degC": {"label": "Temperature", "unit": "°C", "group": "Environment", "required": False, "aliases": ["temperature", "temp", "temperature c", "ambient temperature"]},
    "Solar_Irradiance_W_m2": {"label": "Solar Irradiance", "unit": "W/m²", "group": "Environment", "required": False, "aliases": ["solar irradiance", "irradiance", "solar radiation"]},
    "Occupancy_pct": {"label": "Occupancy", "unit": "%", "group": "Environment", "required": False, "aliases": ["occupancy", "occupancy pct", "occupancy percent", "people occupancy"]},
    "Daily_Energy_kWh": {"label": "Daily Energy", "unit": "kWh", "group": "Derived", "required": False, "aliases": ["daily energy", "daily_energy", "energy kwh"]},
    "Peak_Demand_kW": {"label": "Peak Demand", "unit": "kW", "group": "Derived", "required": False, "aliases": ["peak demand", "peak_demand", "peak load"]},
    "CO2_Emissions_kg": {"label": "CO₂ Emissions", "unit": "kg", "group": "Environment", "required": False, "aliases": ["co2", "co2 emissions", "co2_emissions", "carbon emissions", "emissions kg"]},
    "Power_Factor": {"label": "Power Factor", "unit": "ratio", "group": "Quality", "required": False, "aliases": ["power factor", "pf", "power_factor"]},
    "Data_Status": {"label": "Data Status", "unit": "status", "group": "Quality", "required": False, "aliases": ["data status", "status", "quality status", "record status"]},
    "Society_ID": {"label": "Property", "unit": "text", "group": "Core", "required": False, "aliases": ["society", "society id", "property", "site", "building id", "facility"]},
}

CORE_NUMERIC_FIELDS = [
    "Building_Load_kW", "Solar_Generation_kW", "Grid_Import_kW", "Grid_Export_kW", "Grid_Net_kW",
    "Battery_SOC_pct", "Battery_Charge_kW", "Battery_Discharge_kW", "EV_Charging_kW", "EV_Count_Charging",
    "EV_Fleet_Size", "Tariff_INR_per_kWh", "Temperature_degC", "Solar_Irradiance_W_m2", "Occupancy_pct",
    "Daily_Energy_kWh", "Peak_Demand_kW", "CO2_Emissions_kg", "Power_Factor",
]
NON_NEGATIVE_FIELDS = [
    "Building_Load_kW", "Solar_Generation_kW", "Grid_Import_kW", "Grid_Export_kW", "Battery_Charge_kW",
    "Battery_Discharge_kW", "EV_Charging_kW", "EV_Count_Charging", "EV_Fleet_Size", "Tariff_INR_per_kWh",
    "Solar_Irradiance_W_m2", "Daily_Energy_kWh", "Peak_Demand_kW", "CO2_Emissions_kg",
]


def _normalise_label(value: Any) -> str:
    return "".join(ch for ch in str(value or "").strip().lower() if ch.isalnum())


def _field_aliases(field: str) -> set[str]:
    info = FIELD_CATALOG.get(field, {})
    return {_normalise_label(field), _normalise_label(info.get("label", field)), *(_normalise_label(x) for x in info.get("aliases", []))}


def _best_field(source: str) -> tuple[str | None, float, str]:
    source_key = _normalise_label(source)
    if not source_key:
        return None, 0.0, "blank header"
    for field in FIELD_CATALOG:
        if source_key in _field_aliases(field):
            return field, 1.0, "exact alias"
    best_field: str | None = None
    best_score = 0.0
    for field in FIELD_CATALOG:
        for alias in _field_aliases(field):
            if not alias:
                continue
            score = SequenceMatcher(None, source_key, alias).ratio()
            if alias in source_key or source_key in alias:
                score = max(score, 0.82)
            if score > best_score:
                best_field, best_score = field, score
    if best_score >= 0.68:
        return best_field, round(best_score, 2), "similar header"
    return None, round(best_score, 2), "no confident match"


def detect_column_mapping(columns: Iterable[Any]) -> list[dict[str, Any]]:
    """Suggest canonical mappings without changing the source data."""
    rows: list[dict[str, Any]] = []
    used: set[str] = set()
    for column in columns:
        source = str(column)
        target, confidence, reason = _best_field(source)
        if target and target in used:
            target, confidence, reason = None, 0.0, "duplicate target — review"
        if target:
            used.add(target)
        rows.append({"source": source, "target": target or "Ignore", "confidence": confidence, "reason": reason})
    return rows


def read_uploaded_file(payload: bytes, filename: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Read CSV/XLSX bytes and return a raw frame plus non-sensitive file metadata."""
    name = filename or "uploaded file"
    lower = name.lower()
    if lower.endswith(".csv"):
        return pd.read_csv(BytesIO(payload)), {"filename": name, "format": "CSV", "sheet": None, "sheets": []}
    if lower.endswith(".xlsx") or lower.endswith(".xls"):
        workbook = pd.ExcelFile(BytesIO(payload))
        sheets = list(workbook.sheet_names)
        preferred = "Energy_Data" if "Energy_Data" in sheets else sheets[0]
        return pd.read_excel(BytesIO(payload), sheet_name=preferred), {"filename": name, "format": "XLSX", "sheet": preferred, "sheets": sheets}
    raise ValueError("GridPilot supports CSV and XLSX files. Choose a supported file and try again.")


def apply_mapping(raw: pd.DataFrame, mapping_rows: Iterable[dict[str, Any]]) -> pd.DataFrame:
    """Create a canonical frame using the user's reviewed column mapping."""
    out = pd.DataFrame(index=raw.index)
    for row in mapping_rows:
        source = str(row.get("source", ""))
        target = str(row.get("target", "Ignore"))
        if source not in raw.columns or target in {"", "Ignore", "None", "nan"} or target not in FIELD_CATALOG:
            continue
        if target not in out.columns:
            out[target] = raw[source]
    return prepare_frame(out)


def prepare_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Coerce a canonical frame and derive only transparent, engineering-safe fields."""
    out = frame.copy()
    for field in FIELD_CATALOG:
        if field not in out.columns or field in {"Timestamp", "Data_Status", "Society_ID"}:
            continue
        out[field] = pd.to_numeric(out[field], errors="coerce")
    if "Timestamp" in out.columns:
        out["Timestamp"] = pd.to_datetime(out["Timestamp"], errors="coerce")
    if "Grid_Net_kW" not in out.columns and {"Grid_Import_kW", "Grid_Export_kW"}.issubset(out.columns):
        # Preserve an unknown net value when either constituent signal is
        # unknown. Treating missing import/export as zero would manufacture a
        # physically meaningful-looking measurement.
        out["Grid_Net_kW"] = out["Grid_Import_kW"] - out["Grid_Export_kW"]
    if "Society_ID" not in out.columns:
        out["Society_ID"] = "Uploaded dataset"
    out["Society_ID"] = out["Society_ID"].fillna("Uploaded dataset").astype(str)
    if "Data_Status" not in out.columns:
        out["Data_Status"] = "Imported"
    out["Data_Status"] = out["Data_Status"].fillna("Imported").astype(str)
    return out


def infer_interval_minutes(frame: pd.DataFrame, default: float = 15.0) -> float:
    if "Timestamp" not in frame.columns:
        return default
    values = pd.to_datetime(frame["Timestamp"], errors="coerce").dropna().sort_values().drop_duplicates()
    if len(values) < 2:
        return default
    minutes = values.diff().dropna().dt.total_seconds().div(60)
    minutes = minutes[(minutes > 0) & (minutes <= 24 * 60)]
    return round(float(minutes.median()), 3) if not minutes.empty else default


def _count_missing(frame: pd.DataFrame, field: str) -> int:
    return len(frame) if field not in frame.columns else int(frame[field].isna().sum())


def validate_frame(frame: pd.DataFrame) -> dict[str, Any]:
    """Return a user-facing data-quality report; the frame is never modified."""
    data = prepare_frame(frame)
    rows = len(data)
    timestamp = pd.to_datetime(data["Timestamp"], errors="coerce") if "Timestamp" in data.columns else pd.Series(pd.NaT, index=data.index)
    valid_timestamp = timestamp.dropna().sort_values()
    interval = infer_interval_minutes(data)
    issues: list[dict[str, Any]] = []

    def add_issue(key: str, label: str, count: int, severity: str, description: str, action: str) -> None:
        if count > 0:
            issues.append({"key": key, "label": label, "count": int(count), "severity": severity, "description": description, "action": action})

    invalid_timestamps = int(timestamp.isna().sum())
    duplicate_timestamps = int(timestamp.duplicated().sum()) if rows else 0
    gaps = 0
    if len(valid_timestamp) > 1:
        diffs = valid_timestamp.diff().dropna().dt.total_seconds().div(60)
        gaps = int((diffs > interval * 1.5).sum())
    add_issue("timestamp", "Invalid timestamps", invalid_timestamps, "error", "Some records do not contain a readable date or time.", "Review timestamp values or map the correct column.")
    add_issue("duplicates", "Duplicate timestamps", duplicate_timestamps, "warning", "Repeated timestamps can double-count a time interval.", "Review duplicate records before analysis.")
    add_issue("gaps", "Timestamp gaps", gaps, "warning", f"The observed timeline has {gaps:,} gaps larger than the inferred {interval:g}-minute interval.", "Check whether missing periods are expected.")
    for field in ["Timestamp", "Building_Load_kW"]:
        add_issue(f"missing_{field}", f"Missing {FIELD_CATALOG[field]['label']}", _count_missing(data, field), "error", f"{FIELD_CATALOG[field]['label']} is needed for a complete site analysis.", "Map a source column or continue with a partial analysis.")
    for field in [f for f in CORE_NUMERIC_FIELDS if f in data.columns]:
        invalid = int(data[field].isna().sum())
        add_issue(f"missing_{field}", f"Missing {FIELD_CATALOG[field]['label']}", invalid, "warning", f"{FIELD_CATALOG[field]['label']} has {invalid:,} blank or unreadable values.", "Review affected rows or use a documented estimate.")
        negatives = int((data[field].notna() & (data[field] < 0)).sum()) if field in NON_NEGATIVE_FIELDS else 0
        add_issue(f"negative_{field}", f"Negative {FIELD_CATALOG[field]['label']}", negatives, "warning", f"{FIELD_CATALOG[field]['label']} contains values below zero.", "Check unit and sign conventions.")
    soc_range = int(((data["Battery_SOC_pct"].notna()) & ((data["Battery_SOC_pct"] < 0) | (data["Battery_SOC_pct"] > 100))).sum()) if "Battery_SOC_pct" in data else 0
    occupancy_range = int(((data["Occupancy_pct"].notna()) & ((data["Occupancy_pct"] < 0) | (data["Occupancy_pct"] > 100))).sum()) if "Occupancy_pct" in data else 0
    pf_range = int(((data["Power_Factor"].notna()) & ((data["Power_Factor"] < 0) | (data["Power_Factor"] > 1))).sum()) if "Power_Factor" in data else 0
    add_issue("soc_range", "Battery SOC outside 0–100%", soc_range, "error", "Battery state of charge must be between 0% and 100%.", "Review battery units or values.")
    add_issue("occupancy_range", "Occupancy outside 0–100%", occupancy_range, "warning", "Occupancy percentage is outside a valid range.", "Review occupancy units.")
    add_issue("pf_range", "Power factor outside 0–1", pf_range, "warning", "Power factor is outside the expected ratio range.", "Review power-factor units.")
    grid_warnings = 0
    if {"Grid_Import_kW", "Grid_Export_kW", "Grid_Net_kW"}.issubset(data.columns):
        comparable = data[["Grid_Import_kW", "Grid_Export_kW", "Grid_Net_kW"]].dropna()
        expected = comparable["Grid_Import_kW"] - comparable["Grid_Export_kW"]
        grid_warnings = int(((comparable["Grid_Net_kW"] - expected).abs() > 0.05).sum())
    add_issue("grid_balance", "Grid balance warnings", grid_warnings, "warning", "Grid net values differ from import minus export beyond the 0.05 kW tolerance.", "Review the source sign convention.")
    missing_cells = int(sum(_count_missing(data, field) for field in FIELD_CATALOG if field not in {"Society_ID", "Data_Status"}))
    issue_count = sum(int(issue["count"]) for issue in issues)
    score = round(max(0.0, 100.0 * (1.0 - issue_count / max(rows * max(1, min(len(data.columns), 12)), 1))), 2)
    if rows and "Timestamp" in data.columns and "Building_Load_kW" in data.columns and invalid_timestamps == 0:
        score = round(max(score, 100.0 - (issue_count / rows) * 100.0), 2)
    status = "ready" if rows and not any(issue["severity"] == "error" for issue in issues) else ("review" if rows else "empty")
    return {"rows": rows, "columns": len(data.columns), "interval_minutes": interval, "missing_cells": missing_cells, "invalid_timestamps": invalid_timestamps, "duplicate_timestamps": duplicate_timestamps, "timestamp_gaps": gaps, "grid_balance_warnings": grid_warnings, "quality_score": score, "status": status, "issues": issues, "field_coverage": {field: round((1 - _count_missing(data, field) / rows) * 100, 1) if rows else 0 for field in FIELD_CATALOG if field in data.columns}}


def _series(frame: pd.DataFrame, field: str) -> pd.Series:
    if field not in frame.columns:
        return pd.Series(float("nan"), index=frame.index, dtype="float64")
    return pd.to_numeric(frame[field], errors="coerce")


def calculate_summary(frame: pd.DataFrame, source_label: str = "Uploaded dataset") -> dict[str, Any]:
    """Calculate transparent aggregate KPIs using the observed interval."""
    data = prepare_frame(frame)
    interval_hours = infer_interval_minutes(data) / 60.0
    building, ev, solar = _series(data, "Building_Load_kW"), _series(data, "EV_Charging_kW"), _series(data, "Solar_Generation_kW")
    grid_import, grid_export = _series(data, "Grid_Import_kW"), _series(data, "Grid_Export_kW")
    charge, discharge = _series(data, "Battery_Charge_kW"), _series(data, "Battery_Discharge_kW")
    # A site total is valid only where both constituent load signals are
    # observed. Missing readings remain missing rather than being assumed to
    # be zero. Aggregate fields use their observed rows and the quality report
    # exposes the coverage boundary.
    total_site = building + ev

    def energy(series: pd.Series) -> float | None:
        observed = series.dropna()
        return float(observed.sum() * interval_hours) if not observed.empty else None

    total_site_energy = energy(total_site)
    solar_energy, grid_energy = energy(solar), energy(grid_import)
    grid_export_energy, charge_energy, discharge_energy = energy(grid_export), energy(charge), energy(discharge)
    tariff = _series(data, "Tariff_INR_per_kWh")
    cost_rows = (grid_import * tariff).dropna()
    cost = float(cost_rows.sum() * interval_hours) if not cost_rows.empty else None
    co2_values = _series(data, "CO2_Emissions_kg").dropna()
    co2 = float(co2_values.sum()) if not co2_values.empty else None
    ts = pd.to_datetime(data["Timestamp"], errors="coerce").dropna() if "Timestamp" in data.columns else pd.Series(dtype="datetime64[ns]")
    grid_after_battery = max(0.0, grid_energy - charge_energy) if grid_energy is not None and charge_energy is not None else None
    solar_utilization = max(0.0, min(100.0, 100.0 - grid_export_energy / solar_energy * 100.0)) if solar_energy and grid_export_energy is not None else None

    def mean_field(field: str) -> float | None:
        if field not in data.columns:
            return None
        values = pd.to_numeric(data[field], errors="coerce").dropna()
        return round(float(values.mean()), 4) if not values.empty else None

    return {
        "source_label": source_label, "record_count": len(data), "interval_minutes": infer_interval_minutes(data),
        "date_range": {"start": ts.min().isoformat() if not ts.empty else None, "end": ts.max().isoformat() if not ts.empty else None},
        "energy_kWh": {"building_load": round(energy(building), 3) if energy(building) is not None else None, "EV_charging": round(energy(ev), 3) if energy(ev) is not None else None, "total_site_load": round(total_site_energy, 3) if total_site_energy is not None else None, "solar_generation": round(solar_energy, 3) if solar_energy is not None else None, "grid_import": round(grid_energy, 3) if grid_energy is not None else None, "grid_export": round(grid_export_energy, 3) if grid_export_energy is not None else None, "battery_charge": round(charge_energy, 3) if charge_energy is not None else None, "battery_discharge": round(discharge_energy, 3) if discharge_energy is not None else None},
        "demand_kW": {"peak_building_load": round(float(building.max()), 3) if building.notna().any() else None, "peak_EV_charging": round(float(ev.max()), 3) if ev.notna().any() else None, "peak_total_site_load": round(float(total_site.max()), 3) if total_site.notna().any() else None},
        "averages": {"battery_SOC_pct": mean_field("Battery_SOC_pct"), "tariff_INR_per_kWh": mean_field("Tariff_INR_per_kWh"), "power_factor": mean_field("Power_Factor")},
        "corrected_KPIs": {"solar_contribution_to_site_load_pct": round(solar_energy / total_site_energy * 100, 3) if solar_energy is not None and total_site_energy and total_site_energy > 0 else None, "EV_share_of_site_load_pct": round(energy(ev) / total_site_energy * 100, 3) if energy(ev) is not None and total_site_energy and total_site_energy > 0 else None, "gross_grid_import_ratio_pct": round(grid_energy / total_site_energy * 100, 3) if grid_energy is not None and total_site_energy and total_site_energy > 0 else None, "operational_grid_dependency_pct": round(grid_after_battery / total_site_energy * 100, 3) if grid_after_battery is not None and total_site_energy and total_site_energy > 0 else None, "solar_utilization_pct": round(solar_utilization, 3) if solar_utilization is not None else None, "estimated_grid_cost_INR": round(cost, 2) if cost is not None else None, "total_CO2_emissions_kg": round(co2, 3) if co2 is not None else None},
        "data_quality": {"status_counts": data["Data_Status"].value_counts(dropna=False).to_dict() if "Data_Status" in data.columns else {}},
    }


def _resample_series(data: pd.DataFrame, field: str, resolution: str) -> pd.DataFrame:
    if "Timestamp" not in data.columns or field not in data.columns:
        return pd.DataFrame(columns=["Timestamp", "value"])
    work = data[["Timestamp", field]].copy()
    work["Timestamp"] = pd.to_datetime(work["Timestamp"], errors="coerce")
    work[field] = pd.to_numeric(work[field], errors="coerce")
    work = work.dropna(subset=["Timestamp", field]).sort_values("Timestamp").set_index("Timestamp")
    if work.empty:
        return pd.DataFrame(columns=["Timestamp", "value"])
    freq = {"15 min": "15min", "Hourly": "h", "Daily": "D", "Monthly": "MS"}.get(resolution, "D")
    aggregate = "mean" if field in {"Battery_SOC_pct", "Tariff_INR_per_kWh", "Power_Factor", "Occupancy_pct", "Temperature_degC"} else "sum"
    values = getattr(work[field].resample(freq), aggregate)()
    if aggregate == "sum" and field not in {"CO2_Emissions_kg", "Daily_Energy_kWh"}:
        values = values * (infer_interval_minutes(data) / 60.0)
    return values.reset_index().rename(columns={field: "value"})


def timeseries(frame: pd.DataFrame, metric: str, resolution: str = "Daily") -> pd.DataFrame:
    metric_fields = {"Building load": "Building_Load_kW", "Solar generation": "Solar_Generation_kW", "Grid import": "Grid_Import_kW", "Grid export": "Grid_Export_kW", "EV charging": "EV_Charging_kW", "Battery SOC": "Battery_SOC_pct", "Tariff": "Tariff_INR_per_kWh", "Total site load": "__total_site_load", "CO₂ emissions": "CO2_Emissions_kg"}
    data = prepare_frame(frame)
    field = metric_fields.get(metric, "Building_Load_kW")
    if field == "__total_site_load":
        data = data.copy()
        data[field] = _series(data, "Building_Load_kW") + _series(data, "EV_Charging_kW")
    return _resample_series(data, field, resolution)


@lru_cache(maxsize=12)
def demo_timeseries(society: str, metric: str, resolution: str = "Daily") -> pd.DataFrame:
    if not MASTER_DATASET.exists():
        return pd.DataFrame(columns=["Timestamp", "value"])
    metric_field = {"Building load": "Building_Load_kW", "Solar generation": "Solar_Generation_kW", "Grid import": "Grid_Import_kW", "Grid export": "Grid_Export_kW", "EV charging": "EV_Charging_kW", "Battery SOC": "Battery_SOC_pct", "Tariff": "Tariff_INR_per_kWh", "CO₂ emissions": "CO2_Emissions_kg"}.get(metric, "Building_Load_kW")
    usecols = ["Society_ID", "Timestamp", metric_field]
    chunks: list[pd.DataFrame] = []
    for chunk in pd.read_csv(MASTER_DATASET, usecols=usecols, chunksize=100_000):
        if society != "Portfolio":
            chunk = chunk[chunk["Society_ID"].astype(str) == society]
        if not chunk.empty:
            chunks.append(chunk.drop(columns=["Society_ID"]))
    if not chunks:
        return pd.DataFrame(columns=["Timestamp", "value"])
    return _resample_series(pd.concat(chunks, ignore_index=True), metric_field, resolution)


@lru_cache(maxsize=12)
def demo_preview(society: str, limit: int = 200) -> pd.DataFrame:
    if not MASTER_DATASET.exists():
        return pd.DataFrame()
    usecols = ["Society_ID", "Timestamp", "Building_Load_kW", "Solar_Generation_kW", "Grid_Import_kW", "Grid_Export_kW", "Battery_SOC_pct", "EV_Charging_kW", "Tariff_INR_per_kWh"]
    rows: list[pd.DataFrame] = []
    count = 0
    for chunk in pd.read_csv(MASTER_DATASET, usecols=usecols, chunksize=100_000):
        if society != "Portfolio":
            chunk = chunk[chunk["Society_ID"].astype(str) == society]
        if not chunk.empty:
            take = chunk.head(max(0, limit - count))
            rows.append(take)
            count += len(take)
        if count >= limit:
            break
    return pd.concat(rows, ignore_index=True).head(limit) if rows else pd.DataFrame()


def _row_value(row: dict[str, Any], field: str) -> Any:
    value = row.get(field)
    if pd.isna(value):
        return None
    if field == "Timestamp":
        return pd.Timestamp(value).isoformat() if value is not None else None
    try:
        return float(value)
    except (TypeError, ValueError):
        return value


def _group_day_rows(data: pd.DataFrame, builder) -> tuple[dict[tuple[str, str], list[dict[str, Any]]], list[dict[str, Any]]]:
    days: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    all_rows: list[dict[str, Any]] = []
    if "Timestamp" not in data.columns:
        return days, all_rows
    for raw in data.sort_values("Timestamp").to_dict("records"):
        timestamp = pd.to_datetime(raw.get("Timestamp"), errors="coerce")
        if pd.isna(timestamp):
            continue
        raw = {key: _row_value(raw, key) for key in FIELD_CATALOG}
        parsed = builder(raw)
        days[("Uploaded dataset", timestamp.strftime("%Y-%m-%d"))].append(parsed)
        all_rows.append(parsed)
    return days, all_rows


def _scenario_limit_message(data: pd.DataFrame) -> dict[str, Any] | None:
    return {"status": "unavailable", "reason": "This in-session scenario run is limited to 100,000 rows. Use a summarized or smaller upload; the bundled demo optimizer outputs remain available."} if len(data) > 100_000 else None


def run_ev_scenario(frame: pd.DataFrame) -> dict[str, Any]:
    data = prepare_frame(frame)
    blocked = _scenario_limit_message(data)
    if blocked:
        return blocked
    required = {"Timestamp", "EV_Charging_kW", "Building_Load_kW", "Solar_Generation_kW", "Tariff_INR_per_kWh"}
    missing = sorted(required - set(data.columns))
    if missing:
        return {"status": "unavailable", "reason": "EV optimization needs timestamp, building load, solar generation, EV charging, and tariff columns.", "missing": missing}
    from src.optimization import ev_optimizer
    days, _ = _group_day_rows(data, ev_optimizer.create_day_record)
    result = ev_optimizer.create_result()
    for rows in days.values():
        optimized = ev_optimizer.optimize_day(rows)
        if optimized:
            ev_optimizer.accumulate(result, optimized)
    if result["days_processed"] == 0:
        return {"status": "unavailable", "reason": "No day contained positive EV charging energy that could be optimized."}
    baseline = {"EV_energy_kWh": result["baseline_ev_energy_kWh"], "grid_energy_kWh": result["baseline_grid_energy_kWh"], "cost_INR": result["baseline_cost_INR"], "solar_to_EV_kWh": result["baseline_solar_to_ev_kWh"], "peak_EV_kW": result["baseline_peak_ev_kW"], "peak_total_site_load_kW": result["baseline_peak_total_load_kW"]}
    optimized = {"EV_energy_kWh": result["optimized_ev_energy_kWh"], "grid_energy_kWh": result["optimized_grid_energy_kWh"], "cost_INR": result["optimized_cost_INR"], "solar_to_EV_kWh": result["optimized_solar_to_ev_kWh"], "peak_EV_kW": result["optimized_peak_ev_kW"], "peak_total_site_load_kW": result["optimized_peak_total_load_kW"]}
    impact = {"cost_savings_INR": baseline["cost_INR"] - optimized["cost_INR"], "cost_savings_pct": (baseline["cost_INR"] - optimized["cost_INR"]) / baseline["cost_INR"] * 100 if baseline["cost_INR"] else 0, "grid_reduction_kWh": baseline["grid_energy_kWh"] - optimized["grid_energy_kWh"], "grid_reduction_pct": (baseline["grid_energy_kWh"] - optimized["grid_energy_kWh"]) / baseline["grid_energy_kWh"] * 100 if baseline["grid_energy_kWh"] else 0, "solar_to_EV_increase_kWh": optimized["solar_to_EV_kWh"] - baseline["solar_to_EV_kWh"], "EV_peak_reduction_kW": baseline["peak_EV_kW"] - optimized["peak_EV_kW"], "total_site_peak_reduction_kW": baseline["peak_total_site_load_kW"] - optimized["peak_total_site_peak_load_kW"] if "peak_total_site_peak_load_kW" in optimized else baseline["peak_total_site_load_kW"] - optimized["peak_total_site_load_kW"], "energy_conservation_error_kWh": optimized["EV_energy_kWh"] - baseline["EV_energy_kWh"]}
    return {"status": "completed", "days_processed": result["days_processed"], "baseline": baseline, "optimized": optimized, "impact": impact, "validation": {"energy_conserved": abs(impact["energy_conservation_error_kWh"]) < 1e-6, "cost_not_increased": optimized["cost_INR"] <= baseline["cost_INR"] + 1e-6, "grid_not_increased": optimized["grid_energy_kWh"] <= baseline["grid_energy_kWh"] + 1e-6, "worse_schedules_rejected": result["rejected_worse_schedules"]}, "model_parameters": {"flexible_EV_fraction": ev_optimizer.FLEXIBLE_EV_FRACTION, "interval_minutes": ev_optimizer.INTERVAL_MINUTES if hasattr(ev_optimizer, "INTERVAL_MINUTES") else 15}}


def run_battery_scenario(frame: pd.DataFrame) -> dict[str, Any]:
    data = prepare_frame(frame)
    blocked = _scenario_limit_message(data)
    if blocked:
        return blocked
    required = {"Timestamp", "Building_Load_kW", "Solar_Generation_kW", "Grid_Import_kW", "Battery_SOC_pct", "Battery_Charge_kW", "Battery_Discharge_kW", "Tariff_INR_per_kWh"}
    missing = sorted(required - set(data.columns))
    if missing:
        return {"status": "unavailable", "reason": "Battery optimization needs timestamp, building load, solar generation, grid import, battery SOC, charge, discharge, and tariff columns.", "missing": missing}
    from src.optimization import battery_optimizer
    days, rows = _group_day_rows(data, battery_optimizer.parse_row)
    result, stats = battery_optimizer.process_society("Uploaded dataset", days, rows)
    report = battery_optimizer.finalize(result, stats)
    report["data_quality"]["total_records"] = len(rows)
    if not stats.get("effective_capacity_kWh"):
        return {"status": "unavailable", "reason": "The existing battery engine could not infer an effective capacity from enough observed SOC transitions.", "data_quality": report.get("data_quality", {}), "battery_constraints": report.get("battery_constraints", {})}
    return {"status": "completed", **report}


def run_integrated_scenario(frame: pd.DataFrame) -> dict[str, Any]:
    data = prepare_frame(frame)
    blocked = _scenario_limit_message(data)
    if blocked:
        return blocked
    required = {"Timestamp", "Building_Load_kW", "Solar_Generation_kW", "EV_Charging_kW", "Tariff_INR_per_kWh", "Battery_SOC_pct", "Battery_Charge_kW", "Battery_Discharge_kW"}
    missing = sorted(required - set(data.columns))
    if missing:
        return {"status": "unavailable", "reason": "Integrated optimization needs timestamp, building load, solar, EV, tariff, and battery telemetry columns.", "missing": missing}
    from src.optimization import integrated_optimizer
    days, rows = _group_day_rows(data, integrated_optimizer.parse_row)
    result, stats = integrated_optimizer.process_society("Uploaded dataset", days, rows)
    report = integrated_optimizer.finalize_society(result, stats)
    report["data_quality"]["source_records"] = len(rows)
    if report.get("data_quality", {}).get("valid_optimization_days", 0) == 0:
        return {"status": "unavailable", "reason": "No complete day met the integrated optimizer's battery-data requirements.", "data_quality": report.get("data_quality", {}), "battery_constraints": report.get("battery_constraints", {})}
    return {"status": "completed", **report}


def manual_template(fields: list[str], rows: int = 8) -> pd.DataFrame:
    timestamps = pd.date_range("2026-01-01 08:00", periods=rows, freq="15min")
    data: dict[str, Any] = {"Timestamp": timestamps}
    defaults = {"Building_Load_kW": 120.0, "Solar_Generation_kW": 30.0, "Grid_Import_kW": 90.0, "Grid_Export_kW": 0.0, "Battery_SOC_pct": 55.0, "Battery_Charge_kW": 0.0, "Battery_Discharge_kW": 0.0, "EV_Charging_kW": 12.0, "EV_Count_Charging": 2.0, "EV_Fleet_Size": 8.0, "Tariff_INR_per_kWh": 7.5, "Temperature_degC": 28.0, "Occupancy_pct": 60.0, "Power_Factor": 0.92}
    for field in fields:
        if field != "Timestamp":
            data[field] = [defaults.get(field, 0.0)] * rows
    return pd.DataFrame(data)


def insight_text(summary: dict[str, Any]) -> list[dict[str, str]]:
    kpi = summary.get("corrected_KPIs", {})
    insights: list[dict[str, str]] = []
    dependency, solar_share, ev_share = kpi.get("operational_grid_dependency_pct"), kpi.get("solar_contribution_to_site_load_pct"), kpi.get("EV_share_of_site_load_pct")
    if dependency is not None:
        insights.append({"title": "Grid dependency", "body": f"Grid energy supplies {dependency:.1f}% of calculated site demand after battery charging. A lower dependency scenario should be tested against tariff and peak constraints." if dependency >= 70 else f"Grid dependency is {dependency:.1f}% of calculated site demand, leaving a smaller import exposure than a high-dependency site."})
    if solar_share is not None:
        insights.append({"title": "Solar contribution", "body": f"Solar generation contributes {solar_share:.1f}% of calculated site load. Review export and midday demand together before sizing additional PV."})
    if ev_share is not None and ev_share > 20:
        insights.append({"title": "EV load signal", "body": f"EV charging represents {ev_share:.1f}% of calculated site load. Flexible charging is a meaningful scenario lever, but the optimizer result remains a counterfactual estimate."})
    return insights or [{"title": "More data would improve the explanation", "body": "Add timestamped building load and at least one supply signal to unlock grounded energy insights."}]


def answer_question(question: str, summary: dict[str, Any]) -> str:
    text = (question or "").lower()
    kpi, energy = summary.get("corrected_KPIs", {}), summary.get("energy_kWh", {})
    if "grid" in text or "dependency" in text:
        value = kpi.get("operational_grid_dependency_pct")
        return f"Calculated grid dependency is {value:.1f}% of site load after battery charging." if value is not None else "Grid dependency cannot be calculated until site load and grid import are available."
    if "solar" in text:
        value = kpi.get("solar_contribution_to_site_load_pct")
        return f"The current calculated solar contribution is {value:.1f}% of site load, with {energy.get('solar_generation', 0):,.0f} kWh of generation." if value is not None else "Solar generation is not available in the mapped dataset."
    if "ev" in text or "vehicle" in text or "charging" in text:
        value = kpi.get("EV_share_of_site_load_pct")
        return f"EV charging contributes {value:.1f}% of calculated site load. The next defensible step is to run the EV scenario if timestamp, tariff, solar, load, and EV columns are present." if value is not None else "EV charging is not available in the mapped dataset."
    if "cost" in text or "tariff" in text:
        cost = kpi.get("estimated_grid_cost_INR")
        return f"Estimated grid cost from the mapped tariff and import fields is ₹{cost:,.0f}. This is calculated from the data, not a bill or guaranteed future cost." if cost is not None else "Cost cannot be calculated until tariff and grid-import columns are available."
    return "I can ground answers in the current calculated summary. Ask about grid dependency, solar contribution, EV charging, cost, or what data is missing."
