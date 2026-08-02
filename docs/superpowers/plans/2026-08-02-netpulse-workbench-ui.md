# NetPulse Workbench UI Implementation Plan

> **Execution mode:** Inline Execution in the existing `feat/v3` worktree. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Redesign `/client/netpulse` into an operations workbench where Agent conversation is the primary entry, diagnosis results are the primary output, and V2 monitor/trend/history sections are grouped as secondary operations.

**Architecture:** Keep the existing single-file frontend in `app/static/netpulse.html` and existing API/JS functions. Reorganize markup and CSS into three work areas: `agent-workspace`, `result-workspace`, and `ops-workspace`; keep manual diagnosis available as an advanced fallback under the Agent entry.

**Tech Stack:** HTML, CSS, vanilla JavaScript, pytest page-marker tests.

## Global Constraints

- Do not introduce a frontend build step.
- Keep `/client/netpulse` as a single static HTML page.
- Preserve existing function names used by tests and inline handlers.
- Keep V1 manual diagnosis, V2 monitor, V3 Agent conversation behavior compatible.
- Use restrained operations-console styling, not a landing page.

---

### Task 1: Add Workbench Layout Markers

**Files:**
- Modify: `tests/api/client/test_netpulse_page.py`
- Modify: `app/static/netpulse.html`

**Interfaces:**
- Produces CSS/HTML classes: `workbench-grid`, `agent-workspace`, `result-workspace`, `ops-workspace`, `manual-diagnosis-details`, `agent-command-bar`, `tool-plan-strip`

- [x] **Step 1: Write failing page structure test**

Add a test that asserts the redesigned workbench structure exists.

- [x] **Step 2: Run focused page test and verify failure**

Run:

```powershell
.\venv\Scripts\python.exe -m pytest tests\api\client\test_netpulse_page.py -v
```

Expected: FAIL because the new layout markers do not exist.

- [x] **Step 3: Reorganize markup and CSS**

Update `app/static/netpulse.html` to:

- Make Agent panel the first primary work area.
- Move manual diagnosis into a compact advanced details panel.
- Place detection matrix and report in a right-side result work area.
- Wrap monitor/trend/history in an operations work area below.
- Preserve all existing element IDs and JS function names.

- [x] **Step 4: Run focused page test and V3 regression tests**

Run:

```powershell
.\venv\Scripts\python.exe -m pytest tests\api\client\test_netpulse_page.py -v
.\venv\Scripts\python.exe -m pytest tests\models\test_agent_model.py tests\schemas\test_agent_schemas.py tests\services\common\test_agent_planner.py tests\services\common\test_llm_provider.py tests\services\common\test_diagnostic_tools_selected.py tests\services\client\test_agent_service.py tests\api\client\test_agent_api.py tests\api\client\test_netpulse_page.py -v
```

Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add docs/superpowers/plans/2026-08-02-netpulse-workbench-ui.md tests/api/client/test_netpulse_page.py app/static/netpulse.html
git commit -m "feat: redesign netpulse workbench layout"
```
