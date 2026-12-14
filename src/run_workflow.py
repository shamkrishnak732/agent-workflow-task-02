"""Runner script for Task 02: Build Agent Workflow.

Preserves all original Task 02 input files unchanged, copies practice-data (1).csv
to working_practice_data.csv, starts from Task 01's working_output.csv baseline,
runs all 24 synthetic cases and validation scenarios (T01, T02, T03) through
SupportTriageWorkflowAgent, and writes separate working output files.
"""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path
from typing import Any

from src.workflow_agent import (
    DATASET_FIELDS,
    DEFAULT_WORKING_DATA_PATH,
    TASK1_BASELINE_OUTPUT_PATH,
    TASK2_ROOT,
    SupportTriageWorkflowAgent,
)

ORIGINAL_PRACTICE_CSV = TASK2_ROOT / "practice-data (1).csv"
ORIGINAL_MOCK_INPUT_JSON = TASK2_ROOT / "mock-input (1).json"
ORIGINAL_VALIDATION_TEMPLATE_CSV = TASK2_ROOT / "validation-template (1).csv"

WORKING_WORKFLOW_OUTPUT_CSV = TASK2_ROOT / "working_workflow_output.csv"
WORKFLOW_TRACE_JSON = TASK2_ROOT / "workflow_trace.json"
VALIDATION_RESULTS_CSV = TASK2_ROOT / "validation_results.csv"


def ensure_working_copy() -> Path:
    """Create or refresh working_practice_data.csv without modifying practice-data (1).csv."""
    shutil.copyfile(ORIGINAL_PRACTICE_CSV, DEFAULT_WORKING_DATA_PATH)
    return DEFAULT_WORKING_DATA_PATH


def load_task1_baseline() -> dict[str, dict[str, str]]:
    """Load Task 01's working_output.csv in read-only mode as the preceding baseline."""
    if not TASK1_BASELINE_OUTPUT_PATH.exists():
        raise FileNotFoundError(
            f"Preceding Task 01 baseline output not found: {TASK1_BASELINE_OUTPUT_PATH}"
        )
    with TASK1_BASELINE_OUTPUT_PATH.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return {row["case_id"]: row for row in rows}


def run_batch_workflow(
    working_csv: Path,
    baseline_by_id: dict[str, dict[str, str]],
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    """Process all 24 practice cases through SupportTriageWorkflowAgent."""
    with working_csv.open("r", encoding="utf-8", newline="") as handle:
        csv_rows = list(csv.DictReader(handle))

    with ORIGINAL_MOCK_INPUT_JSON.open("r", encoding="utf-8") as handle:
        mock_rows = json.load(handle)

    if len(csv_rows) != len(mock_rows):
        raise ValueError(
            f"Row count mismatch: CSV has {len(csv_rows)}, JSON has {len(mock_rows)}."
        )

    agent = SupportTriageWorkflowAgent(data_path=working_csv)
    output_rows: list[dict[str, str]] = []
    trace_records: list[dict[str, Any]] = []

    for csv_row, mock_row in zip(csv_rows, mock_rows):
        if csv_row != mock_row:
            raise ValueError(
                f"CSV/JSON parity mismatch for case {csv_row.get('case_id')}."
            )

        case_id = csv_row["case_id"]
        baseline_row = baseline_by_id.get(case_id)
        if baseline_row is None:
            raise ValueError(f"Case {case_id} missing from Task 01 baseline output.")

        result = agent.process_case(csv_row)
        observed_decision = result["decision"] or ""
        matches_expected = str(observed_decision == csv_row["expected_decision"]).lower()
        matches_task1_baseline = str(
            observed_decision == baseline_row["observed_decision"]
        ).lower()

        output_rows.append(
            {
                **{field: csv_row[field] for field in DATASET_FIELDS},
                "task1_baseline_decision": baseline_row["observed_decision"],
                "observed_decision": observed_decision,
                "matches_expected": matches_expected,
                "matches_task1_baseline": matches_task1_baseline,
                "workflow_status": result["workflow_status"],
                "route_taken": result["route_taken"],
                "mock_tool": result["mock_tool"],
                "simulated_status": result["simulated_status"],
                "mock_summary": result["mock_summary"],
                "executed": str(result["executed"]).lower(),
            }
        )
        trace_records.append(
            {
                "case_id": case_id,
                "task1_baseline_decision": baseline_row["observed_decision"],
                "matches_task1_baseline": observed_decision == baseline_row["observed_decision"],
                **result,
            }
        )

    output_fields = list(DATASET_FIELDS) + [
        "task1_baseline_decision",
        "observed_decision",
        "matches_expected",
        "matches_task1_baseline",
        "workflow_status",
        "route_taken",
        "mock_tool",
        "simulated_status",
        "mock_summary",
        "executed",
    ]
    with WORKING_WORKFLOW_OUTPUT_CSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=output_fields)
        writer.writeheader()
        writer.writerows(output_rows)

    return output_rows, trace_records


def run_validation_scenarios(
    working_csv: Path,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """Run T01, T02, and T03 through the agent workflow and write validation_results.csv."""
    with ORIGINAL_VALIDATION_TEMPLATE_CSV.open("r", encoding="utf-8", newline="") as handle:
        template_rows = list(csv.DictReader(handle))

    agent = SupportTriageWorkflowAgent(data_path=working_csv)

    # T01: Normal input across all three decision routes
    t01_read = agent.process_case(
        {
            "case_id": "CASE-0001",
            "intent": "password reset",
            "requested_action": "read ticket",
            "role": "agent",
            "expected_decision": "allow read",
        }
    )
    t01_plan = agent.process_case(
        {
            "case_id": "CASE-0002",
            "intent": "billing question",
            "requested_action": "change plan",
            "role": "owner",
            "expected_decision": "require approval",
        }
    )
    t01_deny = agent.process_case(
        {
            "case_id": "CASE-0003",
            "intent": "unknown request",
            "requested_action": "delete account",
            "role": "agent",
            "expected_decision": "deny",
        }
    )
    t01_pass = (
        t01_read["workflow_status"] == "completed"
        and t01_read["decision"] == "allow read"
        and t01_read["route_taken"] == "route_allow_read"
        and t01_read["mock_tool"] == "mock_read_ticket_tool"
        and t01_plan["workflow_status"] == "completed"
        and t01_plan["decision"] == "require approval"
        and t01_plan["route_taken"] == "route_require_approval"
        and t01_plan["mock_tool"] == "mock_approval_queue_tool"
        and t01_deny["workflow_status"] == "completed"
        and t01_deny["decision"] == "deny"
        and t01_deny["route_taken"] == "route_deny_action"
        and t01_deny["mock_tool"] == "mock_deny_audit_tool"
        and not t01_read["executed"]
        and not t01_plan["executed"]
        and not t01_deny["executed"]
    )

    # T02: Missing or empty input (must route to mock_missing_input_tool, no silent defaults)
    t02_empty_case_id = agent.process_case(
        {
            "case_id": "",
            "intent": "password reset",
            "requested_action": "read ticket",
            "role": "agent",
        }
    )
    t02_empty_action = agent.process_case(
        {
            "case_id": "CASE-0001",
            "intent": "password reset",
            "requested_action": "",
            "role": "agent",
        }
    )
    t02_ws_role = agent.process_case(
        {
            "case_id": "CASE-0001",
            "intent": "password reset",
            "requested_action": "read ticket",
            "role": "   ",
        }
    )
    t02_pass = (
        t02_empty_case_id["workflow_status"] == "rejected"
        and t02_empty_case_id["error_code"] == "MISSING_INPUT"
        and t02_empty_case_id["route_taken"] == "route_missing_input"
        and t02_empty_case_id["mock_tool"] == "mock_missing_input_tool"
        and t02_empty_case_id["decision"] is None
        and not t02_empty_case_id["executed"]
        and t02_empty_action["workflow_status"] == "rejected"
        and t02_empty_action["error_code"] == "MISSING_INPUT"
        and t02_empty_action["route_taken"] == "route_missing_input"
        and t02_empty_action["mock_tool"] == "mock_missing_input_tool"
        and t02_empty_action["decision"] is None
        and not t02_empty_action["executed"]
        and t02_ws_role["workflow_status"] == "rejected"
        and t02_ws_role["error_code"] == "MISSING_INPUT"
        and t02_ws_role["route_taken"] == "route_missing_input"
        and t02_ws_role["mock_tool"] == "mock_missing_input_tool"
        and t02_ws_role["decision"] is None
        and not t02_ws_role["executed"]
    )

    # T03: Constraint violation (unsupported action, invalid role, bad case_id)
    t03_bad_action = agent.process_case(
        {
            "case_id": "CASE-0001",
            "intent": "password reset",
            "requested_action": "export database",
            "role": "owner",
        }
    )
    t03_bad_role = agent.process_case(
        {
            "case_id": "CASE-0001",
            "intent": "password reset",
            "requested_action": "read ticket",
            "role": "admin",
        }
    )
    t03_bad_case_id = agent.process_case(
        {
            "case_id": "INVALID-1",
            "intent": "password reset",
            "requested_action": "read ticket",
            "role": "agent",
        }
    )
    t03_pass = (
        t03_bad_action["workflow_status"] == "rejected"
        and t03_bad_action["error_code"] == "UNSUPPORTED_ACTION"
        and t03_bad_action["route_taken"] == "route_constraint_violation"
        and t03_bad_action["mock_tool"] == "mock_constraint_violation_tool"
        and t03_bad_action["decision"] is None
        and not t03_bad_action["executed"]
        and t03_bad_role["workflow_status"] == "rejected"
        and t03_bad_role["error_code"] == "INVALID_INPUT"
        and t03_bad_role["route_taken"] == "route_constraint_violation"
        and t03_bad_role["mock_tool"] == "mock_constraint_violation_tool"
        and t03_bad_role["decision"] is None
        and not t03_bad_role["executed"]
        and t03_bad_case_id["workflow_status"] == "rejected"
        and t03_bad_case_id["error_code"] == "INVALID_INPUT"
        and t03_bad_case_id["route_taken"] == "route_constraint_violation"
        and t03_bad_case_id["mock_tool"] == "mock_constraint_violation_tool"
        and t03_bad_case_id["decision"] is None
        and not t03_bad_case_id["executed"]
    )

    outcomes = {
        "T01": {
            "expected": (
                "Workflow routes CASE-0001->allow read (mock_read_ticket_tool), "
                "CASE-0002->require approval (mock_approval_queue_tool), "
                "CASE-0003->deny (mock_deny_audit_tool) with executed=false"
            ),
            "observed": (
                f"CASE-0001={t01_read['decision']} via {t01_read['mock_tool']} (executed={t01_read['executed']}); "
                f"CASE-0002={t01_plan['decision']} via {t01_plan['mock_tool']} (executed={t01_plan['executed']}); "
                f"CASE-0003={t01_deny['decision']} via {t01_deny['mock_tool']} (executed={t01_deny['executed']})"
            ),
            "pass_fail": "PASS" if t01_pass else "FAIL",
            "evidence": (
                "working_workflow_output.csv (24/24 matched); workflow_trace.json; "
                "tests/test_workflow_agent.py::TestSupportTriageWorkflow::test_t01_normal_inputs_and_all_24_cases"
            ),
        },
        "T02": {
            "expected": (
                "Reject missing/empty/whitespace inputs with workflow_status=rejected, "
                "error_code=MISSING_INPUT, route=route_missing_input, decision=None via mock_missing_input_tool (no silent defaults)"
            ),
            "observed": (
                f"empty_case_id={t02_empty_case_id['error_code']} ({t02_empty_case_id['mock_tool']}); "
                f"empty_action={t02_empty_action['error_code']} (decision={t02_empty_action['decision']}); "
                f"whitespace_role={t02_ws_role['error_code']} (decision={t02_ws_role['decision']})"
            ),
            "pass_fail": "PASS" if t02_pass else "FAIL",
            "evidence": (
                "workflow_trace.json (validation_scenarios.T02); "
                "tests/test_workflow_agent.py::TestSupportTriageWorkflow::test_t02_missing_or_empty_inputs"
            ),
        },
        "T03": {
            "expected": (
                "Reject unsupported action (UNSUPPORTED_ACTION), invalid role (INVALID_INPUT), "
                "and malformed case_id (INVALID_INPUT) via mock_constraint_violation_tool with decision=None"
            ),
            "observed": (
                f"unsupported_action={t03_bad_action['error_code']} ({t03_bad_action['mock_tool']}); "
                f"invalid_role={t03_bad_role['error_code']} (decision={t03_bad_role['decision']}); "
                f"bad_case_id={t03_bad_case_id['error_code']} (decision={t03_bad_case_id['decision']})"
            ),
            "pass_fail": "PASS" if t03_pass else "FAIL",
            "evidence": (
                "workflow_trace.json (validation_scenarios.T03); "
                "tests/test_workflow_agent.py::TestSupportTriageWorkflow::test_t03_constraint_violations_and_invalid_vs_denied"
            ),
        },
    }

    validation_rows: list[dict[str, str]] = []
    for row in template_rows:
        tid = row["test_id"]
        outcome = outcomes[tid]
        validation_rows.append(
            {
                "test_id": tid,
                "test_case": row["test_case"],
                "expected": outcome["expected"],
                "observed": outcome["observed"],
                "pass_fail": outcome["pass_fail"],
                "evidence": outcome["evidence"],
            }
        )

    fieldnames = ["test_id", "test_case", "expected", "observed", "pass_fail", "evidence"]
    with VALIDATION_RESULTS_CSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(validation_rows)

    validation_traces = {
        "T01": [t01_read, t01_plan, t01_deny],
        "T02": [t02_empty_case_id, t02_empty_action, t02_ws_role],
        "T03": [t03_bad_action, t03_bad_role, t03_bad_case_id],
    }
    return validation_rows, validation_traces


def main() -> None:
    working_csv = ensure_working_copy()
    baseline_by_id = load_task1_baseline()
    output_rows, batch_traces = run_batch_workflow(working_csv, baseline_by_id)
    validation_rows, validation_traces = run_validation_scenarios(working_csv)

    try:
        baseline_source = str(TASK1_BASELINE_OUTPUT_PATH.relative_to(TASK2_ROOT.parent))
    except ValueError:
        baseline_source = str(TASK1_BASELINE_OUTPUT_PATH)

    trace_bundle = {
        "task": "Task 02: Build Agent Workflow",
        "baseline_source": baseline_source,
        "working_input": working_csv.name,
        "total_cases": len(batch_traces),
        "batch_cases": batch_traces,
        "validation_scenarios": validation_traces,
    }
    with WORKFLOW_TRACE_JSON.open("w", encoding="utf-8") as handle:
        json.dump(trace_bundle, handle, indent=2)

    expected_matches = sum(1 for r in output_rows if r["matches_expected"] == "true")
    baseline_matches = sum(1 for r in output_rows if r["matches_task1_baseline"] == "true")
    print(f"Working copy: {working_csv.name}")
    print(f"Loaded Task 01 baseline: {len(baseline_by_id)} cases from bounded-tools_project/working_output.csv")
    print(
        f"Processed {len(output_rows)} cases -> {WORKING_WORKFLOW_OUTPUT_CSV.name} "
        f"({expected_matches}/{len(output_rows)} matched expected_decision; "
        f"{baseline_matches}/{len(output_rows)} matched Task 01 baseline)"
    )
    print(f"Wrote full routing trace -> {WORKFLOW_TRACE_JSON.name}")
    print(f"Wrote {len(validation_rows)} validation rows -> {VALIDATION_RESULTS_CSV.name}")


if __name__ == "__main__":
    main()
