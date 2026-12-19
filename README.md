# AWS Glue ETL Framework with Dynamic Frame & Data Quality Gates

> **New here? Start with the [step-by-step guide](docs/STEP-BY-STEP.md)** and the **[hands-on walkthrough](docs/WALKTHROUGH.md).** The guide walks through prerequisites, setup, building each component, deploying, verifying, troubleshooting and adapting the project to your own.

Glue ETL jobs that profile data with rule sets, halt on drift or null spikes beyond a 1% tolerance, and route bad rows to a quarantine bucket.

![Architecture](docs/architecture.svg)

## Problem

A financial enterprise requires every ETL run to evaluate quality rules and stop before bad data reaches executive reports.

## Architecture

- Glue DynamicFrames handle schema-flexible inputs; a Data Quality ruleset (`IsComplete`, `Uniqueness`, `ColumnValues`) is evaluated before catalog insertion.
- Rows failing row-level rules go to the quarantine S3 prefix; if the failing share exceeds tolerance the job fails and SNS notifies on-call.
- `dq/rules.py` implements the rule semantics so rule sets can be tested before they reach Glue.

| Component | Role |
|---|---|
| `dq/rules.py` | Rule evaluation: completeness, uniqueness ratio, value predicates |
| `dq/gate.py` | Split valid/quarantine and apply the failure tolerance |
| `glue/job.py` | Glue job skeleton with the ruleset |
| `terraform/` | Gold and quarantine buckets, SNS topic, Glue database |

## Operational challenges and how this design handles them

| Challenge | Approach |
|---|---|
| Silent schema drift | Completeness and type rules fail fast on drift |
| Partial bad data | Row-level quarantine keeps good rows flowing within tolerance |
| Visibility | Gate result includes per-rule failure counts for the SNS message |

## Getting started

Full detail, with Windows and macOS/Linux commands, expected output and troubleshooting, is in the [step-by-step guide](docs/STEP-BY-STEP.md). The short version:

1. Install Git and Python 3.11+ (add Docker Desktop and Terraform if the guide's prerequisites list them).
2. Clone and enter the repo: `git clone https://github.com/Maarioon/AWS-Glue-ETL-Framework-Dynamic-Frame-Data-Quality-Gates.git` then `cd` into it.
3. Create and activate a virtual environment: `python -m venv .venv` then `.\.venv\Scripts\Activate.ps1` (Windows) or `source .venv/bin/activate` (macOS/Linux).
4. Install and test:

```bash
pip install -r requirements-dev.txt && python -m pytest
cd terraform && terraform init -backend=false && terraform validate
```

5. Continue with *Build and understand it, step by step* in the guide to run the stack, deploy and adapt it.

## How to prove it works

- `pytest` covers each rule, tolerance behaviour and the quarantine split.
- `terraform validate`.

## Layout

Every tracked file and what it is for (the step-by-step guide explains each one in depth):

| Path | What it is |
|---|---|
| `.github/workflows/ci.yml` | GitHub Actions pipeline (lint, test, validate on every push and pull request) |
| `README.md` | Project overview |
| `conftest.py` | pytest configuration so tests can import the project from the repo root |
| `docs/architecture.md` | Documentation |
| `dq/gate.py` | Row-level quarantine plus a failure-tolerance gate. |
| `dq/rules.py` | Data quality rules mirroring AWS Glue Data Quality semantics. |
| `glue/job.py` | Python module |
| `requirements-dev.txt` | Python dependencies |
| `terraform/main.tf` | Terraform configuration (8 resources, 1 variables) |
| `terraform/versions.tf` | Terraform and provider version pins |
| `tests/test_core.py` | Unit tests (4 test functions) |

## License

MIT
