"""Bounded authenticated projections of the private AI workflow."""

import base64
from contextlib import contextmanager
from copy import deepcopy

from . import records as r
from . import validation as v
from .admission import execution_mode
from .lifecycle import _port
from .synthetic_protocol import ROUTABLE_STATES, route_capability_result
from .understanding_catalog import (
    CATALOG_REVISION, LANE_REUSE_API, RESULT_LANES, capability_catalog,
    capability_decision, catalog_preflight,
)
from ..media import MediaIngestError
from ..media.ingest import _fail


INSTRUCTION_FIELDS = (
    "instruction_id revision project_id clip_id preset_id user_instruction "
    "target_description changes preserve unresolved target_origin created_at"
)
PROFILE_FIELDS = (
    "profile_id provider_id model_id operation capability_revision readiness unavailable_reason"
)
PARAMETER_FIELDS = (
    "key label value_type unit required editable allowed_values minimum maximum "
    "step default_mode default_value"
)
INPUT_FIELDS = (
    "role kinds mime_types min_count max_count max_bytes_each min_duration_us "
    "max_duration_us max_width max_height"
)
OUTPUT_FIELDS = "kinds mime_types duration_behavior audio_behavior canvas_behavior"
DISCLOSURE_FIELDS = "revision retention retention_summary cleanup pricing pricing_summary"
HISTORY_KINDS = "instructions plans consents tasks analyses candidates"


def _pick(record, fields):
    return {key: deepcopy(record[key]) for key in fields.split()}


def instruction_view(record):
    return _pick(record, INSTRUCTION_FIELDS)


def profile_view(profile):
    raw = profile.as_dict()
    return {
        **_pick(raw, PROFILE_FIELDS),
        "parameters": [_pick(item, PARAMETER_FIELDS) for item in raw["parameters"]],
        "input_rules": [_pick(item, INPUT_FIELDS) for item in raw["input_rules"]],
        "output_rule": _pick(raw["output_rule"], OUTPUT_FIELDS),
        "disclosure": _pick(raw["disclosure"], DISCLOSURE_FIELDS),
        "evidence_level": raw["evidence"]["level"],
    }


def expected_output_view(policy):
    if policy is None:
        return None
    return {
        "mime_type": policy["mime_type"],
        "container": policy["container"],
        "video_codec": policy["video_codec"],
        "pixel_format": policy["pixel_format"],
        "width": policy["canvas"]["width"],
        "height": policy["canvas"]["height"],
        "fps_num": policy["fps"]["num"],
        "fps_den": policy["fps"]["den"],
        "expected_duration_us": policy["expected_duration_us"],
        "audio_policy": policy["audio_policy"],
        # `audio_mode` is the public behavior enum, not a codec name.  The
        # codec remains an internal output detail and must not redefine the
        # preserve/use-generated/silent contract.
        "audio_mode": policy["audio_policy"],
    }


class AIViews:
    """Read-only discovery plus the existing manual instruction/review commands."""

    def __init__(self, service):
        self.service = service

    @property
    def workflow(self):
        return self.service.ai_workflow

    @contextmanager
    def _read(self, owner):
        with self.service.runtime.lock:
            self.service._ready(owner)
            yield self.workflow

    @_port
    def profiles(self, owner):
        with self._read(owner) as flow:
            profiles = []
            for identity in sorted(flow.profiles):
                raw = flow.profiles[identity]
                try:
                    profile = flow._profile(identity, raw["operation"])
                except MediaIngestError as error:
                    if error.code != "unsupported_capability":
                        raise
                    continue
                profiles.append(profile_view(profile))
            # Profiles alone are not an executor. P2 owns dispatch activation,
            # but an injected fixture registry is truthfully disclosed.
            return {
                "profiles": profiles,
                "execution_mode": (
                    "controlled_live" if any(p["evidence_level"] != "fixture" for p in profiles)
                    else "offline_fixture" if profiles else "unavailable"
                ),
            }

    @_port
    def capability_catalog(self, owner):
        """Expose the offline WSP-8 catalog without registering executors."""
        with self._read(owner):
            return {
                "catalog_revision": CATALOG_REVISION,
                "capabilities": capability_catalog(),
                "execution_mode": "offline_catalog",
                "automatic_fallback": False,
                "automatic_retry": False,
                "automatic_model_switch": False,
                "result_routing": {
                    "schema": "wsp10.result_routing.v1",
                    "lanes": dict(RESULT_LANES),
                    "reuse_api": dict(LANE_REUSE_API),
                    "automatic_accept": False,
                    "automatic_retry": False,
                    "replaces_source": False,
                    "modifies_original_project": False,
                },
            }

    @_port
    def capability_preflight(self, owner, provider_id, model_id, capability):
        """Preflight exactly one catalog entry; this never creates a plan."""
        v.text(provider_id, "provider_id", 128)
        v.text(model_id, "model_id", 256)
        v.choice(capability, {"understanding", "generation", "editing"}, "capability")
        with self._read(owner):
            entries = capability_catalog()
            entry = next((item for item in entries
                          if item["provider_id"] == provider_id
                          and item["model_id"] == model_id), None)
            result = catalog_preflight(provider_id, model_id, capability)
            decision = capability_decision(provider_id, model_id, capability)
            if entry is None:
                return {
                    **result,
                    "catalog_revision": CATALOG_REVISION,
                    "profile": None,
                    "decision": decision,
                    "decision_id": decision["decision_id"],
                    "result_lane": decision["result_lane"],
                    "reuse_api": decision["reuse_api"],
                    "result_disposition": "private_candidate",
                    "mutation": "none",
                    "automatic_retry": False,
                    "automatic_model_switch": False,
                }
            return {
                **result,
                "catalog_revision": CATALOG_REVISION,
                "profile": {
                    "provider_id": entry["provider_id"],
                    "model_id": entry["model_id"],
                    "capability": entry["capability"],
                    "operation": entry["operation"],
                    "availability": entry["availability"],
                    "readiness": entry["readiness"],
                    "input_modes": entry["input_modes"],
                    "structured_output": entry["structured_output"],
                    "response_text_path": entry["response_text_path"],
                    "file_readiness": entry["file_readiness"],
                    "limits": entry["limits"],
                    "pricing": entry["pricing"],
                    "retention": entry["retention"],
                    "local_input_boundary": entry["local_input_boundary"],
                    "synthetic_only": entry["synthetic_only"],
                    "notes": entry["notes"],
                },
                "decision": decision,
                "decision_id": decision["decision_id"],
                "result_lane": decision["result_lane"],
                "reuse_api": decision["reuse_api"],
                "result_disposition": "private_candidate",
                "mutation": "none",
                "automatic_retry": False,
                "automatic_model_switch": False,
            }

    @_port
    def capability_result_route(self, owner, provider_id, model_id, capability, state,
                                has_suggestion, has_video_url, expired, decision_id):
        """Route one offline outcome against a frozen capability decision.

        Read-only projection: it never creates a task, candidate or analysis and
        never accepts, replaces source media or modifies the original project.
        """
        v.text(provider_id, "provider_id", 128)
        v.text(model_id, "model_id", 256)
        v.choice(capability, {"understanding", "generation", "editing"}, "capability")
        v.choice(state, ROUTABLE_STATES, "state")
        for name, value in (("has_suggestion", has_suggestion),
                            ("has_video_url", has_video_url), ("expired", expired)):
            if type(value) is not bool:
                v.invalid(name)
        if type(decision_id) is not str or not decision_id.startswith("sha256:"):
            v.invalid("decision_id")
        with self._read(owner):
            decision = capability_decision(provider_id, model_id, capability)
            return route_capability_result(
                decision, state=state, has_suggestion=has_suggestion,
                has_video_url=has_video_url, expired=expired, decision_id=decision_id,
            )


    @_port
    def save_instruction(self, owner, project_id, expected_head_revision, fields):
        return instruction_view(self.workflow.save_instruction(
            owner, project_id, expected_head_revision, fields,
        ))

    @_port
    def instruction(self, owner, project_id, instruction_id):
        r.identity(project_id, "prj")
        r.identity(instruction_id, "int")
        with self._read(owner) as flow:
            snapshot = flow._snapshot(owner, project_id)
            items = [item for item in snapshot["instructions"]
                     if item["instruction_id"] == instruction_id]
            if not items:
                raise _fail("not_found", "lookup", field="instruction_id")
            return instruction_view(max(items, key=lambda item: item["revision"]))

    @staticmethod
    def _selection_view(binding):
        source = {
            key: deepcopy(binding["source"][key])
            for key in ("asset_id", "source_in_us", "source_out_us")
        }
        references = [
            {key: deepcopy(reference[key]) for key in ("asset_id", "role")}
            for reference in binding["references"]
        ]
        return {
            "project_id": binding["project_id"],
            "expected_project_revision": binding["expected_project_revision"],
            "clip_id": binding["clip_id"],
            "source": source,
            "references": references,
        }

    def _plan_view(self, owner, operation, plan_id):
        r.identity(plan_id, "ana" if operation == "analysis" else "edit")
        with self._read(owner) as flow:
            ref_field = "analysis_id" if operation == "analysis" else "edit_plan_id"
            snapshot, plan = flow._locate(
                owner, "analyses" if operation == "analysis" else "edit_plans",
                ref_field, plan_id,
            )
            binding = plan["binding"]
            profile_raw = flow._value(snapshot, binding["profile_digest"], "profile")
            profile = v.validate_profile(profile_raw)
            transport = flow._value(snapshot, binding["transport_policy_digest"], "transport_policy")
            output = (
                flow._value(snapshot, binding["output_policy_digest"], "output_policy")
                if binding["output_policy_digest"] is not None else None
            )
            instruction = flow._instruction(snapshot, binding["instruction"], head=False)
            compiled = flow._value(snapshot, binding["compiled_digest"], "compiled")
            actions = ["submit"] if transport["media_delivery"] == "none" else ["upload", "submit"]
            return {
                "plan_ref": flow.plan_ref(plan),
                "instruction": instruction_view(instruction),
                "selection": self._selection_view(binding),
                "profile": profile_view(profile),
                "parameter_values": deepcopy(binding["parameter_values"]),
                "provider_omissions": deepcopy(binding["provider_omissions"]),
                "compiled_instruction": compiled,
                "audio_policy": output["audio_policy"] if output else None,
                "disclosure": {
                    **deepcopy(profile.as_dict()["disclosure"]),
                    "media_delivery": transport["media_delivery"],
                    "source_audio_may_be_uploaded": transport["media_delivery"] != "none",
                    "execution_mode": execution_mode(profile_raw),
                },
                "expected_output": expected_output_view(output),
                "authorized_actions": actions,
                "created_at": plan["created_at"],
                "expires_at": plan["expires_at"],
            }

    @_port
    def create_analysis_plan(self, owner, instruction_ref, profile_id, parameter_values, selection):
        plan = self.workflow.plan_analysis(
            owner, instruction_ref, profile_id, parameter_values, self._wire_selection(owner, selection),
        )
        return self._plan_view(owner, "analysis", plan["analysis_id"])

    @_port
    def create_edit_plan(self, owner, instruction_ref, profile_id, parameter_values,
                         selection, audio_policy):
        if audio_policy != "silent":
            raise _fail("unsupported_capability", "preflight", field="audio_policy")
        plan = self.workflow.plan_edit(
            owner, instruction_ref, profile_id, parameter_values, self._wire_selection(owner, selection), audio_policy,
        )
        return self._plan_view(owner, "edit", plan["edit_plan_id"])

    def _wire_selection(self, owner, selection):
        """Resolve server-owned digests; the unchanged core revalidates bytes."""
        r.keys(selection, "project_id expected_project_revision clip_id source references")
        r.identity(selection["project_id"], "prj")
        r.number(selection["expected_project_revision"])
        r.asset_id(selection["clip_id"])
        r.keys(selection["source"], "asset_id source_in_us source_out_us")
        r.array(selection["references"], 8)
        for reference in selection["references"]:
            r.keys(reference, "asset_id role")
            r.enum(reference["role"], "reference_image reference_video")
        result = deepcopy(selection)
        with self._read(owner):
            for source in [result["source"], *result["references"]]:
                r.asset_id(source["asset_id"])
                asset = self.service.asset(owner, source["asset_id"])
                source["digest"] = "sha256:" + asset.content_sha256
        return result

    @_port
    def plan(self, owner, operation, plan_id):
        r.enum(operation, "analysis edit")
        return self._plan_view(owner, operation, plan_id)

    @_port
    def grant_consent(self, owner, plan_ref, authorized_actions):
        r._plan_ref(plan_ref)
        if plan_ref["operation"] == "edit":
            with self._read(owner) as flow:
                snapshot, plan = flow._locate_plan(owner, plan_ref)
                output = flow._value(snapshot, plan["binding"]["output_policy_digest"], "output_policy")
                if output["audio_policy"] != "silent":
                    raise _fail("unsupported_capability", "submit", field="audio_policy")
        consent = self.workflow.grant_consent(owner, plan_ref, authorized_actions)
        return {
            **_pick(consent, "consent_id authorized_actions created_at expires_at"),
            "plan_ref": deepcopy(consent["plan"]),
            "task_id": None,
        }

    @_port
    def consent(self, owner, consent_id):
        r.identity(consent_id, "con")
        with self._read(owner) as flow:
            snapshot, consent = flow._locate(owner, "consents", "consent_id", consent_id)
            submit = next((item for item in snapshot["submits"]
                           if item["consent_id"] == consent_id), None)
            return {
                **_pick(consent, "consent_id authorized_actions created_at expires_at"),
                "plan_ref": deepcopy(consent["plan"]),
                "task_id": submit["task_id"] if submit else None,
            }

    @_port
    def submit(self, owner, consent_id):
        task = self.service.submit_ai(owner, consent_id)
        return self.task(owner, task["task_id"])

    @_port
    def cancel(self, owner, task_id):
        task = self.workflow.cancel(owner, task_id)
        return self.task(owner, task["task_id"])

    @_port
    def task(self, owner, task_id):
        r.identity(task_id, "task")
        with self._read(owner) as flow:
            snapshot, task = flow._locate(owner, "tasks", "task_id", task_id)
            submit = next(item for item in snapshot["submits"]
                          if item["submit_id"] == task["submit_id"])
            result = task["result_ref"]
            if result is not None:
                result = {
                    "kind": result["kind"],
                    "analysis_id" if result["kind"] == "analysis" else "candidate_id": result["id"],
                }
            return {
                **_pick(task, "task_id revision state cancel_requested reason_code created_at updated_at"),
                "project_id": snapshot["project_id"],
                "operation": submit["plan"]["operation"],
                "result": result,
            }

    @_port
    def analysis(self, owner, analysis_id):
        r.identity(analysis_id, "ana")
        with self._read(owner) as flow:
            snapshot, result = flow._locate(owner, "results", "analysis_id", analysis_id)
            plan = next(item for item in snapshot["analyses"]
                        if item["analysis_id"] == analysis_id)
            return {
                **_pick(result, "analysis_id result_revision task_id target_description ambiguity "
                        "changes preserve unresolved created_at expires_at"),
                "plan_ref": deepcopy(result["plan"]),
                "input_instruction_revision": plan["binding"]["instruction"]["revision"],
            }

    def _candidate_view(self, owner, candidate_id):
        r.identity(candidate_id, "cand")
        with self._read(owner) as flow:
            snapshot, candidate = flow._locate(
                owner, "candidates", "candidate_id", candidate_id,
            )
            if candidate["disposition"] not in {"private", "mismatch", "accepted", "discarded"}:
                raise _fail("conflict", "lookup", field="candidate")
            _, plan = flow._locate_plan(owner, candidate["plan"])
            output = (
                flow._value(snapshot, plan["binding"]["output_policy_digest"], "output_policy")
                if plan["binding"]["output_policy_digest"] is not None else None
            )
            facts = candidate["facts"]
            fps = facts["fps"]
            actual = {
                "mime_type": facts["mime_type"],
                "video_codec": facts["video_codec"],
                "width": facts["width"],
                "height": facts["height"],
                "fps_num": fps["num"],
                "fps_den": fps["den"],
                "duration_us": facts["duration_us"],
                "byte_length": facts["byte_length"],
                "has_audio": facts["audio"] is not None,
            }
            acceptance = next((
                item for item in snapshot["acceptances"]
                if item["candidate_id"] == candidate_id
                and item["state"] == "completed"
            ), None)
            return {
                "candidate_id": candidate["candidate_id"],
                "revision": candidate["revision"],
                "task_id": candidate["task_id"],
                "disposition": candidate["disposition"],
                "source_project_id": plan["binding"]["project_id"],
                "source_project_revision": plan["binding"]["expected_project_revision"],
                "source_interval": {
                    "source_in_us": plan["binding"]["source"]["source_in_us"],
                    "source_out_us": plan["binding"]["source"]["source_out_us"],
                },
                "actual": actual,
                "expected": expected_output_view(output),
                "mismatch_codes": ["output_mismatch"] if candidate["disposition"] == "mismatch" else [],
                "preview_available": candidate["disposition"] in {"private", "mismatch"},
                "destination_project_id": (
                    acceptance["destination_project_id"] if acceptance else None
                ),
                "created_at": candidate["created_at"],
                "updated_at": candidate["updated_at"],
            }

    @_port
    def candidate(self, owner, candidate_id):
        return self._candidate_view(owner, candidate_id)

    @_port
    def accept_candidate(self, owner, candidate_id, expected_candidate_revision,
                         expected_project_revision):
        destination = self.service.ai_candidates.accept_candidate(
            owner, candidate_id, expected_candidate_revision, expected_project_revision,
        )
        view = self._candidate_view(owner, candidate_id)
        return {
            "candidate_id": candidate_id,
            "candidate_revision": view["revision"],
            "destination_project_id": destination["project_id"],
            "destination_project_revision": destination["revision"],
        }

    @_port
    def discard_candidate(self, owner, candidate_id, expected_candidate_revision):
        self.service.ai_candidates.discard_candidate(
            owner, candidate_id, expected_candidate_revision,
        )
        return self._candidate_view(owner, candidate_id)

    @_port
    def accept_analysis(self, owner, analysis_id, expected_instruction_revision):
        return instruction_view(self.workflow.accept_analysis(
            owner, analysis_id, expected_instruction_revision,
        ))

    @staticmethod
    def _history_items(snapshot, kind):
        collections = {
            "instructions": (("instructions", "instruction_id", "revision"),),
            "plans": (("analyses", "analysis_id", "revision"),
                      ("edit_plans", "edit_plan_id", "revision")),
            "consents": (("consents", "consent_id", None),),
            "tasks": (("tasks", "task_id", "revision"),),
            "analyses": (("results", "analysis_id", "result_revision"),),
            "candidates": (("candidates", "candidate_id", "revision"),),
        }
        items = {}
        for collection, identity, revision in collections[kind]:
            for record in snapshot[collection]:
                item = {
                    "id": record[identity],
                    "revision": record[revision] if revision else 1,
                    "created_at": record["created_at"],
                }
                if kind == "plans":
                    item["operation"] = "analysis" if collection == "analyses" else "edit"
                previous = items.get(item["id"])
                if previous is None or item["revision"] > previous["revision"]:
                    items[item["id"]] = item
        return sorted(items.values(), key=lambda item: (item["created_at"], item["id"]))

    @staticmethod
    def _cursor(cursor, project_id, kind, revision):
        if type(cursor) is not str or not 1 <= len(cursor) <= 1024:
            r.invalid()
        try:
            raw = base64.b64decode(cursor.encode("ascii"), altchars=b"-_", validate=True)
        except (ValueError, UnicodeError):
            r.invalid()
        if base64.urlsafe_b64encode(raw).decode("ascii") != cursor:
            r.invalid()
        value = r.decode(raw)
        r.keys(value, "project_id kind store_revision created_at id")
        r.identity(value["project_id"], "prj")
        r.enum(value["kind"], HISTORY_KINDS)
        r.number(value["store_revision"], 0)
        if type(value["created_at"]) is not str or type(value["id"]) is not str:
            r.invalid()
        if (value["project_id"], value["kind"], value["store_revision"]) != (
            project_id, kind, revision,
        ):
            raise _fail("conflict", "lookup", field="cursor")
        return value["created_at"], value["id"]

    @_port
    def history(self, owner, project_id, kind, cursor, limit):
        r.identity(project_id, "prj")
        r.enum(kind, HISTORY_KINDS)
        r.number(limit, 1, 50)
        with self._read(owner) as flow:
            snapshot = flow._snapshot(owner, project_id)
            items = self._history_items(snapshot, kind)
            start = 0
            if cursor is not None:
                key = self._cursor(cursor, project_id, kind, snapshot["store_revision"])
                positions = [index for index, item in enumerate(items)
                             if (item["created_at"], item["id"]) == key]
                if not positions:
                    raise _fail("conflict", "lookup", field="cursor")
                start = positions[0] + 1
            page = items[start:start + limit]
            next_cursor = None
            if start + limit < len(items):
                last = page[-1]
                raw = r.canonical({
                    "project_id": project_id, "kind": kind,
                    "store_revision": snapshot["store_revision"],
                    "created_at": last["created_at"], "id": last["id"],
                }, limit=768)
                next_cursor = base64.urlsafe_b64encode(raw).decode("ascii")
            return {
                "store_revision": snapshot["store_revision"],
                "items": page, "next_cursor": next_cursor,
            }
