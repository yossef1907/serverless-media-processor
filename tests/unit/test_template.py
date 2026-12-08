"""Template guardrails: the S3 -> SQS notification must fire for every
file a user can upload, not just images/videos.

Regression: the OriginalBucket used to list one QueueConfiguration per
suffix (.jpg/.png/.mp4/...). A .pdf/.docx/.xlsx/.zip/.mp3 upload then
never produced an S3 event, so Conversion Center jobs for those types
sat at UPLOADED forever (seen live 2026-12-08, PDF->TXT). The fix is a
single prefix-only rule on uploads/.
"""

from pathlib import Path

import yaml

TEMPLATE = Path(__file__).resolve().parents[2] / "infrastructure" / "template.yaml"


def _load():
    # CloudFormation tags (!Ref/!Sub/!GetAtt/!If/...) are not YAML
    # natives: teach the loader to keep them as plain data.
    loader = yaml.SafeLoader
    yaml.add_multi_constructor(
        "!", lambda ldr, tag, node: ldr.construct_scalar(node)
        if isinstance(node, yaml.ScalarNode)
        else ldr.construct_sequence(node)
        if isinstance(node, yaml.SequenceNode)
        else ldr.construct_mapping(node),
        Loader=loader,
    )
    return yaml.load(TEMPLATE.read_text(), Loader=loader)


def test_upload_notification_fires_for_every_extension():
    template = _load()
    bucket = template["Resources"]["OriginalBucket"]
    configs = bucket["Properties"]["NotificationConfiguration"]["QueueConfigurations"]
    assert len(configs) == 1, (
        "expected a single prefix-only notification rule, got "
        f"{len(configs)} (a suffix list silently drops file types)")
    rules = configs[0]["Filter"]["S3Key"]["Rules"]
    assert {"Name": "prefix", "Value": "uploads/"} in rules
    assert not any(r["Name"] == "suffix" for r in rules), (
        "a suffix filter drops uploads whose extension is not listed")


def test_notification_targets_the_processing_queue():
    template = _load()
    bucket = template["Resources"]["OriginalBucket"]
    config = bucket["Properties"]["NotificationConfiguration"]["QueueConfigurations"][0]
    assert config["Event"] == "s3:ObjectCreated:*"
    # !GetAtt ProcessingQueue.Arn parses as the plain scalar below.
    assert config["Queue"] == "ProcessingQueue.Arn"
