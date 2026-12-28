"""Голосовой модуль (TTS / STT) для режимов Live и Jarvis."""

from __future__ import annotations

import platform
import shutil
import subprocess


def speak(text: str, enabled: bool = True) -> None:
    """Озвучить текст нативно: `say` на macOS, PowerShell Speech на Windows."""
    if not enabled or not text.strip():
        return
    clean = " ".join(text.replace("`", "").replace("*", "").replace("#", "").split())
    if len(clean) > 400:
        clean = clean[:400] + "..."

    sys_name = platform.system()
    try:
        if sys_name == "Darwin" and shutil.which("say"):
            subprocess.Popen(["say", clean], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif sys_name == "Windows":
            safe = clean.replace("'", "''")
            cmd = (
                "Add-Type -AssemblyName System.Speech; "
                f"(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{safe}')"
            )
            subprocess.Popen(
                ["powershell", "-NoProfile", "-Command", cmd],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    except Exception:
        pass


def _listen_sounddevice(language: str = "ru-RU", duration: int = 5, samplerate: int = 16000) -> str | None:
    """Записать голос через sounddevice + numpy (не требует Homebrew/portaudio)."""
    try:
        import numpy as np  # type: ignore
        import sounddevice as sd  # type: ignore
        import speech_recognition as sr  # type: ignore
    except ImportError:
        return None

    try:
        recording = sd.rec(int(duration * samplerate), samplerate=samplerate, channels=1, dtype="int16")
        sd.wait()
        audio_bytes = np.asarray(recording, dtype="int16").tobytes()
        audio = sr.AudioData(audio_bytes, samplerate, 2)
        recognizer = sr.Recognizer()
        return recognizer.recognize_google(audio, language=language)
    except Exception:
        return None


def listen_once(language: str = "ru-RU", timeout: int = 8) -> str | None:
    """Распознать речь с микрофона: пробует PyAudio, затем sounddevice."""
    try:
        import speech_recognition as sr  # type: ignore
    except ImportError:
        return None

    recognizer = sr.Recognizer()
    try:
        with sr.Microphone() as source:
            recognizer.adjust_for_ambient_noise(source, duration=0.4)
            audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=15)
        return recognizer.recognize_google(audio, language=language)
    except Exception:
        return _listen_sounddevice(language=language)


def has_wake_word(text: str, wake_words: tuple[str, ...] = ("джарвис", "jarvis", "привет")) -> bool:
    lower = text.lower()
    return any(w in lower for w in wake_words)
