"""Isolated UA-2 disclosure/review test; all model outputs are hand-authored."""

from pathlib import Path
import socket
from types import MappingProxyType

import pytest
from playwright.sync_api import expect

from video_workbench.ai import records as r, understanding as u, validation as v
from video_workbench.ai.lifecycle import AIWorkflow
from video_workbench.ai.runner import AIRunner
from video_workbench.assets import WORKSPACE_OWNER
from test_video_workbench_ai_browser import prepared, fill_intent
from test_video_workbench_ai_lifecycle import UNDERSTAND_ID
from test_video_workbench_ai_records import profile_value, transport_policy
from test_video_workbench_ai_understanding_rest import synthetic_envelope
from test_video_workbench_browser import wb, api, login


@pytest.mark.parametrize("width", [1440, 390])
def test_controlled_disclosure_does_not_authorize_browser_dispatch(wb, monkeypatch, width):
    page, service, url, errors = wb
    connect = socket.socket.connect

    def local_only(sock, address):
        if not isinstance(address, tuple) or address[0] not in {"127.0.0.1", "::1"}:
            raise AssertionError("UA-2 browser test forbids external network")
        return connect(sock, address)

    monkeypatch.setattr(socket.socket, "connect", local_only)
    page.set_viewport_size({"width": width, "height": 900})
    project_id, clip = prepared(wb, full=True)
    expect(page.locator("#wbAIAvailability")).to_have_text("AI 理解/编辑不可用")
    before = api(page, url, "/projects/" + project_id)
    monkeypatch.setattr(v, "EVIDENCE_REFS", MappingProxyType({u.PROTOCOL_REF: "documented"}))
    profile = profile_value("video_understand")
    profile.update(profile_id=UNDERSTAND_ID, adapter_id=u.ADAPTER, model_id=u.MODEL,
                   endpoint_revision=u.REVISION, capability_revision=u.REVISION)
    profile["evidence"].update(
        level="documented", source_refs=[u.PROTOCOL_REF],
        verified_scope="SYNTHETIC UA-2 isolated UI test, not remote evidence.",
    )
    profile["disclosure"]["pricing_summary"] = "SYNTHETIC UA-2 offline test; no request or fee."
    profile["input_rules"][0].update(max_duration_us=10_000_000, max_bytes_each=u.MAX_SOURCE)
    flow = AIWorkflow(
        service, profiles={UNDERSTAND_ID: profile},
        transport_policies={UNDERSTAND_ID: transport_policy(
            r.make_value("profile", profile)["digest"],
            media_delivery="inline_post", evidence_level="documented",
        )}, controlled_analysis_root=service.media.root,
    )
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator("#wbAIAvailability")).to_contain_text("真实调用仍需单独授权")
    page.locator("#wbAIClip").select_option(clip["clip_id"])
    fill_intent(page)
    page.locator("#wbAISave").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
    page.locator("#wbAIProfile").select_option(UNDERSTAND_ID)
    expect(page.locator("#wbAIPreflight")).to_be_disabled()
    # Test-only server control. There is no permission endpoint or default client.
    instruction = flow.store.read(WORKSPACE_OWNER, project_id)["instructions"][-1]
    asset = service.asset(WORKSPACE_OWNER, clip["asset_id"])
    plan = flow.plan_analysis(
        WORKSPACE_OWNER, {k: instruction[k] for k in ("instruction_id", "revision")},
        UNDERSTAND_ID, {}, {
            "project_id": project_id, "expected_project_revision": before["revision"],
            "clip_id": clip["clip_id"], "references": [],
            "source": {"asset_id": asset.asset_id, "digest": "sha256:" + asset.content_sha256,
                       "source_in_us": 0, "source_out_us": asset.metadata.duration_us},
        },
    )
    consent = flow.grant_consent(WORKSPACE_OWNER, flow.plan_ref(plan), ["upload", "submit"])
    task = flow.submit(WORKSPACE_OWNER, consent["consent_id"])
    authority = u.AnalysisAuthority(flow, WORKSPACE_OWNER)
    permit = authority.issue(task["task_id"])
    response = synthetic_envelope()
    local = u.ControlledUnderstanding(
        authority, permit, client_factory=lambda: lambda _: (200, r.canonical(response)),
    )
    assert AIRunner(flow, local.callbacks()).run(WORKSPACE_OWNER, task["task_id"])["state"] == "completed"
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator("#wbAITasks")).to_contain_text("已完成", timeout=15000)
    page.get_by_role("button", name="审阅分析建议", exact=True).click()
    expect(page.locator("#wbAIReview")).to_contain_text("受控分析结果，须人工核对")
    expect(page.locator("#wbAIAcceptAnalysis")).to_have_text("明确接受此分析目标")
    # Explicitly label screenshots so simulated controlled admission is not live evidence.
    page.evaluate("""() => {
      const banner = document.createElement('p');
      banner.textContent = 'UA-2 SYNTHETIC OFFLINE TEST: no model request';
      document.querySelector('#wbAIReview').prepend(banner);
    }""")
    evidence = Path(__file__).resolve().parents[1] / "artifacts" / "ua2-offline"
    evidence.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(evidence / f"ua2-review-{width}.png"), full_page=True)
    page.locator("#wbAIAcceptAnalysis").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("已审阅分析结果")
    assert api(page, url, "/projects/" + project_id) == before
    assert local.submit_count == 1
    page.locator("#wbAITarget").fill("Human correction after synthetic admission.")
    page.locator("#wbAISave").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator("#wbAITarget")).to_have_value("Human correction after synthetic admission.")
    assert local.submit_count == 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors
