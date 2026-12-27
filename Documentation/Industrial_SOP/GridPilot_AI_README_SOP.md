# GridPilot AI — Energy Analytics & EV Charging

**Prince Kumar | Sandip University | v1.0 | 27 December 2026**

Source: https://github.com/iamprince3/GridPilot-AI-Public — commit `4329848a36554198958efb11284d87be9c89b765`

## 1. Project metadata
Target: Python / Streamlit / pandas / Plotly

## 2. Executive summary
Compare demand, PV generation, battery use and charging while maintaining dataset provenance.

Ingestion, energy calculations and optimization are separate from dashboard. Public edition excludes historical confidential property/financial data and derived figures.

> **Recorded evidence:** Prior public review 3 passed, 4 deselected; data-dependent tests excluded. Actual public-source landing screenshot only; no current data-specific result.

> **Scope:** Public safe source only. No private datasets, financial aggregates or current data-specific verification; not connected to physical EV or power systems.

## 3. Software & PC environment
| Dependency | Requirement |
| --- | --- |
| Python | requirements.txt |
| UI | Streamlit, pandas and Plotly |
| Dataset | Manual input or separately authorized synthetic data |
| Evidence | Original private history not included |

## 4. System architecture and BOM

```mermaid
flowchart LR
  N0["Approved inputs"] --> N1
  N1["Ingestion validation"] --> N2
  N2["Energy & optimization"] --> N3
  N3["Streamlit dashboard"]
```

| Component | Specification | Qty |
| --- | --- | --- |
| Workstation | Python / Streamlit / pandas / Plotly | 1 |
| Data / simulation | Manual/approved dataset and public source | software |
| Physical PLC/field equipment | Not connected/verified in public source | 0 |

Local Streamlit endpoint printed by app; no fieldbus/physical equipment.

## 5. I/O and tags
| Address | Tag | Type | Meaning |
| --- | --- | --- | --- |
| Input | demand | kW/kWh | User-approved input |
| Input | solar | kW/kWh | User-approved input |
| Model | battery | energy/state | Simulated |
| Model | charging | demand | EV scenario |
| Output | dashboard | chart | Local preview |

## 6. Sequence
1. Prepare an authorized demo input; do not import confidential records.
2. Run backend/dashboard in clean environment.
3. Review data validation and accepted fields.
4. Run available energy calculations only with approved data.
5. Export only review-safe outputs.

Local manual input or independently approved data; no production utility control.

## 7. Program structure
| Layer | Responsibility |
| --- | --- |
| dashboard.py | Streamlit UI |
| src/app_services.py | App services |
| src/project_paths.py | Project path logic |
| tests/test_gridpilot.py | Historical test suite |
| docs/showcase/CASE_STUDY.md | Public methodology |

## 8. Key logic
### Data governance
Public edition excludes raw/processed private records. Validate provenance before sharing.

### Simulation
Demand, PV, battery and EV charging comparison; input-specific results depend on authorized dataset.

### Evidence
Public landing screenshot establishes render only; historical 3/4 deselected test scope not a fresh run.

## 9. Safety / alarms
| Condition | Cause | Action |
| --- | --- | --- |
| No records | Public edition excludes private datasets | Use approved demo only |
| Data-dependent test skipped | Source omitted for privacy | Report limitation, not pass |
| Input invalid | Ingestion contract | Correct units/provenance |

## 10. Commissioning
1. Clone the public repository (GridPilot-AI-Public) or download ZIP and extract into a clean folder.
2. Preserve the pinned source and archived evidence; use a separate writable review copy.
3. python -m pip install -r requirements.txt
4. python -m streamlit run dashboard.py
5. Open local address. Verify landing and try authorized synthetic/manual input; separate new output logs.

## 11. Troubleshooting
| Issue | Response |
| --- | --- |
| Missing property data | Intentional public scope, do not recreate private data. |
| Provider/provenance | Review use and redistribution rights. |
| Data validation | Check field units and missing values. |

## 12. HMI / evidence and conclusion
Public source documents the architecture and limited verification. Future independently approved benchmark data is needed for meaningful reproducible analytics.

![Actual public landing-only capture](https://github.com/iamprince3/GridPilot-AI-Public/blob/4329848a36554198958efb11284d87be9c89b765/docs/showcase/screenshots/public-preview-local.png?raw=true)

Sources:
- https://github.com/iamprince3/GridPilot-AI-Public/blob/4329848a36554198958efb11284d87be9c89b765/README.md
- https://github.com/iamprince3/GridPilot-AI-Public/blob/4329848a36554198958efb11284d87be9c89b765/docs/showcase/CASE_STUDY.md
- https://github.com/iamprince3/GridPilot-AI-Public/blob/4329848a36554198958efb11284d87be9c89b765/LICENSE-SCOPE.md
- https://github.com/iamprince3/GridPilot-AI-Public/blob/4329848a36554198958efb11284d87be9c89b765/tests/test_gridpilot.py
- https://github.com/iamprince3/GridPilot-AI-Public/blob/4329848a36554198958efb11284d87be9c89b765/docs/showcase/screenshots/README.md