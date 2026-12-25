from __future__ import annotations

import dashboard
import pandas as pd

from src import app_services as svc


def test_summary_files_are_loaded():
    data = dashboard.source()
    assert set(data) == {"energy", "ev", "battery", "integrated", "validation", "master"}
    assert "portfolio" in data["energy"]
    assert "societies" in data["energy"]


def test_property_lookup_works_for_portfolio():
    data = dashboard.source()
    record = dashboard.rec(data["energy"], "Portfolio")
    assert "energy_kWh" in record
    assert record["energy_kWh"]["total_site_load"] > 0


def test_render_html_falls_back_to_markdown_when_html_api_is_unavailable(monkeypatch):
    calls = []

    class FakeStreamlit:
        def markdown(self, content, unsafe_allow_html=False):
            calls.append((content, unsafe_allow_html))

    monkeypatch.setattr(dashboard, "st", FakeStreamlit())
    dashboard.md("<div>safe html</div>")

    assert calls
    assert calls[0][1] is True


def test_processed_portfolio_scenario_status_is_reconciled(monkeypatch):
    class SessionState(dict):
        def __getattr__(self, key):
            return self[key]

    class FakeStreamlit:
        session_state = SessionState(source_mode="demo", selected_property="Portfolio")

    monkeypatch.setattr(dashboard, "st", FakeStreamlit())
    data = {
        "integrated": {
            "status": "COMPLETED",
            "portfolio": {"baseline": {}, "optimized": {}, "impact": {}},
        }
    }

    scenario = dashboard.scenario_for("integrated", data)
    assert scenario["status"] == "COMPLETED"
    assert dashboard.scenario_status(scenario)[0] is True


def test_repeated_ui_helper_stability():
    summary = {
        "energy_kWh": {"solar_generation": 12.5, "building_load": 42.0, "EV_charging": 8.0, "battery_charge": 1.0, "battery_discharge": 2.0, "grid_import": 38.5},
    }
    expected_flow = dashboard.flow_html(summary)
    for _ in range(10_000):
        assert dashboard.flow_html(summary) == expected_flow
        assert dashboard.scenario_status({"status": "COMPLETED"})[0] is True
        assert dashboard.fmt_energy(123.4) == "123.4 kWh"


def test_missing_measurements_are_not_silently_converted_to_zero():
    frame = pd.DataFrame(
        {
            "Timestamp": ["2026-01-01 00:00", "2026-01-01 00:15"],
            "Building_Load_kW": [10.0, None],
            "EV_Charging_kW": [2.0, None],
            "Grid_Import_kW": [12.0, None],
            "Grid_Export_kW": [None, 1.0],
        }
    )

    prepared = svc.prepare_frame(frame)
    summary = svc.calculate_summary(prepared)

    assert pd.isna(prepared.loc[0, "Grid_Net_kW"])
    assert pd.isna(prepared.loc[1, "Grid_Net_kW"])
    assert summary["energy_kWh"]["total_site_load"] == 3.0
    assert summary["energy_kWh"]["grid_import"] == 3.0


def test_invalid_soc_is_reported_without_changing_the_source_value():
    frame = pd.DataFrame(
        {
            "Timestamp": ["2026-01-01 00:00"],
            "Building_Load_kW": [10.0],
            "Battery_SOC_pct": [110.0],
        }
    )

    report = svc.validate_frame(frame)

    assert any(issue["key"] == "soc_range" for issue in report["issues"])
