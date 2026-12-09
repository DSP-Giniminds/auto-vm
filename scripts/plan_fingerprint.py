import argparse
import copy
import hashlib
import json
import re
from pathlib import Path


VERSION = "1"
VM_ADDRESS = "module.vm.aws_instance.this"
COMMIT_PATTERN = re.compile(r"^[0-9a-f]{40}$")


def load_json(path):
    with Path(path).open(encoding="utf-8") as file:
        return json.load(file)


def canonical_json(data):
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def sha256(data):
    return hashlib.sha256(
        canonical_json(data).encode("utf-8")
    ).hexdigest()


def request_fingerprint(request):
    if not isinstance(request, dict):
        raise ValueError("Invalid request JSON")

    return sha256(request)


def normalize_tags(values, expected_commit):
    """Normalize only the known SourceCommit audit tag."""

    if not isinstance(values, dict):
        return

    for key in ("tags", "tags_all"):
        tags = values.get(key)

        if isinstance(tags, dict) and "SourceCommit" in tags:

            if tags["SourceCommit"] != expected_commit:
                raise ValueError("Unexpected SourceCommit tag")

            tags["SourceCommit"] = "__SOURCE_COMMIT__"

    for device in values.get("root_block_device") or []:
        normalize_tags(device, expected_commit)


def normalize_module(module, expected_commit):

    for resource in module.get("resources", []):

        if resource.get("address") == VM_ADDRESS:

            normalize_tags(
                resource.get("values"),
                expected_commit,
            )

    for child in module.get("child_modules", []):
        normalize_module(child, expected_commit)


def normalize_plan(plan, expected_commit):

    if (
        expected_commit != "pending-merge"
        and not COMMIT_PATTERN.fullmatch(expected_commit)
    ):
        raise ValueError("Invalid source commit")

    if not isinstance(plan, dict):
        raise ValueError("Invalid Terraform plan")

    if str(plan.get("format_version", "")).split(".")[0] != "1":
        raise ValueError("Unsupported Terraform plan format")

    if plan.get("errored") is True:
        raise ValueError("Terraform plan contains errors")

    if plan.get("complete") is False:
        raise ValueError("Incomplete Terraform plan")

    if plan.get("applyable") is not True:
        raise ValueError("Terraform plan is not applyable")

    required = (
        "variables",
        "configuration",
        "planned_values",
        "resource_changes",
    )

    for field in required:
        if field not in plan:
            raise ValueError(f"Missing plan field: {field}")

    normalized = copy.deepcopy(plan)

    normalized.pop("timestamp", None)

    source_commit = normalized["variables"].get(
        "source_commit", {}
    )

    if source_commit.get("value") != expected_commit:
        raise ValueError("Unexpected source_commit variable")

    source_commit["value"] = "__SOURCE_COMMIT__"

    managed_changes = []

    for resource in normalized["resource_changes"]:

        change = resource.get("change", {})
        actions = change.get("actions", [])

        if resource.get("mode") == "managed":

            if actions != ["no-op"]:
                managed_changes.append(resource)

        if resource.get("address") == VM_ADDRESS:

            normalize_tags(
                change.get("after"),
                expected_commit,
            )

    if len(managed_changes) != 1:
        raise ValueError(
            "Expected exactly one managed resource change"
        )

    vm = managed_changes[0]

    if (
        vm.get("address") != VM_ADDRESS
        or vm.get("change", {}).get("actions") != ["create"]
    ):
        raise ValueError(
            "Only new EC2 VM creation is supported"
        )

    root_module = normalized["planned_values"].get(
        "root_module", {}
    )

    normalize_module(root_module, expected_commit)

    
    # Canonicalize Terraform relevant attribute ordering.
    # Preserve all entries for approval verification.
    if "relevant_attributes" in normalized:
        attributes = normalized["relevant_attributes"]

        if not isinstance(attributes, list):
            raise ValueError("Invalid relevant_attributes format")

        normalized["relevant_attributes"] = sorted(
            attributes,
            key=canonical_json
        )

    return normalized



def plan_fingerprint(plan, expected_commit):
    return sha256(normalize_plan(plan, expected_commit))


def main():

    parser = argparse.ArgumentParser(
        description="Generate VM approval fingerprints"
    )

    parser.add_argument("--request-file", required=True)
    parser.add_argument("--plan-file", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--output", required=True)

    args = parser.parse_args()

    request = load_json(args.request_file)
    plan = load_json(args.plan_file)

    result = {
        "fingerprint_version": VERSION,
        "request_id": request["request_id"],
        "request_sha256": request_fingerprint(request),
        "plan_sha256": plan_fingerprint(
            plan,
            args.source_commit,
        ),
        "source_commit": args.source_commit,
    }

    Path(args.output).write_text(
        json.dumps(result, indent=2) + "\n",
        encoding="utf-8",
    )

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
