locals {
  # extra_tags first so the core tags below can never be overridden by a caller.
  tags = merge(var.extra_tags, {
    Name        = var.vm_name
    RequestID   = var.request_id
    Requester   = var.requester
    Environment = var.environment
    AppProfile  = var.app_profile
    # The apply role's IAM conditions key on this exact value. Don't change one without the other.
    ManagedBy = "terraform-request-pipeline"
  })
}

# Resolved at creation time through the public SSM parameter (no hard-coded AMI ID).
data "aws_ssm_parameter" "ami" {
  name = var.os_ssm_parameters[var.os]
}

resource "aws_instance" "this" {
  #checkov:skip=CKV_AWS_126: detailed (1 minute) monitoring is a paid feature; basic monitoring is enough for this PoC
  #checkov:skip=CKV_AWS_135: t2.micro (allowed type) does not support EBS optimization, and t3 is optimized by default
  #checkov:skip=CKV2_AWS_41: the instance profile is passed in as a variable (the shared role created by bootstrap), which the check cannot resolve
  ami                         = data.aws_ssm_parameter.ami.insecure_value
  instance_type               = var.instance_type
  subnet_id                   = var.subnet_id
  vpc_security_group_ids      = length(var.security_group_ids) > 0 ? var.security_group_ids : null
  associate_public_ip_address = var.assign_public_ip
  # Every VM gets the shared role: the pipeline reaches it through Session Manager
  # to install the monitoring agent (and any requested application).
  iam_instance_profile = var.instance_profile_name

  # IMDSv2 only: blocks the common SSRF-to-credentials path.
  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = var.root_volume_gb
    encrypted             = true
    delete_on_termination = true
    tags                  = local.tags
  }

  # Root volume tags are set inside root_block_device (they conflict with volume_tags).
  tags = local.tags

  lifecycle {
    # "Latest" AMI moves over time. Without this, any later run would want to
    # REPLACE the VM just because AWS published a new image, and the same request
    # would not give the same VM. The AMI chosen at creation stays fixed; to roll
    # to a newer image, change the request deliberately (for example via a taint or
    # a new request).
    ignore_changes = [ami]
  }
}
