
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "scripts"),
)

from plan_fingerprint import (
    request_fingerprint,
    plan_fingerprint,
)


COMMIT = "a" * 40


def sample_plan(commit="pending-merge"):

    values = {
        "ami": "ami-12345678",
        "instance_type": "t3.micro",
        "subnet_id": "subnet-12345678",
        "vpc_security_group_ids": ["sg-12345678"],
        "associate_public_ip_address": False,
        "tags": {
            "Name": "test-vm",
            "SourceCommit": commit,
        },
        "root_block_device": [
            {
                "volume_size": 20,
                "encrypted": True,
                "tags": {
                    "SourceCommit": commit,
                },
            }
        ],
    }

    return {
        "format_version": "1.2",
        "terraform_version": "1.17.2",
        "timestamp": "2026-12-09T10:00:00Z",
        "applyable": True,
        "complete": True,
        "errored": False,
        "variables": {
            "source_commit": {
                "value": commit,
            }
        },
        "configuration": {},
        "planned_values": {
            "root_module": {
                "child_modules": [
                    {
                        "resources": [
                            {
                                "address":
                                    "module.vm.aws_instance.this",
                                "values": copy.deepcopy(values),
                            }
                        ]
                    }
                ]
            }
        },
        "resource_changes": [
            {
                "address": "module.vm.aws_instance.this",
                "mode": "managed",
                "type": "aws_instance",
                "change": {
                    "actions": ["create"],
                    "before": None,
                    "after": copy.deepcopy(values),
                    "after_unknown": {
                        "id": True,
                    },
                }
            }
        ],
    }


def change_values(plan, key, value):

    plan["resource_changes"][0]["change"]["after"][key] = (
        copy.deepcopy(value)
    )

    plan["planned_values"]["root_module"]["child_modules"][0][
        "resources"
    ][0]["values"][key] = copy.deepcopy(value)


def sample_relevant_attributes():

    return [
        {
            "resource": "module.vm.data.aws_ssm_parameter.ami",
            "attribute": ["value"],
        },
        {
            "resource": "module.vm.aws_instance.this",
            "attribute": ["instance_type"],
        },
        {
            "resource": "module.vm.aws_instance.this",
            "attribute": ["root_block_device", 0, "volume_size"],
        },
    ]


class FingerprintTests(unittest.TestCase):

    def test_identical_requests(self):

        first = {
            "vm_name": "test-vm",
            "root_volume_gb": 20,
        }

        second = {
            "root_volume_gb": 20,
            "vm_name": "test-vm",
        }

        self.assertEqual(
            request_fingerprint(first),
            request_fingerprint(second),
        )

    def test_changed_request(self):

        self.assertNotEqual(
            request_fingerprint({"root_volume_gb": 20}),
            request_fingerprint({"root_volume_gb": 50}),
        )

    def test_identical_plans(self):

        self.assertEqual(
            plan_fingerprint(
                sample_plan(),
                "pending-merge",
            ),
            plan_fingerprint(
                sample_plan(),
                "pending-merge",
            ),
        )

    def test_source_commit_change(self):

        self.assertEqual(
            plan_fingerprint(
                sample_plan(),
                "pending-merge",
            ),
            plan_fingerprint(
                sample_plan(COMMIT),
                COMMIT,
            ),
        )

    def test_timestamp_change(self):

        first = sample_plan()
        second = sample_plan()

        second["timestamp"] = "2026-12-09T11:00:00Z"

        self.assertEqual(
            plan_fingerprint(first, "pending-merge"),
            plan_fingerprint(second, "pending-merge"),
        )

    def test_instance_type_change(self):

        changed = sample_plan()

        change_values(
            changed,
            "instance_type",
            "t2.micro",
        )

        self.assertNotEqual(
            plan_fingerprint(
                sample_plan(),
                "pending-merge",
            ),
            plan_fingerprint(
                changed,
                "pending-merge",
            ),
        )

    def test_ami_change(self):

        changed = sample_plan()

        change_values(
            changed,
            "ami",
            "ami-87654321",
        )

        self.assertNotEqual(
            plan_fingerprint(
                sample_plan(),
                "pending-merge",
            ),
            plan_fingerprint(
                changed,
                "pending-merge",
            ),
        )

    def test_security_group_change(self):

        changed = sample_plan()

        change_values(
            changed,
            "vpc_security_group_ids",
            ["sg-87654321"],
        )

        self.assertNotEqual(
            plan_fingerprint(
                sample_plan(),
                "pending-merge",
            ),
            plan_fingerprint(
                changed,
                "pending-merge",
            ),
        )

    def test_public_ip_change(self):

        changed = sample_plan()

        change_values(
            changed,
            "associate_public_ip_address",
            True,
        )

        self.assertNotEqual(
            plan_fingerprint(
                sample_plan(),
                "pending-merge",
            ),
            plan_fingerprint(
                changed,
                "pending-merge",
            ),
        )

    def test_volume_size_change(self):

        changed = sample_plan()

        device = copy.deepcopy(
            changed["resource_changes"][0]["change"]["after"][
                "root_block_device"
            ]
        )

        device[0]["volume_size"] = 100

        change_values(
            changed,
            "root_block_device",
            device,
        )

        self.assertNotEqual(
            plan_fingerprint(
                sample_plan(),
                "pending-merge",
            ),
            plan_fingerprint(
                changed,
                "pending-merge",
            ),
        )

    def test_destroy_rejected(self):

        changed = sample_plan()

        changed["resource_changes"][0]["change"]["actions"] = [
            "delete"
        ]

        with self.assertRaises(ValueError):

            plan_fingerprint(
                changed,
                "pending-merge",
            )

    def test_unexpected_commit_rejected(self):

        with self.assertRaises(ValueError):

            plan_fingerprint(
                sample_plan(),
                COMMIT,
            )

    def test_incomplete_plan_rejected(self):

        changed = sample_plan()

        changed["complete"] = False

        with self.assertRaises(ValueError):

            plan_fingerprint(
                changed,
                "pending-merge",
            )

    # Regression tests for relevant_attributes normalization.

    def test_relevant_attributes_order_independent(self):

        first = sample_plan()
        first["relevant_attributes"] = sample_relevant_attributes()

        second = copy.deepcopy(first)
        second["relevant_attributes"].reverse()

        self.assertEqual(
            plan_fingerprint(first, "pending-merge"),
            plan_fingerprint(second, "pending-merge"),
        )

    def test_relevant_attribute_modified(self):

        first = sample_plan()
        first["relevant_attributes"] = sample_relevant_attributes()

        second = copy.deepcopy(first)

        second["relevant_attributes"][0]["attribute"] = [
            "version"
        ]

        self.assertNotEqual(
            plan_fingerprint(first, "pending-merge"),
            plan_fingerprint(second, "pending-merge"),
        )

    def test_relevant_attribute_removed(self):

        first = sample_plan()
        first["relevant_attributes"] = sample_relevant_attributes()

        second = copy.deepcopy(first)
        second["relevant_attributes"].pop()

        self.assertNotEqual(
            plan_fingerprint(first, "pending-merge"),
            plan_fingerprint(second, "pending-merge"),
        )

    def test_invalid_relevant_attributes_rejected(self):

        for invalid_value in ({}, "invalid", None, 123):

            with self.subTest(value=invalid_value):

                changed = sample_plan()
                changed["relevant_attributes"] = invalid_value

                with self.assertRaises(ValueError):

                    plan_fingerprint(
                        changed,
                        "pending-merge",
                    )


if __name__ == "__main__":
    unittest.main()
