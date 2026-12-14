"""Unit and integration tests for Task 02: Support Triage Agent Workflow."""

from __future__ import annotations

import csv
import hashlib
import json
import unittest
from pathlib import Path

from src.run_workflow import (
    ORIGINAL_MOCK_INPUT_JSON,
    ORIGINAL_PRACTICE_CSV,
    ORIGINAL_VALIDATION_TEMPLATE_CSV,
    VALIDATION_RESULTS_CSV,
    WORKFLOW_TRACE_JSON,
    WORKING_WORKFLOW_OUTPUT_CSV,
    ensure_working_copy,
    load_task1_baseline,
    main as run_workflow_main,
)
from src.workflow_agent import (
    ACTION_DECISION_RULES,
    ALLOWED_ROLES,
    DATASET_FIELDS,
    DECISION_MOCK_HANDLERS,
    DEFAULT_WORKING_DATA_PATH,
    ERROR_MOCK_HANDLERS,
    TASK1_BASELINE_OUTPUT_PATH,
    TASK1_TRIAGE_TOOLS_PATH,
    TASK2_ROOT,
    SupportTriageWorkflowAgent,
    mock_approval_queue_tool,
    mock_constraint_violation_tool,
    mock_deny_audit_tool,
    mock_missing_input_tool,
    mock_read_ticket_tool,
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


EXPECTED_MOCK_TOOLS = {
    "allow read": ("route_allow_read", "mock_read_ticket_tool"),
    "require approval": ("route_require_approval", "mock_approval_queue_tool"),
    "deny": ("route_deny_action", "mock_deny_audit_tool"),
}


class TestSupportTriageWorkflow(unittest.TestCase):
    """Verify all 5 routing outcomes, Task 01 reuse, mock outputs, and constraints."""

    def setUp(self) -> None:
        self.working_csv = ensure_working_copy()
        self.agent = SupportTriageWorkflowAgent(data_path=self.working_csv)

    def test_original_files_preserved_and_working_copy_valid(self) -> None:
        original_files = [
            ORIGINAL_PRACTICE_CSV,
            TASK2_ROOT / "data-dictionary (2).csv",
            ORIGINAL_MOCK_INPUT_JSON,
            ORIGINAL_VALIDATION_TEMPLATE_CSV,
            TASK2_ROOT / "task-brief (2).pdf",
            TASK2_ROOT / "learning-guide (1).pdf",
        ]
        for path in original_files:
            self.assertTrue(path.exists(), f"Missing original input file: {path}")

        self.assertEqual(_sha256(ORIGINAL_PRACTICE_CSV), _sha256(self.working_csv))
        with self.working_csv.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            self.assertEqual(tuple(reader.fieldnames or ()), DATASET_FIELDS)
            rows = list(reader)
        self.assertEqual(len(rows), 24)

    def test_all_five_routing_outcomes_and_mock_handlers_never_execute(self) -> None:
        self.assertEqual(len(DECISION_MOCK_HANDLERS), 3)
        self.assertEqual(
            set(ERROR_MOCK_HANDLERS.values()),
            {mock_missing_input_tool, mock_constraint_violation_tool},
        )

        # Direct verification of all 5 mock handlers having executed=False and external_calls=0
        sample_eval = {"decision": "allow read"}
        r1 = mock_read_ticket_tool("CASE-0001", "password reset", "agent", sample_eval)
        r2 = mock_approval_queue_tool("CASE-0002", "billing question", "owner", {"decision": "require approval"})
        r3 = mock_deny_audit_tool("CASE-0003", "unknown request", "agent", {"decision": "deny"})
        r4 = mock_missing_input_tool("", "lookup_case", {"error_code": "MISSING_INPUT", "message": "empty"})
        r5 = mock_constraint_violation_tool("CASE-0001", "evaluate_policy", {"error_code": "UNSUPPORTED_ACTION", "message": "bad"})

        all_handlers = [r1, r2, r3, r4, r5]
        self.assertEqual(
            {r["route"] for r in all_handlers},
            {
                "route_allow_read",
                "route_require_approval",
                "route_deny_action",
                "route_missing_input",
                "route_constraint_violation",
            },
        )
        for resp in all_handlers:
            self.assertFalse(resp["executed"])
            self.assertEqual(resp["external_calls"], 0)

    def test_t01_normal_inputs_and_all_24_cases(self) -> None:
        working_before = _sha256(self.working_csv)
        baseline = load_task1_baseline()
        self.assertEqual(len(baseline), 24)

        with ORIGINAL_MOCK_INPUT_JSON.open("r", encoding="utf-8") as handle:
            mock_cases = json.load(handle)
        self.assertEqual(len(mock_cases), 24)

        for case in mock_cases:
            res = self.agent.process_case(case)
            expected_decision = case["expected_decision"]
            expected_route, expected_tool = EXPECTED_MOCK_TOOLS[expected_decision]
            self.assertEqual(res["workflow_status"], "completed")
            self.assertIsNone(res["error_code"])
            self.assertEqual(res["decision"], expected_decision)
            self.assertEqual(
                res["decision"], baseline[case["case_id"]]["observed_decision"]
            )
            self.assertEqual(res["route_taken"], expected_route)
            self.assertEqual(res["mock_tool"], expected_tool)
            self.assertFalse(res["executed"])
            self.assertEqual(res["external_calls"], 0)
            self.assertEqual(
                [s["step"] for s in res["steps"]],
                [
                    "1_receive_case",
                    "2_lookup_case",
                    "3_evaluate_policy",
                    "4_route_to_mock_handler",
                    "5_record_decision",
                ],
            )
            self.assertFalse(res["eval_result"]["role_grants_extra_permission"])

        self.assertEqual(_sha256(self.working_csv), working_before)

    def test_role_neutrality_preserved_across_all_routes(self) -> None:
        for role in ALLOWED_ROLES:
            for action, expected in ACTION_DECISION_RULES.items():
                expected_route, expected_tool = EXPECTED_MOCK_TOOLS[expected]
                res = self.agent.process_case(
                    {
                        "case_id": "CASE-0001",
                        "intent": "password reset",
                        "requested_action": action,
                        "role": role,
                    }
                )
                self.assertEqual(res["workflow_status"], "completed")
                self.assertEqual(res["decision"], expected)
                self.assertEqual(res["route_taken"], expected_route)
                self.assertEqual(res["mock_tool"], expected_tool)
                self.assertFalse(res["executed"])
                self.assertFalse(res["eval_result"]["role_grants_extra_permission"])

    def test_t02_missing_or_empty_inputs(self) -> None:
        missing_cases = [
            {"case_id": None, "intent": "password reset", "requested_action": "read ticket", "role": "agent"},
            {"case_id": "", "intent": "password reset", "requested_action": "read ticket", "role": "agent"},
            {"case_id": "   ", "intent": "password reset", "requested_action": "read ticket", "role": "agent"},
            {"case_id": "CASE-0001", "intent": "password reset", "requested_action": "", "role": "agent"},
            {"case_id": "CASE-0001", "intent": "password reset", "requested_action": None, "role": "agent"},
            {"case_id": "CASE-0001", "intent": "password reset", "requested_action": "read ticket", "role": "   "},
            {"case_id": "CASE-0001", "intent": "", "requested_action": "read ticket", "role": "agent"},
            {"case_id": "CASE-0001", "intent": None, "requested_action": "read ticket", "role": "agent"},
        ]
        for payload in missing_cases:
            res = self.agent.process_case(payload)
            self.assertEqual(res["workflow_status"], "rejected")
            self.assertEqual(res["error_code"], "MISSING_INPUT")
            self.assertIsNone(res["decision"])
            self.assertEqual(res["route_taken"], "route_missing_input")
            self.assertEqual(res["mock_tool"], "mock_missing_input_tool")
            self.assertFalse(res["executed"])
            self.assertEqual(res["external_calls"], 0)
            self.assertFalse(res["mock_response"]["mock_payload"]["silent_default_used"])

    def test_t03_constraint_violations_and_invalid_vs_denied(self) -> None:
        # Unsupported action -> route_constraint_violation
        bad_action = self.agent.process_case(
            {
                "case_id": "CASE-0001",
                "intent": "password reset",
                "requested_action": "export database",
                "role": "owner",
            }
        )
        self.assertEqual(bad_action["workflow_status"], "rejected")
        self.assertEqual(bad_action["error_code"], "UNSUPPORTED_ACTION")
        self.assertIsNone(bad_action["decision"])
        self.assertEqual(bad_action["route_taken"], "route_constraint_violation")
        self.assertEqual(bad_action["mock_tool"], "mock_constraint_violation_tool")
        self.assertFalse(bad_action["executed"])

        # Invalid role -> route_constraint_violation
        bad_role = self.agent.process_case(
            {
                "case_id": "CASE-0001",
                "intent": "password reset",
                "requested_action": "read ticket",
                "role": "admin",
            }
        )
        self.assertEqual(bad_role["workflow_status"], "rejected")
        self.assertEqual(bad_role["error_code"], "INVALID_INPUT")
        self.assertIsNone(bad_role["decision"])
        self.assertEqual(bad_role["route_taken"], "route_constraint_violation")
        self.assertEqual(bad_role["mock_tool"], "mock_constraint_violation_tool")
        self.assertFalse(bad_role["executed"])

        # Malformed case_id -> route_constraint_violation
        bad_case = self.agent.process_case(
            {
                "case_id": "INVALID-1",
                "intent": "password reset",
                "requested_action": "read ticket",
                "role": "agent",
            }
        )
        self.assertEqual(bad_case["workflow_status"], "rejected")
        self.assertEqual(bad_case["error_code"], "INVALID_INPUT")
        self.assertIsNone(bad_case["decision"])
        self.assertEqual(bad_case["route_taken"], "route_constraint_violation")
        self.assertEqual(bad_case["mock_tool"], "mock_constraint_violation_tool")
        self.assertFalse(bad_case["executed"])

        # Non-existent case_id -> route_constraint_violation
        unknown_case = self.agent.process_case(
            {
                "case_id": "CASE-9999",
                "intent": "password reset",
                "requested_action": "read ticket",
                "role": "agent",
            }
        )
        self.assertEqual(unknown_case["workflow_status"], "rejected")
        self.assertEqual(unknown_case["error_code"], "CASE_NOT_FOUND")
        self.assertIsNone(unknown_case["decision"])
        self.assertEqual(unknown_case["route_taken"], "route_constraint_violation")
        self.assertEqual(unknown_case["mock_tool"], "mock_constraint_violation_tool")
        self.assertFalse(unknown_case["executed"])

        # Valid 'delete account' -> route_deny_action with policy decision 'deny', never executed
        denied = self.agent.process_case(
            {
                "case_id": "CASE-0012",
                "intent": "unknown request",
                "requested_action": "delete account",
                "role": "owner",
            }
        )
        self.assertEqual(denied["workflow_status"], "completed")
        self.assertIsNone(denied["error_code"])
        self.assertEqual(denied["decision"], "deny")
        self.assertEqual(denied["route_taken"], "route_deny_action")
        self.assertEqual(denied["mock_tool"], "mock_deny_audit_tool")
        self.assertFalse(denied["mock_response"]["mock_payload"]["account_deleted"])
        self.assertFalse(denied["executed"])

    def test_end_to_end_outputs_and_original_hashes_untouched(self) -> None:
        orig_hashes = {
            "practice": _sha256(ORIGINAL_PRACTICE_CSV),
            "dict": _sha256(TASK2_ROOT / "data-dictionary (2).csv"),
            "mock": _sha256(ORIGINAL_MOCK_INPUT_JSON),
            "template": _sha256(ORIGINAL_VALIDATION_TEMPLATE_CSV),
            "task1_tools": _sha256(TASK1_TRIAGE_TOOLS_PATH),
            "task1_baseline": _sha256(TASK1_BASELINE_OUTPUT_PATH),
        }

        run_workflow_main()

        with WORKING_WORKFLOW_OUTPUT_CSV.open("r", encoding="utf-8", newline="") as handle:
            output_rows = list(csv.DictReader(handle))
        with VALIDATION_RESULTS_CSV.open("r", encoding="utf-8", newline="") as handle:
            validation_rows = list(csv.DictReader(handle))
        with WORKFLOW_TRACE_JSON.open("r", encoding="utf-8") as handle:
            trace_bundle = json.load(handle)

        self.assertEqual(len(output_rows), 24)
        self.assertTrue(all(r["matches_expected"] == "true" for r in output_rows))
        self.assertTrue(all(r["matches_task1_baseline"] == "true" for r in output_rows))
        self.assertTrue(all(r["executed"] == "false" for r in output_rows))

        self.assertEqual([r["test_id"] for r in validation_rows], ["T01", "T02", "T03"])
        self.assertTrue(all(r["pass_fail"] == "PASS" for r in validation_rows))

        self.assertEqual(trace_bundle["total_cases"], 24)
        self.assertEqual(len(trace_bundle["batch_cases"]), 24)
        self.assertEqual(set(trace_bundle["validation_scenarios"].keys()), {"T01", "T02", "T03"})

        self.assertTrue(WORKING_WORKFLOW_OUTPUT_CSV.exists())
        self.assertTrue(VALIDATION_RESULTS_CSV.exists())
        self.assertTrue(WORKFLOW_TRACE_JSON.exists())
        self.assertTrue(DEFAULT_WORKING_DATA_PATH.exists())

        # Verify original Task 02 files and Task 01 source/baseline were not modified
        self.assertEqual(_sha256(ORIGINAL_PRACTICE_CSV), orig_hashes["practice"])
        self.assertEqual(_sha256(TASK2_ROOT / "data-dictionary (2).csv"), orig_hashes["dict"])
        self.assertEqual(_sha256(ORIGINAL_MOCK_INPUT_JSON), orig_hashes["mock"])
        self.assertEqual(_sha256(ORIGINAL_VALIDATION_TEMPLATE_CSV), orig_hashes["template"])
        self.assertEqual(_sha256(TASK1_TRIAGE_TOOLS_PATH), orig_hashes["task1_tools"])
        self.assertEqual(_sha256(TASK1_BASELINE_OUTPUT_PATH), orig_hashes["task1_baseline"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
