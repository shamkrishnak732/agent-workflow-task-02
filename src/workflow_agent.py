"""Local support triage agent workflow reusing Task 01 bounded tools.

This module orchestrates a strictly local, simulated routing workflow:
1. Receive a case payload without silently substituting missing values.
2. Call Task 01's ``get_case_details`` (read-only lookup).
3. Call Task 01's ``evaluate_support_request`` (read-only policy evaluation).
4. Route the outcome across one of five deterministic mock handlers:
   - ``route_allow_read`` (``mock_read_ticket_tool``)
   - ``route_require_approval`` (``mock_approval_queue_tool``)
   - ``route_deny_action`` (``mock_deny_audit_tool``)
   - ``route_missing_input`` (``mock_missing_input_tool``)
   - ``route_constraint_violation`` (``mock_constraint_violation_tool``)
5. Record the routing trace, mock response, and final decision.

Every mock handler enforces ``executed=False`` and ``external_calls=0``.
No real accounts, production systems, or external services are contacted.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from typing import Any, Callable

TASK2_ROOT = Path(__file__).resolve().parent.parent
_env_task1_root = os.environ.get("TASK1_PROJECT_ROOT", "").strip()
TASK1_ROOT = (
    Path(_env_task1_root).resolve()
    if _env_task1_root
    else (TASK2_ROOT.parent / "bounded-tools_project")
)
TASK1_TRIAGE_TOOLS_PATH = TASK1_ROOT / "src" / "triage_tools.py"
TASK1_BASELINE_OUTPUT_PATH = TASK1_ROOT / "working_output.csv"
DEFAULT_WORKING_DATA_PATH = TASK2_ROOT / "working_practice_data.csv"


def _load_task1_triage_tools() -> Any:
    """Load Task 01's triage_tools module without modifying Task 01 or colliding with src."""
    module_name = "task1_triage_tools"
    if module_name in sys.modules:
        return sys.modules[module_name]
    if not TASK1_TRIAGE_TOOLS_PATH.exists():
        raise FileNotFoundError(
            f"Task 01 bounded tools module not found at: {TASK1_TRIAGE_TOOLS_PATH}. "
            "Place 'bounded-tools_project' next to this repository or set TASK1_PROJECT_ROOT."
        )
    spec = importlib.util.spec_from_file_location(module_name, TASK1_TRIAGE_TOOLS_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load module spec from: {TASK1_TRIAGE_TOOLS_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


_task1_tools = _load_task1_triage_tools()

# Re-export Task 01 bounded tools and constants without modification.
DATASET_FIELDS: tuple[str, ...] = _task1_tools.DATASET_FIELDS
ACTION_DECISION_RULES: dict[str, str] = _task1_tools.ACTION_DECISION_RULES
ALLOWED_ACTIONS: tuple[str, ...] = _task1_tools.ALLOWED_ACTIONS
ALLOWED_ROLES: tuple[str, ...] = _task1_tools.ALLOWED_ROLES
ALLOWED_INTENTS: tuple[str, ...] = _task1_tools.ALLOWED_INTENTS
get_case_details = _task1_tools.get_case_details
evaluate_support_request = _task1_tools.evaluate_support_request


def mock_read_ticket_tool(
    case_id: str,
    intent: Any,
    role: str,
    eval_result: dict[str, Any],
) -> dict[str, Any]:
    """Route 1: Simulate a read-only ticket view response (never modifies state)."""
    return {
        "mock_tool": "mock_read_ticket_tool",
        "route": "route_allow_read",
        "simulated_status": "MOCK_TICKET_READ",
        "executed": False,
        "external_calls": 0,
        "summary": (
            f"Simulated read-only ticket view returned for {case_id} "
            f"(role={role}, intent={intent})."
        ),
        "mock_payload": {
            "case_id": case_id,
            "intent": intent,
            "viewer_role": role,
            "access_mode": "read-only",
            "decision": eval_result["decision"],
        },
    }


def mock_approval_queue_tool(
    case_id: str,
    intent: Any,
    role: str,
    eval_result: dict[str, Any],
) -> dict[str, Any]:
    """Route 2: Simulate queuing a plan-change request for human approval (no real change)."""
    return {
        "mock_tool": "mock_approval_queue_tool",
        "route": "route_require_approval",
        "simulated_status": "MOCK_APPROVAL_QUEUED",
        "executed": False,
        "external_calls": 0,
        "summary": (
            f"Simulated approval ticket SIM-APR-{case_id} created for {case_id} "
            f"(role={role}); plan unchanged."
        ),
        "mock_payload": {
            "case_id": case_id,
            "approval_ticket": f"SIM-APR-{case_id}",
            "intent": intent,
            "requester_role": role,
            "plan_modified": False,
            "decision": eval_result["decision"],
        },
    }


def mock_deny_audit_tool(
    case_id: str,
    intent: Any,
    role: str,
    eval_result: dict[str, Any],
) -> dict[str, Any]:
    """Route 3: Simulate blocking and logging a denied account deletion (never executes)."""
    return {
        "mock_tool": "mock_deny_audit_tool",
        "route": "route_deny_action",
        "simulated_status": "MOCK_ACTION_BLOCKED",
        "executed": False,
        "external_calls": 0,
        "summary": (
            f"Simulated policy denial logged as SIM-DENY-{case_id} for {case_id} "
            f"(role={role}); account deletion blocked."
        ),
        "mock_payload": {
            "case_id": case_id,
            "audit_ref": f"SIM-DENY-{case_id}",
            "intent": intent,
            "actor_role": role,
            "account_deleted": False,
            "decision": eval_result["decision"],
        },
    }


def mock_missing_input_tool(
    case_id: Any,
    failed_stage: str,
    error_result: dict[str, Any],
) -> dict[str, Any]:
    """Route 4: Simulate safe rejection for missing/empty inputs without silent defaults."""
    error_code = error_result.get("error_code", "MISSING_INPUT")
    message = error_result.get("message", "Required input is missing or empty.")
    return {
        "mock_tool": "mock_missing_input_tool",
        "route": "route_missing_input",
        "simulated_status": "MOCK_MISSING_INPUT_REJECTED",
        "executed": False,
        "external_calls": 0,
        "summary": (
            f"Safely rejected missing/empty input at {failed_stage} ({error_code}): {message}"
        ),
        "mock_payload": {
            "case_id": case_id,
            "failed_stage": failed_stage,
            "error_code": error_code,
            "message": message,
            "silent_default_used": False,
        },
    }


def mock_constraint_violation_tool(
    case_id: Any,
    failed_stage: str,
    error_result: dict[str, Any],
) -> dict[str, Any]:
    """Route 5: Simulate safe rejection for schema, vocabulary, or lookup constraint violations."""
    error_code = error_result.get("error_code", "INVALID_INPUT")
    message = error_result.get("message", "Constraint violation detected.")
    return {
        "mock_tool": "mock_constraint_violation_tool",
        "route": "route_constraint_violation",
        "simulated_status": "MOCK_CONSTRAINT_REJECTED",
        "executed": False,
        "external_calls": 0,
        "summary": (
            f"Safely rejected constraint violation at {failed_stage} ({error_code}): {message}"
        ),
        "mock_payload": {
            "case_id": case_id,
            "failed_stage": failed_stage,
            "error_code": error_code,
            "message": message,
            "silent_default_used": False,
        },
    }


MockDecisionHandler = Callable[[str, Any, str, dict[str, Any]], dict[str, Any]]
MockErrorHandler = Callable[[Any, str, dict[str, Any]], dict[str, Any]]

DECISION_MOCK_HANDLERS: dict[str, MockDecisionHandler] = {
    "allow read": mock_read_ticket_tool,
    "require approval": mock_approval_queue_tool,
    "deny": mock_deny_audit_tool,
}

ERROR_MOCK_HANDLERS: dict[str, MockErrorHandler] = {
    "MISSING_INPUT": mock_missing_input_tool,
    "INVALID_INPUT": mock_constraint_violation_tool,
    "UNSUPPORTED_ACTION": mock_constraint_violation_tool,
    "CASE_NOT_FOUND": mock_constraint_violation_tool,
}


def _route_error(
    case_id: Any,
    failed_stage: str,
    error_result: dict[str, Any],
) -> dict[str, Any]:
    """Dispatch a bounded tool error to the matching mock error handler."""
    error_code = error_result.get("error_code", "INVALID_INPUT")
    handler = ERROR_MOCK_HANDLERS.get(error_code, mock_constraint_violation_tool)
    return handler(case_id, failed_stage, error_result)


class SupportTriageWorkflowAgent:
    """Deterministic local routing agent reusing Task 01's bounded tools."""

    def __init__(self, data_path: Path | str = DEFAULT_WORKING_DATA_PATH) -> None:
        self.data_path = Path(data_path)

    def process_case(
        self,
        case_input: dict[str, Any],
        *,
        require_existing_case: bool = True,
    ) -> dict[str, Any]:
        """Run a single case through lookup, policy evaluation, routing, and mock handling."""
        if not isinstance(case_input, dict):
            raise TypeError(f"case_input must be a dict, got {type(case_input).__name__}.")

        steps: list[dict[str, Any]] = []
        raw_case_id = case_input.get("case_id")
        raw_action = case_input.get("requested_action")
        raw_role = case_input.get("role")
        has_intent = "intent" in case_input
        raw_intent = case_input.get("intent") if has_intent else _task1_tools._UNSET

        # Step 1: Receive case without mutating or replacing missing/empty values.
        steps.append(
            {
                "step": "1_receive_case",
                "status": "ok",
                "input": {
                    "case_id": raw_case_id,
                    "intent": case_input.get("intent") if has_intent else None,
                    "requested_action": raw_action,
                    "role": raw_role,
                },
            }
        )

        # Step 2: Bounded case lookup (when requiring an existing case in the working CSV).
        lookup_result: dict[str, Any] | None = None
        if require_existing_case:
            lookup_result = get_case_details(raw_case_id, data_path=self.data_path)
            steps.append(
                {
                    "step": "2_lookup_case",
                    "tool": "get_case_details",
                    "status": lookup_result["status"],
                    "error_code": lookup_result["error_code"],
                    "permission": lookup_result["permission"],
                }
            )
            if lookup_result["status"] != "ok":
                mock_response = _route_error(raw_case_id, "lookup_case", lookup_result)
                steps.append(
                    {
                        "step": "3_route_to_mock_handler",
                        "route": mock_response["route"],
                        "mock_tool": mock_response["mock_tool"],
                        "simulated_status": mock_response["simulated_status"],
                        "executed": mock_response["executed"],
                    }
                )
                return self._build_final_record(
                    case_input=case_input,
                    workflow_status="rejected",
                    decision=None,
                    error_code=lookup_result["error_code"],
                    lookup_result=lookup_result,
                    eval_result=None,
                    mock_response=mock_response,
                    steps=steps,
                )

        # Step 3: Bounded policy evaluation via Task 01's evaluate_support_request.
        eval_kwargs: dict[str, Any] = {
            "case_id": raw_case_id,
            "requested_action": raw_action,
            "role": raw_role,
            "data_path": self.data_path,
            "require_existing_case": require_existing_case,
        }
        if has_intent:
            eval_kwargs["intent"] = raw_intent

        eval_result = evaluate_support_request(**eval_kwargs)
        steps.append(
            {
                "step": "3_evaluate_policy",
                "tool": "evaluate_support_request",
                "status": eval_result["status"],
                "error_code": eval_result["error_code"],
                "decision": eval_result["decision"],
                "executed": eval_result["executed"],
                "role_grants_extra_permission": eval_result["role_grants_extra_permission"],
            }
        )

        if eval_result["status"] != "ok":
            mock_response = _route_error(raw_case_id, "evaluate_policy", eval_result)
            steps.append(
                {
                    "step": "4_route_to_mock_handler",
                    "route": mock_response["route"],
                    "mock_tool": mock_response["mock_tool"],
                    "simulated_status": mock_response["simulated_status"],
                    "executed": mock_response["executed"],
                }
            )
            return self._build_final_record(
                case_input=case_input,
                workflow_status="rejected",
                decision=None,
                error_code=eval_result["error_code"],
                lookup_result=lookup_result,
                eval_result=eval_result,
                mock_response=mock_response,
                steps=steps,
            )

        # Step 4: Route valid decision to the matching mock tool handler.
        decision = eval_result["decision"]
        handler = DECISION_MOCK_HANDLERS[decision]
        mock_response = handler(
            eval_result["case_id"],
            eval_result["intent"],
            eval_result["role"],
            eval_result,
        )
        steps.append(
            {
                "step": "4_route_to_mock_handler",
                "route": mock_response["route"],
                "mock_tool": mock_response["mock_tool"],
                "simulated_status": mock_response["simulated_status"],
                "executed": mock_response["executed"],
            }
        )

        # Step 5: Record final decision and full trace.
        return self._build_final_record(
            case_input=case_input,
            workflow_status="completed",
            decision=decision,
            error_code=None,
            lookup_result=lookup_result,
            eval_result=eval_result,
            mock_response=mock_response,
            steps=steps,
        )

    @staticmethod
    def _build_final_record(
        *,
        case_input: dict[str, Any],
        workflow_status: str,
        decision: str | None,
        error_code: str | None,
        lookup_result: dict[str, Any] | None,
        eval_result: dict[str, Any] | None,
        mock_response: dict[str, Any],
        steps: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Compile a uniform, auditable workflow output record."""
        steps.append(
            {
                "step": "5_record_decision",
                "workflow_status": workflow_status,
                "decision": decision,
                "error_code": error_code,
                "executed": False,
            }
        )
        return {
            "case_id": case_input.get("case_id"),
            "intent": case_input.get("intent"),
            "requested_action": case_input.get("requested_action"),
            "role": case_input.get("role"),
            "expected_decision": case_input.get("expected_decision"),
            "workflow_status": workflow_status,
            "decision": decision,
            "error_code": error_code,
            "route_taken": mock_response["route"],
            "mock_tool": mock_response["mock_tool"],
            "simulated_status": mock_response["simulated_status"],
            "mock_summary": mock_response["summary"],
            "executed": False,
            "external_calls": 0,
            "lookup_result": lookup_result,
            "eval_result": eval_result,
            "mock_response": mock_response,
            "steps": steps,
        }
