"""Main application controller integrating UI, Voice, AI, Command Router, and Automation."""

from __future__ import annotations

import logging
import sys
from typing import Optional

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import QApplication, QMessageBox

from jarvis.ai.conversation_manager import ConversationManager
from jarvis.ai.openai_compatible import OpenAICompatibleProvider
from jarvis.ai.provider_base import AIProviderError
from jarvis.ai.system_prompts import JARVIS_PERSONALITY_PROMPT
from jarvis.automation.action_executor import ActionExecutor
from jarvis.automation.action_validator import ActionValidator
from jarvis.automation.app_registry import AppRegistry
from jarvis.automation.folder_registry import FolderRegistry
from jarvis.core.command_router import CommandRouter
from jarvis.core.config import AppConfig, ConfigManager
from jarvis.core.constants import AssistantState
from jarvis.core.logger import setup_logging
from jarvis.core.schemas import ActionResult, ActionStep, IntentType
from jarvis.core.state_manager import StateManager
from jarvis.ui.main_window import MainWindow
from jarvis.ui.onboarding_dialog import OnboardingDialog
from jarvis.ui.styles.theme import STYLESHEET
from jarvis.utils.security import delete_api_key, get_api_key, has_api_key, mask_secret, store_api_key
from jarvis.voice.audio_capture import list_input_devices, test_microphone
from jarvis.voice.audio_manager import AudioManager
from jarvis.voice.speech_recognition import is_model_cached
from jarvis.voice.speech_synthesis import list_sapi_voices

logger = logging.getLogger("jarvis.app")


class _ApiTestWorker(QThread):
    completed = Signal(bool, str)

    def __init__(self, base_url: str, model: str, api_key: Optional[str]) -> None:
        super().__init__()
        self._base_url = base_url
        self._model = model
        self._api_key = api_key

    def run(self) -> None:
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


class _AssistantWorker(QThread):
    """Background worker for command interpretation, action execution, and AI streaming."""

    stream_started = Signal()
    stream_chunk = Signal(str)
    stream_finished = Signal(str)
    response_ready = Signal(str)
    action_reported = Signal(str, bool, str)
    history_recorded = Signal(str, str, str)
    error_occurred = Signal(str)

    def __init__(
        self,
        user_text: str,
        router: CommandRouter,
        executor: ActionExecutor,
        conversation: ConversationManager,
        provider: Optional[OpenAICompatibleProvider],
        stream: bool,
    ) -> None:
        super().__init__()
        self._user_text = user_text
        self._router = router
        self._executor = executor
        self._conversation = conversation
        self._provider = provider
        self._stream = stream

    def run(self) -> None:
        try:
            decision = self._router.interpret(self._user_text, provider=self._provider)

            if decision.intent == IntentType.CLARIFY:
                q = decision.clarification_question or "Could you clarify what you would like me to open?"
                self._conversation.add_user_message(self._user_text)
                self._conversation.add_assistant_message(q)
                self.history_recorded.emit(self._user_text, "CLARIFY", "Clarification requested")
                self.response_ready.emit(q)
                return

            if decision.intent in (IntentType.OPEN_APP, IntentType.OPEN_FOLDER, IntentType.GET_TIME):
                step = ActionStep(intent=decision.intent, target=decision.target)
                result = self._executor.execute_step(step)
                self._emit_action_results([result])
                return

            if decision.intent == IntentType.MULTI_ACTION:
                steps = decision.actions or []
                if not steps:
                    self.response_ready.emit("I didn't detect any specific actions to run.")
                    return
                results = self._executor.execute_many(steps)
                self._emit_action_results(results)
                return

            # Ordinary CHAT intent
            if self._provider is None:
                offline_msg = (
                    "I'm currently in offline mode because no AI API key is configured. "
                    "You can still ask me to open approved apps or folders (e.g., 'Open Chrome', "
                    "'Open Downloads'), or configure an API key in Settings."
                )
                self._conversation.add_user_message(self._user_text)
                self._conversation.add_assistant_message(offline_msg)
                self.history_recorded.emit(self._user_text, "CHAT (Offline)", "Offline notice")
                self.response_ready.emit(offline_msg)
                return

            self._conversation.add_user_message(self._user_text)
            messages = self._conversation.build_messages(JARVIS_PERSONALITY_PROMPT)

            if self._stream:
                self.stream_started.emit()
                chunks: list[str] = []
                for chunk in self._provider.stream_chat(messages):
                    chunks.append(chunk)
                    self.stream_chunk.emit(chunk)
                full_reply = "".join(chunks).strip()
                if not full_reply:
                    full_reply = "I received an empty response from the AI provider."
                self._conversation.add_assistant_message(full_reply)
                self.history_recorded.emit(self._user_text, "CHAT", "Completed")
                self.stream_finished.emit(full_reply)
            else:
                full_reply = self._provider.chat(messages)
                self._conversation.add_assistant_message(full_reply)
                self.history_recorded.emit(self._user_text, "CHAT", "Completed")
                self.response_ready.emit(full_reply)

        except AIProviderError as exc:
            self.history_recorded.emit(self._user_text, "AI_ERROR", "Failed")
            self.error_occurred.emit(str(exc))
        except Exception as exc:
            logger.exception("Unhandled error in assistant worker")
            self.error_occurred.emit(f"Unexpected error: {exc}")

    def _emit_action_results(self, results: list[ActionResult]) -> None:
        summary_lines: list[str] = []
        for res in results:
            self.action_reported.emit(res.target or res.intent.value, res.success, res.message)
            self.history_recorded.emit(
                self._user_text,
                f"{res.intent.value}: {res.target}",
                "OK" if res.success else "Denied/Failed",
            )
            summary_lines.append(res.message)

        final_msg = " ".join(summary_lines).strip()
        self._conversation.add_user_message(self._user_text)
        self._conversation.add_assistant_message(final_msg)
        self.response_ready.emit(final_msg)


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
        self.validator = ActionValidator(self.app_registry, self.folder_registry)
        self.executor = ActionExecutor(self.validator)
        self.router = CommandRouter(self.app_registry, self.folder_registry)

        self.audio_manager = AudioManager(self.config.voice, self)
        self._assistant_worker: Optional[_AssistantWorker] = None
        self._api_test_worker: Optional[_ApiTestWorker] = None
        self._mic_test_worker: Optional[_MicTestWorker] = None

        self._wire_signals()
        self._refresh_ui_from_config()

    def _wire_signals(self) -> None:
        # State -> Reactor Core & Control Bar
        self.state_manager.state_changed.connect(self.window.dashboard.core_widget.set_state)
        self.state_manager.state_changed.connect(lambda state, _d: self.window.control_bar.set_status(state))

        # Control Bar & Chat & Dashboard inputs
        self.window.control_bar.toggle_listen_requested.connect(self.audio_manager.toggle_listening)
        self.window.control_bar.stop_speaking_requested.connect(self.audio_manager.stop_speaking)
        self.window.control_bar.text_submitted.connect(self.handle_user_input)
        self.window.chat_panel.message_submitted.connect(self.handle_user_input)
        self.window.dashboard.quick_command_clicked.connect(self.handle_user_input)

        # Conversation controls
        self.window.chat_panel.clear_requested.connect(self.conversation.clear)
        self.window.chat_panel.new_conversation_requested.connect(self._new_conversation)

        # Voice Engine -> UI & Router
        self.audio_manager.recording_started.connect(self._on_recording_started)
        self.audio_manager.recording_stopped.connect(self._on_recording_stopped)
        self.audio_manager.audio_level.connect(self.window.dashboard.core_widget.set_audio_level)
        self.audio_manager.audio_level.connect(self.window.control_bar.set_audio_level)
        self.audio_manager.transcription_ready.connect(self._on_transcription_ready)
        self.audio_manager.transcription_error.connect(self._on_voice_error)
        self.audio_manager.model_progress.connect(self.window.telemetry_panel.add_activity)
        self.audio_manager.tts_started.connect(
            lambda: self.state_manager.set_state(AssistantState.SPEAKING, "Speaking response")
        )
        self.audio_manager.tts_finished.connect(self._on_tts_finished)

        # Shortcuts management
        self.window.shortcuts_panel.app_added.connect(self._add_custom_app)
        self.window.shortcuts_panel.app_removed.connect(self._remove_custom_app)
        self.window.shortcuts_panel.folder_added.connect(self._add_custom_folder)
        self.window.shortcuts_panel.folder_removed.connect(self._remove_custom_folder)

        # Settings
        self.window.settings_panel.save_requested.connect(self._save_settings)
        self.window.settings_panel.delete_api_key_requested.connect(self._delete_api_key)
        self.window.settings_panel.test_api_requested.connect(self._test_api_connection)
        self.window.settings_panel.test_mic_requested.connect(self._test_microphone)

    def _refresh_ui_from_config(self) -> None:
        mics = list_input_devices()
        voices = list_sapi_voices()
        key_present = has_api_key(self.config.ai.provider_name)
        masked = mask_secret("configured" if key_present else None)

        self.window.settings_panel.load_config(self.config, masked, mics, voices)
        self.window.shortcuts_panel.populate(
            self.app_registry.list_table_rows(),
            self.folder_registry.list_table_rows(),
        )
        self.window.dashboard.core_widget.set_animations_enabled(
            self.config.ui.animations_enabled,
            self.config.ui.animation_fps,
        )
        self.window.telemetry_panel.update_ai_info(
            self.config.ai.provider_name,
            self.config.ai.model,
            "Key Configured" if key_present else "Offline Mode (No Key)",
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

    def _on_transcription_ready(self, text: str) -> None:
        cleaned = text.strip()
        if not cleaned:
            self.state_manager.set_state(AssistantState.IDLE, "No speech recognized")
            return
        self.handle_user_input(cleaned)

    def _on_voice_error(self, message: str) -> None:
        self.window.control_bar.set_listening(False)
        self.state_manager.set_state(AssistantState.ERROR, message)
        self.window.chat_panel.append_error(message)
        self.window.telemetry_panel.add_activity(message)

    def _on_tts_finished(self) -> None:
        if not self.audio_manager.is_recording:
            self.state_manager.set_state(AssistantState.IDLE, "System Ready")

    def _build_provider(self) -> Optional[OpenAICompatibleProvider]:
        api_key = get_api_key(self.config.ai.provider_name)
        if not api_key:
            return None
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
        self.window.telemetry_panel.set_last_command(cleaned)

        lower = cleaned.lower().strip(".!?")
        # Local conversational controls
        if lower in {"stop", "stop speaking", "be quiet", "cancel speech", "silence"}:
            self.audio_manager.stop_speaking()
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

        if self._assistant_worker is not None and self._assistant_worker.isRunning():
            self.window.chat_panel.append_error("Still processing previous request. Please wait.")
            return

        self.state_manager.set_state(AssistantState.PROCESSING, "Thinking...")
        provider = self._build_provider()

        self._assistant_worker = _AssistantWorker(
            user_text=cleaned,
            router=self.router,
            executor=self.executor,
            conversation=self.conversation,
            provider=provider,
            stream=self.config.ai.stream_responses,
        )
        self._assistant_worker.stream_started.connect(self.window.chat_panel.start_assistant_stream)
        self._assistant_worker.stream_chunk.connect(self.window.chat_panel.append_assistant_chunk)
        self._assistant_worker.stream_finished.connect(self._on_stream_finished)
        self._assistant_worker.response_ready.connect(self._on_response_ready)
        self._assistant_worker.action_reported.connect(self._on_action_reported)
        self._assistant_worker.history_recorded.connect(self.window.history_panel.add_entry)
        self._assistant_worker.error_occurred.connect(self._on_assistant_error)
        self._assistant_worker.start()

    def _on_stream_finished(self, full_text: str) -> None:
        self.window.chat_panel.finish_assistant_stream()
        self.window.dashboard.add_feed_entry("J.A.R.V.I.S.", full_text, "#00E5FF")
        self.state_manager.set_state(AssistantState.IDLE, "System Ready")
        self.audio_manager.speak(full_text)

    def _on_response_ready(self, text: str) -> None:
        self.window.chat_panel.append_assistant_message(text)
        self.window.dashboard.add_feed_entry("J.A.R.V.I.S.", text, "#00E5FF")
        self.state_manager.set_state(AssistantState.IDLE, "System Ready")
        self.audio_manager.speak(text)

    def _on_action_reported(self, target: str, success: bool, detail: str) -> None:
        self.window.chat_panel.append_action_status(target, success, detail)
        self.window.telemetry_panel.add_activity(f"{'OK' if success else 'ERR'}: {target}")

    def _on_assistant_error(self, message: str) -> None:
        self.state_manager.set_state(AssistantState.ERROR, "AI Provider Error")
        self.window.chat_panel.append_error(message)
        self.window.dashboard.add_feed_entry("SYSTEM", message, "#FF5252")
        self.window.telemetry_panel.add_activity(message)

    def _add_custom_app(self, alias: str, path: str) -> None:
        key = self.app_registry.add_custom_app(alias, path)
        self.config.automation.custom_apps[alias.strip()] = path.strip()
        self.config_manager.save(self.config)
        self.window.shortcuts_panel.populate(
            self.app_registry.list_table_rows(),
            self.folder_registry.list_table_rows(),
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

    def _delete_api_key(self, provider_name: str) -> None:
        delete_api_key(provider_name)
        self._refresh_ui_from_config()
        self.window.telemetry_panel.add_activity("Stored API key deleted")

    def _test_api_connection(self, provider_name: str, base_url: str, model: str, temp_key: str) -> None:
        key_to_use = temp_key or get_api_key(provider_name)
        self._api_test_worker = _ApiTestWorker(base_url, model, key_to_use)
        self._api_test_worker.completed.connect(self._on_api_test_done)
        self._api_test_worker.start()

    def _on_api_test_done(self, ok: bool, msg: str) -> None:
        self.window.settings_panel.set_api_test_result(ok, msg)
        self.window.telemetry_panel.update_ai_info(
            self.config.ai.provider_name,
            self.config.ai.model,
            "Connected" if ok else "Connection Failed",
        )
        self.window.telemetry_panel.add_activity(msg)

    def _test_microphone(self, device_index: Optional[int]) -> None:
        self._mic_test_worker = _MicTestWorker(device_index)
        self._mic_test_worker.completed.connect(self.window.settings_panel.set_mic_test_result)
        self._mic_test_worker.start()

    def shutdown(self) -> None:
        if self._assistant_worker is not None and self._assistant_worker.isRunning():
            self._assistant_worker.wait(2000)
        self.audio_manager.shutdown()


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
    _maybe_run_onboarding(config_manager)

    window = MainWindow()
    controller = JarvisController(window, config_manager)
    app.aboutToQuit.connect(controller.shutdown)

    window.show()
    return app.exec()
