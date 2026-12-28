"""Плавающий мини-виджет (оверлей) статуса Джарвиса поверх всех окон."""

from __future__ import annotations

import threading


class JarvisOverlay:
    def __init__(self) -> None:
        self._root = None
        self._label = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()

    def start(self) -> bool:
        try:
            import tkinter as tk  # type: ignore
        except ImportError:
            return False

        def _run() -> None:
            try:
                root = tk.Tk()
                root.title("nAI Jarvis")
                root.overrideredirect(True)
                root.attributes("-topmost", True)
                root.configure(bg="#111827")
                sw = root.winfo_screenwidth()
                root.geometry(f"220x44+{sw - 240}+20")
                label = tk.Label(
                    root,
                    text="● nAI: ГОТОВ",
                    fg="#22d3ee",
                    bg="#111827",
                    font=("Helvetica", 12, "bold"),
                )
                label.pack(expand=True, fill="both")
                self._root = root
                self._label = label
                self._ready.set()
                root.mainloop()
            except Exception:
                self._ready.set()

        self._thread = threading.Thread(target=_run, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)
        return self._root is not None

    def set_status(self, text: str, color: str = "#22d3ee") -> None:
        if self._root is None or self._label is None:
            return
        try:
            self._root.after(0, lambda: self._label.config(text=f"● {text}", fg=color))
        except Exception:
            pass

    def close(self) -> None:
        if self._root is None:
            return
        try:
            self._root.after(0, self._root.destroy)
        except Exception:
            pass
        self._root = None
