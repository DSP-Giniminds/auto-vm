# Short-lived files Ansible moves to a VM over Session Manager. Everything
# expires after one day.

resource "aws_s3_bucket" "ansible" {
  # Transient transfer files only:
  #checkov:skip=CKV_AWS_18: access logging needs a second log bucket; objects live one day
  #checkov:skip=CKV_AWS_21: objects are temporary, versioning is not needed
  #checkov:skip=CKV_AWS_144: single-region PoC, cross-region replication is not needed
  #checkov:skip=CKV_AWS_145: SSE-S3 (AES256) is accepted; a customer-managed KMS key adds cost and a key policy to maintain
  #checkov:skip=CKV2_AWS_62: no consumer of bucket events exists, notifications are not needed
  bucket = local.ansible_bucket_name
}

resource "aws_s3_bucket_server_side_encryption_configuration" "ansible" {
  bucket = aws_s3_bucket.ansible.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "ansible" {
  bucket                  = aws_s3_bucket.ansible.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "ansible" {
  bucket = aws_s3_bucket.ansible.id

  rule {
    id     = "expire-transfer-files"
    status = "Enabled"

    filter {}

    expiration {
      days = 1
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

data "aws_iam_policy_document" "ansible_bucket" {
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.ansible.arn, "${aws_s3_bucket.ansible.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "ansible" {
  bucket = aws_s3_bucket.ansible.id
  policy = data.aws_iam_policy_document.ansible_bucket.json

  depends_on = [aws_s3_bucket_public_access_block.ansible]
}
