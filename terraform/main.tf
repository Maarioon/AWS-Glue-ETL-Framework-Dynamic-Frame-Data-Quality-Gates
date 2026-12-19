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
