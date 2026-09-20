"""Fresh-interpreter and malformed-value checks for the local AI boundary."""

from dataclasses import FrozenInstanceError
import subprocess
import sys

import pytest

from video_workbench.ai.contracts import AIContractError, NormalizedParameters
from video_workbench.ai.validation import bounded


def test_ai_import_has_no_runtime_side_effects():
    script = r"""
import os
import sys
import threading

def audit(event, args):
    if event == "open":
        path, mode, flags = args
        if (mode and any(flag in mode for flag in "wax+")) or (
            flags & (os.O_CREAT | os.O_TRUNC | os.O_APPEND | os.O_WRONLY | os.O_RDWR)
        ):
            raise AssertionError("write during AI import")
    if event.startswith("socket.") or event in {
        "subprocess.Popen", "os.system", "os.mkdir", "os.remove",
        "os.rename", "os.rmdir", "os.chmod", "os.link", "os.symlink",
    }:
        raise AssertionError("side effect during AI import")

def no_thread(*args, **kwargs):
    raise AssertionError("thread during AI import")

threading.Thread.start = no_thread
sys.addaudithook(audit)
import video_workbench.ai as ai
from video_workbench.ai import validation
assert not validation.EVIDENCE_REFS
assert not validation.PREDICATES
assert "main" not in sys.modules
assert set(ai.__all__) == {
    "validate_profile", "initial_parameters", "validate_parameters",
    "create_preset", "validate_intent", "compile_review", "AIWorkflow",
}
assert ai.AIWorkflow.__module__ == "video_workbench.ai.lifecycle"
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", script], capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr


def test_immutable_values_detach_input_and_serialized_output():
    raw = {"nested": {"values": [1, 2]}}
    value = NormalizedParameters(raw, ["optional"])
    raw["nested"]["values"].append(3)
    assert value.values["nested"]["values"] == (1, 2)
    exported = value.as_dict()
    exported["values"]["nested"]["values"].append(4)
    assert value.values["nested"]["values"] == (1, 2)
    with pytest.raises(TypeError):
        value.values["nested"]["new"] = 1
    with pytest.raises(FrozenInstanceError):
        value.provider_omissions = ()


@pytest.mark.parametrize("raw", [
    {"number": float("nan")}, {"number": float("inf")},
    {"value": object()}, {"text": "\ud800"}, {"x": "a" * 65536},
    {1: "not a field", "x": 1},
])
def test_bounded_rejects_malformed_values_without_echo(raw):
    with pytest.raises(AIContractError) as caught:
        bounded(raw, "intent")
    assert str(caught.value) == "invalid_input: intent"
    assert caught.value.public_code == "invalid_request"


def test_bounded_rejects_cycles():
    raw = []
    raw.append(raw)
    with pytest.raises(AIContractError):
        bounded(raw, "intent")


def test_private_value_repr_does_not_include_fields():
    value = NormalizedParameters({"instruction": "private synthetic marker"}, ())
    assert "private synthetic marker" not in repr(value)
