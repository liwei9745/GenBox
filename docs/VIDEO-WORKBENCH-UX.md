# Video Workbench Interaction Specification

Date: 2026-09-19. Revision: 0.3.
Status: **WB-1 asset/project UI locally accepted; WB-2 UI integration pending.
AI-first target flow below is a proposed refinement, not implemented UI.**
Scope: [PRD](VIDEO-WORKBENCH-PRD.md). Provider behavior:
[extension contract](VIDEO-WORKBENCH-PROVIDERS.md).

## Navigation And Layout

The independent entry uses `#/workbench`; retain existing image/video generation
routes unchanged. Working title: **AI 视频导演工作台**; compact navigation:
**AI 视频导演**, with the full accessible name/tooltip.

Target desktop composition: project toolbar at top, source/reference assets
on the left, unframed source/candidate preview in the center, editing intent
and target-description review on the right. Presets/free instruction lead the
AI journey. Auxiliary interval/timeline controls sit below and may collapse;
users need not assemble a multi-track project before describing an edit.
Toolbar owns project name/save state and available actions. Do not expose
planned analysis, undo/redo or export as functioning controls before delivery.
The current WB-1 shell contains asset/project preparation only.

Asset browser has two explicit actions: import external files and choose from
GenBox library. Search/type filters operate on paginated metadata. Load thumbnails
on demand; do not fetch all media as Base64 on page open.

Timeline owns playhead, bounded zoom, picture track and audio track. Stable track
heights and minimum panel sizes prevent dynamic labels from shifting controls.
Panels use separators rather than decorative nested cards.

## Primary Interactions

| State / action | Expected behavior |
| --- | --- |
| Empty project | Import and library actions available without selecting an AI model |
| File drop | Show per-file validation/progress; reject unsupported files individually |
| Import to remote GenBox | Disclose transfer to configured GenBox host, separately from AI upload |
| Add media | Explicit add or drag to timeline; still-image duration is visible/editable |
| Trim/split/reorder | Preview affected interval; one reversible editing command |
| Select AI edit | Require a video clip/interval, then show compatible models and presets |
| Analyze selected source | Separate analysis model/input/cost/retention confirmation; no background upload |
| Review target description | Show original instruction, inferred target and uncertainty; user edits/approves before edit preflight |
| Decline analysis | Accept user-authored target description without claiming scene understanding |
| Switch model | Preserve draft intent, invalidate preflight, revalidate roles/settings |
| Submit | Show cloud/charge disclosure; disable duplicate submit while intent is pending |
| Candidate ready | Side-by-side or toggle comparison, linked seeking, accept/discard |
| Duration mismatch | Keep candidate; explain incompatibility, never stretch automatically |
| Save conflict | Keep local unsaved draft and offer reload/save-as; never silent overwrite |
| Missing asset | Mark affected clip and offer explicit relink; do not guess a substitute |
| Export | Snapshot revision, show queued/running/finalizing state and output destination |

Linked comparison maps both players to the selected interval and stops at the
shorter valid boundary. It must not imply equal durations when they differ.
Default comparison is muted; original/candidate audio selection is explicit.
Acceptance shows the original-audio preservation policy.

## Model And Preset Selection

Searchable model list grouped by provider. Operation and asset compatibility
filters come from the server's capabilities, not names containing "video".
Settings may explain unavailable models; ordinary selection contains only
eligible or explicitly opted-in experimental profiles.

Six preset families appear as compact selectable tools, not claims of guaranteed
output. The selected preset reveals target, changes, preservation intent and
editable final instruction. Advanced options appear only when the adapter
declares them. No hidden prompt changes or invented percentages.

Reference images occupy a distinct optional slot only for verified combinations;
the source-video slot must never be confused with a reference-video slot.

## State And Feedback

Display local save state independently from render/edit job state.
Use stage and elapsed time when actual progress is unavailable. A result is ready
only after local validation and publication, not after submission was accepted.

Keep a compact job/log area above the editing controls, not over preview content
or below an inaccessible overflow boundary. Show sanitized errors with next
actions. Completion/failure notifications use bottom-right positioning with
limited stacking; persistent failures also remain in the relevant job panel.

Cancel messaging distinguishes local processing stopped, upstream cancellation
confirmed, and local waiting stopped while upstream outcome remains unknown.
Refresh reattaches to a job; it never triggers another submission.

## Responsive And Accessible Behavior

Validate at 1440x900, 1114x994 (the user's observed layout), 1024x768 and 390x844.
At narrow widths, collapse side panels into accessible drawers and use bounded
timeline scrolling; keep preview, save status and primary actions reachable.
MVP mobile support means functional access, not full desktop editing parity.

Use existing project tokens and icon conventions. Icon tools need accessible
names, tooltips and keyboard focus. Support keyboard add/reorder/trim through
controls as an alternative to dragging. Dialogs return focus, Escape closes only
the current dismissible layer, and error status is announced appropriately.
Respect reduced motion; text must not overlap or rely on color alone.

WB-0 produces a reviewed low-fidelity flow before detailed visual implementation.
Screenshots use synthetic fixtures only, never exposed keys or private media.
Do not add a separate frontend framework merely to copy a component-library demo.

## WB-0 Interaction Freeze

The preview-first shell, four acceptance viewports, state matrix, consent
boundary and accessibility/performance targets in this document are the
required WB-1 interaction baseline. Detailed visual styling, provider-specific
controls and desktop/mobile parity beyond the stated path remain implementation
work and must not expand the first-release scope silently.

WB-1 starts with the local path only: empty project -> external/library asset
selection -> validation -> project asset references -> atomic save -> refresh/restart
restore. Online provider selection, presets and candidate acceptance remain
disabled or explanatory until WB-3 qualifies a provider profile.

The AI-first refinement does not waive the frozen responsive/accessibility
targets or introduce a new UI framework. Each phase must attach the
[Omni alignment checklist](VIDEO-WORKBENCH-OMNI-ALIGNMENT.md#9-每阶段强制对齐检查),
separating target interactions from implemented and live-qualified behavior.
