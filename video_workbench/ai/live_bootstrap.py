"""WSP-13 controlled live-understanding bootstrap (offline construction).

Builds an isolated, explicitly controlled understanding runtime and stages one
synthetic task so the WSP-12 entry point can run exactly one authorized call.
This module is an operator tool: the running app never imports it, it reads no
credential and it sends no request by itself.

The bootstrap makes the otherwise-empty production registry treatable for one
explicit live attempt:

* one controlled understanding profile is derived from the documented
  ``u.ADAPTER``/``u.MODEL``/``u.REVISION`` protocol;
* the evidence reference is registered only inside an explicit
  :func:`controlled_evidence_registry` scope and restored afterwards;
* the controlled analysis root is pinned to the isolated runtime's media root;
* only a complete silent H.264 MP4 within the local input boundary is staged.

Real execution still requires :class:`LiveCallAuthorization` plus an injected
``GENBOX_UA2_UNDERSTANDING_KEY``; nothing here fabricates that evidence.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
from pathlib import Path
from types import MappingProxyType

from . import records as r
from . import understanding as u
from . import validation as v
from .live_understanding import AuthorizedUnderstandingCall
from .lifecycle import AIWorkflow
from ..assets import AssetService, WORKSPACE_OWNER


DEFAULT_EVIDENCE_LEVEL = "live_scoped"
CLIP_ID = "live_clip"
PROJECT_OUTPUT = {
    "profile_id": "landscape_1080p_30",
    "canvas": {"width": 1920, "height": 1080},
    "fps": {"num": 30, "den": 1},
    "fit_mode": "contain",
}
DEFAULT_INSTRUCTION = {
    "preset_id": "free_edit",
    "user_instruction": "Describe the selected clip for a private understanding suggestion.",
    "target_description": "A concise description of the visible subject and scene.",
    "changes": [{
        "target": "jacket", "property": "clothing",
        "instruction": "Describe the current appearance.",
    }],
    "preserve": [{"target": "person", "property": "identity"}],
    "unresolved": [],
}


def controlled_profile_id():
    digest = hashlib.sha256(f"wsp13:{u.ADAPTER}:{u.MODEL}".encode("utf-8")).hexdigest()
    return "cap_" + digest[:32]


def controlled_understanding_profile(*, reviewed_at, verified_scope,
                                     evidence_level=DEFAULT_EVIDENCE_LEVEL):
    """Build the single controlled understanding profile for one live attempt."""
    return {
        "contract_version": 1,
        "profile_id": controlled_profile_id(),
        "adapter_id": u.ADAPTER,
        "provider_id": "google",
        "model_id": u.MODEL,
        "endpoint_revision": u.REVISION,
        "capability_revision": u.REVISION,
        "operation": "video_understand",
        "readiness": "experimental",
        "unavailable_reason": None,
        "input_rules": [{
            "role": "source_video", "kinds": ["video"], "mime_types": ["video/mp4"],
            "min_count": 1, "max_count": 1, "max_bytes_each": u.MAX_SOURCE,
            "min_duration_us": 1, "max_duration_us": 10_000_000,
            "max_width": 1920, "max_height": 1080,
        }],
        "output_rule": {
            "kinds": ["text"], "mime_types": ["application/json"],
            "duration_behavior": "preserve", "audio_behavior": "silent",
            "canvas_behavior": "preserve",
        },
        "parameters": [],
        "constraint_ids": [],
        "transport": {
            "submission_mode": "sync", "idempotency": "unsupported",
            "cancellation": "unsupported", "reconciliation": "unavailable",
        },
        "disclosure": {
            "revision": 1, "retention": "unknown",
            "retention_summary": "Retention evidence requires account confirmation.",
            "cleanup": "unsupported", "pricing": "unknown",
            "pricing_summary": "Video-input pricing evidence is required before a live call.",
        },
        "evidence": {
            "level": evidence_level, "reviewed_at": reviewed_at,
            "source_refs": [u.PROTOCOL_REF], "verified_scope": verified_scope,
        },
    }


@contextmanager
def controlled_evidence_registry(level=DEFAULT_EVIDENCE_LEVEL):
    """Temporarily admit the controlled protocol's evidence reference.

    Production keeps ``EVIDENCE_REFS`` empty on purpose.  This scope admits the
    one controlled reference for an explicit live attempt and restores the
    previous registry on exit, so the running app never gains a default profile.
    """
    previous = v.EVIDENCE_REFS
    v.EVIDENCE_REFS = MappingProxyType({**dict(previous), u.PROTOCOL_REF: level})
    try:
        yield
    finally:
        v.EVIDENCE_REFS = previous


@dataclass
class ControlledRuntime:
    root: Path
    service: object
    workflow: object
    owner: str
    profile_id: str
    project_id: str
    clip_id: str
    task_id: str

    def close(self):
        self.service.close()


def _isolated_root(root):
    path = Path(root)
    if not path.is_absolute() or not path.is_dir():
        raise ValueError("bootstrap root must be an absolute existing directory")
    return path


def stage_synthetic_task(root, *, media_bytes, instruction=None, media_name="synthetic.mp4",
                         title="Live bootstrap project",
                         evidence_level=DEFAULT_EVIDENCE_LEVEL):
    """Build the controlled runtime and stage one queued understanding task."""
    root = _isolated_root(root)
    if type(media_bytes) is not bytes or not 0 < len(media_bytes) <= u.MAX_SOURCE:
        raise ValueError("bootstrap media must be a bounded non-empty byte string")
    service = AssetService(root / "media", root / "gallery", root / "videos")
    try:
        profile = controlled_understanding_profile(
            reviewed_at=_now(), verified_scope="WSP-13 controlled bootstrap.",
            evidence_level=evidence_level,
        )
        profile_id = profile["profile_id"]
        transport = {
            "policy_version": 1,
            "profile_digest": r.make_value("profile", profile)["digest"],
            "media_delivery": "inline_post",
            "evidence_level": evidence_level,
        }
        owner = WORKSPACE_OWNER
        imported = service.import_files(
            owner, "live-bootstrap", [(media_name, media_bytes)],
        )
        if imported["job"]["state"] != "succeeded":
            raise ValueError("bootstrap media import failed")
        asset = service.asset(owner, imported["files"][0]["asset_id"])
        project = service.projects.create(owner, title, PROJECT_OUTPUT)
        project["asset_refs"] = [{
            "asset_id": asset.asset_id, "kind": "video",
            "digest": "sha256:" + asset.content_sha256,
        }]
        project["tracks"][0]["clips"] = [{
            "clip_id": CLIP_ID, "asset_id": asset.asset_id,
            "source_in_us": 0, "source_out_us": asset.metadata.duration_us,
            "timeline_start_us": 0, "duration_us": asset.metadata.duration_us,
            "playback_rate": {"num": 1, "den": 1},
        }]
        project = service.projects.save(
            owner, project["project_id"], project["revision"], project,
        )
        # The controlled root must resolve to the isolated media root, which
        # exists only after the first import, so construct the workflow here.
        workflow = AIWorkflow(
            service, profiles={profile_id: profile},
            transport_policies={profile_id: transport},
            controlled_analysis_root=service.media.root,
        )
        selection = {
            "project_id": project["project_id"],
            "expected_project_revision": project["revision"],
            "clip_id": CLIP_ID,
            "source": {
                "asset_id": asset.asset_id,
                "digest": "sha256:" + asset.content_sha256,
                "source_in_us": 0, "source_out_us": asset.metadata.duration_us,
            },
            "references": [],
        }
        saved = workflow.save_instruction(owner, project["project_id"], 0, {
            "instruction_id": None, "clip_id": CLIP_ID,
            **{**DEFAULT_INSTRUCTION, **(instruction or {})},
        })
        plan = workflow.plan_analysis(
            owner, {"instruction_id": saved["instruction_id"], "revision": saved["revision"]},
            profile_id, {}, selection,
        )
        consent = workflow.grant_consent(
            owner, workflow.plan_ref(plan), ["upload", "submit"],
        )
        task = workflow.submit(owner, consent["consent_id"])
        return ControlledRuntime(
            root=root, service=service, workflow=workflow, owner=owner,
            profile_id=profile_id, project_id=project["project_id"],
            clip_id=CLIP_ID, task_id=task["task_id"],
        )
    except Exception:
        service.close()
        raise


def run_authorized_understanding(runtime, authorization, *, credential_loader=None,
                                 client_factory=None, isolated_root=None, attempt_id=None):
    """Run exactly one authorized call against a staged controlled runtime."""
    call = AuthorizedUnderstandingCall(
        runtime.workflow, runtime.owner,
        authorization=authorization,
        credential_loader=credential_loader,
        client_factory=client_factory,
        isolated_root=isolated_root or runtime.root,
        attempt_id=attempt_id,
    )
    return call.execute(runtime.task_id)


def _now():
    from ..projects import schema

    return schema.now()
