"""Sesiones de terminal con PTY para el panel web (solo biblioteca estándar).

Cada sesión es un shell real dentro de Termux. El acceso queda protegido por
el token del panel y el servidor debe habilitarlo explícitamente.
"""

from __future__ import annotations

import fcntl
import os
import pty
import select
import secrets
import shutil
import signal
import struct
import subprocess
import termios
import threading
import time
from collections import deque

MAX_SESSIONS = 2
MAX_BUFFER = 256 * 1024
IDLE_TIMEOUT = 30 * 60

_ENV_KEEP = (
    "HOME",
    "PREFIX",
    "PATH",
    "LANG",
    "LC_ALL",
    "TMPDIR",
    "ANDROID_ROOT",
    "ANDROID_DATA",
    "LOGNAME",
    "USER",
)


def shell_path() -> str:
    return shutil.which("bash") or shutil.which("sh") or "/system/bin/sh"


def clean_env() -> dict[str, str]:
    """Entorno mínimo: sin tokens de phone-control, ngrok ni Telegram."""
    env = {key: os.environ[key] for key in _ENV_KEEP if key in os.environ}
    env["TERM"] = "xterm-256color"
    env["COLORTERM"] = "truecolor"
    env["SHELL"] = shell_path()
    if "PATH" not in env:
        env["PATH"] = "/data/data/com.termux/files/usr/bin:/system/bin"
    return env


class Session:
    def __init__(self, cols: int = 80, rows: int = 24):
        self.id = secrets.token_urlsafe(9)
        self.cols = max(20, min(int(cols), 300))
        self.rows = max(5, min(int(rows), 120))
        self.created = time.time()
        self.last = self.created
        self._lock = threading.Lock()
        self._chunks: deque[tuple[int, bytes]] = deque()
        self._start = 0
        self._end = 0
        self.alive = True

        self.master, slave = pty.openpty()
        self.proc = subprocess.Popen(
            [shell_path()],
            stdin=slave,
            stdout=slave,
            stderr=slave,
            preexec_fn=os.setsid,
            env=clean_env(),
            close_fds=True,
        )
        os.close(slave)
        self.resize(self.cols, self.rows)
        threading.Thread(target=self._reader, name=f"pty-{self.id}", daemon=True).start()

    # ------------------------------------------------------------- lectura
    def _reader(self) -> None:
        while True:
            try:
                ready, _, _ = select.select([self.master], [], [], 0.2)
            except (OSError, ValueError):
                break
            if not ready:
                if self.proc.poll() is not None:
                    break
                continue
            try:
                data = os.read(self.master, 65536)
            except OSError:
                break
            if not data:
                break
            self._append(data)
        self.alive = False

    def _append(self, data: bytes) -> None:
        with self._lock:
            self._chunks.append((self._end, data))
            self._end += len(data)
            self.last = time.time()
            while self._end - self._start > MAX_BUFFER and self._chunks:
                _, old = self._chunks.popleft()
                self._start += len(old)

    def read(self, since: int) -> tuple[bytes, int, bool, bool]:
        """Devuelve (datos, cursor, vivo, se_perdió)."""
        with self._lock:
            lost = since < self._start
            if lost:
                since = self._start
            parts = [
                chunk[max(0, since - offset):]
                for offset, chunk in self._chunks
                if offset + len(chunk) > since
            ]
            return b"".join(parts), self._end, self.alive, lost

    # ------------------------------------------------------------- escritura
    def write(self, data: bytes) -> None:
        with self._lock:
            self.last = time.time()
        try:
            os.write(self.master, data)
        except OSError as exc:
            raise TerminalError(f"la sesión terminó: {exc}") from exc

    def resize(self, cols: int, rows: int) -> None:
        self.cols = max(20, min(int(cols), 300))
        self.rows = max(5, min(int(rows), 120))
        try:
            fcntl.ioctl(
                self.master,
                termios.TIOCSWINSZ,
                struct.pack("HHHH", self.rows, self.cols, 0, 0),
            )
        except OSError:
            pass

    def close(self) -> None:
        if not self.alive and self.proc.poll() is not None:
            return
        self.alive = False
        try:
            os.killpg(os.getpgid(self.proc.pid), signal.SIGHUP)
        except (OSError, ProcessLookupError):
            pass
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(self.proc.pid), signal.SIGKILL)
            except (OSError, ProcessLookupError):
                pass
        try:
            os.close(self.master)
        except OSError:
            pass


class TerminalError(Exception):
    pass


class TerminalManager:
    def __init__(self, max_sessions: int = MAX_SESSIONS, idle_timeout: int = IDLE_TIMEOUT):
        self.max_sessions = max_sessions
        self.idle_timeout = idle_timeout
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def _cleanup(self) -> None:
        now = time.time()
        with self._lock:
            expired = [
                sid
                for sid, session in self._sessions.items()
                if not session.alive
                or now - session.last > self.idle_timeout
            ]
            sessions = [self._sessions.pop(sid) for sid in expired]
        for session in sessions:
            session.close()

    def create(self, cols: int = 80, rows: int = 24) -> Session:
        self._cleanup()
        with self._lock:
            if len(self._sessions) >= self.max_sessions:
                oldest = min(self._sessions.values(), key=lambda item: item.last)
                self._sessions.pop(oldest.id, None)
                oldest.close()
            session = Session(cols, rows)
            self._sessions[session.id] = session
            return session

    def get(self, session_id: str) -> Session:
        with self._lock:
            session = self._sessions.get(session_id)
        if session is None:
            raise TerminalError("sesión inexistente o cerrada")
        return session

    def close(self, session_id: str) -> None:
        with self._lock:
            session = self._sessions.pop(session_id, None)
        if session is not None:
            session.close()

    def close_all(self) -> None:
        with self._lock:
            sessions = list(self._sessions.values())
            self._sessions.clear()
        for session in sessions:
            session.close()
