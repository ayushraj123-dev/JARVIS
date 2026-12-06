"""Main application controller integrating UI, Voice, AI, Command Router, and Automation."""

from __future__ import annotations

import logging
import sys
import threading
import uuid
from typing import Optional

from PySide6.QtCore import QObject, QThread, QTimer, Signal
from PySide6.QtWidgets import QApplication, QMessageBox

from jarvis.ai.conversation_manager import ConversationManager
from jarvis.ai.gemini_provider import GeminiProvider
from jarvis.ai.openai_compatible import OpenAICompatibleProvider
from jarvis.ai.provider_base import AIProviderError, LLMProvider
from jarvis.ai.system_prompts import JARVIS_PERSONALITY_PROMPT
from jarvis.automation.action_executor import ActionExecutor
from jarvis.automation.action_validator import ActionValidator
from jarvis.automation.app_registry import AppRegistry
from jarvis.automation.folder_registry import FolderRegistry
from jarvis.automation.voice_command_normalizer import VoiceCommandNormalizer
from jarvis.automation.website_registry import WebsiteRegistry
from jarvis.automation.workspace_registry import WorkspaceRegistry
from jarvis.core.command_router import CommandRouter
from jarvis.core.config import AppConfig, ConfigManager, WorkspaceProfileConfig
from jarvis.core.constants import (
    AssistantState,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_THINKING_LEVEL,
    PROVIDER_GEMINI,
    PROVIDER_OPENAI,
    PROVIDER_SHORT_NAMES,
)
from jarvis.core.logger import setup_logging
from jarvis.core.schemas import ActionResult, ActionStep, IntentType, RequestStatus
from jarvis.core.state_manager import StateManager
from jarvis.ui.main_window import MainWindow
from jarvis.ui.onboarding_dialog import OnboardingDialog
from jarvis.ui.styles.theme import STYLESHEET
from jarvis.utils.paths import get_data_dir
from jarvis.utils.security import delete_api_key, get_api_key, has_api_key, mask_secret, store_api_key
from jarvis.voice.audio_capture import (
    AudioDiagnostics,
    get_device_info,
    list_input_devices,
    preprocess_audio,
    test_microphone,
)
from jarvis.voice.audio_manager import AudioManager
from jarvis.voice.speech_recognition import SpeechRecognizer, TranscriptionResult, is_model_cached
from jarvis.voice.speech_synthesis import list_sapi_voices
from jarvis.voice.transcript_validator import validate_transcript

logger = logging.getLogger("jarvis.app")


class _ApiTestWorker(QThread):
    completed = Signal(bool, str)

    def __init__(
        self,
        provider_name: str,
        base_url: str,
        model: str,
        thinking_level: str,
        api_key: Optional[str],
    ) -> None:
        super().__init__()
        self._provider_name = provider_name
        self._base_url = base_url
        self._model = model
        self._thinking_level = thinking_level
        self._api_key = api_key

    def run(self) -> None:
        provider: LLMProvider
        if self._provider_name == PROVIDER_GEMINI:
            provider = GeminiProvider(
                api_key=self._api_key,
                model=self._model,
                thinking_level=self._thinking_level,
            )
        else:
            provider = OpenAICompatibleProvider(
                base_url=self._base_url,
                api_key=self._api_key,
                model=self._model,
            )
        ok, msg = provider.test_connection()
        self.completed.emit(ok, msg)


class _MicTestWorker(QThread):
    completed = Signal(bool, str)

    def __init__(self, device_index: Optional[int]) -> None:
        super().__init__()
        self._device_index = device_index

    def run(self) -> None:
        ok, msg = test_microphone(self._device_index)
        self.completed.emit(ok, msg)


class _MicCalibrationWorker(QThread):
    """Records 2.5s of audio, runs Whisper STT, and reports full audio/STT diagnostics."""

    completed = Signal(bool, str)

    def __init__(
        self,
        recognizer: SpeechRecognizer,
        device_index: Optional[int],
        model_size: str,
        language: str,
        vocabulary: str,
        prefer_gpu: bool,
        save_wav: bool,
    ) -> None:
        super().__init__()
        self._recognizer = recognizer
        self._device_index = device_index
        self._model_size = model_size
        self._language = language
        self._vocabulary = vocabulary
        self._prefer_gpu = prefer_gpu
        self._save_wav = save_wav

    def run(self) -> None:
        try:
            import sounddevice as sd
            import soundfile as sf

            dev_name, hw_sr, channels = get_device_info(self._device_index)
            frames = int(hw_sr * 2.5)
            rec = sd.rec(
                frames,
                samplerate=hw_sr,
                channels=channels,
                dtype="float32",
                device=self._device_index,
            )
            sd.wait()

            audio, diag = preprocess_audio(rec, orig_sr=hw_sr, device_name=dev_name)
            if audio.size < 1600 or diag.is_too_quiet:
                self.completed.emit(
                    False,
                    f"{dev_name} @ {hw_sr} Hz | Input too quiet (rms={diag.rms_level:.4f}, peak={diag.peak_level:.3f}).",
                )
                return

            if self._save_wav:
                wav_path = get_data_dir() / "calibration_test.wav"
                sf.write(str(wav_path), audio, 16000)

            res = self._recognizer.transcribe_detailed(
                audio,
                model_size=self._model_size,
                language=self._language,
                prefer_gpu=self._prefer_gpu,
                vocabulary=self._vocabulary,
                recording_id=diag.recording_id,
            )
            validation = validate_transcript(res.text, res.segments, diag)
            clip_warn = " [CLIPPING DETECTED]" if diag.is_clipped else ""
            seg_lines = "; ".join(
                f"#{s.segment_id}({s.start:.1f}-{s.end:.1f}s lp={s.avg_logprob:.2f}): {s.text!r}"
                for s in res.segments
            )
            summary = (
                f"Device: {dev_name} ({hw_sr} Hz, {channels}ch, {diag.duration_seconds:.2f}s) | "
                f"RMS={diag.rms_level:.4f}, Peak={diag.peak_level:.3f}{clip_warn}\n"
                f"Transcript: \"{res.text or '<empty>'}\" | Lang={res.detected_language} "
                f"(p={res.language_probability:.2f}) | {res.duration_seconds:.2f}s on {res.inference_device.upper()}\n"
                f"Validator: {'ACCEPTED' if validation.is_valid else 'REJECTED'} ({validation.reason})\n"
                f"Segments: {seg_lines or 'none'}"
            )
            self.completed.emit(validation.is_valid, summary)
        except Exception as exc:
            self.completed.emit(False, f"Calibration failed: {exc}")


class _LocalCommandWorker(QThread):
    """Independent worker for fast, local Windows actions (never blocked by AI)."""

    actions_completed = Signal(str, str, list)  # (request_id, user_text, list[ActionResult])
    worker_finished = Signal(str)

    def __init__(
        self,
        request_id: str,
        user_text: str,
        steps: list[ActionStep],
        executor: ActionExecutor,
    ) -> None:
        super().__init__()
        self.request_id = request_id
        self._user_text = user_text
        self._steps = steps
        self._executor = executor

    def run(self) -> None:
        results: list[ActionResult] = []
        try:
            results = self._executor.execute_many(self._steps)
        except Exception as exc:
            logger.exception("Unhandled error in local command worker")
            results = [
                ActionResult(
                    success=False,
                    intent=IntentType.CHAT,
                    target="local_action",
                    message=f"Local action error: {exc}",
                    error_code="EXECUTION_ERROR",
                )
            ]
        finally:
            self.actions_completed.emit(self.request_id, self._user_text, results)
            self.worker_finished.emit(self.request_id)


class _AIRequestWorker(QThread):
    """Background worker for AI interpretation, chat, and streaming with unique request_id."""

    stream_started = Signal(str)
    stream_chunk = Signal(str, str)
    stream_finished = Signal(str, str)
    response_ready = Signal(str, str)
    action_reported = Signal(str, str, bool, str)
    history_recorded = Signal(str, str, str)
    error_occurred = Signal(str, str)
    request_finished = Signal(str, str)  # (request_id, RequestStatus.value)

    def __init__(
        self,
        request_id: str,
        user_text: str,
        router: CommandRouter,
        executor: ActionExecutor,
        conversation: ConversationManager,
        provider: Optional[LLMProvider],
        stream: bool,
    ) -> None:
        super().__init__()
        self.request_id = request_id
        self._user_text = user_text
        self._router = router
        self._executor = executor
        self._conversation = conversation
        self._provider = provider
        self._stream = stream
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        terminal_status = RequestStatus.ERROR
        try:
            if self._cancel_event.is_set():
                terminal_status = RequestStatus.CANCELLED
                return

            decision = self._router.interpret(self._user_text, provider=self._provider)

            if self._cancel_event.is_set():
                terminal_status = RequestStatus.CANCELLED
                return

            if decision.intent == IntentType.CLARIFY:
                q = decision.clarification_question or "Could you clarify what you would like me to open?"
                self._conversation.add_user_message(self._user_text)
                self._conversation.add_assistant_message(q)
                self.history_recorded.emit(self._user_text, "CLARIFY", "Clarification requested")
                self.response_ready.emit(self.request_id, q)
                terminal_status = RequestStatus.SUCCESS
                return

            if decision.intent in (
                IntentType.OPEN_APP,
                IntentType.OPEN_FOLDER,
                IntentType.OPEN_WEBSITE,
                IntentType.GET_TIME,
            ):
                step = ActionStep(intent=decision.intent, target=decision.target)
                result = self._executor.execute_step(step)
                self._emit_action_results([result])
                terminal_status = RequestStatus.SUCCESS
                return

            if decision.intent == IntentType.MULTI_ACTION and not decision.chat_prompt:
                steps = decision.actions or []
                if not steps:
                    self.response_ready.emit(self.request_id, "I didn't detect any specific actions to run.")
                    terminal_status = RequestStatus.SUCCESS
                    return
                results = self._executor.execute_many(steps)
                self._emit_action_results(results)
                terminal_status = RequestStatus.SUCCESS
                return

            # Ordinary CHAT (or remaining chat_prompt)
            if self._provider is None:
                offline_msg = (
                    "I'm currently in offline mode because no AI API key is configured. "
                    "You can still ask me to open approved apps or folders (e.g., 'Open Chrome', "
                    "'Open Downloads'), or configure an API key in Settings."
                )
                self._conversation.add_user_message(self._user_text)
                self._conversation.add_assistant_message(offline_msg)
                self.history_recorded.emit(self._user_text, "CHAT (Offline)", "Offline notice")
                self.response_ready.emit(self.request_id, offline_msg)
                terminal_status = RequestStatus.SUCCESS
                return

            self._conversation.add_user_message(self._user_text)
            messages = self._conversation.build_messages(JARVIS_PERSONALITY_PROMPT)

            if self._stream:
                self.stream_started.emit(self.request_id)
                chunks: list[str] = []
                for chunk in self._provider.stream_chat(messages):
                    if self._cancel_event.is_set():
                        terminal_status = RequestStatus.CANCELLED
                        return
                    chunks.append(chunk)
                    self.stream_chunk.emit(self.request_id, chunk)
                full_reply = "".join(chunks).strip()
                if not full_reply:
                    full_reply = "I received an empty response from the AI provider."
                self._conversation.add_assistant_message(full_reply)
                self.history_recorded.emit(self._user_text, "CHAT", "Completed")
                self.stream_finished.emit(self.request_id, full_reply)
                terminal_status = RequestStatus.SUCCESS
            else:
                full_reply = self._provider.chat(messages)
                if self._cancel_event.is_set():
                    terminal_status = RequestStatus.CANCELLED
                    return
                self._conversation.add_assistant_message(full_reply)
                self.history_recorded.emit(self._user_text, "CHAT", "Completed")
                self.response_ready.emit(self.request_id, full_reply)
                terminal_status = RequestStatus.SUCCESS

        except AIProviderError as exc:
            if not self._cancel_event.is_set():
                self.history_recorded.emit(self._user_text, "AI_ERROR", "Failed")
                self.error_occurred.emit(self.request_id, str(exc))
            terminal_status = RequestStatus.CANCELLED if self._cancel_event.is_set() else RequestStatus.ERROR
        except Exception as exc:
            logger.exception("Unhandled error in AI request worker")
            if not self._cancel_event.is_set():
                self.error_occurred.emit(self.request_id, f"Unexpected error: {exc}")
            terminal_status = RequestStatus.CANCELLED if self._cancel_event.is_set() else RequestStatus.ERROR
        finally:
            self.request_finished.emit(self.request_id, terminal_status.value)

    def _emit_action_results(self, results: list[ActionResult]) -> None:
        summary_lines: list[str] = []
        for res in results:
            self.action_reported.emit(
                self.request_id,
                res.target or res.intent.value,
                res.success,
                res.message,
            )
            self.history_recorded.emit(
                self._user_text,
                f"{res.intent.value}: {res.target}",
                "OK" if res.success else "Denied/Failed",
            )
            summary_lines.append(res.message)

        final_msg = " ".join(summary_lines).strip()
        self._conversation.add_user_message(self._user_text)
        self._conversation.add_assistant_message(final_msg)
        self.response_ready.emit(self.request_id, final_msg)


class JarvisController(QObject):
    """Coordinates all J.A.R.V.I.S. subsystems and binds them to MainWindow."""

    def __init__(self, window: MainWindow, config_manager: ConfigManager) -> None:
        super().__init__(window)
        self.window = window
        self.config_manager = config_manager
        self.config: AppConfig = config_manager.config

        self.state_manager = StateManager(self)
        self.conversation = ConversationManager(self.config.ui.max_history_messages)

        self.app_registry = AppRegistry(custom_apps=self.config.automation.custom_apps)
        self.folder_registry = FolderRegistry(custom_folders=self.config.automation.custom_folders)
        self.website_registry = WebsiteRegistry(custom_websites=self.config.automation.custom_websites)
        self.workspace_registry = WorkspaceRegistry(profiles=self.config.automation.workspaces)
        self.validator = ActionValidator(
            self.app_registry,
            self.folder_registry,
            self.website_registry,
            self.workspace_registry,
        )
        self.executor = ActionExecutor(self.validator)
        self.router = CommandRouter(
            self.app_registry,
            self.folder_registry,
            self.website_registry,
            self.workspace_registry,
        )
        self.voice_normalizer = VoiceCommandNormalizer(
            self.app_registry,
            self.folder_registry,
            self.website_registry,
        )

        self.audio_manager = AudioManager(self.config.voice, self)
        self._ai_worker: Optional[_AIRequestWorker] = None
        self._stale_ai_workers: list[_AIRequestWorker] = []
        self._local_workers: list[_LocalCommandWorker] = []
        self._api_test_worker: Optional[_ApiTestWorker] = None
        self._mic_test_worker: Optional[_MicTestWorker] = None
        self._mic_cal_worker: Optional[_MicCalibrationWorker] = None

        self.is_processing: bool = False
        self.active_request_id: Optional[str] = None
        self._retired_request_ids: set[str] = set()
        self._processed_recording_ids: set[str] = set()
        self._last_failed_ai_input: str = ""

        self._timeout_timer = QTimer(self)
        self._timeout_timer.setSingleShot(True)
        self._timeout_timer.timeout.connect(self._on_ai_request_timeout)

        self._wire_signals()
        self._refresh_ui_from_config()

    def _wire_signals(self) -> None:
        # State -> Reactor Core & Control Bar
        self.state_manager.state_changed.connect(self.window.dashboard.core_widget.set_state)
        self.state_manager.state_changed.connect(lambda state, _d: self.window.control_bar.set_status(state))

        # Control Bar & Chat & Dashboard inputs
        self.window.control_bar.toggle_listen_requested.connect(self.audio_manager.toggle_listening)
        self.window.control_bar.stop_speaking_requested.connect(self.audio_manager.stop_speaking)
        self.window.control_bar.cancel_request_requested.connect(self.cancel_active_ai_request)
        self.window.control_bar.text_submitted.connect(self.handle_user_input)
        self.window.chat_panel.message_submitted.connect(self.handle_user_input)
        self.window.dashboard.quick_command_clicked.connect(self.handle_user_input)

        # Conversation controls
        self.window.chat_panel.retry_requested.connect(self._retry_last_input)
        self.window.chat_panel.clear_requested.connect(self.conversation.clear)
        self.window.chat_panel.new_conversation_requested.connect(self._new_conversation)

        # Voice Engine -> UI & Router
        self.audio_manager.recording_started.connect(self._on_recording_started)
        self.audio_manager.recording_stopped.connect(self._on_recording_stopped)
        self.audio_manager.audio_level.connect(self.window.dashboard.core_widget.set_audio_level)
        self.audio_manager.audio_level.connect(self.window.control_bar.set_audio_level)
        self.audio_manager.transcription_detailed.connect(self._on_transcription_detailed)
        self.audio_manager.transcription_error.connect(self._on_voice_error)
        self.audio_manager.model_progress.connect(self.window.telemetry_panel.add_activity)
        self.audio_manager.tts_started.connect(
            lambda: self.state_manager.set_state(AssistantState.SPEAKING, "Speaking response")
        )
        self.audio_manager.tts_finished.connect(self._on_tts_finished)

        # Shortcuts / Desktop Control management
        self.window.shortcuts_panel.app_added.connect(self._add_custom_app)
        self.window.shortcuts_panel.app_removed.connect(self._remove_custom_app)
        self.window.shortcuts_panel.folder_added.connect(self._add_custom_folder)
        self.window.shortcuts_panel.folder_removed.connect(self._remove_custom_folder)
        self.window.shortcuts_panel.website_added.connect(self._add_custom_website)
        self.window.shortcuts_panel.website_removed.connect(self._remove_custom_website)
        self.window.shortcuts_panel.workspace_added.connect(self._add_workspace)
        self.window.shortcuts_panel.workspace_removed.connect(self._remove_workspace)
        self.window.shortcuts_panel.workspace_launch_requested.connect(
            lambda name: self.handle_user_input(f"Open {name} workspace")
        )
        self.window.shortcuts_panel.command_requested.connect(self.handle_user_input)

        # Settings
        self.window.settings_panel.save_requested.connect(self._save_settings)
        self.window.settings_panel.save_api_key_requested.connect(self._save_single_api_key)
        self.window.settings_panel.delete_api_key_requested.connect(self._delete_api_key)
        self.window.settings_panel.provider_changed.connect(self._on_settings_provider_changed)
        self.window.settings_panel.test_api_requested.connect(self._test_api_connection)
        self.window.settings_panel.test_mic_requested.connect(self._test_microphone)
        self.window.settings_panel.calibrate_mic_requested.connect(self._calibrate_microphone)

    def _refresh_ui_from_config(self) -> None:
        mics = list_input_devices()
        voices = list_sapi_voices()
        key_present = has_api_key(self.config.ai.provider_name)
        masked = mask_secret("configured" if key_present else None)

        self.window.settings_panel.load_config(self.config, masked, mics, voices)
        self.window.shortcuts_panel.populate(
            self.app_registry.list_table_rows(),
            self.folder_registry.list_table_rows(),
            self.website_registry.list_table_rows(),
            self.workspace_registry.list_table_rows(),
        )
        self.window.dashboard.core_widget.set_animations_enabled(
            self.config.ui.animations_enabled,
            self.config.ui.animation_fps,
        )
        self.window.telemetry_panel.update_ai_info(
            PROVIDER_SHORT_NAMES.get(self.config.ai.provider_name, self.config.ai.provider_name),
            self.config.ai.model,
            "Not Configured" if not key_present else "Unverified",
        )
        mic_status = "Detected" if len(mics) > 1 else "Default / None"
        self.window.telemetry_panel.update_audio_info(mic_status, self.config.voice.tts_voice_name)

    def _new_conversation(self) -> None:
        self.conversation.clear()
        self.window.chat_panel.clear_messages()
        self.window.dashboard.clear_feed()
        self.window.telemetry_panel.add_activity("Started new conversation")

    def _on_recording_started(self) -> None:
        self.window.control_bar.set_listening(True)
        self.state_manager.set_state(AssistantState.LISTENING, "Listening...")
        self.window.telemetry_panel.add_activity("Listening to microphone")

    def _on_recording_stopped(self) -> None:
        self.window.control_bar.set_listening(False)
        self.state_manager.set_state(AssistantState.PROCESSING, "Transcribing speech...")

    def _on_transcription_detailed(self, result: TranscriptionResult, diag: AudioDiagnostics) -> None:
        if diag.recording_id and diag.recording_id in self._processed_recording_ids:
            logger.warning("Duplicate transcription ignored for recording_id=%s", diag.recording_id)
            return
        if diag.recording_id:
            self._processed_recording_ids.add(diag.recording_id)

        raw_text = result.text.strip()
        self.window.telemetry_panel.add_activity(
            f"STT ({result.model_name}/{result.inference_device}): "
            f"lang={result.detected_language}({result.language_probability:.2f}) "
            f"{result.duration_seconds:.2f}s | rms={diag.rms_level:.3f}"
        )

        validation = validate_transcript(raw_text, result.segments, diag)
        if not validation.is_valid:
            msg = f"Transcription rejected ({validation.reason}). Please repeat your command."
            self.window.dashboard.add_feed_entry("HEARD", f'"{raw_text}"' if raw_text else "<empty>", "#FFB300")
            self.window.dashboard.add_feed_entry("SYSTEM", msg, "#FF5252")
            self.window.chat_panel.append_error(msg)
            self.window.telemetry_panel.add_activity(f"STT rejected: {validation.reason}")
            self.state_manager.set_state(AssistantState.IDLE, "Repeat command")
            return

        # Always preserve and display original Whisper transcript
        self.window.dashboard.add_feed_entry("HEARD", f'"{raw_text}"', "#90CAF9")

        norm = self.voice_normalizer.normalize(raw_text)
        if norm is not None:
            if norm.status == "UNCERTAIN":
                msg = norm.clarification_question or "Sorry, could you repeat the command?"
                self.window.chat_panel.append_user_message(raw_text)
                self.window.chat_panel.append_assistant_message(msg)
                self.window.dashboard.add_feed_entry("J.A.R.V.I.S.", msg, "#FFB300")
                self.state_manager.set_state(AssistantState.IDLE, "Clarification needed")
                self.audio_manager.speak(msg)
                return

            if norm.status == "CLARIFY":
                msg = norm.clarification_question or "Did you mean a different command?"
                self.window.chat_panel.append_user_message(raw_text)
                self.window.chat_panel.append_assistant_message(msg)
                self.window.dashboard.add_feed_entry("J.A.R.V.I.S.", msg, "#FFB300")
                self.state_manager.set_state(AssistantState.IDLE, "Clarification needed")
                self.audio_manager.speak(msg)
                return

            if norm.status == "RESOLVED" and norm.intent is not None and norm.target_key:
                self.window.dashboard.add_feed_entry(
                    "INTERPRETED",
                    f'"{norm.interpreted_command}" ({norm.intent.value} -> {norm.target_key})',
                    "#00E5FF",
                )
                self.window.chat_panel.append_user_message(f'{raw_text}  [Interpreted: {norm.interpreted_command}]')
                self._dispatch_local_actions(
                    norm.interpreted_command,
                    [ActionStep(intent=norm.intent, target=norm.target_key)],
                )
                return

        self.handle_user_input(raw_text)

    def _on_voice_error(self, message: str) -> None:
        self.window.control_bar.set_listening(False)
        self.state_manager.set_state(AssistantState.ERROR, message)
        self.window.chat_panel.append_error(message)
        self.window.telemetry_panel.add_activity(message)

    def _on_tts_finished(self) -> None:
        if not self.audio_manager.is_recording:
            self.state_manager.set_state(AssistantState.IDLE, "System Ready")

    def _build_provider(self) -> Optional[LLMProvider]:
        api_key = get_api_key(self.config.ai.provider_name)
        if not api_key:
            return None
        if self.config.ai.provider_name == PROVIDER_GEMINI:
            return GeminiProvider(
                api_key=api_key,
                model=self.config.ai.model,
                thinking_level=self.config.ai.thinking_level,
                max_tokens=self.config.ai.max_tokens,
                timeout_seconds=self.config.ai.timeout_seconds,
            )
        return OpenAICompatibleProvider(
            base_url=self.config.ai.base_url,
            api_key=api_key,
            model=self.config.ai.model,
            temperature=self.config.ai.temperature,
            max_tokens=self.config.ai.max_tokens,
            timeout_seconds=self.config.ai.timeout_seconds,
        )

    def handle_user_input(self, text: str) -> None:
        cleaned = text.strip()
        if not cleaned:
            return

        self.window.chat_panel.append_user_message(cleaned)
        self.window.dashboard.add_feed_entry("YOU", cleaned, "#7C4DFF")

        lower = cleaned.lower().strip(".!?")
        # 1. Local conversational controls
        if lower in {"stop", "stop speaking", "be quiet", "cancel speech", "silence"}:
            self.audio_manager.stop_speaking()
            if not self.is_processing:
                self.state_manager.set_state(AssistantState.IDLE, "Speech stopped")
            self.window.chat_panel.append_assistant_message("Speech stopped.")
            return

        if lower in {"repeat", "repeat that", "say that again"}:
            last = self.conversation.last_assistant_response
            reply = last if last else "I haven't said anything to repeat yet."
            self.window.chat_panel.append_assistant_message(reply)
            self.window.dashboard.add_feed_entry("J.A.R.V.I.S.", reply, "#00E5FF")
            self.audio_manager.speak(reply)
            return

        # 2. Local fast-path intent resolution (ALWAYS bypasses Gemini for unambiguous local commands)
        provider = self._build_provider()
        local_decision = self.router.interpret_local(cleaned, allow_unknown_fallback=(provider is None))

        if local_decision is not None:
            if local_decision.intent == IntentType.LOCK_PC:
                confirm = QMessageBox.question(
                    self.window,
                    "Confirm Lock Session",
                    "Are you sure you want to lock your Windows session?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if confirm != QMessageBox.StandardButton.Yes:
                    self.window.chat_panel.append_assistant_message("Lock PC cancelled.")
                    self.window.shortcuts_panel.set_action_result(False, "Lock PC cancelled by user.")
                    return
                self._dispatch_local_actions(cleaned, [ActionStep(intent=IntentType.LOCK_PC)])
                return

            if local_decision.intent == IntentType.MULTI_ACTION:
                if local_decision.actions:
                    self._dispatch_local_actions(cleaned, local_decision.actions)
                if local_decision.chat_prompt:
                    self._dispatch_ai_request(local_decision.chat_prompt, provider)
                return

            if local_decision.intent not in (IntentType.CHAT, IntentType.CLARIFY):
                steps = [
                    ActionStep(
                        intent=local_decision.intent,
                        target=local_decision.target,
                        value=local_decision.value,
                    )
                ]
                self._dispatch_local_actions(cleaned, steps)
                return

        # 3. AI Request Path (independent of local command execution)
        self._dispatch_ai_request(cleaned, provider)

    def _dispatch_local_actions(self, user_text: str, steps: list[ActionStep]) -> None:
        req_id = f"local-{uuid.uuid4().hex[:8]}"
        if not self.is_processing:
            self.state_manager.set_state(AssistantState.PROCESSING, "Executing local command...")

        worker = _LocalCommandWorker(req_id, user_text, steps, self.executor)
        self._local_workers.append(worker)
        worker.actions_completed.connect(self._on_local_actions_completed)
        worker.worker_finished.connect(lambda rid, w=worker: self._cleanup_local_worker(w))
        worker.start()

    def _cleanup_local_worker(self, worker: _LocalCommandWorker) -> None:
        if worker in self._local_workers:
            self._local_workers.remove(worker)

    def _on_local_actions_completed(self, _req_id: str, user_text: str, results: list[ActionResult]) -> None:
        summary_lines: list[str] = []
        for res in results:
            self.window.chat_panel.append_action_status(res.target or res.intent.value, res.success, res.message)
            self.window.history_panel.add_entry(
                user_text,
                f"{res.intent.value}: {res.target}",
                "OK" if res.success else "Denied/Failed",
            )
            self.window.telemetry_panel.add_activity(f"{'OK' if res.success else 'ERR'}: {res.target}")
            summary_lines.append(res.message)

        final_msg = " ".join(summary_lines).strip()
        succeeded_targets = [r.target for r in results if r.success and r.target]
        if succeeded_targets:
            self.window.telemetry_panel.set_last_command(", ".join(succeeded_targets))
        if final_msg:
            self.window.shortcuts_panel.set_action_result(all(r.success for r in results), final_msg)
            self._conversation_record_local(user_text, final_msg)
            self.window.chat_panel.append_assistant_message(final_msg)
            self.window.dashboard.add_feed_entry("J.A.R.V.I.S.", final_msg, "#00E5FF")
            if all(r.success for r in results):
                self.window.dashboard.add_feed_entry("SYSTEM", "Action completed successfully.", "#00E676")
            self.audio_manager.speak(final_msg)

        if not self.is_processing:
            self.state_manager.set_state(AssistantState.IDLE, "System Ready")

    def _conversation_record_local(self, user_text: str, assistant_text: str) -> None:
        self.conversation.add_user_message(user_text)
        self.conversation.add_assistant_message(assistant_text)

    def _dispatch_ai_request(self, user_text: str, provider: Optional[LLMProvider]) -> None:
        if self.is_processing:
            self.window.chat_panel.append_error(
                "An AI request is already in progress. Use 'Cancel Request' to cancel it, "
                "or run local commands like 'Open Downloads'."
            )
            return

        req_id = f"ai-{uuid.uuid4().hex[:8]}"
        self.is_processing = True
        self.active_request_id = req_id
        self.window.control_bar.set_ai_processing(True)
        self.state_manager.set_state(AssistantState.PROCESSING, "Thinking...")

        timeout_ms = max(5000, int(self.config.ai.timeout_seconds * 1000))
        self._timeout_timer.start(timeout_ms)

        worker = _AIRequestWorker(
            request_id=req_id,
            user_text=user_text,
            router=self.router,
            executor=self.executor,
            conversation=self.conversation,
            provider=provider,
            stream=self.config.ai.stream_responses,
        )
        self._ai_worker = worker
        worker.stream_started.connect(self._on_stream_started)
        worker.stream_chunk.connect(self._on_stream_chunk)
        worker.stream_finished.connect(self._on_stream_finished)
        worker.response_ready.connect(self._on_response_ready)
        worker.action_reported.connect(self._on_action_reported)
        worker.history_recorded.connect(self.window.history_panel.add_entry)
        worker.error_occurred.connect(self._on_assistant_error)
        worker.request_finished.connect(self._on_ai_request_finished)
        worker.finished.connect(lambda w=worker: self._cleanup_stale_worker(w))
        worker.start()

    def _cleanup_stale_worker(self, worker: _AIRequestWorker) -> None:
        if worker in self._stale_ai_workers:
            self._stale_ai_workers.remove(worker)
        if self._ai_worker is worker:
            self._ai_worker = None

    def _is_current_request(self, request_id: str) -> bool:
        return (
            request_id == self.active_request_id
            and request_id not in self._retired_request_ids
        )

    def _release_ai_processing_lock(self) -> None:
        self._timeout_timer.stop()
        self.is_processing = False
        self.active_request_id = None
        self.window.control_bar.set_ai_processing(False)

    def cancel_active_ai_request(self) -> None:
        if not self.is_processing or not self.active_request_id:
            return
        req_id = self.active_request_id
        self._retired_request_ids.add(req_id)
        if self._ai_worker is not None:
            self._last_failed_ai_input = self._ai_worker._user_text
            self._ai_worker.cancel()
            self._stale_ai_workers.append(self._ai_worker)
        self._release_ai_processing_lock()
        self.window.chat_panel.finish_assistant_stream()
        self.window.chat_panel.append_error("Request cancelled locally. You may send a new command.")
        self.window.dashboard.add_feed_entry("SYSTEM", "Request cancelled.", "#FFB300")
        self.window.telemetry_panel.add_activity("AI request cancelled")
        self.state_manager.set_state(AssistantState.IDLE, "System Ready")

    def _on_ai_request_timeout(self) -> None:
        if not self.is_processing or not self.active_request_id:
            return
        req_id = self.active_request_id
        self._retired_request_ids.add(req_id)
        if self._ai_worker is not None:
            self._last_failed_ai_input = self._ai_worker._user_text
            self._ai_worker.cancel()
            self._stale_ai_workers.append(self._ai_worker)
        self._release_ai_processing_lock()
        msg = "Request timed out. You can retry or continue using local commands."
        self.window.chat_panel.finish_assistant_stream()
        self.window.chat_panel.append_error(msg)
        self.window.dashboard.add_feed_entry("SYSTEM", msg, "#FF5252")
        self.window.telemetry_panel.update_ai_info(
            PROVIDER_SHORT_NAMES.get(self.config.ai.provider_name, self.config.ai.provider_name),
            self.config.ai.model,
            "Network Error",
        )
        self.window.telemetry_panel.add_activity("AI request timed out")
        self.state_manager.set_state(AssistantState.IDLE, "System Ready")

    def _on_stream_started(self, request_id: str) -> None:
        if self._is_current_request(request_id):
            self.window.chat_panel.start_assistant_stream()

    def _on_stream_chunk(self, request_id: str, chunk: str) -> None:
        if self._is_current_request(request_id):
            self.window.chat_panel.append_assistant_chunk(chunk)

    def _on_stream_finished(self, request_id: str, full_text: str) -> None:
        if not self._is_current_request(request_id):
            return
        self._last_failed_ai_input = ""
        self.window.chat_panel.finish_assistant_stream()
        self.window.dashboard.add_feed_entry("J.A.R.V.I.S.", full_text, "#00E5FF")
        self.window.telemetry_panel.update_ai_info(
            PROVIDER_SHORT_NAMES.get(self.config.ai.provider_name, self.config.ai.provider_name),
            self.config.ai.model,
            "Connected",
        )
        self.state_manager.set_state(AssistantState.IDLE, "System Ready")
        self.audio_manager.speak(full_text)

    def _on_response_ready(self, request_id: str, text: str) -> None:
        if not self._is_current_request(request_id):
            return
        self._last_failed_ai_input = ""
        self.window.chat_panel.append_assistant_message(text)
        self.window.dashboard.add_feed_entry("J.A.R.V.I.S.", text, "#00E5FF")
        if self._build_provider() is not None:
            self.window.telemetry_panel.update_ai_info(
                PROVIDER_SHORT_NAMES.get(self.config.ai.provider_name, self.config.ai.provider_name),
                self.config.ai.model,
                "Connected",
            )
        self.state_manager.set_state(AssistantState.IDLE, "System Ready")
        self.audio_manager.speak(text)

    def _on_action_reported(self, request_id: str, target: str, success: bool, detail: str) -> None:
        if not self._is_current_request(request_id):
            return
        self.window.chat_panel.append_action_status(target, success, detail)
        self.window.telemetry_panel.add_activity(f"{'OK' if success else 'ERR'}: {target}")

    def _on_ai_request_finished(self, request_id: str, status_str: str) -> None:
        if not self._is_current_request(request_id):
            return
        self._release_ai_processing_lock()
        if status_str in (RequestStatus.CANCELLED.value, RequestStatus.TIMEOUT.value):
            self.state_manager.set_state(AssistantState.IDLE, "System Ready")

    def _retry_last_input(self) -> None:
        if self.is_processing:
            self.window.chat_panel.append_error("An AI request is already active. Please wait or cancel it.")
            return
        if self._last_failed_ai_input:
            target = self._last_failed_ai_input
            self._last_failed_ai_input = ""
            self.handle_user_input(target)
        else:
            self.window.chat_panel.append_error("No failed AI request to retry.")

    @staticmethod
    def _classify_api_status(message: str) -> str:
        low = message.lower()
        if "400" in low or "invalid request" in low or "bad request" in low:
            return "Invalid Request"
        if "401" in low or "authentication" in low or "unauthorized" in low or "invalid api key" in low:
            return "Authentication Error"
        if "403" in low or "permission" in low:
            return "Permission Error"
        if "429" in low or "rate limit" in low or "quota" in low:
            return "Rate Limited"
        if "404" in low or "not found" in low:
            return "Model Unavailable"
        if "500" in low or "503" in low or "unavailable" in low or "internal provider" in low:
            return "Service Unavailable"
        if "no " in low and "api key" in low:
            return "Not Configured"
        return "Network Error"

    def _on_assistant_error(self, request_id: str, message: str) -> None:
        if not self._is_current_request(request_id):
            return
        if self._ai_worker is not None:
            self._last_failed_ai_input = self._ai_worker._user_text
        self.state_manager.set_state(AssistantState.ERROR, "AI Provider Error")
        self.window.telemetry_panel.update_ai_info(
            PROVIDER_SHORT_NAMES.get(self.config.ai.provider_name, self.config.ai.provider_name),
            self.config.ai.model,
            self._classify_api_status(message),
        )
        friendly = f"{message} Your other desktop commands are still available."
        self.window.chat_panel.append_error(friendly)
        self.window.dashboard.add_feed_entry("SYSTEM", friendly, "#FF5252")
        self.window.telemetry_panel.add_activity(message)
        QTimer.singleShot(3000, self._recover_from_error)

    def _recover_from_error(self) -> None:
        if not self.is_processing and self.state_manager.state == AssistantState.ERROR:
            self.state_manager.set_state(AssistantState.IDLE, "System Ready")

    def _refresh_desktop_control_tables(self) -> None:
        self.window.shortcuts_panel.populate(
            self.app_registry.list_table_rows(),
            self.folder_registry.list_table_rows(),
            self.website_registry.list_table_rows(),
            self.workspace_registry.list_table_rows(),
        )

    def _add_custom_website(self, alias: str, url: str) -> None:
        try:
            key = self.website_registry.add_custom_website(alias, url)
            self.config.automation.custom_websites[alias.strip()] = url.strip()
            self.config_manager.save(self.config)
            self._refresh_desktop_control_tables()
            self.window.shortcuts_panel.set_action_result(True, f"Added website shortcut '{key}'.")
        except ValueError as exc:
            self.window.shortcuts_panel.set_action_result(False, str(exc))

    def _remove_custom_website(self, key: str) -> None:
        if self.website_registry.remove_custom_website(key):
            self.config.automation.custom_websites = {
                k: v for k, v in self.config.automation.custom_websites.items() if k.lower().replace(" ", "_") != key
            }
            self.config_manager.save(self.config)
            self._refresh_desktop_control_tables()
            self.window.shortcuts_panel.set_action_result(True, f"Removed website shortcut '{key}'.")

    def _add_workspace(self, name: str, apps_csv: str, folders_csv: str, webs_csv: str) -> None:
        profile = WorkspaceProfileConfig(
            apps=[x.strip() for x in apps_csv.split(",") if x.strip()],
            folders=[x.strip() for x in folders_csv.split(",") if x.strip()],
            websites=[x.strip() for x in webs_csv.split(",") if x.strip()],
        )
        key = self.workspace_registry.add_profile(name, profile)
        self.config.automation.workspaces[key] = profile
        self.config_manager.save(self.config)
        self._refresh_desktop_control_tables()
        self.window.shortcuts_panel.set_action_result(True, f"Saved workspace profile '{key}'.")

    def _remove_workspace(self, name: str) -> None:
        if self.workspace_registry.remove_profile(name):
            self.config.automation.workspaces.pop(name, None)
            self.config_manager.save(self.config)
            self._refresh_desktop_control_tables()
            self.window.shortcuts_panel.set_action_result(True, f"Removed workspace profile '{name}'.")

    def _add_custom_app(self, alias: str, path: str) -> None:
        key = self.app_registry.add_custom_app(alias, path)
        self.config.automation.custom_apps[alias.strip()] = path.strip()
        self.config_manager.save(self.config)
        self.window.shortcuts_panel.populate(
            self.app_registry.list_table_rows(),
            self.folder_registry.list_table_rows(),
            self.website_registry.list_table_rows(),
            self.workspace_registry.list_table_rows(),
        )
        self.window.telemetry_panel.add_activity(f"Added app alias '{key}'")

    def _remove_custom_app(self, key: str) -> None:
        if self.app_registry.remove_custom_app(key):
            self.config.automation.custom_apps = {
                k: v for k, v in self.config.automation.custom_apps.items() if k.lower().replace(" ", "_") != key
            }
            self.config_manager.save(self.config)
            self.window.shortcuts_panel.populate(
                self.app_registry.list_table_rows(),
                self.folder_registry.list_table_rows(),
            )
            self.window.telemetry_panel.add_activity(f"Removed custom app '{key}'")

    def _add_custom_folder(self, alias: str, path: str) -> None:
        norm = self.folder_registry.add_custom_folder(alias, path)
        self.config.automation.custom_folders[norm] = path.strip()
        self.config_manager.save(self.config)
        self.window.shortcuts_panel.populate(
            self.app_registry.list_table_rows(),
            self.folder_registry.list_table_rows(),
            self.website_registry.list_table_rows(),
            self.workspace_registry.list_table_rows(),
        )
        self.window.telemetry_panel.add_activity(f"Added folder alias '{norm}'")

    def _remove_custom_folder(self, key: str) -> None:
        if self.folder_registry.remove_custom_folder(key):
            self.config.automation.custom_folders.pop(key, None)
            self.config_manager.save(self.config)
            self.window.shortcuts_panel.populate(
                self.app_registry.list_table_rows(),
                self.folder_registry.list_table_rows(),
            )
            self.window.telemetry_panel.add_activity(f"Removed folder alias '{key}'")

    def _save_settings(self, new_cfg: AppConfig, new_api_key: str) -> None:
        self.config = new_cfg
        self.config_manager.save(new_cfg)
        self.audio_manager.update_config(new_cfg.voice)
        self.conversation.set_max_messages(new_cfg.ui.max_history_messages)

        if new_api_key:
            store_api_key(new_api_key, new_cfg.ai.provider_name)

        self._refresh_ui_from_config()
        self.window.telemetry_panel.add_activity("Settings saved")
        QMessageBox.information(self.window, "Settings Saved", "Configuration updated successfully.")

    def _save_single_api_key(self, provider_name: str, api_key: str) -> None:
        if store_api_key(api_key, provider_name):
            self.window.settings_panel.set_key_status(mask_secret("configured"))
            self.window.settings_panel.set_api_test_result(
                True,
                f"API key saved securely for {PROVIDER_SHORT_NAMES.get(provider_name, provider_name)}.",
            )
            self.window.telemetry_panel.add_activity(f"Saved key for {provider_name}")
        else:
            self.window.settings_panel.set_api_test_result(False, "Failed to store API key in keyring.")

    def _delete_api_key(self, provider_name: str) -> None:
        delete_api_key(provider_name)
        self.window.settings_panel.set_key_status(mask_secret(None))
        if provider_name == self.config.ai.provider_name:
            self.window.telemetry_panel.update_ai_info(
                PROVIDER_SHORT_NAMES.get(provider_name, provider_name),
                self.config.ai.model,
                "Not Configured",
            )
        self.window.telemetry_panel.add_activity(f"Deleted API key for {provider_name}")

    def _on_settings_provider_changed(self, provider_name: str) -> None:
        key_present = has_api_key(provider_name)
        self.window.settings_panel.set_key_status(mask_secret("configured" if key_present else None))

    def _test_api_connection(
        self,
        provider_name: str,
        base_url: str,
        model: str,
        thinking_level: str,
        temp_key: str,
    ) -> None:
        key_to_use = temp_key or get_api_key(provider_name)
        self.window.telemetry_panel.update_ai_info(
            PROVIDER_SHORT_NAMES.get(provider_name, provider_name),
            model or self.config.ai.model,
            "Connecting",
        )
        self._api_test_worker = _ApiTestWorker(
            provider_name,
            base_url,
            model,
            thinking_level,
            key_to_use,
        )
        self._api_test_worker.completed.connect(
            lambda ok, msg, p=provider_name, m=model: self._on_api_test_done(ok, msg, p, m)
        )
        self._api_test_worker.start()

    def _on_api_test_done(self, ok: bool, msg: str, provider_name: str = "", model: str = "") -> None:
        p_name = provider_name or self.config.ai.provider_name
        m_name = model or self.config.ai.model
        status = "Connected" if ok else self._classify_api_status(msg)
        self.window.settings_panel.set_api_test_result(ok, msg)
        self.window.telemetry_panel.update_ai_info(
            PROVIDER_SHORT_NAMES.get(p_name, p_name),
            m_name,
            status,
        )
        self.window.telemetry_panel.add_activity(msg)

    def _test_microphone(self, device_index: Optional[int]) -> None:
        self._mic_test_worker = _MicTestWorker(device_index)
        self._mic_test_worker.completed.connect(self.window.settings_panel.set_mic_test_result)
        self._mic_test_worker.start()

    def _calibrate_microphone(
        self,
        device_index: Optional[int],
        model_size: str,
        language: str,
        vocabulary: str,
        save_wav: bool,
    ) -> None:
        self._mic_cal_worker = _MicCalibrationWorker(
            recognizer=self.audio_manager._recognizer,
            device_index=device_index,
            model_size=model_size,
            language=language,
            vocabulary=vocabulary,
            prefer_gpu=self.config.voice.prefer_gpu,
            save_wav=save_wav,
        )
        self._mic_cal_worker.completed.connect(self.window.settings_panel.set_mic_test_result)
        self._mic_cal_worker.start()

    def shutdown(self) -> None:
        self._timeout_timer.stop()
        if self._ai_worker is not None:
            self._ai_worker.cancel()
            if self._ai_worker.isRunning():
                self._ai_worker.wait(1500)
        for w in list(self._stale_ai_workers):
            w.cancel()
            if w.isRunning():
                w.wait(1000)
        for lw in list(self._local_workers):
            if lw.isRunning():
                lw.wait(1000)
        self.audio_manager.shutdown()


def _maybe_run_gemini_migration(config_manager: ConfigManager) -> None:
    """Safely offer migrating legacy openai_compatible installs to Google Gemini."""
    cfg = config_manager.config
    if cfg.gemini_migration_prompted or cfg.ai.provider_name != PROVIDER_OPENAI:
        if not cfg.gemini_migration_prompted:
            cfg.gemini_migration_prompted = True
            config_manager.save(cfg)
        return

    answer = QMessageBox.question(
        None,
        "Upgrade Primary AI to Google Gemini",
        "J.A.R.V.I.S. now uses Google Gemini (gemini-4-hydrogen) as the primary AI engine.\n\n"
        "Would you like to switch your active AI provider to Google Gemini?\n"
        "(Your existing OpenAI-compatible credentials will remain safely stored.)",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.Yes,
    )
    if answer == QMessageBox.StandardButton.Yes:
        cfg.ai.provider_name = PROVIDER_GEMINI
        cfg.ai.model = DEFAULT_GEMINI_MODEL
        cfg.ai.thinking_level = DEFAULT_THINKING_LEVEL
    cfg.gemini_migration_prompted = True
    config_manager.save(cfg)


def _maybe_run_onboarding(config_manager: ConfigManager) -> None:
    cfg = config_manager.config
    if cfg.onboarding_completed and not cfg.ui.show_onboarding_on_startup:
        return

    mics = list_input_devices()
    mic_ok = len(mics) > 1
    mic_summary = f"{len(mics) - 1} input device(s) detected" if mic_ok else "Using system default"
    dlg = OnboardingDialog(
        config_ok=True,
        mic_available=mic_ok,
        mic_summary=mic_summary,
        whisper_cached=is_model_cached(cfg.voice.whisper_model),
        base_url=cfg.ai.base_url,
        model_name=cfg.ai.model,
        has_api_key=has_api_key(cfg.ai.provider_name),
    )
    dlg.setStyleSheet(STYLESHEET)

    def _on_test_mic() -> None:
        ok, msg = test_microphone(cfg.voice.input_device_index)
        dlg.set_mic_test_status(ok, msg)

    dlg.test_mic_requested.connect(_on_test_mic)

    if dlg.exec() == OnboardingDialog.DialogCode.Accepted:
        base_url, model_name, api_key = dlg.values()
        if base_url:
            cfg.ai.base_url = base_url
        if model_name:
            cfg.ai.model = model_name
        if api_key:
            store_api_key(api_key, cfg.ai.provider_name)
    cfg.onboarding_completed = True
    config_manager.save(cfg)


def main() -> int:
    setup_logging()
    app = QApplication(sys.argv)
    app.setApplicationName("J.A.R.V.I.S.")
    app.setStyleSheet(STYLESHEET)

    config_manager = ConfigManager()
    _maybe_run_gemini_migration(config_manager)
    _maybe_run_onboarding(config_manager)

    window = MainWindow()
    controller = JarvisController(window, config_manager)
    app.aboutToQuit.connect(controller.shutdown)

    window.show()
    return app.exec()
