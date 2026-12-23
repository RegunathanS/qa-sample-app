"""Spec deliverable 2 - @mock_aws (moto) tests for app.aws_collector.

Spins up fake S3/EC2/IAM with moto, drives collect_aws_account(), and asserts the
adapter produces a valid snapshot that the real check engine then scores correctly.
"""

import pytest

boto3 = pytest.importorskip("boto3")
moto = pytest.importorskip("moto")
from app.aws_collector import collect_aws_account
from app.checks import scan_snapshot
from moto import mock_aws

pytestmark = [pytest.mark.scanner, pytest.mark.moto]

REGION = "us-east-1"


@pytest.fixture
def aws(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SECURITY_TOKEN", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    with mock_aws():
        yield {
            "s3": boto3.client("s3", region_name=REGION),
            "ec2": boto3.client("ec2", region_name=REGION),
            "iam": boto3.client("iam", region_name=REGION),
        }


def test_collects_s3_pab_and_scores(aws):
    s3 = aws["s3"]
    s3.create_bucket(Bucket="locked-bucket")
    s3.put_public_access_block(
        Bucket="locked-bucket",
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True, "IgnorePublicAcls": True,
            "BlockPublicPolicy": True, "RestrictPublicBuckets": True,
        },
    )
    s3.create_bucket(Bucket="open-bucket")  # no PAB configured

    snapshot = collect_aws_account(s3_client=s3, ec2_client=aws["ec2"])
    buckets = {b["name"]: b for b in snapshot["accounts"][0]["resources"]["s3_buckets"]}

    assert buckets["locked-bucket"]["public_access_block"] == {
        "block_public_acls": True, "ignore_public_acls": True,
        "block_public_policy": True, "restrict_public_buckets": True,
    }
    assert buckets["open-bucket"]["public_access_block"] is None  # -> FAIL downstream

    findings = scan_snapshot(snapshot, [snapshot["accounts"][0]["account_id"]], workers=2)
    s3_findings = {f.resource_id: f.status for f in findings if f.check_id == "AWS-S3-01"}
    assert s3_findings["locked-bucket"] == "PASS"
    assert s3_findings["open-bucket"] == "FAIL"


def test_collects_open_security_group(aws):
    ec2 = aws["ec2"]
    sg_id = ec2.create_security_group(GroupName="jump", Description="jump box")["GroupId"]
    ec2.authorize_security_group_ingress(
        GroupId=sg_id,
        IpPermissions=[{
            "IpProtocol": "tcp", "FromPort": 22, "ToPort": 22,
            "IpRanges": [{"CidrIp": "0.0.0.0/0"}],
        }],
    )

    snapshot = collect_aws_account(s3_client=aws["s3"], ec2_client=ec2)
    groups = {g["group_id"]: g for g in snapshot["accounts"][0]["resources"]["security_groups"]}
    rule = groups[sg_id]["ingress"][0]
    assert rule["protocol"] == "tcp" and rule["from_port"] == 22 and "0.0.0.0/0" in rule["cidrs"]

    findings = scan_snapshot(snapshot, [snapshot["accounts"][0]["account_id"]], workers=2)
    ec2_findings = {f.resource_id: f.status for f in findings if f.check_id == "AWS-EC2-01"}
    assert ec2_findings[sg_id] == "FAIL"


def test_collects_iam_users_when_client_provided(aws):
    iam = aws["iam"]
    iam.create_user(UserName="svc-bot")
    iam.create_access_key(UserName="svc-bot")

    snapshot = collect_aws_account(s3_client=aws["s3"], ec2_client=aws["ec2"], iam_client=iam)
    users = snapshot["accounts"][0]["resources"]["iam_users"]
    names = {u["user_name"] for u in users}
    assert "svc-bot" in names
    svc = next(u for u in users if u["user_name"] == "svc-bot")
    assert svc["access_keys"][0]["status"] == "Active"
    # Key just created -> well under 90 days -> PASS.
    findings = scan_snapshot(snapshot, [snapshot["accounts"][0]["account_id"]], workers=2)
    iam_findings = {f.resource_id: f.status for f in findings if f.check_id == "AWS-IAM-01"}
    assert iam_findings["svc-bot"] == "PASS"


def test_iam_skipped_when_client_absent(aws):
    snapshot = collect_aws_account(s3_client=aws["s3"], ec2_client=aws["ec2"], iam_client=None)
    assert "iam_users" not in snapshot["accounts"][0]["resources"]
