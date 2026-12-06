"""Natural language command router with offline fast-path and Pydantic-validated AI routing."""

from __future__ import annotations

import json
import logging
import re
from typing import Optional

from pydantic import ValidationError

from jarvis.ai.provider_base import AIProviderError, LLMProvider
from jarvis.ai.system_prompts import build_router_prompt
from jarvis.automation.app_registry import AppRegistry
from jarvis.automation.folder_registry import FolderRegistry
from jarvis.automation.website_registry import WebsiteRegistry
from jarvis.core.schemas import ActionStep, CommandDecision, IntentType

logger = logging.getLogger("jarvis.core.router")

_TIME_PATTERNS = re.compile(
    r"\b(what(?:'s| is) the time|current time|what time is it|tell me the time|time now)\b",
    re.IGNORECASE,
)
_LAUNCH_VERB_PREFIX = re.compile(
    r"^(?:please\s+|jarvis[,\s]+|can you\s+|could you\s+|would you\s+)*"
    r"(?:open|launch|start|run|bring up|show me|show|take me to|go to)\s+(.+)$",
    re.IGNORECASE,
)


def parse_decision_json(raw_text: str) -> Optional[CommandDecision]:
    """Safely parse and validate LLM JSON output into CommandDecision."""
    if not raw_text:
        return None
    cleaned = raw_text.strip()
    # Strip optional markdown code fences
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        data = json.loads(cleaned)
        return CommandDecision.model_validate(data)
    except (ValueError, ValidationError) as exc:
        logger.warning("Invalid router JSON from AI (%s)", type(exc).__name__)
        return None


class CommandRouter:
    """Interprets user text into structured CommandDecision objects."""

    def __init__(
        self,
        app_registry: AppRegistry,
        folder_registry: FolderRegistry,
        website_registry: Optional[WebsiteRegistry] = None,
    ) -> None:
        self.app_registry = app_registry
        self.folder_registry = folder_registry
        self.website_registry = website_registry or WebsiteRegistry()

    def interpret_local(
        self,
        user_text: str,
        allow_unknown_fallback: bool = True,
    ) -> Optional[CommandDecision]:
        """Fast, offline-capable pattern & registry matcher for direct commands."""
        text = user_text.strip()
        if not text:
            return None

        if _TIME_PATTERNS.search(text):
            return CommandDecision(intent=IntentType.GET_TIME, display_response="Checking the time.")

        # Support multi-action phrases joined by ' and ' or ' & '
        match = _LAUNCH_VERB_PREFIX.match(text)
        if not match:
            return None

        remainder = match.group(1).strip().rstrip(".!?")
        remainder = re.sub(r"\s+(?:for me|please)$", "", remainder, flags=re.IGNORECASE).strip()
        parts = [p.strip() for p in re.split(r"\s+(?:and|&)\s+", remainder) if p.strip()]
        # Clean leading verbs on secondary clauses (e.g. "open chrome and start vs code")
        cleaned_parts: list[str] = []
        for part in parts:
            sub_match = _LAUNCH_VERB_PREFIX.match(part)
            cleaned_part = sub_match.group(1).strip() if sub_match else part
            cleaned_part = re.sub(r"\s+(?:for me|please)$", "", cleaned_part, flags=re.IGNORECASE).strip()
            cleaned_parts.append(cleaned_part)

        steps: list[ActionStep] = []
        chat_parts: list[str] = []
        for idx, part in enumerate(cleaned_parts):
            step = self._classify_single_target(part)
            if step is not None:
                steps.append(step)
            elif idx > 0:
                # Secondary clause is conversational/AI (e.g. "Open Chrome and explain quantum computing")
                chat_parts.append(parts[idx])

        if not steps:
            if allow_unknown_fallback and len(cleaned_parts) == 1:
                target = cleaned_parts[0]
                if "folder" in target.lower() or "directory" in target.lower():
                    return CommandDecision(intent=IntentType.OPEN_FOLDER, target=target)
                return CommandDecision(intent=IntentType.OPEN_APP, target=target)
            return None

        chat_prompt = " and ".join(chat_parts).strip() if chat_parts else None
        if len(steps) == 1 and not chat_prompt:
            return CommandDecision(intent=steps[0].intent, target=steps[0].target)

        return CommandDecision(
            intent=IntentType.MULTI_ACTION,
            actions=steps,
            chat_prompt=chat_prompt,
        )

    def _classify_single_target(self, raw_target: str) -> Optional[ActionStep]:
        cleaned = raw_target.strip()
        for prefix in ("my ", "the "):
            if cleaned.lower().startswith(prefix):
                cleaned = cleaned[len(prefix) :].strip()

        if self.website_registry.resolve(cleaned) is not None:
            return ActionStep(intent=IntentType.OPEN_WEBSITE, target=cleaned)
        if self.folder_registry.resolve(cleaned) is not None:
            return ActionStep(intent=IntentType.OPEN_FOLDER, target=cleaned)
        if self.app_registry.resolve(cleaned) is not None:
            return ActionStep(intent=IntentType.OPEN_APP, target=cleaned)
        return None

    def interpret(
        self,
        user_text: str,
        provider: Optional[LLMProvider] = None,
    ) -> CommandDecision:
        """Route user input via local fast-path first, then AI structured classification."""
        local_decision = self.interpret_local(
            user_text,
            allow_unknown_fallback=(provider is None),
        )
        if local_decision is not None:
            return local_decision

        if provider is None:
            return CommandDecision(intent=IntentType.CHAT, display_response="")

        router_prompt = build_router_prompt(
            self.app_registry.list_keys(),
            self.folder_registry.list_aliases(),
            self.website_registry.list_keys(),
        )
        messages = [
            {"role": "system", "content": router_prompt},
            {"role": "user", "content": user_text},
        ]
        try:
            classify_fn = getattr(provider, "classify_structured", None)
            if callable(classify_fn):
                raw = classify_fn(
                    router_prompt,
                    user_text,
                    CommandDecision.model_json_schema(),
                )
            else:
                raw = provider.chat(messages)
            parsed = parse_decision_json(raw)
            if parsed is not None:
                return parsed
            # Controlled retry once with explicit correction hint
            retry_messages = messages + [
                {"role": "assistant", "content": raw},
                {"role": "user", "content": "Respond with ONLY valid JSON matching the schema."},
            ]
            raw_retry = provider.chat(retry_messages)
            parsed_retry = parse_decision_json(raw_retry)
            if parsed_retry is not None:
                return parsed_retry
            return CommandDecision(
                intent=IntentType.CLARIFY,
                clarification_question="I couldn't clearly parse that command. Could you rephrase what you'd like me to do?",
            )
        except AIProviderError:
            # Propagate provider errors so caller can inform user / fall back cleanly
            raise
