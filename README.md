# AWS Glue ETL Framework with Dynamic Frame & Data Quality Gates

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

```bash
pip install -r requirements-dev.txt && python -m pytest
cd terraform && terraform init -backend=false && terraform validate
```

## How to prove it works

- `pytest` covers each rule, tolerance behaviour and the quarantine split.
- `terraform validate`.

## Layout

```
src dirs   dq
terraform/  infrastructure
other       glue
tests/      unit tests
```

## License

MIT
