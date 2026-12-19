# AWS Glue ETL Framework with Dynamic Frame & Data Quality Gates: step-by-step guide

> Follow this document from top to bottom and you will have the whole project running on your own machine, understand every moving part, and know exactly what to change to build your own version. Commands are given for **Windows PowerShell** and for **macOS / Linux (bash)** wherever they differ.

## Contents

1. [What you are building](#what-you-are-building)
2. [Prerequisites](#prerequisites)
3. [Get the code](#get-the-code)
4. [Project map: what every file is for](#project-map-what-every-file-is-for)
5. [Set up your local environment](#set-up-your-local-environment)
6. [Build and understand it, step by step](#build-and-understand-it-step-by-step)
7. [Deploy the infrastructure](#deploy-the-infrastructure)
8. [Verify it works](#verify-it-works)
9. [How the CI pipeline protects you](#how-the-ci-pipeline-protects-you)
10. [Make it your own](#make-it-your-own)
11. [Troubleshooting](#troubleshooting)
12. [Clean up](#clean-up)
13. [Further reading](#further-reading)

## What you are building

Glue ETL jobs that profile data with rule sets, halt on drift or null spikes beyond a 1% tolerance, and route bad rows to a quarantine bucket.

**The problem it solves.** A financial enterprise requires every ETL run to evaluate quality rules and stop before bad data reaches executive reports.

![Architecture](architecture.svg)

*Figure 1: the architecture you will assemble. The same diagram, with a written walkthrough of every box and arrow, is in [architecture.md](architecture.md).*

| | |
|---|---|
| Difficulty | Intermediate |
| Time to reproduce | 3 to 5 hours including cloud deployment |
| What you need | Git, Python 3.11+, Terraform 1.5+, AWS CLI v2 |
| Cloud cost | Deploying the Terraform creates billable AWS resources; see [Clean up](#clean-up). Running the tests costs nothing. |

**How much has been verified.** The unit tests pass (4 tests on the last run). `terraform validate` passes for the Terraform in this repo, but it has **not** been applied to a real AWS account by the author, so read the plan carefully before you apply. Anything not listed here is a design described in the documentation rather than something measured.

## Prerequisites

Install each tool below, then run its check command. Every check should print a version number rather than an error.

| Tool | Windows (PowerShell) | macOS (Homebrew) | Check |
|---|---|---|---|
| Git | `winget install --id Git.Git -e` | `brew install git` | `git --version` |
| Python 3.12+ | `winget install --id Python.Python.3.12 -e` | `brew install python@3.12` | `python --version` |
| Terraform 1.6.0+ | `winget install --id Hashicorp.Terraform -e` | `brew install hashicorp/tap/terraform` | `terraform version` |
| AWS CLI v2 | `winget install --id Amazon.AWSCLI -e` | `brew install awscli` | `aws --version` |

On Linux use your package manager (`apt`, `dnf`, ...) or the vendor's download page for the same tools.

**An AWS account** is also required for the deployment steps. Create one at <https://aws.amazon.com>, then create an IAM user or SSO profile for yourself (do not use the root user for daily work), and configure it:

```bash
aws configure sso        # recommended: short-lived credentials
# or: aws configure         # access key + secret for an IAM user
aws sts get-caller-identity   # prints the account you are about to change
```
Always run that last command before `terraform apply`. It prints the account ID and ARN that Terraform will act on. **Never paste that account ID into a public repository, issue or screenshot.**

## Get the code

```bash
git clone https://github.com/Maarioon/AWS-Glue-ETL-Framework-Dynamic-Frame-Data-Quality-Gates.git
cd AWS-Glue-ETL-Framework-Dynamic-Frame-Data-Quality-Gates
```
Look around before you run anything:

```bash
ls            # macOS / Linux
dir           # Windows
```
## Project map: what every file is for

| Path | What it is |
|---|---|
| `.editorconfig` | Editor formatting rules |
| `.github/workflows/ci.yml` | GitHub Actions pipeline (lint, test, validate on every push and pull request) |
| `.gitignore` | Files Git must never track (virtualenvs, state, secrets) |
| `LICENSE` | MIT license |
| `README.md` | Project overview |
| `conftest.py` | pytest configuration so tests can import the project from the repo root |
| `docs/architecture.md` | Documentation |
| `docs/architecture.svg` | Architecture diagram (vector) |
| `dq/__init__.py` | Package marker |
| `dq/gate.py` | Row-level quarantine plus a failure-tolerance gate. |
| `dq/rules.py` | Data quality rules mirroring AWS Glue Data Quality semantics. |
| `glue/job.py` | Python module |
| `requirements-dev.txt` | Python dependencies |
| `terraform/.terraform.lock.hcl` | Pinned provider checksums (commit this file) |
| `terraform/main.tf` | Terraform configuration (8 resources, 1 variables) |
| `terraform/versions.tf` | Terraform and provider version pins |
| `tests/__init__.py` | Package marker |
| `tests/test_core.py` | Unit tests (4 test functions) |

## Set up your local environment

**Step 1. Create an isolated Python environment** so this project's packages do not mix with anything else on your machine.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
If PowerShell refuses to run the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and retry.

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```
Your prompt now starts with `(.venv)`. Everything you install from here stays inside this folder.

**Step 2. Install the dependencies.**

```bash
pip install -r requirements-dev.txt
```
`requirements-dev.txt` lists exactly what is needed:

```text
pytest>=8
```
**Step 3. Run the tests.** This is the quickest way to prove your environment is correct.

```bash
python -m pytest -v
```
What you should see: every test line ending in `PASSED`, and a final summary like:

```text
4 passed, 1 warning in 0.24s
```
## Build and understand it, step by step

This is the heart of the guide. Each step explains **what** you are building, **why** it is designed that way, and shows the real code from this repository so you can copy the approach for your own project.

### Step 1. Glue DynamicFrames handle schema-flexible inputs; a Data Quality ruleset (IsComplete,...

**What and why.** Glue DynamicFrames handle schema-flexible inputs; a Data Quality ruleset (`IsComplete`, `Uniqueness`, `ColumnValues`) is evaluated before catalog insertion.

**Implemented in Terraform.** This step is infrastructure, so it is built by these resources (see the full variable and resource tables in [Deploy the infrastructure](#deploy-the-infrastructure)):

| Resource | Name | Purpose |
|---|---|---|
| `aws_glue_catalog_database` | `db` | Glue Data Catalog database |

To build this step yourself: copy the resource blocks into your own `.tf` file, change the names, run `terraform validate`, then `terraform plan` and read the plan before applying.

**Checkpoint 1.** Re-read the files above and confirm you can explain what each one does before moving on. If a test fails, the failure message names the exact function and the expected value.

### Step 2. Rows failing row-level rules go to the quarantine S3 prefix; if the failing share...

**What and why.** Rows failing row-level rules go to the quarantine S3 prefix; if the failing share exceeds tolerance the job fails and SNS notifies on-call.

**Implemented in Terraform.** This step is infrastructure, so it is built by these resources (see the full variable and resource tables in [Deploy the infrastructure](#deploy-the-infrastructure)):

| Resource | Name | Purpose |
|---|---|---|
| `aws_s3_bucket` | `buckets` | S3 bucket |
| `aws_s3_bucket_public_access_block` | `buckets` | Blocks all public access to a bucket |
| `aws_sns_topic` | `dq` | SNS topic for fan-out notifications |
| `aws_sns_topic_subscription` | `email` | Subscription that delivers a topic's messages |
| `aws_sns_topic_policy` | `dq` | Supporting resource; see the file |

To build this step yourself: copy the resource blocks into your own `.tf` file, change the names, run `terraform validate`, then `terraform plan` and read the plan before applying.

**Checkpoint 2.** Re-read the files above and confirm you can explain what each one does before moving on. If a test fails, the failure message names the exact function and the expected value.

### Step 3. dq/rules.py implements the rule semantics so rule sets can be tested before they reach...

**What and why.** `dq/rules.py` implements the rule semantics so rule sets can be tested before they reach Glue.

**Files for this step:** `dq/rules.py`

`dq/rules.py` explained: Data quality rules mirroring AWS Glue Data Quality semantics.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `is_complete` | def | `(rows: list[dict], col: str) -> float` | see source |
| `uniqueness` | def | `(rows: list[dict], col: str) -> float` | see source |
| `column_values` | def | `(rows: list[dict], col: str, pred) -> float` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `is_complete` (line 5)
  - **Takes** `rows` (`list[dict]`), `col` (`str`)
  - **Returns** `sum((1 for r in rows if r.get(col) not in (None, ''))) / len(rows) if `
- `uniqueness` (line 9)
  - **Takes** `rows` (`list[dict]`), `col` (`str`)
  - **Returns** `len(set(vals)) / len(vals) if vals else 1.0`
- `column_values` (line 14)
  - **Takes** `rows` (`list[dict]`), `col` (`str`), `pred`
  - **Calls** `pred`
  - **Returns** `sum((1 for r in rows if r.get(col) is not None and pred(r[col]))) / le`

<details>
<summary><code>dq/rules.py</code> (15 lines) &mdash; click to read the full file</summary>

```python
"""Data quality rules mirroring AWS Glue Data Quality semantics."""
from __future__ import annotations


def is_complete(rows: list[dict], col: str) -> float:
    return sum(1 for r in rows if r.get(col) not in (None, "")) / len(rows) if rows else 1.0


def uniqueness(rows: list[dict], col: str) -> float:
    vals = [r.get(col) for r in rows]
    return len(set(vals)) / len(vals) if vals else 1.0


def column_values(rows: list[dict], col: str, pred) -> float:
    return sum(1 for r in rows if r.get(col) is not None and pred(r[col])) / len(rows) if rows else 1.0
```

</details>

**Checkpoint 3.** Run `python -m pytest -v` again; the tests that exercise these files must still pass. If a test fails, the failure message names the exact function and the expected value.

### Step 4. Supporting files that wire the pieces together

**What and why.** Supporting files that wire the pieces together

**Files for this step:** `dq/gate.py`, `glue/job.py`

`dq/gate.py` explained: Row-level quarantine plus a failure-tolerance gate.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `split` | def | `(rows: list[dict])` | see source |
| `run` | def | `(rows: list[dict], tolerance: float=0.01) -> dict` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `split` (line 12)
  - **Takes** `rows` (`list[dict]`)
  - **Decides on** `r.get('transaction_id') in seen`
  - **Calls** `f`
  - **Returns** `(good, bad, failures)`
- `run` (line 26)
  - **Takes** `rows` (`list[dict]`), `tolerance` (`float`)
  - **Returns** `{'good': good, 'quarantine': bad, 'failure_share': share, 'failures': `

<details>
<summary><code>dq/gate.py</code> (29 lines) &mdash; click to read the full file</summary>

```python
"""Row-level quarantine plus a failure-tolerance gate."""
from __future__ import annotations

from .rules import column_values, is_complete, uniqueness

ROW_RULES = {
    "account_id complete": lambda r: r.get("account_id") not in (None, ""),
    "amount > 0": lambda r: isinstance(r.get("amount"), (int, float)) and r["amount"] > 0,
}


def split(rows: list[dict]):
    good, bad, failures = [], [], {k: 0 for k in ROW_RULES}
    seen = set()
    for r in rows:
        failed = [name for name, f in ROW_RULES.items() if not f(r)]
        if r.get("transaction_id") in seen:
            failed.append("transaction_id unique")
        seen.add(r.get("transaction_id"))
        for name in failed:
            failures[name] = failures.get(name, 0) + 1
        (bad if failed else good).append({"row": r, "failed": failed} if failed else r)
    return good, bad, failures


def run(rows: list[dict], tolerance: float = 0.01) -> dict:
    good, bad, failures = split(rows)
    share = len(bad) / len(rows) if rows else 0.0
    return {"good": good, "quarantine": bad, "failure_share": share, "failures": failures, "halt": share > tolerance}
```

</details>

<details>
<summary><code>glue/job.py</code> (18 lines) &mdash; click to read the full file</summary>

```python
import sys

from awsglue.context import GlueContext
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext

args = getResolvedOptions(sys.argv, ["JOB_NAME", "SOURCE", "GOLD", "QUARANTINE"])
glue = GlueContext(SparkContext.getOrCreate())

RULESET = """
Rules = [
    IsComplete "account_id",
    Uniqueness "transaction_id" > 0.99,
    ColumnValues "amount" > 0
]
"""
# Read with DynamicFrames, evaluate RULESET with the EvaluateDataQuality transform, write passing rows to GOLD
# and failing rows to QUARANTINE, then fail the job when failures exceed 1 percent so SNS is notified.
```

</details>

**Checkpoint 4.** Run `python -m pytest -v` again; the tests that exercise these files must still pass. If a test fails, the failure message names the exact function and the expected value.

## Deploy the infrastructure

> **Read this first.** The commands below create real AWS resources in your account, and some of them cost money while they exist. `terraform plan` is free and changes nothing, so always run it and read it before `apply`. When you finish experimenting run `terraform destroy` (see [Clean up](#clean-up)).

### Terraform root: `terraform`

Files: `main.tf`, `versions.tf`. Providers: aws.

**Variables you can set**

| Variable | Type | Default | Meaning |
|---|---|---|---|
| `alert_email` | `string` | `"data-oncall@example.com"` | see the file |

**Resources it creates and why each exists**

| Resource | Name | Purpose |
|---|---|---|
| `aws_s3_bucket` | `buckets` | S3 bucket |
| `aws_s3_bucket_public_access_block` | `buckets` | Blocks all public access to a bucket |
| `aws_glue_catalog_database` | `db` | Glue Data Catalog database |
| `aws_sns_topic` | `dq` | SNS topic for fan-out notifications |
| `aws_sns_topic_subscription` | `email` | Subscription that delivers a topic's messages |
| `aws_cloudwatch_event_rule` | `glue_failed` | EventBridge rule that matches events or runs on a schedule |
| `aws_cloudwatch_event_target` | `sns` | Target (queue, function, bus) an EventBridge rule delivers to |
| `aws_sns_topic_policy` | `dq` | Supporting resource; see the file |

**Step 1. Move into the folder and download the providers**

```bash
cd terraform
terraform init
```
`init` downloads the provider plugins and prepares the working directory. It is safe to run repeatedly.

**Step 2. Format and validate** (catches typos and wrong argument names without touching AWS)

```bash
terraform fmt -check
terraform validate
```
You should see `Success! The configuration is valid.`

**Step 3. (Optional) override variables.** Create `terraform.tfvars` next to the `.tf` files. It is git-ignored, so values stay private:

```hcl
alert_email = "data-oncall@example.com"
```
**Step 4. Preview the changes**

```bash
terraform plan -out tfplan
```
Read the list. `+` means create, `~` update in place, `-` destroy. On a first run you should see only `+` lines. If you see anything you do not understand, stop and ask before continuing.

**Step 5. Apply exactly the plan you reviewed**

```bash
terraform apply tfplan
```
**Step 6. Confirm the result**

```bash
terraform output
terraform state list
```
<details>
<summary><code>terraform/main.tf</code> (68 lines) &mdash; click to read the full file</summary>

```hcl
provider "aws" {
  region = "us-east-1"
}

data "aws_caller_identity" "me" {}

variable "alert_email" {
  type    = string
  default = "data-oncall@example.com"
}

resource "aws_s3_bucket" "buckets" {
  for_each = toset(["gold-data", "quarantine-data"])
  bucket   = "${each.key}-${data.aws_caller_identity.me.account_id}"
}

resource "aws_s3_bucket_public_access_block" "buckets" {
  for_each                = aws_s3_bucket.buckets
  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_glue_catalog_database" "db" {
  name = "finance"
}

resource "aws_sns_topic" "dq" {
  name = "glue-dq-failures"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.dq.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_cloudwatch_event_rule" "glue_failed" {
  name = "glue-job-failed"
  event_pattern = jsonencode({
    source        = ["aws.glue"]
    "detail-type" = ["Glue Job State Change"]
    detail        = { state = ["FAILED"] }
  })
}

resource "aws_cloudwatch_event_target" "sns" {
  rule = aws_cloudwatch_event_rule.glue_failed.name
  arn  = aws_sns_topic.dq.arn
}

data "aws_iam_policy_document" "sns" {
  statement {
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.dq.arn]
    principals {
      type        = "Service"
      identifiers = ["events.amazonaws.com"]
    }
  }
}

resource "aws_sns_topic_policy" "dq" {
  arn    = aws_sns_topic.dq.arn
  policy = data.aws_iam_policy_document.sns.json
}
```

</details>

<details>
<summary><code>terraform/versions.tf</code> (9 lines) &mdash; click to read the full file</summary>

```hcl
terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }
}
```

</details>

## Verify it works

The tests are the executable specification of the behaviour. Run them all, then one file or one test while you work:

```bash
python -m pytest -v
python -m pytest tests/ -k <word-in-test-name> -v
```
| Test file | Test | What it proves |
|---|---|---|
| `tests/test_core.py` | `test_rules` | Rules. |
| `tests/test_core.py` | `test_below_tolerance_continues_with_quarantine` | Below tolerance continues with quarantine. |
| `tests/test_core.py` | `test_above_tolerance_halts` | Above tolerance halts. |
| `tests/test_core.py` | `test_duplicates_are_quarantined` | Duplicates are quarantined. |

To see that a test genuinely protects behaviour, break the code on purpose (for example change a threshold constant), run the tests, watch the matching test fail with a clear message, then undo the change.

**Further checks suggested by the project:**

- `pytest` covers each rule, tolerance behaviour and the quarantine split.
- `terraform validate`.

## How the CI pipeline protects you

`.github/workflows/ci.yml` runs automatically on every push and pull request on GitHub, so nobody can merge code that breaks the checks. Its steps, in order:


Open the **Actions** tab of your fork to watch it run. A red cross means a step failed; click it to read the log, fix the cause locally with the same command, and push again.

<details>
<summary><code>.github/workflows/ci.yml</code> (28 lines) &mdash; click to read the full file</summary>

```yaml
name: ci
on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12", cache: pip }
      - run: pip install -r requirements-dev.txt
      - run: python -m pytest -q

  terraform:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: hashicorp/setup-terraform@v3
        with: { terraform_version: 1.9.8 }
      - run: terraform -chdir=terraform fmt -check -recursive
      - run: terraform -chdir=terraform init -backend=false -input=false
      - run: terraform -chdir=terraform validate
```

</details>

## Make it your own

Follow this checklist to turn the project into your own, not a copy of mine:

1. **Fork or copy.** Click *Fork* on GitHub (or `git clone` then delete `.git` and run `git init`) so history starts clean.
2. **Rename identifiers.** Search for the project's resource and package names and replace them with yours: `git grep -n "<old-name>"`.
3. **Set your own values.** Put your region, domain names and sizing in `terraform.tfvars`; nothing account-specific is committed. Never commit state files or credentials.
4. **Change one resource at a time.** Edit a `.tf` file, run `terraform plan`, read the diff, apply, and commit. Small steps are easy to roll back.
5. **Keep the tests green.** They are your safety net when you change thresholds, schemas or rules.
6. **Update the diagram** in `docs/architecture.svg` and the notes in `docs/architecture.md` whenever the design changes, so the documentation stays true.
7. **Never commit secrets or account IDs.** Use environment variables or a secret manager; `.gitignore` already excludes common secret files.

### Design decisions you should understand before changing anything

| Challenge | Approach |
|---|---|
| Silent schema drift | Completeness and type rules fail fast on drift |
| Partial bad data | Row-level quarantine keeps good rows flowing within tolerance |
| Visibility | Gate result includes per-rule failure counts for the SNS message |

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `python` is not recognized | Python not on PATH | Reinstall and tick *Add python.exe to PATH*; or use `py` on Windows |
| `ModuleNotFoundError` when running tests | Virtual environment not active or dependencies not installed | Activate `.venv`, then re-run the install command |
| PowerShell: *running scripts is disabled* | Execution policy | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `pytest` collects 0 tests | Wrong directory | Run it from the repository root, where `conftest.py` lives |
| `Error: No valid credential sources found` | AWS credentials missing or expired | `aws sso login` or `aws configure`, then `aws sts get-caller-identity` |
| `AccessDenied` during apply | The IAM identity lacks permission | Attach the permissions the failing service needs; the message names the action |
| `BucketAlreadyExists` / name taken | S3 and some other names are global | Add a unique suffix variable to the name |
| `Error acquiring the state lock` | A previous run was interrupted | Confirm nobody else is running, then `terraform force-unlock <ID>` |
| Plan wants to destroy something unexpectedly | Resource renamed or moved | Use `terraform state mv` or a `moved` block instead of recreating |
| Provider download fails (`PROTOCOL_ERROR`, timeout) | Flaky network | Re-run `terraform init`; set `TF_PLUGIN_CACHE_DIR` to cache providers |
| Spark job fails at startup | Missing connector JAR or Java | Install JDK 17 and pass the matching `--packages` for your Spark version |

## Clean up

Destroy cloud resources as soon as you finish so they stop costing money:

```bash
terraform destroy
```
Review the list, type `yes`, and wait. Afterwards check the AWS console (or `terraform state list`, which should be empty). Some resources such as KMS keys are scheduled for deletion after a waiting period; that is normal.

Leave the Python environment with `deactivate` and delete the `.venv` folder when you no longer need it.

## Further reading

- [Terraform AWS provider docs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs)
- [Spark Structured Streaming guide](https://spark.apache.org/docs/latest/structured-streaming-programming-guide.html)
- [pytest documentation](https://docs.pytest.org/)
- [AWS documentation](https://docs.aws.amazon.com/)
- [GitHub Actions documentation](https://docs.github.com/actions)

- Architecture write-up for this repo: [architecture.md](architecture.md)

