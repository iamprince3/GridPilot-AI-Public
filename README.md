# GridPilot AI

![Documented engineering workflow](docs/showcase/workflow.svg)

[Engineering case study](docs/showcase/CASE_STUDY.md) · [Run locally](#run-locally)

**Energy analytics & EV charging** · Python · Streamlit · pandas · Plotly

Compare building demand, solar production, battery behavior and EV charging in one local workspace.

## Actual screenshot evidence

Genuine screenshot of the restored public-source app opening locally without private data. Demo dataset unavailable in the captured view; the screenshot demonstrates the landing screen only, not optimization, data ingestion or live telemetry.

[![Actual local public-source landing — genuine screenshot](docs/showcase/screenshots/public-preview-local.png)](docs/showcase/screenshots/public-preview-local.png)

*No private data; no fresh data-dependent run claimed.*

## What is implemented

The code separates ingestion, energy calculations and optimization from the dashboard. The ingestion pipeline validates user-supplied and independently approved records; no private source records are distributed.


## Run locally

From the project root, after installing the declared tools:

```text
python -m pip install -r requirements.txt
python -m streamlit run dashboard.py
```



These are intended entry points. Local verification for this preview: **3 passed, 4 deselected; data-dependent tests deliberately excluded**.

## Evidence and reproducibility

[Actual local public-source landing screenshot](docs/showcase/screenshots/README.md) (no private data; landing render only).

The original review recorded limited test outcomes; those are historical evidence, not re-execution. The new public source edition omits historical property/financial dashboard captures and the data-derived reconciliation figure because source redistribution rights were not established.

## Limitations

Confirm data provenance before sharing. Raw and processed property records were excluded. Use manual input or a separately approved demo dataset. Data-specific tests may skip or fail without those records.

## Credits

Portfolio project: Prince Kumar.

## Public source edition

The original historical repository remains private. This clean source snapshot preserves the original dashboard, ingestion, calculations and optimization implementation and the original conceptual workflow diagrams. Private historical datasets, property/financial aggregates and data-derived screenshots are not distributed. The previous limited test record is retained with its limitations; no current runtime or data-specific result is claimed. Use manual inputs or a separately authorized sample dataset.

[MIT License](LICENSE) · [Rights and dataset scope](LICENSE-SCOPE.md)

## Professional engineering documentation

- [Technical report (PDF)](docs/Professional_Report.pdf) — 7 pages, project architecture, process flow, demonstrated scope and validation boundaries.
- [Professional presentation (PowerPoint)](docs/Professional_Presentation.pptx) — 8 editable slides with standard fade transitions.

Public-source missing-data preview only; no private property records or live telemetry.


## Reproduction reference index

Python requirements; data-dependent coverage pending.

- Project-specific technical documentation: [Documentation/Industrial_SOP/GridPilot_AI_README_SOP.md](https://github.com/iamprince3/GridPilot-AI-Public/blob/25a0648282ea88e4f7395b204d03ce4027061d84/Documentation/Industrial_SOP/GridPilot_AI_README_SOP.md)
- Tracked visual or source artifact: [docs/showcase/screenshots/public-preview-local.png](https://github.com/iamprince3/GridPilot-AI-Public/blob/25a0648282ea88e4f7395b204d03ce4027061d84/docs/showcase/screenshots/public-preview-local.png)
