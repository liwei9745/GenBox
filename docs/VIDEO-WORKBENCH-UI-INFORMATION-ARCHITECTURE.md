# AI Video Workbench Information Architecture

Date: 2026-09-23. Status: local UI alignment implemented; live model behavior
remains separately gated.

## Product Hierarchy

The workbench is an AI-first editor for media enthusiasts, not a manual NLE
with an AI button attached. The default hierarchy is therefore:

1. **Core:** source clip, edit preset/instruction, target description,
   change/preserve review, capability preflight and explicit confirmation.
2. **Result:** durable task state, original/private-candidate comparison,
   explicit accept or discard.
3. **Common support:** media import/library, preview and canvas information.
4. **Advanced support:** manual source-range/timeline preparation, project
   references, local export and task diagnostics.

This is an information-architecture change only. It reuses the existing asset,
project, interval, analysis, consent, task, candidate and acceptance APIs. It
does not add a model, DTO, storage path, Provider registration or live-call
permission.

## External Product References

Official product documentation was checked on 2026-09-23:

- Google Flow documents SceneBuilder as an extension of generation where users
  arrange clips, trim them and extend a scene. GenBox follows the same boundary:
  generation/edit intent stays primary; manual assembly is a later supporting
  surface.
  `https://support.google.com/flow/answer/16353334`
- Adobe Firefly's video editor places text-prompt generation in the editor and
  adds generated clips to the timeline. GenBox keeps the prompt/review path in
  the main surface while retaining the timeline as an advanced refinement tool.
  `https://helpx.adobe.com/sg/firefly/web/work-with-audio-and-video/work-with-video/generate-videos-using-text-prompts.html`
- Runway Edit Studio starts from an uploaded video, previews the edit and
  generates a transformation. GenBox keeps source selection adjacent to the
  prompt and preserves the existing structured target/change/preserve review
  instead of hiding the edit intent in a generic chat history.
  `https://help.runwayml.com/hc/en-us/articles/51683104370451-Creating-with-Edit-Studio`

The references inform hierarchy and interaction only. They are not evidence of
GenBox model compatibility or permission to copy provider behavior.

## Implemented UI Decisions

- The main surface now exposes four stable stages: select clip, describe edit,
  preflight/confirm, compare result.
- The desktop surface now exposes five presentation-only workspace presets:
  A1 Edit (default), A2 Inspect, D1 Storyboard, D2 Compare and E1 Progressive.
  They share the same project, prompt, consent, task and candidate state; a
  switch changes layout/visibility and sends no backend request.
- Desktop Splitters resize the AI panel and main stage with pointer, keyboard
  and reset behavior. Bounded dimensions and the selected workspace are local
  non-sensitive UI preferences. Medium/narrow layouts remove the Splitters
  before the preview falls below its existing usable-width boundary.
- Import, media-library selection and preview access are available beside the
  source stage, so the user does not need to discover a separate manual panel
  before writing a prompt.
- Media/preview remains a common expandable band. Manual refinement and local
  task diagnostics are lower-priority expandable bands.
- Manual refinement opens automatically after clips exist; local tasks open
  automatically when a job exists. Users can still collapse either band.
- Existing control IDs, API calls, project safety, provenance, stale-consent
  invalidation and candidate boundaries remain unchanged.

## Remaining UI Work

- WSP-1 shell behavior and responsive layout are locally accepted. The next UI
  package should exercise populated offline fixtures to refine the A1 common
  path first and the D2 private-candidate review second; it should not create a
  second workflow or storage path.
- Real understanding/edit profiles remain unavailable by default.
- Live candidate quality, latency, billing and provider-specific controls need
  separately authorized evidence before their production states can be designed
  as successful online workflows.
- Future visual refinement should be based on actual user acceptance at desktop
  and narrow widths, without promoting timeline controls back into the primary
  path or hiding safety disclosures.

The implementation sequence and workspace responsibilities are recorded in
`VIDEO-WORKBENCH-WORKSPACE-STRATEGY.md`.
