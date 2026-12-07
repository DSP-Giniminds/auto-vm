# Shared instance role for VMs that get software installed after they are built.
# It lets Session Manager reach the VM (no SSH, no public IP needed) and nothing
# else. The module attaches it only when a software profile is requested.
# The apply role may pass THIS role to EC2 and no other (see apply_software.tf).

data "aws_iam_policy_document" "instance_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "instance" {
  name               = "vm-governance-instance"
  assume_role_policy = data.aws_iam_policy_document.instance_trust.json
}

resource "aws_iam_role_policy_attachment" "instance_ssm" {
  role       = aws_iam_role.instance.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

# Only the transfer bucket Ansible uses to move files to the VM.
data "aws_iam_policy_document" "instance_transfer" {
  statement {
    sid       = "TransferObjects"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.ansible.arn}/*"]
  }

  statement {
    sid       = "TransferBucketLocation"
    actions   = ["s3:GetBucketLocation"]
    resources = [aws_s3_bucket.ansible.arn]
  }
}

resource "aws_iam_role_policy" "instance_transfer" {
  name   = "ansible-transfer"
  role   = aws_iam_role.instance.id
  policy = data.aws_iam_policy_document.instance_transfer.json
}

resource "aws_iam_instance_profile" "instance" {
  name = aws_iam_role.instance.name
  role = aws_iam_role.instance.name
}
