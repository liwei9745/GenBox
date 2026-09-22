"""Owner-bound local instruction, analysis, consent and queued-task services."""

from contextlib import ExitStack, contextmanager
from copy import deepcopy
from datetime import timedelta
from functools import wraps
import shutil
import stat
from pathlib import Path
from types import MappingProxyType
import uuid

from . import records as r, validation as v
from .admission import controlled_edit_profile, controlled_profile, output_matches, transport_matches
from .contracts import AIContractError, ClipFact, SourceFact, ValidationContext
from .intents import _context, validate_intent
from .presets import compile_review
from .store import AIStore
from ..media import MediaIngestError
from ..media.ingest import _fail
from ..projects import schema


MIMES = {"mp4": "video/mp4", "webm": "video/webm", "png": "image/png",
         "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}


def _now():
    return schema.now()


def _id(prefix):
    return prefix + "_" + uuid.uuid4().hex


def _expires(created, minutes):
    return (schema.timestamp(created) + timedelta(minutes=minutes)).isoformat(
        timespec="microseconds").replace("+00:00", "Z")


def _port(method):
    @wraps(method)
    def guarded(self, owner, *args, **kwargs):
        self.service._owner(owner)
        try:
            return method(self, owner, *args, **kwargs)
        except AIContractError as error:
            raise _fail(error.public_code, "preflight", field="ai_record") from None
        except MediaIngestError:
            raise
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
            raise _fail("invalid_request", "admission", field="ai_record") from None
        except (OSError, RuntimeError):
            raise _fail("internal", "preflight") from None
    return guarded


class AIWorkflow:
    """Private lifecycle; only a separately injected offline runner dispatches."""

    def __init__(self, asset_service, *, profiles=None, output_policies=None,
                 transport_policies=None, store=None, controlled_analysis_root=None,
                 controlled_edit_root=None):
        self.service = asset_service
        self.store = store or AIStore(asset_service)
        self.profiles = profiles if profiles is not None else MappingProxyType({})
        self.output_policies = output_policies if output_policies is not None else MappingProxyType({})
        self.transport_policies = transport_policies if transport_policies is not None else MappingProxyType({})
        # Explicit server-side isolation opt-in; never derived from a browser DTO.
        self.controlled_analysis_root = None
        if controlled_analysis_root is not None:
            root = Path(controlled_analysis_root)
            if not root.is_absolute() or root.resolve(strict=True) != asset_service.media.root.resolve(strict=True):
                raise ValueError("isolated analysis root mismatch")
            self.controlled_analysis_root = root.resolve(strict=True)
        self.controlled_edit_root = None
        if controlled_edit_root is not None:
            root = Path(controlled_edit_root)
            if not root.is_absolute() or root.resolve(strict=True) != asset_service.media.root.resolve(strict=True):
                raise ValueError("isolated edit root mismatch")
            self.controlled_edit_root = root.resolve(strict=True)
        # An explicitly constructed workflow is the service's current private
        # AI coordinator. Tests inject fixture profiles this way; production
        # constructs exactly one default workflow. Keep the candidate service
        # on the same coordinator rather than retaining a stale empty registry.
        asset_service.ai_workflow = self
        candidate_service = getattr(asset_service, "ai_candidates", None)
        if candidate_service is not None:
            candidate_service.workflow = self

    @contextmanager
    def _locked(self, owner, *, wait=False):
        with self.service._exclusive(wait=wait), self.service.runtime.lock, ExitStack() as resources:
            self.service._ready(owner)
            yield resources

    def _snapshot(self, owner, project_id):
        self.service.projects.read(owner, project_id)
        return self.store._read(self.store._path(project_id), missing=True)

    def _locate(self, owner, collection, field, identity):
        root = self.store.root
        self.service.media._assert_confined(root, self.service.media.root)
        if root.exists():
            directories = list(root.iterdir())
            if len(directories) > r.MAX_PROJECTS:
                raise _fail("conflict", "lookup")
            for directory in sorted(directories):
                self.service.media._assert_confined(directory, root)
                r.identity(directory.name, "prj")
                if not directory.is_dir():
                    raise _fail("internal", "lookup")
                snapshot = self._snapshot(owner, directory.name)
                for item in snapshot[collection]:
                    if item[field] == identity:
                        return snapshot, item
        raise _fail("not_found", "lookup", field=field)

    @staticmethod
    def _instruction(snapshot, ref, *, head=True):
        r._instruction_ref(ref)
        items = [item for item in snapshot["instructions"] if item["instruction_id"] == ref["instruction_id"]]
        if not items:
            raise _fail("not_found", "lookup", field="instruction_id")
        latest = max(items, key=lambda item: item["revision"])
        if head and latest["revision"] != ref["revision"]:
            raise _fail("conflict", "preflight", field="instruction_revision")
        for item in items:
            if item["revision"] == ref["revision"]:
                return item
        raise _fail("not_found", "lookup", field="instruction_revision")

    def _profile(self, profile_id, operation):
        v.identifier(profile_id, "profile_id", r"cap_[a-f0-9]{32}")
        raw = self.profiles.get(profile_id)
        if raw is None:
            raise _fail("unsupported_capability", "lookup", field="profile")
        profile = v.validate_profile(raw)
        if profile.profile_id != profile_id or profile.operation != operation or (
            profile.readiness == "unavailable" or (
                profile.evidence.level != "fixture" and not (
                    (controlled_profile(profile.as_dict())
                     and self.controlled_analysis_root == self.service.media.root.resolve(strict=True))
                    or (controlled_edit_profile(profile.as_dict())
                        and self.controlled_edit_root == self.service.media.root.resolve(strict=True))
                )
            )
        ):
            raise _fail("unsupported_capability", "preflight", field="profile")
        return profile

    @staticmethod
    def _find_clip(project, clip_id):
        r.asset_id(clip_id)
        for track in project["tracks"]:
            for clip in track["clips"]:
                if clip["clip_id"] == clip_id and track["kind"] == "picture":
                    return clip
        raise _fail("not_found", "lookup", field="clip_id")

    def _selection(self, owner, selection, resources, profile):
        r.keys(selection, "project_id expected_project_revision clip_id source references")
        r.identity(selection["project_id"], "prj")
        r.number(selection["expected_project_revision"])
        project = self.service.projects.read(owner, selection["project_id"])
        if project["revision"] != selection["expected_project_revision"]:
            raise _fail("conflict", "preflight", field="project_revision")
        clip = self._find_clip(project, selection["clip_id"])
        source = selection["source"]
        r._source(source)
        if source["asset_id"] != clip["asset_id"] or not (
            clip["source_in_us"] <= source["source_in_us"] < source["source_out_us"] <= clip["source_out_us"]
        ):
            raise _fail("conflict", "preflight", field="source")
        r.array(selection["references"], 8)
        refs = selection["references"]
        seen = set()
        facts = []
        for index, ref in enumerate([source, *refs]):
            if index:
                r.keys(ref, "asset_id digest role")
                r.asset_id(ref["asset_id"])
                r.hash_id(ref["digest"])
                r.enum(ref["role"], "reference_image reference_video")
            if ref["asset_id"] in seen:
                r.invalid()
            seen.add(ref["asset_id"])
            asset = self.service.asset(owner, ref["asset_id"])
            if asset.kind not in {"video", "image"} or asset.state != "ready" or (
                asset.asset_id != ref["asset_id"] or "sha256:" + asset.content_sha256 != ref["digest"]
            ):
                raise _fail("conflict", "preflight", field="source")
            path = self.service.media.assets_root / asset.asset_id / "original"
            if asset.storage_path != path:
                raise _fail("conflict", "preflight", field="source")
            resources.enter_context(self.service.runtime.lease(path))
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise _fail("conflict", "preflight", field="source")
            length, checksum = self.service.media._hash_file(path)
            if length != asset.byte_length or "sha256:" + checksum != ref["digest"]:
                raise _fail("conflict", "preflight", field="source")
            metadata = asset.metadata
            if index == 0 and controlled_edit_profile(profile.as_dict()) and (
                source["source_in_us"] != 0
                or source["source_out_us"] != metadata.duration_us
                or metadata.format != "mp4" or metadata.video_codec != "h264"
                or metadata.video_streams != 1 or metadata.audio_streams != 0
                or metadata.duration_us > 10_000_000
            ):
                raise _fail("unsupported_capability", "preflight", field="source")
            if metadata.format not in MIMES:
                raise _fail("unsupported_media", "preflight")
            facts.append(SourceFact(
                asset.asset_id, ref["digest"], asset.kind, MIMES[metadata.format],
                length, metadata.width, metadata.height, metadata.duration_us,
                True, True,
            ))
        context = _context(ValidationContext(
            project["project_id"], project["revision"],
            ClipFact(clip["clip_id"], clip["asset_id"], clip["source_in_us"], clip["source_out_us"]),
            profile, tuple(facts),
        ))
        if facts[0].kind != "video" or clip["source_out_us"] > facts[0].duration_us:
            r.invalid()
        inputs = {"source_video": [(facts[0], source["source_out_us"] - source["source_in_us"])]}
        for ref, fact in zip(refs, facts[1:]):
            inputs.setdefault(ref["role"], []).append((fact, fact.duration_us))
        rules = {rule.role: rule for rule in profile.input_rules}
        if inputs.keys() - rules.keys():
            r.invalid()
        for role, rule in rules.items():
            items = inputs.get(role, [])
            if not rule.min_count <= len(items) <= rule.max_count:
                r.invalid()
            for fact, duration in items:
                if fact.kind not in rule.kinds or fact.mime_type not in rule.mime_types or (
                    fact.byte_length > rule.max_bytes_each or fact.width > rule.max_width
                    or fact.height > rule.max_height
                ):
                    r.invalid()
                if fact.kind == "video" and not rule.min_duration_us <= duration <= rule.max_duration_us:
                    r.invalid()
        return project, context

    @staticmethod
    def _value(snapshot, digest, kind):
        for item in snapshot["values"]:
            if item["digest"] == digest and item["content"]["kind"] == kind:
                return deepcopy(item["content"]["value"])
        raise _fail("conflict", "lookup", field="value")

    def _policies(self, profile, parameters, source_fact, duration, audio_policy=None):
        profile_value = r.make_value("profile", profile.as_dict())
        transport_raw = self.transport_policies.get(profile.profile_id)
        if transport_raw is None:
            raise _fail("unsupported_capability", "preflight", field="transport")
        transport = r.make_value("transport_policy", transport_raw)
        if transport_raw["profile_digest"] != profile_value["digest"] or not transport_matches(
            profile.as_dict(), transport_raw,
        ):
            raise _fail("conflict", "preflight", field="transport")
        output = None
        if profile.operation == "video_edit":
            raw = self.output_policies.get(profile.profile_id)
            if raw is None:
                raise _fail("unsupported_capability", "preflight", field="output")
            output = r.make_value("output_policy", raw)
            if raw["profile_digest"] != profile_value["digest"] or (
                raw["expected_duration_us"] != duration or raw["audio_policy"] != audio_policy
                or not output_matches(profile.as_dict(), raw)
                or raw["mime_type"] not in profile.output_rule.mime_types
                or raw["canvas_binding"]["mode"] != profile.output_rule.canvas_behavior
                or profile.output_rule.duration_behavior == "unknown"
                or profile.output_rule.audio_behavior == "unknown"
            ):
                raise _fail("conflict", "preflight", field="output")
            mode = raw["canvas_binding"]["mode"]
            if mode == "preserve" and raw["canvas"] != {
                "width": source_fact.width, "height": source_fact.height,
            }:
                raise _fail("conflict", "preflight", field="canvas")
            if mode == "parameterized":
                # Initial trusted fixture rule; vendor mappings need adapter evidence.
                names = raw["canvas_binding"]["parameter_keys"]
                if names != ["width", "height"] or any(
                    type(parameters.values.get(name)) is not int
                    or parameters.values[name] != raw["canvas"][name] for name in names
                ):
                    raise _fail("unsupported_capability", "preflight", field="canvas")
            behavior = profile.output_rule.audio_behavior
            if behavior == "silent" and raw["audio"] is not None or (
                behavior == "generates" and audio_policy != "use_generated"
                or behavior == "preserves_source" and audio_policy != "preserve_source"
            ):
                raise _fail("conflict", "preflight", field="audio")
        return profile_value, transport, output

    def _commit(self, snapshot, *, settlement_id=None):
        return self.store._commit_locked(
            snapshot["project_id"], snapshot["store_revision"], snapshot,
            settlement_id=settlement_id,
        )

    def _reviewed_context(self, owner, snapshot, instruction, selection, resources, edit_profile=None):
        if instruction["target_origin"] != "analysis_reviewed":
            return
        acceptance = instruction["accepted_analysis"]
        result = next(item for item in snapshot["results"]
                      if item["analysis_id"] == acceptance["analysis_id"])
        _, analysis = self._locate_plan(owner, result["plan"])
        if edit_profile is not None and controlled_edit_profile(edit_profile.as_dict()):
            analysis_profile = self._value(snapshot, analysis["binding"]["profile_digest"], "profile")
            if (analysis_profile["evidence"]["level"] != "live_scoped"
                or not controlled_profile(analysis_profile)
                or acceptance["plan_digest"] != r.digest(analysis)
                or acceptance["result_revision"] != result["result_revision"]):
                raise _fail("unsupported_capability", "preflight", field="analysis")
        for name in ("project_id", "expected_project_revision", "clip_id", "source", "references"):
            if not r._equal(analysis["binding"][name], selection[name]):
                raise _fail("conflict", "preflight", field="analysis")
        # The understanding profile may differ from the edit profile, but its
        # provenance must still match the trusted current understanding context.
        self._revalidate(owner, snapshot, analysis, resources, expiry=False, head=False)

    @_port
    def save_instruction(self, owner, project_id, expected_head_revision, fields):
        r.number(expected_head_revision, 0)
        r.keys(fields, "instruction_id clip_id preset_id user_instruction target_description changes preserve unresolved")
        with self._locked(owner):
            snapshot = self._snapshot(owner, project_id)
            project = self.service.projects.read(owner, project_id)
            clip = self._find_clip(project, fields["clip_id"])
            if self.service.asset(owner, clip["asset_id"]).kind != "video":
                raise _fail("unsupported_capability", "preflight", field="clip_id")
            if fields["instruction_id"] is None:
                if expected_head_revision != 0:
                    raise _fail("conflict", "publish", field="instruction_revision")
                identity, revision = _id("int"), 1
            else:
                current = self._instruction(snapshot, {
                    "instruction_id": fields["instruction_id"], "revision": expected_head_revision,
                })
                if current["clip_id"] != fields["clip_id"]:
                    raise _fail("conflict", "publish", field="clip_id")
                identity, revision = current["instruction_id"], current["revision"] + 1
            item = {
                **deepcopy(fields), "record_version": 1, "instruction_id": identity,
                "revision": revision, "project_id": project_id, "target_origin": "manual",
                "accepted_analysis": None, "created_at": _now(),
            }
            r.validate_record("instructions", item)
            snapshot["instructions"].append(item)
            self._commit(snapshot)
            return deepcopy(item)

    @staticmethod
    def plan_ref(plan):
        analysis = "analysis_id" in plan
        return {
            "operation": "analysis" if analysis else "edit",
            "plan_id": plan["analysis_id" if analysis else "edit_plan_id"],
            "revision": plan["revision"], "digest": r.digest(plan),
        }

    def _plan(self, owner, instruction_ref, profile_id, parameter_values, selection, operation, audio_policy=None):
        with self._locked(owner) as resources:
            profile = self._profile(profile_id, operation)
            project, context = self._selection(owner, selection, resources, profile)
            snapshot = self._snapshot(owner, project["project_id"])
            instruction = self._instruction(snapshot, instruction_ref)
            if instruction["clip_id"] != selection["clip_id"]:
                raise _fail("conflict", "preflight", field="clip_id")
            if operation == "video_edit":
                self._reviewed_context(owner, snapshot, instruction, selection, resources, profile)
            params = v.validate_parameters(profile, parameter_values)
            duration = selection["source"]["source_out_us"] - selection["source"]["source_in_us"]
            profile_value, transport, output = self._policies(
                profile, params, context.assets[0], duration, audio_policy,
            )
            detail_fields = ("preset_id", "user_instruction", "target_description",
                             "target_origin", "changes", "preserve", "unresolved")
            values = [profile_value, transport]
            intent_value = None
            if operation == "video_edit":
                raw = {
                    "contract_version": 1, "intent_id": instruction["instruction_id"],
                    "revision": instruction["revision"],
                    **deepcopy(selection), **{name: instruction[name] for name in detail_fields},
                    "profile_id": profile.profile_id, "capability_revision": profile.capability_revision,
                    "parameter_values": params.as_dict()["values"], "audio_policy": audio_policy,
                }
                intent = validate_intent(raw, profile, lambda *_: context)
                text = compile_review(intent, profile).final_instruction
                intent_value = r.make_value("intent", intent.as_dict())
                values.extend([intent_value, output])
            else:
                text = r.canonical({
                    "operation": "video_understand", **{
                        name: instruction[name] for name in detail_fields if name != "target_origin"
                    },
                }).decode("utf-8")
            compiled = r.make_value("compiled", text)
            values.append(compiled)
            binding = {
                **deepcopy(selection), "instruction": deepcopy(instruction_ref),
                "profile_digest": profile_value["digest"],
                "parameter_values": params.as_dict()["values"],
                "provider_omissions": list(params.provider_omissions),
                "compiled_digest": compiled["digest"],
                "disclosure_digest": r.digest(profile.disclosure.as_dict()),
                "output_policy_digest": output["digest"] if output else None,
                "transport_policy_digest": transport["digest"],
            }
            now = _now()
            analysis = operation == "video_understand"
            plan = {
                "record_version": 1, "analysis_id" if analysis else "edit_plan_id": _id("ana" if analysis else "edit"),
                "revision": 1, "binding": binding, "created_at": now, "expires_at": _expires(now, 15),
            }
            if intent_value:
                plan["intent_digest"] = intent_value["digest"]
            known = {item["digest"] for item in snapshot["values"]}
            for value in values:
                if value["digest"] not in known:
                    snapshot["values"].append(value)
                    known.add(value["digest"])
            snapshot["analyses" if analysis else "edit_plans"].append(plan)
            self._commit(snapshot)
            return deepcopy(plan)

    @_port
    def plan_analysis(self, owner, instruction_ref, profile_id, parameter_values, selection):
        return self._plan(owner, instruction_ref, profile_id, parameter_values, selection, "video_understand")

    @_port
    def plan_edit(self, owner, instruction_ref, profile_id, parameter_values, selection, audio_policy):
        return self._plan(owner, instruction_ref, profile_id, parameter_values, selection, "video_edit", audio_policy)

    def _locate_plan(self, owner, ref):
        r._plan_ref(ref)
        analysis = ref["operation"] == "analysis"
        snapshot, plan = self._locate(owner, "analyses" if analysis else "edit_plans",
                                      "analysis_id" if analysis else "edit_plan_id", ref["plan_id"])
        if not r._equal(self.plan_ref(plan), ref):
            raise _fail("conflict", "preflight", field="plan")
        return snapshot, plan

    def _revalidate(self, owner, snapshot, plan, resources, *, expiry=True, head=True):
        if expiry and schema.timestamp(_now()) >= schema.timestamp(plan["expires_at"]):
            raise _fail("conflict", "preflight", field="expires_at")
        binding = plan["binding"]
        ins = self._instruction(snapshot, binding["instruction"], head=head)
        old_profile = self._value(snapshot, binding["profile_digest"], "profile")
        profile = self._profile(old_profile["profile_id"], old_profile["operation"])
        if not r._equal(profile.as_dict(), old_profile):
            raise _fail("conflict", "preflight", field="profile")
        selection = {name: binding[name] for name in (
            "project_id", "expected_project_revision", "clip_id", "source", "references",
        )}
        _, context = self._selection(owner, selection, resources, profile)
        params = v.validate_parameters(profile, binding["parameter_values"])
        audio_policy = None
        if "intent_digest" in plan:
            self._reviewed_context(owner, snapshot, ins, selection, resources, profile)
            raw = self._value(snapshot, plan["intent_digest"], "intent")
            validate_intent(raw, profile, lambda *_: context)
            audio_policy = raw["audio_policy"]
        profile_value, transport, output = self._policies(
            profile, params, context.assets[0],
            binding["source"]["source_out_us"] - binding["source"]["source_in_us"], audio_policy,
        )
        if profile_value["digest"] != binding["profile_digest"] or (
            transport["digest"] != binding["transport_policy_digest"]
            or (output["digest"] if output else None) != binding["output_policy_digest"]
        ):
            raise _fail("conflict", "preflight", field="policy")
        return ins

    @_port
    def grant_consent(self, owner, plan_ref, authorized_actions):
        with self._locked(owner) as resources:
            snapshot, plan = self._locate_plan(owner, plan_ref)
            self._revalidate(owner, snapshot, plan, resources)
            transport = self._value(snapshot, plan["binding"]["transport_policy_digest"], "transport_policy")
            expected = ["submit"] if transport["media_delivery"] == "none" else ["upload", "submit"]
            if type(authorized_actions) is not list or authorized_actions != expected:
                r.invalid()
            now = _now()
            consent = {
                "record_version": 1, "consent_id": _id("con"), "plan": deepcopy(plan_ref),
                "authorized_actions": expected, "created_at": now,
                "expires_at": min(_expires(now, 5), plan["expires_at"], key=schema.timestamp),
            }
            snapshot["consents"].append(consent)
            self._commit(snapshot)
            return deepcopy(consent)

    def _material_bytes(self, directory):
        """Measure retained entries without following links or trusting manifests."""
        media = self.service.media
        pending = [(directory, 0)]
        total = 0
        entries = 0
        while pending:
            path, depth = pending.pop()
            media._assert_confined(path, media.root)
            try:
                before = path.lstat()
            except FileNotFoundError:
                if path == directory:
                    return 0
                raise _fail("internal", "admission") from None
            entries += 1
            if entries > 4096 or depth > 32:
                raise _fail("internal", "admission")
            if stat.S_ISDIR(before.st_mode):
                children = []
                for child in path.iterdir():
                    children.append((child, depth + 1))
                    if len(children) + len(pending) + entries > 4096:
                        raise _fail("internal", "admission")
                pending.extend(children)
            elif path != directory and stat.S_ISREG(before.st_mode) and before.st_nlink == 1:
                total += before.st_size
            else:
                raise _fail("internal", "admission")
            media._assert_confined(path, media.root)
            after = path.lstat()
            if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
            ):
                raise _fail("internal", "admission")
        return total

    def _media_capacity(self, project_id):
        totals = {}
        allocations = []
        claimed_assets = set()
        claimed_stages = set()
        media = self.service.media
        root = self.store.root
        media._assert_confined(root, media.root)
        if root.exists():
            for directory in root.iterdir():
                media._assert_confined(directory, root)
                if not directory.is_dir():
                    raise _fail("internal", "admission")
                r.identity(directory.name, "prj")
                snapshot = self.store._read(directory / "state.json", missing=True)
                totals[directory.name] = 0
                for item in snapshot["materializations"]:
                    if item["asset_id"] in claimed_assets or item["task_id"] in claimed_stages:
                        raise _fail("internal", "admission")
                    claimed_assets.add(item["asset_id"])
                    claimed_stages.add(item["task_id"])
                    allocations.append((directory.name, item))
        # AI-looking paths without a validated allocation have unknown ownership.
        # Legacy candidate staging is retained too, never silently ignored.
        for parent, claimed, prefixes in (
            (media.assets_root, claimed_assets, ("ai_",)),
            (media.staging_root, claimed_stages, ("task_", "ai_candidate_")),
        ):
            media._assert_confined(parent, media.root)
            if parent.exists():
                for path in parent.iterdir():
                    if path.name.startswith(prefixes) and path.name not in claimed:
                        raise _fail("internal", "admission")
                    if parent == media.assets_root and path.name not in claimed:
                        media._assert_confined(path, parent)
                        if path.is_dir() and any(
                            child.name.startswith((".frames-", ".audio-", ".audio-frames-"))
                            for child in path.iterdir()
                        ):
                            # Source-audio comparison can leave decoder scratch
                            # beside an imported asset after a process crash.
                            raise _fail("internal", "admission")
        for owner_project, item in allocations:
            paths = (media.staging_root / item["task_id"], media.assets_root / item["asset_id"])
            physical = sum(self._material_bytes(path) for path in paths)
            if item["state"] == "released" and any(path.exists() for path in paths):
                raise _fail("internal", "admission")
            recorded = item["reserved_bytes"] or (
                (item["byte_length"] or 0) + 16384 if item["state"] == "published" else 0
            )
            totals[owner_project] += max(recorded, physical)
        if totals.get(project_id, 0) + r.MEDIA_RESERVATION > 2 * 1024**3 or (
            sum(totals.values()) + r.MEDIA_RESERVATION > 8 * 1024**3
        ):
            raise _fail("disk_space", "admission")
        if shutil.disk_usage(self.service.media.root).free < sum(totals.values()) + r.MEDIA_RESERVATION:
            raise _fail("disk_space", "admission")

    @_port
    def submit(self, owner, consent_id, *, _return_created=False):
        r.identity(consent_id, "con")
        with self._locked(owner) as resources:
            snapshot, consent = self._locate(owner, "consents", "consent_id", consent_id)
            previous = next((item for item in snapshot["submits"] if item["consent_id"] == consent_id), None)
            if previous:
                result = deepcopy(next(item for item in snapshot["tasks"] if item["task_id"] == previous["task_id"]))
                return (result, False) if _return_created else result
            if consent["plan"]["operation"] == "analysis" and any(
                item["plan"]["plan_id"] == consent["plan"]["plan_id"]
                for item in snapshot["submits"]
            ):
                raise _fail("conflict", "submit", field="analysis")
            if schema.timestamp(_now()) >= schema.timestamp(consent["expires_at"]):
                raise _fail("conflict", "submit", field="expires_at")
            if any(item["state"] not in r.TERMINAL for item in snapshot["tasks"]):
                raise _fail("conflict", "submit", field="task")
            _, plan = self._locate_plan(owner, consent["plan"])
            self._revalidate(owner, snapshot, plan, resources)
            if consent["plan"]["operation"] == "edit":
                profile = self._value(snapshot, plan["binding"]["profile_digest"], "profile")
                if profile["evidence"]["level"] != "fixture" and not (
                    controlled_edit_profile(profile)
                    and self.controlled_edit_root == self.service.media.root.resolve(strict=True)
                ):
                    raise _fail("unsupported_capability", "submit", field="profile")
            if consent["plan"]["operation"] == "edit":
                self._media_capacity(snapshot["project_id"])
            now = _now()
            sub = {"record_version": 1, "submit_id": _id("sub"), "task_id": _id("task"),
                   "consent_id": consent_id, "plan": deepcopy(consent["plan"]),
                   "idempotency_key": _id("idem"), "created_at": now}
            task = {
                "record_version": 1, "task_id": sub["task_id"], "revision": 1,
                "submit_id": sub["submit_id"], "state": "queued", "upload_boundary": "none",
                "post_boundary": "not_reached", "result_ref": None, "cancel_requested": False,
                "reason_code": None, "created_at": now, "updated_at": now,
            }
            snapshot["submits"].append(sub)
            snapshot["tasks"].append(task)
            snapshot["metadata_reservations"].append({
                "operation_id": task["task_id"], "reserved_bytes": r.TASK_RESERVATION, "reserved_records": 16,
            })
            if consent["plan"]["operation"] == "edit":
                snapshot["materializations"].append({
                    "record_version": 1, "task_id": task["task_id"], "revision": 1,
                    "candidate_id": _id("cand"), "asset_id": "ai_" + uuid.uuid4().hex,
                    "state": "reserved", "reserved_bytes": r.MEDIA_RESERVATION,
                    "stage_identity": None, "original_identity": None, "manifest_identity": None,
                    "digest": None, "byte_length": None, "created_at": now, "updated_at": now,
                })
            self._commit(snapshot)
            result = deepcopy(task)
            return (result, True) if _return_created else result

    @_port
    def get_task(self, owner, task_id):
        r.identity(task_id, "task")
        with self.service.runtime.lock:
            self.service._ready(owner)
            _, task = self._locate(owner, "tasks", "task_id", task_id)
            return deepcopy(task)

    def _settle(self, snapshot, task_id):
        """Spend only this task's measured growth, including the final revision."""
        previous = self.store._read(self.store._path(snapshot["project_id"]))
        task = next(item for item in snapshot["tasks"] if item["task_id"] == task_id)
        if task["state"] in r.TERMINAL:
            snapshot["metadata_reservations"] = [
                item for item in snapshot["metadata_reservations"]
                if item["operation_id"] != task_id
            ]
        else:
            before = next(item for item in previous["metadata_reservations"]
                          if item["operation_id"] == task_id)
            after = next(item for item in snapshot["metadata_reservations"]
                         if item["operation_id"] == task_id)
            slots = max(0, sum(len(snapshot[name]) - len(previous[name]) for name in r.COLLECTIONS))
            old_size = len(r.canonical(previous))
            after["reserved_records"] = before["reserved_records"] - slots
            # Reservation integer width itself affects the canonical byte delta.
            for _ in range(8):
                size = len(r.canonical({**snapshot, "store_revision": previous["store_revision"] + 1}))
                remaining = before["reserved_bytes"] - max(0, size - old_size)
                if after["reserved_bytes"] == remaining:
                    break
                after["reserved_bytes"] = remaining
            else:
                raise _fail("internal", "publish")
            if after["reserved_bytes"] <= 0 or after["reserved_records"] <= 0:
                raise _fail("disk_space", "publish")
        return self._commit(snapshot, settlement_id=task_id)

    @staticmethod
    def _change_task(task, **changes):
        task.update(changes)
        task["revision"] += 1
        task["updated_at"] = max((_now(), task["updated_at"]), key=schema.timestamp)

    @staticmethod
    def _uncertain_state(task, *, cancelled=False):
        if task["post_boundary"] != "not_reached":
            return "submission_unknown"
        if task["upload_boundary"] == "possible":
            return "upload_unknown"
        return "cancelled" if cancelled else "interrupted"

    def _finish_task(self, snapshot, task, state, *, reason_code=None, **changes):
        never_dispatched = (
            task["state"] == "queued" and task["upload_boundary"] == "none"
            and task["post_boundary"] == "not_reached"
        )
        self._change_task(task, state=state, reason_code=reason_code, **changes)
        for material in snapshot["materializations"]:
            if material["task_id"] == task["task_id"] and material["state"] in {"reserved", "staging"}:
                releasable = never_dispatched and material["state"] == "reserved" and all(
                    material[name] is None for name in (
                        "stage_identity", "original_identity", "manifest_identity",
                        "digest", "byte_length",
                    )
                )
                if releasable:
                    try:
                        for root, name in (
                            (self.service.media.assets_root, material["asset_id"]),
                            (self.service.media.staging_root, task["task_id"]),
                        ):
                            target = root / name
                            self.service.media._assert_confined(target, root)
                            try:
                                target.lstat()
                            except FileNotFoundError:
                                pass
                            else:
                                releasable = False
                    except (OSError, MediaIngestError):
                        releasable = False
                # Only a queued task proves no local stage was issued. Once
                # dispatch starts, unknown or uncleared bytes retain capacity.
                material.update(state="released" if releasable else "quarantined",
                                reserved_bytes=0 if releasable else material["reserved_bytes"],
                                revision=material["revision"] + 1,
                                updated_at=task["updated_at"])
        self._settle(snapshot, task["task_id"])
        return deepcopy(task)

    @_port
    def cancel(self, owner, task_id):
        r.identity(task_id, "task")
        with self._locked(owner):
            snapshot, task = self._locate(owner, "tasks", "task_id", task_id)
            if task["state"] in r.TERMINAL:
                return deepcopy(task)
            if task["cancel_requested"]:
                active = self.service._ai_active.get(task_id)
                if active is not None:
                    active.set()
                return deepcopy(task)
            # A live dispatch permit may already be outside the lock. Its
            # receipt, if any, determines whether upload is known to have ended.
            if task_id in self.service._ai_active and task["state"] != "queued":
                self._change_task(task, cancel_requested=True)
                self._settle(snapshot, task_id)
                self.service._ai_active[task_id].set()
                return deepcopy(task)
            return self._finish_task(
                snapshot, task, self._uncertain_state(task, cancelled=True),
                cancel_requested=True,
            )

    def _recover_locked(self):
        root = self.store.root
        self.service.media._assert_confined(root, self.service.media.root)
        if not root.exists():
            return
        directories = list(root.iterdir())
        if len(directories) > r.MAX_PROJECTS:
            raise _fail("internal", "recovery")
        for directory in sorted(directories):
            self.service.media._assert_confined(directory, root)
            r.identity(directory.name, "prj")
            if not directory.is_dir():
                raise _fail("internal", "recovery")
            # Startup cannot call public project.read -> _ready recursively.
            self.service.projects._read(self.service.projects._path(directory.name))
            snapshot = self.store._read(directory / "state.json", missing=True)
            for task in snapshot["tasks"]:
                if task["state"] not in r.TERMINAL and task["task_id"] not in self.service._ai_active:
                    self._finish_task(snapshot, task, self._uncertain_state(task),
                                      reason_code="internal")

    @_port
    def recover(self, owner):
        with self._locked(owner):
            self._recover_locked()
            self.service.ai_candidates._recover_locked()

    @_port
    def accept_analysis(self, owner, analysis_id, expected_instruction_revision):
        r.identity(analysis_id, "ana")
        r.number(expected_instruction_revision)
        with self._locked(owner) as resources:
            snapshot, result = self._locate(owner, "results", "analysis_id", analysis_id)
            for ins in snapshot["instructions"]:
                accepted = ins["accepted_analysis"]
                if accepted and accepted["analysis_id"] == analysis_id:
                    if accepted["input_instruction_revision"] != expected_instruction_revision:
                        raise _fail("conflict", "preflight", field="instruction_revision")
                    return deepcopy(ins)
            _, plan = self._locate_plan(owner, result["plan"])
            ins = self._revalidate(owner, snapshot, plan, resources, expiry=False)
            if ins["revision"] != expected_instruction_revision or (
                schema.timestamp(_now()) >= schema.timestamp(result["expires_at"])
                or result["ambiguity"] not in {"none", "low"} or result["unresolved"]
            ):
                raise _fail("conflict", "preflight", field="analysis")
            now = _now()
            reviewed = {
                **deepcopy(ins), **{name: result[name] for name in (
                    "target_description", "changes", "preserve", "unresolved",
                )}, "revision": ins["revision"] + 1, "target_origin": "analysis_reviewed",
                "created_at": now, "accepted_analysis": {
                    "analysis_id": analysis_id, "result_revision": result["result_revision"],
                    "plan_digest": r.digest(plan), "input_instruction_revision": ins["revision"],
                    "output_instruction_revision": ins["revision"] + 1, "accepted_at": now,
                },
            }
            snapshot["instructions"].append(reviewed)
            self._commit(snapshot)
            return deepcopy(reviewed)
