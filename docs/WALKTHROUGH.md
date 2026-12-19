# Hands-on walkthrough: an ETL job that quarantines bad rows and halts when too many fail

An ETL job that happily loads garbage is worse than one that crashes. A good data quality gate does two things: it **separates** bad rows (so the good data keeps flowing) and it **halts the job** when the failure rate shows something is badly wrong upstream (so one broken feed does not silently wreck the warehouse). This project implements that gate as tested Python (`dq/rules.py`, `dq/gate.py`) with the same semantics as **AWS Glue Data Quality**, plus the Glue job skeleton and the alerting infrastructure.

Time: about 75 minutes. Python 3.11+ for the gate. Terraform 1.6+ and a lab AWS account for the cloud part. The Glue script needs the Glue runtime (`awsglue` is not pip-installable normally); it is a skeleton you complete in the Glue console or a Glue Docker image.

---

## The flow

```
source (S3, finance transactions) -> Glue job: read DynamicFrame
  -> evaluate rules -> passing rows -> GOLD bucket
                    -> failing rows -> QUARANTINE bucket (with the failed rule names)
  -> failure share > 1 %  -> job FAILS -> EventBridge "glue-job-failed" -> SNS -> email
```

---

## Step 1. Tests

```powershell
git clone https://github.com/Maarioon/AWS-Glue-ETL-Framework-Dynamic-Frame-Data-Quality-Gates.git
cd AWS-Glue-ETL-Framework-Dynamic-Frame-Data-Quality-Gates
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest -q
```

## Step 2. Dataset-level rules (`dq/rules.py`)

Three functions return a **fraction between 0 and 1** (1.0 on an empty dataset, so nothing fails by default), mirroring Glue's `IsComplete`, `Uniqueness` and `ColumnValues`:

- `is_complete(rows, col)`: share of rows where the column is present and not empty,
- `uniqueness(rows, col)`: distinct values divided by row count,
- `column_values(rows, col, predicate)`: share of rows whose value is present and satisfies the predicate.

For five sample transactions (one empty `account_id`, one duplicate `transaction_id`, one negative and one non-numeric `amount`) the real results are:

```text
is_complete(account_id)         -> 0.8
uniqueness(transaction_id)      -> 0.8
column_values(amount > 0)       -> 0.6
is_complete([], "x")            -> 1.0
```

You compare each against a threshold (`Uniqueness "transaction_id" > 0.99` in Glue's language). These tell you *how bad*, but not *which rows*: that is what the row gate is for.

## Step 3. The row-level gate (`dq/gate.py`)

Two row rules: `account_id` must be present and `amount` must be a positive number; and a repeated `transaction_id` fails `transaction_id unique` (the second occurrence is the bad one). `split(rows)` returns good rows, bad rows annotated with **every rule they failed**, and a per-rule failure count. `run(rows, tolerance=0.01)` adds `failure_share` and `halt = failure_share > tolerance`. Real run on the five rows (t1 good; t2 empty account; t3 amount -1; t1 again with amount 7; t4 amount "x"):

```text
good rows:        1  (the first t1)
quarantine:       t2 -> ['account_id complete']
                  t3 -> ['amount > 0']
                  t1 -> ['transaction_id unique']      the second t1
                  t4 -> ['amount > 0']
failure_share:    0.8      failures: {'account_id complete': 1, 'amount > 0': 2, 'transaction_id unique': 1}
halt:             True
```

And the tolerance behaviour on 200 clean rows:

```text
200 good rows                       -> halt False
200 good + 1 bad (0.50 % failing)   -> halt False   (0.4975 % is under the 1 % tolerance)
```

So a trickle of bad rows is quarantined and the job continues; a flood stops it. Choose `tolerance` with the business: for financial postings you may want zero (halt on any failure), for analytics clickstream 5 % may be fine. Each quarantined row keeps the **original data and the rules it failed**, which is what lets an engineer fix the source and replay.

## Step 4. The Glue job (`glue/job.py`)

The script reads job arguments (`JOB_NAME`, `SOURCE`, `GOLD`, `QUARANTINE`), creates a `GlueContext`, and declares the ruleset in Glue's **DQDL** language:

```text
Rules = [
    IsComplete "account_id",
    Uniqueness "transaction_id" > 0.99,
    ColumnValues "amount" > 0
]
```

The file ends with a comment describing the remaining work, which is yours to complete: read the source with `glue.create_dynamic_frame.from_options` (a **DynamicFrame** tolerates mixed or missing types per row, which suits messy inputs better than a strict DataFrame), apply `EvaluateDataQuality.apply(frame=..., ruleset=RULESET, publishing_options={...})`, write passing rows to `GOLD` and failing rows to `QUARANTINE`, and **raise an exception** if failures exceed 1 % so the job fails and the alert fires. Use the Python `dq.gate` logic as your reference for the expected behaviour on test data.

## Step 5. The infrastructure (`terraform/main.tf`)

| Resource | Purpose |
|---|---|
| `aws_s3_bucket.buckets` for `gold-data` and `quarantine-data` | One bucket each, named with your account ID, public access blocked |
| `aws_glue_catalog_database.db` (`finance`) | Catalog database for the tables |
| `aws_sns_topic.dq` (`glue-dq-failures`) + email subscription | Where failures are sent (`alert_email` default `data-oncall@example.com` is a placeholder: set yours and confirm the email) |
| `aws_cloudwatch_event_rule.glue_failed` (`glue-job-failed`) + target + topic policy | Sends an event to the topic whenever a Glue job run fails (EventBridge is allowed to publish by the topic policy) |

```powershell
aws sso login
cd terraform
terraform init
terraform validate
terraform plan -var alert_email=you@yourdomain.com -out tfplan
terraform apply tfplan
```

Not included: the Glue job resource itself, its IAM role and a source bucket. Add `aws_glue_job` pointing at `glue/job.py` uploaded to S3, with `--SOURCE`, `--GOLD` and `--QUARANTINE` default arguments.

## Exercises

1. Add a rule that `currency` must be one of three codes and test it.
2. Make `run` report which rule triggered the halt, and add per-rule tolerances.
3. Complete `glue/job.py` using the Glue Docker image locally.
4. Partition the quarantine output by date and failed rule.
5. Add a CloudWatch metric for the failure share per run.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Job halts on a tiny number of bad rows | Tolerance too strict for this feed | Tune `tolerance` per dataset |
| No alert email | Subscription unconfirmed | Confirm it; check the topic policy |
| `ModuleNotFoundError: awsglue` locally | Glue libraries are not on PyPI | Use the AWS Glue Docker image or the Glue console |

## Clean up

Empty both buckets, then `terraform destroy`.
