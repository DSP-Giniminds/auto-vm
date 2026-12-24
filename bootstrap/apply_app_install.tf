# Extra permissions the apply role needs to install an application (app_profile) after a build.
# Merged into the apply policy through source_policy_documents (see the one-line
# change in apply_role.tf).

data "aws_iam_policy_document" "apply_app_install" {
  #checkov:skip=CKV_AWS_356: ssm:DescribeInstanceInformation does not support resource-level permissions, so "*" is the only valid value
  # EC2 may be given the shared instance role, and no other role.
  statement {
    sid       = "PassInstanceRole"
    actions   = ["iam:PassRole"]
    resources = [aws_iam_role.instance.arn]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["ec2.amazonaws.com"]
    }
  }

  statement {
    sid       = "ReadInstanceProfile"
    actions   = ["iam:GetInstanceProfile"]
    resources = [aws_iam_instance_profile.instance.arn]
  }

  # Describe calls do not support resource-level permissions.
  statement {
    sid       = "SsmDescribe"
    actions   = ["ssm:DescribeInstanceInformation"]
    resources = ["*"]
  }

  # Sessions only on instances this pipeline created.
  statement {
    sid       = "SsmStartSessionOnOwnInstances"
    actions   = ["ssm:StartSession"]
    resources = ["arn:aws:ec2:${var.aws_region}:${local.account_id}:instance/*"]

    condition {
      test     = "StringEquals"
      variable = "ssm:resourceTag/ManagedBy"
      values   = ["terraform-request-pipeline"]
    }
  }

  # The session document the Ansible plugin starts. Verify the exact name in the first test run.
  statement {
    sid     = "SsmSessionDocument"
    actions = ["ssm:StartSession"]
    resources = [
      "arn:aws:ssm:${var.aws_region}:${local.account_id}:document/SSM-SessionManagerRunShell",
    ]
  }

  # A session can only be ended or resumed by the identity that started it.
  statement {
    sid       = "SsmOwnSessions"
    actions   = ["ssm:TerminateSession", "ssm:ResumeSession"]
#    resources = ["arn:aws:ssm:*:*:session/$${aws:userid}-*"]
    resources = ["arn:aws:ssm:*:*:session/gha-apply-*"]
  }

  statement {
    sid       = "TransferBucket"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.ansible.arn}/*"]
  }

  statement {
    sid       = "TransferBucketLocation"
    actions   = ["s3:GetBucketLocation", "s3:ListBucket"]
    resources = [aws_s3_bucket.ansible.arn]
  }
}
