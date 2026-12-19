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
