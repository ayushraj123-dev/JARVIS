"""Safe desktop action executor with auditable logging."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from jarvis.automation import media_controls, system_controls, window_manager
from jarvis.automation.action_validator import ActionValidator, ValidatedAction
from jarvis.automation.file_search import search_files
from jarvis.automation.system_controls import UnsupportedHardwareError
from jarvis.automation.windows_integration import (
    launch_application,
    launch_folder,
    launch_website,
)
from jarvis.core.logger import get_audit_logger
from jarvis.core.schemas import ActionResult, ActionStep, IntentType


class ActionExecutor:
    """Executes validated actions via safe Windows APIs and logs outcomes."""

    MAX_LOCAL_ACTIONS_PER_REQUEST = 3
    MAX_WORKSPACE_ACTIONS = 6

    def __init__(self, validator: ActionValidator) -> None:
        self.validator = validator
        self._audit = get_audit_logger()

    def execute_step(self, step: ActionStep) -> ActionResult:
        validated, err = self.validator.validate(step.intent, step.target, step.value)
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
            intent = action.intent

            if intent == IntentType.GET_TIME:
                now_str = datetime.now().strftime("%I:%M %p on %A, %B %d, %Y").lstrip("0")
                msg = f"It is currently {now_str}."
                self._audit.info("EXECUTED | intent=GET_TIME | target=clock | result=OK")
                return ActionResult(success=True, intent=intent, target="clock", message=msg)

            if intent == IntentType.OPEN_APP and action.resolved_target:
                launch_application(action.resolved_target)
                msg = f"Opening {action.canonical_name}."
                self._audit.info("EXECUTED | intent=OPEN_APP | target=%s | result=OK", action.canonical_name)
                return ActionResult(success=True, intent=intent, target=action.canonical_name, message=msg)

            if intent == IntentType.OPEN_FOLDER and action.resolved_folder:
                launch_folder(action.resolved_folder)
                msg = f"Opening {action.canonical_name} folder."
                self._audit.info("EXECUTED | intent=OPEN_FOLDER | target=%s | result=OK", action.canonical_name)
                return ActionResult(success=True, intent=intent, target=action.canonical_name, message=msg)

            if intent == IntentType.OPEN_WEBSITE and action.resolved_target:
                launch_website(action.resolved_target)
                msg = f"Opening {action.canonical_name}."
                self._audit.info("EXECUTED | intent=OPEN_WEBSITE | target=%s | result=OK", action.canonical_name)
                return ActionResult(success=True, intent=intent, target=action.canonical_name, message=msg)

            # System controls
            if intent == IntentType.SET_VOLUME and action.value is not None:
                pct = system_controls.set_volume(action.value)
                msg = f"Volume set to {pct}%."
                self._audit.info("EXECUTED | intent=SET_VOLUME | value=%d | result=OK", pct)
                return ActionResult(success=True, intent=intent, target=f"volume {pct}%", message=msg)

            if intent == IntentType.VOLUME_UP:
                pct = system_controls.change_volume(10)
                msg = f"Volume increased to {pct}%."
                self._audit.info("EXECUTED | intent=VOLUME_UP | value=%d | result=OK", pct)
                return ActionResult(success=True, intent=intent, target=f"volume {pct}%", message=msg)

            if intent == IntentType.VOLUME_DOWN:
                pct = system_controls.change_volume(-10)
                msg = f"Volume decreased to {pct}%."
                self._audit.info("EXECUTED | intent=VOLUME_DOWN | value=%d | result=OK", pct)
                return ActionResult(success=True, intent=intent, target=f"volume {pct}%", message=msg)

            if intent == IntentType.MUTE:
                system_controls.set_mute(True)
                self._audit.info("EXECUTED | intent=MUTE | result=OK")
                return ActionResult(success=True, intent=intent, target="mute", message="Audio muted.")

            if intent == IntentType.UNMUTE:
                system_controls.set_mute(False)
                self._audit.info("EXECUTED | intent=UNMUTE | result=OK")
                return ActionResult(success=True, intent=intent, target="unmute", message="Audio unmuted.")

            if intent == IntentType.GET_VOLUME:
                pct, muted = system_controls.get_volume()
                state = " (muted)" if muted else ""
                msg = f"Current volume is {pct}%{state}."
                self._audit.info("EXECUTED | intent=GET_VOLUME | value=%d | result=OK", pct)
                return ActionResult(success=True, intent=intent, target="volume", message=msg)

            if intent == IntentType.SET_BRIGHTNESS and action.value is not None:
                pct = system_controls.set_brightness(action.value)
                msg = f"Screen brightness set to {pct}%."
                self._audit.info("EXECUTED | intent=SET_BRIGHTNESS | value=%d | result=OK", pct)
                return ActionResult(success=True, intent=intent, target=f"brightness {pct}%", message=msg)

            if intent == IntentType.BRIGHTNESS_UP:
                pct = system_controls.change_brightness(10)
                msg = f"Screen brightness increased to {pct}%."
                self._audit.info("EXECUTED | intent=BRIGHTNESS_UP | value=%d | result=OK", pct)
                return ActionResult(success=True, intent=intent, target=f"brightness {pct}%", message=msg)

            if intent == IntentType.BRIGHTNESS_DOWN:
                pct = system_controls.change_brightness(-10)
                msg = f"Screen brightness decreased to {pct}%."
                self._audit.info("EXECUTED | intent=BRIGHTNESS_DOWN | value=%d | result=OK", pct)
                return ActionResult(success=True, intent=intent, target=f"brightness {pct}%", message=msg)

            if intent == IntentType.LOCK_PC:
                ok = system_controls.lock_workstation()
                self._audit.info("EXECUTED | intent=LOCK_PC | result=%s", "OK" if ok else "FAIL")
                return ActionResult(
                    success=ok,
                    intent=intent,
                    target="lock pc",
                    message="Locking Windows session." if ok else "Could not lock Windows session.",
                )

            if intent == IntentType.GET_BATTERY:
                msg = system_controls.get_battery_status()
                self._audit.info("EXECUTED | intent=GET_BATTERY | result=OK")
                return ActionResult(success=True, intent=intent, target="battery", message=msg)

            if intent == IntentType.GET_UPTIME:
                msg = system_controls.get_system_uptime()
                self._audit.info("EXECUTED | intent=GET_UPTIME | result=OK")
                return ActionResult(success=True, intent=intent, target="uptime", message=msg)

            # Media controls
            if intent in (IntentType.MEDIA_PLAY, IntentType.MEDIA_PAUSE):
                msg = media_controls.media_play_pause()
                self._audit.info("EXECUTED | intent=%s | result=OK", intent.value)
                return ActionResult(success=True, intent=intent, target=intent.value.lower(), message=msg)

            if intent == IntentType.MEDIA_NEXT:
                msg = media_controls.media_next_track()
                self._audit.info("EXECUTED | intent=MEDIA_NEXT | result=OK")
                return ActionResult(success=True, intent=intent, target="next track", message=msg)

            if intent == IntentType.MEDIA_PREVIOUS:
                msg = media_controls.media_previous_track()
                self._audit.info("EXECUTED | intent=MEDIA_PREVIOUS | result=OK")
                return ActionResult(success=True, intent=intent, target="previous track", message=msg)

            # Window management
            if intent == IntentType.MINIMIZE_ALL:
                msg = window_manager.minimize_all_windows()
                self._audit.info("EXECUTED | intent=MINIMIZE_ALL | result=OK")
                return ActionResult(success=True, intent=intent, target="minimize all", message=msg)

            if intent == IntentType.RESTORE_WINDOWS:
                msg = window_manager.restore_all_windows()
                self._audit.info("EXECUTED | intent=RESTORE_WINDOWS | result=OK")
                return ActionResult(success=True, intent=intent, target="restore windows", message=msg)

            if intent == IntentType.MAXIMIZE_WINDOW:
                msg = window_manager.maximize_active_window()
                self._audit.info("EXECUTED | intent=MAXIMIZE_WINDOW | result=OK")
                return ActionResult(success=True, intent=intent, target="maximize window", message=msg)

            if intent == IntentType.MINIMIZE_WINDOW:
                msg = window_manager.minimize_active_window()
                self._audit.info("EXECUTED | intent=MINIMIZE_WINDOW | result=OK")
                return ActionResult(success=True, intent=intent, target="minimize window", message=msg)

            if intent == IntentType.SWITCH_APP and action.resolved_target:
                msg = window_manager.switch_to_window(action.resolved_target)
                self._audit.info("EXECUTED | intent=SWITCH_APP | target=%s | result=OK", action.resolved_target)
                return ActionResult(success=True, intent=intent, target=action.resolved_target, message=msg)

            # Safe local file search
            if intent == IntentType.FILE_SEARCH and action.resolved_target:
                msg = self._run_file_search(action.resolved_target)
                self._audit.info("EXECUTED | intent=FILE_SEARCH | query=%s | result=OK", action.resolved_target)
                return ActionResult(success=True, intent=intent, target=action.resolved_target, message=msg)

            # Workspace profile launch
            if intent == IntentType.OPEN_WORKSPACE and action.resolved_target:
                steps = self.validator.workspace_registry.expand_steps(action.resolved_target)
                if not steps:
                    return ActionResult(
                        success=False,
                        intent=intent,
                        target=action.canonical_name,
                        message=f"Workspace '{action.canonical_name}' has no configured items.",
                    )
                sub_results = [self.execute_step(s) for s in steps[: self.MAX_WORKSPACE_ACTIONS]]
                ok_count = sum(1 for r in sub_results if r.success)
                msg = f"Workspace '{action.canonical_name}': launched {ok_count}/{len(sub_results)} items. " + " ".join(
                    r.message for r in sub_results
                )
                self._audit.info("EXECUTED | intent=OPEN_WORKSPACE | target=%s | ok=%d/%d", action.canonical_name, ok_count, len(sub_results))
                return ActionResult(
                    success=ok_count > 0,
                    intent=intent,
                    target=f"workspace:{action.canonical_name}",
                    message=msg.strip(),
                )

            return ActionResult(
                success=False,
                intent=intent,
                target=action.canonical_name,
                message="Unsupported action configuration.",
                error_code="UNSUPPORTED_ACTION",
            )
        except UnsupportedHardwareError as exc:
            self._audit.info("UNSUPPORTED | intent=%s | detail=%s", action.intent.value, exc)
            return ActionResult(
                success=False,
                intent=action.intent,
                target=action.canonical_name,
                message=str(exc),
                error_code="UNSUPPORTED_HARDWARE",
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

    def _run_file_search(self, raw_query: str) -> str:
        low = raw_query.lower()
        roots: list[Path] = []
        for alias in self.validator.folder_registry.list_aliases():
            res = self.validator.folder_registry.resolve(alias)
            if res is not None and res[2]:
                roots.append(res[1])

        modified_today = "today" in low
        ext = ".py" if "python" in low else None
        q = low
        for token in ("find my", "search for", "find", "search", "files", "file", "modified today", "today", "my", "python", "project"):
            q = q.replace(token, " ")
        q = " ".join(q.split())
        if "jarvis" in low and not q:
            q = "jarvis"

        matches = search_files(
            query=q,
            search_roots=roots,
            modified_today=modified_today,
            extension=ext,
            max_results=10,
            timeout_seconds=4.0,
        )
        if not matches:
            return f"No matching files found for '{raw_query}' in configured folders."
        preview = "\n".join(f"• {p}" for p in matches[:5])
        more = f"\n(...and {len(matches) - 5} more)" if len(matches) > 5 else ""
        return f"Found {len(matches)} match(es) for '{raw_query}':\n{preview}{more}"

    def execute_many(self, steps: list[ActionStep]) -> list[ActionResult]:
        """Deduplicate identical steps and cap local actions per request."""
        seen: set[tuple[IntentType, str, int | None]] = set()
        unique_steps: list[ActionStep] = []
        for step in steps:
            key = (step.intent, (step.target or "").strip().lower(), step.value)
            if key in seen:
                continue
            seen.add(key)
            unique_steps.append(step)
            if len(unique_steps) >= self.MAX_LOCAL_ACTIONS_PER_REQUEST:
                break
        return [self.execute_step(step) for step in unique_steps]
