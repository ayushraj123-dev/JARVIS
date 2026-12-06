"""Safe desktop action executor with auditable logging."""

from __future__ import annotations

from datetime import datetime

from jarvis.automation.action_validator import ActionValidator, ValidatedAction
from jarvis.automation.windows_integration import (
    launch_application,
    launch_folder,
    launch_website,
)
from jarvis.core.logger import get_audit_logger
from jarvis.core.schemas import ActionResult, ActionStep, IntentType


class ActionExecutor:
    """Executes validated actions via safe Windows APIs and logs outcomes."""

    def __init__(self, validator: ActionValidator) -> None:
        self.validator = validator
        self._audit = get_audit_logger()

    def execute_step(self, step: ActionStep) -> ActionResult:
        validated, err = self.validator.validate(step.intent, step.target)
        if validated is None:
            self._audit.info("DENIED | intent=%s | target=%s | reason=%s", step.intent.value, step.target, err)
            return ActionResult(
                success=False,
                intent=step.intent,
                target=step.target or "",
                message=err,
                error_code="VALIDATION_FAILED",
            )
        return self._run_validated(validated)

    def _run_validated(self, action: ValidatedAction) -> ActionResult:
        try:
            if action.intent == IntentType.GET_TIME:
                now_str = datetime.now().strftime("%I:%M %p on %A, %B %d, %Y").lstrip("0")
                msg = f"It is currently {now_str}."
                self._audit.info("EXECUTED | intent=GET_TIME | target=clock | result=OK")
                return ActionResult(success=True, intent=action.intent, target="clock", message=msg)

            if action.intent == IntentType.OPEN_APP and action.resolved_target:
                launch_application(action.resolved_target)
                msg = f"Opening {action.canonical_name}."
                self._audit.info("EXECUTED | intent=OPEN_APP | target=%s | result=OK", action.canonical_name)
                return ActionResult(
                    success=True,
                    intent=action.intent,
                    target=action.canonical_name,
                    message=msg,
                )

            if action.intent == IntentType.OPEN_FOLDER and action.resolved_folder:
                launch_folder(action.resolved_folder)
                msg = f"Opening {action.canonical_name} folder."
                self._audit.info("EXECUTED | intent=OPEN_FOLDER | target=%s | result=OK", action.canonical_name)
                return ActionResult(
                    success=True,
                    intent=action.intent,
                    target=action.canonical_name,
                    message=msg,
                )

            if action.intent == IntentType.OPEN_WEBSITE and action.resolved_target:
                launch_website(action.resolved_target)
                msg = f"Opening {action.canonical_name}."
                self._audit.info("EXECUTED | intent=OPEN_WEBSITE | target=%s | result=OK", action.canonical_name)
                return ActionResult(
                    success=True,
                    intent=action.intent,
                    target=action.canonical_name,
                    message=msg,
                )

            return ActionResult(
                success=False,
                intent=action.intent,
                target=action.canonical_name,
                message="Unsupported action configuration.",
                error_code="UNSUPPORTED_ACTION",
            )
        except Exception as exc:
            self._audit.info(
                "FAILED | intent=%s | target=%s | error=%s",
                action.intent.value,
                action.canonical_name,
                type(exc).__name__,
            )
            return ActionResult(
                success=False,
                intent=action.intent,
                target=action.canonical_name,
                message=f"Could not execute {action.canonical_name}: {exc}",
                error_code="EXECUTION_ERROR",
            )

    MAX_LOCAL_ACTIONS_PER_REQUEST = 3

    def execute_many(self, steps: list[ActionStep]) -> list[ActionResult]:
        """Deduplicate identical steps and cap local actions per request."""
        seen: set[tuple[IntentType, str]] = set()
        unique_steps: list[ActionStep] = []
        for step in steps:
            key = (step.intent, (step.target or "").strip().lower())
            if key in seen:
                continue
            seen.add(key)
            unique_steps.append(step)
            if len(unique_steps) >= self.MAX_LOCAL_ACTIONS_PER_REQUEST:
                break
        return [self.execute_step(step) for step in unique_steps]
