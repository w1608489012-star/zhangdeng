# SB-010B-AIC02 — Local workflow handoff

## Scope

This change extends the existing AI-CORE-01 local planning panel with a versioned `ac_plan.v2` protocol and a single controlled handoff to a workflow the user has already selected. It does not create, edit, enable, authorize, or execute arbitrary workflows. SQLite remains at schema v12; no runtime dependency was added.

## `ac_plan.v2`

The response must be one UTF-8 JSON object no larger than 16 KiB, with exactly these top-level fields:

```json
{
  "version": "ac_plan.v2",
  "goal_summary": "先读取本地状态，再请求复核现有流程",
  "steps": [
    {"id": "s1", "tool": "device.health.read", "reason": "读取现有本地状态"},
    {"id": "s2", "tool": "workflow.selected.handoff", "reason": "请求用户复核已选流程"}
  ],
  "limitations": "工作流仍需在原界面单独确认"
}
```

Rules:

- One to five steps; IDs are unique, bounded ASCII tokens.
- The only tools are `device.health.read`, `diagnostics.safe_summary.read`, and `workflow.selected.handoff`.
- Each step has exactly `id`, `tool`, and `reason`; duplicate JSON keys and extra fields are rejected.
- The handoff may appear at most once and only as the last step. It has no model-controlled arguments.
- Workflow IDs, names, application IDs, paths, URLs, executable names, commands, and scripts are rejected or never accepted as action fields.
- When no currently authorized workflow is selected, a handoff plan is rejected while read-only plans remain available.
- `ac_plan.v1` and its original parser remain unchanged for existing AIC01 callers.

## Selection and authorization boundary

The UI obtains the local workflow list from the existing `WorkflowService` and public skill metadata from the existing `SkillRegistry`. The local capability view exposes fixed built-in skill IDs, names, versions, safe purposes, and enabled state; it does not expose permission grants, file paths, or credentials.

The selected workflow ID, name, version, definition fingerprint, workflow authorization state, and latest config event ID remain in volatile application memory. The model request contains only the fixed tool vocabulary and the user's goal; workflow names, IDs, definitions, targets, paths, and permission details are not appended automatically. If the user types any such details into the goal, they remain part of the explicitly previewed goal text.

The handoff process is:

1. The user selects an existing enabled, authorized workflow. Its current version and authorization fingerprint are bound to the request and plan.
2. The user previews the exact local model request and separately confirms sending it to the existing loopback-only LocalAI service.
3. The model returns a structured plan. Strict parsing rejects actions or fields outside the fixed protocol.
4. The user approves that AI plan once. Read-only steps may execute. A workflow step produces only `awaiting_handoff`; it does not call `WorkflowService`.
5. The application rechecks the selected workflow and its workspace targets, then opens the existing Workflow Center. That center shows the workflow definition and version and requests a separate user confirmation.
6. Only the existing `WorkflowService.start_run(trigger="manual", user_confirmed=True, expected_version=...)` path creates a run. The existing `WorkflowRunner` executes it and the existing approval UI handles any workspace-launch checkpoint and underlying target permissions.

Disabling a workflow or skill, changing the definition, changing a workspace target, or changing a target grant invalidates the old selection. The binding includes the latest workflow config event, skill update/audit state, and a hash of workspace target/grant identities and audit IDs (real paths are not retained in the fingerprint). Disabling and then re-enabling does not revive an old AI approval, even when both transitions share one-second timestamps. Filesystem and platform checks are repeated before the handoff; unknown or unsupported state prevents run creation.

An AI approval never counts as approval of a workflow checkpoint. If a run is queued, waiting for an existing workflow approval, completed, failed, cancelled, or needs review, the UI reports the state from the actual run tables. Queued or started is not reported as completed. Unknown external outcomes are not retried by this layer.

## Demonstration

Use the existing `workspace_review_example` built-in workflow with a test-only authorized target:

1. Create and enable the existing review workflow in Workflow Center.
2. Open AI task planning, choose that local workflow, enter a goal, and inspect the full request preview. Confirm the prompt contains neither the workflow name nor ID nor target path.
3. Request a plan containing `device.health.read` followed by `workflow.selected.handoff`; review the untrusted suggestion and the validated plan.
4. Approve the AI plan once. The AI pane reports `awaiting_handoff`; the database still has no new workflow run.
5. Choose “转到原工作流中心复核”. The original center displays the workflow plan and requires its own confirmation.
6. After confirmation, the actual run ID and state appear. For the demo workflow, the real existing runner reaches `awaiting_approval`; approve or reject only in Workflow Center, which continues to enforce its own permissions.

Automated integration tests use an isolated SQLite database and a temporary `.exe` placeholder. They exercise real `WorkflowService.start_run` and `WorkflowRunner.run_to_checkpoint` code through the approval checkpoint; they do not launch the placeholder program.

## Data, privacy, and platform

- No prompt, model response, user goal, selected workflow definition, or model plan is persisted by this feature.
- Existing workflow runs, approvals, and audit history continue to be persisted by the pre-existing workflow service.
- No schema migration, new dependency, network endpoint, telemetry, model service, file operation, clipboard access, or shell execution was added.
- The existing local model service may itself be configured to forward requests; the UI continues to warn that loopback binding alone does not prove the service is offline.
- Automated tests ran on Linux. Tk GUI interaction, Windows 11, actual Windows application launch, real hardware, and Windows resource performance were not tested in this environment.
- A GUI smoke test could not start because this environment has no display (`TclError: no display name and no $DISPLAY environment variable`) and no `xvfb-run` executable.

