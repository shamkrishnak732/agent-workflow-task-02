# Support Triage Agent Workflow (Task 02 — Build Agent Workflow)

## Internship Task 02 Description

**Task 02: Build Agent Workflow** for the **Swynex Technologies Agentic AI Development Internship**.

This project implements a local, deterministic support triage **agent workflow** over 24 synthetic practice cases. It reuses the strictly read-only bounded tools built in Task 01 (`get_case_details` and `evaluate_support_request`), starts from Task 01's `working_output.csv` baseline, routes every case to one of five deterministic mock tool handlers, and records full audit traces and validation evidence without mutating original files or executing any real account actions.

---

## Workflow Overview

Each incoming case payload goes through a five-step pipeline implemented in [`src/workflow_agent.py`](src/workflow_agent.py):

1. **Receive Case (`1_receive_case`):** Captures `case_id`, `intent`, `requested_action`, and `role` without silently substituting defaults for missing or empty values.
2. **Bounded Case Lookup (`2_lookup_case`):** Calls Task 01's `get_case_details(case_id, data_path=working_practice_data.csv)` in read-only mode.
3. **Bounded Policy Evaluation (`3_evaluate_policy`):** Calls Task 01's `evaluate_support_request(...)` to enforce explicit action rules (`read ticket` -> `allow read`, `change plan` -> `require approval`, `delete account` -> `deny`) with strict role neutrality (`role_grants_extra_permission=False`).
4. **Route to Mock Tool Handler (`4_route_to_mock_handler`):** Dispatches the result across five distinct simulated handlers (`executed=False`, `external_calls=0`).
5. **Record Decision & Trace (`5_record_decision`):** Emits an auditable decision record, comparison against `expected_decision` and the Task 01 baseline, and step-by-step JSON trace.

```mermaid
flowchart LR
    A["1. Receive Case Payload<br/>(case_id, intent, requested_action, role)"] --> B["2. Lookup Case<br/>Task 01: get_case_details"]
    B -->|status = error| E["Route to Mock Error Handler"]
    B -->|status = ok| C["3. Evaluate Policy<br/>Task 01: evaluate_support_request"]
    C -->|status = error| E
    C -->|allow read| D1["4a. route_allow_read<br/>mock_read_ticket_tool"]
    C -->|require approval| D2["4b. route_require_approval<br/>mock_approval_queue_tool"]
    C -->|deny| D3["4c. route_deny_action<br/>mock_deny_audit_tool"]
    E -->|MISSING_INPUT| D4["4d. route_missing_input<br/>mock_missing_input_tool"]
    E -->|INVALID_INPUT / UNSUPPORTED_ACTION / CASE_NOT_FOUND| D5["4e. route_constraint_violation<br/>mock_constraint_violation_tool"]
    D1 --> F["5. Record Decision & Trace<br/>(executed = false, external_calls = 0)"]
    D2 --> F
    D3 --> F
    D4 --> F
    D5 --> F
```

### Five Routing Outcomes (All Mocked, `executed=False`)

| # | Trigger Condition | Route Name | Mock Tool Handler | Simulated Status | `executed` |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 1 | `decision == "allow read"` (`read ticket`) | `route_allow_read` | `mock_read_ticket_tool` | `MOCK_TICKET_READ` | `false` |
| 2 | `decision == "require approval"` (`change plan`) | `route_require_approval` | `mock_approval_queue_tool` | `MOCK_APPROVAL_QUEUED` | `false` |
| 3 | `decision == "deny"` (`delete account`) | `route_deny_action` | `mock_deny_audit_tool` | `MOCK_ACTION_BLOCKED` | `false` |
| 4 | `error_code == "MISSING_INPUT"` (`None`, `""`, whitespace) | `route_missing_input` | `mock_missing_input_tool` | `MOCK_MISSING_INPUT_REJECTED` | `false` |
| 5 | `INVALID_INPUT`, `UNSUPPORTED_ACTION`, or `CASE_NOT_FOUND` | `route_constraint_violation` | `mock_constraint_violation_tool` | `MOCK_CONSTRAINT_REJECTED` | `false` |

---

## Technologies Used

- **Language:** Python 3.10+ (verified on Python 3.14.2)
- **Standard Library Only (zero external dependencies):** `csv`, `json`, `re`, `shutil`, `pathlib`, `importlib.util`, `hashlib`, `os`, `sys`, `unittest`
- **Data Formats:** CSV, JSON

---

## Project Folder Structure

```text
agent-workflow-task-02/
├── .gitignore
├── README.md
├── data-dictionary (2).csv        # Original input schema (preserved unchanged)
├── learning-guide (1).pdf         # Original Task 02 learning guide (preserved unchanged)
├── mock-input (1).json            # Original 24 JSON practice cases (preserved unchanged)
├── practice-data (1).csv          # Original 24 CSV practice cases (preserved unchanged)
├── task-brief (2).pdf             # Original Task 02 brief (preserved unchanged)
├── validation-template (1).csv    # Original validation template (preserved unchanged)
├── working_practice_data.csv      # Working copy of practice-data (1).csv
├── working_workflow_output.csv    # 24-case workflow output + Task 01 baseline comparison
├── workflow_trace.json            # Full 5-step execution traces for 24 cases + T01/T02/T03
├── validation_results.csv         # Completed validation table (T01, T02, T03)
├── test_evidence.txt              # Verbatim CLI, test, and SHA-256 verification logs
├── src/
│   ├── __init__.py
│   ├── workflow_agent.py          # SupportTriageWorkflowAgent, Task 01 loader, 5 mock handlers
│   └── run_workflow.py            # Batch runner & validation runner
└── tests/
    └── test_workflow_agent.py     # Unit & integration test suite (7 tests)
```

---

## Task 01 Dependency

Task 02 intentionally **reuses** Task 01 without duplicating or modifying Task 01's source code:

- **Dynamic Import ([`src/workflow_agent.py`](src/workflow_agent.py)):** Loads `bounded-tools_project/src/triage_tools.py` via `importlib.util.spec_from_file_location("task1_triage_tools", ...)` so that Task 01's `src` package does not collide with Task 02's `src` package. It reuses `get_case_details`, `evaluate_support_request`, `DATASET_FIELDS`, `ACTION_DECISION_RULES`, `ALLOWED_ACTIONS`, `ALLOWED_ROLES`, and `ALLOWED_INTENTS`.
- **Baseline Input ([`src/run_workflow.py`](src/run_workflow.py)):** Reads `bounded-tools_project/working_output.csv` in read-only mode to compare all 24 Task 02 workflow decisions against Task 01's baseline.

### Configuring Task 01 After Cloning

Choose either option below after cloning `agent-workflow-task-02`:

1. **Option A — Sibling Directory Layout (Default, Recommended):**
   Place the Task 01 folder (`bounded-tools_project`) next to `agent-workflow-task-02` under the same parent folder:
   ```text
   parent-folder/
   ├── bounded-tools_project/
   │   ├── src/triage_tools.py
   │   └── working_output.csv
   └── agent-workflow-task-02/
   ```
   If `bounded-tools_project/working_output.csv` has not been generated yet, generate it once from `bounded-tools_project`:
   ```powershell
   Set-Location ..\bounded-tools_project
   python -m src.run_triage
   ```

2. **Option B — Custom Task 01 Path (`TASK1_PROJECT_ROOT` Environment Variable):**
   If Task 01 lives in another location or folder name, set `TASK1_PROJECT_ROOT` in PowerShell before running Task 02:
   ```powershell
   $env:TASK1_PROJECT_ROOT = "C:\path\to\bounded-tools_project"
   ```

---

## Installation and Setup Instructions

No `pip install` or third-party packages are required.

1. Ensure **Python 3.10+** is installed (`python --version`).
2. Clone this repository alongside `bounded-tools_project` (or set `$env:TASK1_PROJECT_ROOT`):
   ```powershell
   git clone https://github.com/shamkrishnak732/agent-workflow-task-02.git
   Set-Location agent-workflow-task-02
   ```

---

## PowerShell Commands to Run the Workflow

From the repository root (`agent-workflow-task-02`):

```powershell
# Optional: only needed if bounded-tools_project is NOT a sibling folder
# $env:TASK1_PROJECT_ROOT = "C:\path\to\bounded-tools_project"

python -m src.run_workflow
```

Expected output:
- Refreshes `working_practice_data.csv` from `practice-data (1).csv`.
- Processes all 24 cases and writes `working_workflow_output.csv` (`24/24` matched `expected_decision`; `24/24` matched Task 01 baseline).
- Writes `workflow_trace.json` and `validation_results.csv`.

---

## Commands to Run Automated Tests

Run the Task 02 unit and integration test suite:

```powershell
Set-Location agent-workflow-task-02
python -m unittest discover -s tests -v
```

*(Tip: use `python -B -m unittest discover -s tests -v` if you want to run tests without creating `__pycache__` directories.)*

Run the Task 01 regression test suite (from the Task 01 folder) to verify Task 01 remains unbroken:

```powershell
Set-Location ..\bounded-tools_project
python -m unittest discover -s tests -v
```

---

## Validation and Test Results

All validation scenarios and automated tests passed on **Python 3.14.2** (full verbatim logs in [`test_evidence.txt`](test_evidence.txt)):

- **Batch Workflow (`working_workflow_output.csv`):** `24/24` synthetic cases completed with `matches_expected=true`, `matches_task1_baseline=true`, and `executed=false`.
- **Task 02 Test Suite (`tests/test_workflow_agent.py`):** `7/7` tests passed (`OK`).
- **Task 01 Regression Suite (`bounded-tools_project/tests/test_triage_tools.py`):** `5/5` tests passed (`OK`).

| `test_id` | `test_case` | Result | Summary of Observed Behavior |
| :--- | :--- | :--- | :--- |
| `T01` | Normal input | **PASS** | `CASE-0001`→`allow read` (`mock_read_ticket_tool`), `CASE-0002`→`require approval` (`mock_approval_queue_tool`), `CASE-0003`→`deny` (`mock_deny_audit_tool`); `24/24` matched; `executed=False`. |
| `T02` | Missing or empty input | **PASS** | `None`, `""`, and whitespace-only inputs rejected with `workflow_status=rejected`, `error_code=MISSING_INPUT`, `decision=None`, `route_missing_input` (`mock_missing_input_tool`), no silent defaults. |
| `T03` | Constraint violation | **PASS** | `export database`→`UNSUPPORTED_ACTION`, `admin` role→`INVALID_INPUT`, `INVALID-1`→`INVALID_INPUT`, `CASE-9999`→`CASE_NOT_FOUND` via `route_constraint_violation` (`mock_constraint_violation_tool`, `decision=None`); distinct from valid `delete account` (`decision=deny`, `account_deleted=False`). |

---

## Assumptions and Limitations

1. **Simulation Only:** All data is synthetic and all five downstream handlers are local deterministic mocks (`executed=False`, `external_calls=0`). No real accounts, production systems, credentials, or external APIs are used.
2. **Original Files Preserved:** All six original Task 02 input files remain unmodified (verified via SHA-256 checksums in `test_evidence.txt` and `tests/test_workflow_agent.py`).
3. **Role Neutrality:** Consistent with Task 01 and all 24 dataset cases, `role` (`agent`, `owner`, `requester`) is validated and logged but never escalates permissions (`role_grants_extra_permission=False`).
4. **Strict Input Boundaries:** Missing, empty, or leading/trailing-whitespace values are rejected rather than normalized or silently defaulted.
5. **Bounded Scope & External Dependency:** Supports only the three documented actions (`read ticket`, `change plan`, `delete account`) and exact 5-field schema (`case_id`, `intent`, `requested_action`, `role`, `expected_decision`), and requires access to Task 01 (`bounded-tools_project`) at runtime.
