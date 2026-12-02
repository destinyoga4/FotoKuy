import json
import logging
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from urllib.parse import urlparse


_HTTPS_URL_RE = re.compile(
    r"https://[a-zA-Z0-9][a-zA-Z0-9.-]*\.(?:trycloudflare\.com|lhr\.life|ngrok-free\.app|ngrok\.io|ngrok\.app)"
)
_RESERVED_SUBDOMAINS = frozenset({"admin", "api", "docs", "status", "support", "www"})


def extract_tunnel_url(line: str) -> str | None:
    """
    Ekstrak URL tunnel HTTPS publik yang valid dari satu baris output CLI.
    Mengabaikan URL banner/dokumentasi seperti https://admin.localhost.run.
    """
    text = (line or "").strip()
    if not text:
        return None

    # Dukung format JSON jika provider mengirimkannya (mis. localhost.run --output json)
    if text.startswith("{") and text.endswith("}"):
        try:
            payload = json.loads(text)
            addr = str(payload.get("address", "")).strip()
            if addr and "." in addr:
                candidate = addr if addr.startswith("https://") else f"https://{addr}"
                match = _HTTPS_URL_RE.search(candidate)
                if match:
                    return match.group(0).rstrip("/")
        except Exception:
            pass

    for match in _HTTPS_URL_RE.finditer(text):
        url = match.group(0).rstrip("/")
        host = (urlparse(url).hostname or "").lower()
        first_label = host.split(".", 1)[0] if host else ""
        if first_label in _RESERVED_SUBDOMAINS:
            continue
        return url
    return None


def get_local_ip() -> str:
    """Ambil IP LAN lokal perangkat untuk fallback jaringan lokal."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        return sock.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        sock.close()


def find_cloudflared_binary() -> str | None:
    """Cari binary cloudflared di PATH atau folder bin lokal proyek."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(base_dir, "bin", "cloudflared.exe"),
        os.path.join(base_dir, "cloudflared.exe"),
        shutil.which("cloudflared"),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def _popen_hidden_kwargs() -> dict:
    """Sembunyikan jendela konsol proses tunnel di Windows."""
    kwargs = {}
    if os.name == "nt":
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        kwargs["startupinfo"] = startupinfo
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return kwargs


class TunnelManager:
    """
    Membuka tunnel HTTPS publik menuju server lokal agar link Play Together
    bisa dibuka Guest melalui internet (HP/laptop beda jaringan) dengan izin kamera aktif.

    Prioritas otomatis:
    1. cloudflared (Cloudflare Quick Tunnel — gratis, tanpa akun)
    2. ngrok (jika terpasang di PATH)
    3. ssh.exe -> localhost.run (bawaan Windows, tanpa instalasi tambahan)
    """

    def __init__(self, local_port: int):
        self.local_port = int(local_port)
        self.public_url: str | None = None
        self.provider: str | None = None
        self.last_error: str | None = None

        self._process: subprocess.Popen | None = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()

    def start_async(self, on_ready=None, on_error=None, timeout: float = 30.0):
        """Jalankan pembuatan tunnel di background thread."""
        self.stop()
        self._stop_event.clear()

        def _worker():
            url, provider, err = self._start_blocking(timeout=timeout)
            if self._stop_event.is_set():
                return
            if url:
                if on_ready:
                    on_ready(url, provider)
            else:
                if on_error:
                    on_error(err or "Gagal membuat link internet.")

        threading.Thread(target=_worker, daemon=True).start()

    def _start_blocking(self, timeout: float = 18.0) -> tuple[str | None, str | None, str | None]:
        attempts = []

        cloudflared = find_cloudflared_binary()
        if cloudflared:
            attempts.append((
                "Cloudflare Tunnel",
                [
                    cloudflared,
                    "tunnel",
                    "--url",
                    f"http://127.0.0.1:{self.local_port}",
                    "--no-autoupdate",
                ],
            ))

        ngrok = shutil.which("ngrok")
        if ngrok:
            attempts.append((
                "ngrok",
                [ngrok, "http", str(self.local_port), "--log=stdout", "--log-format=logfmt"],
            ))

        ssh_bin = shutil.which("ssh")
        if ssh_bin:
            attempts.append((
                "localhost.run (SSH)",
                [
                    ssh_bin,
                    "-T",
                    "-n",
                    "-o", "StrictHostKeyChecking=no",
                    "-o", "ConnectTimeout=10",
                    "-o", "ServerAliveInterval=25",
                    "-o", "ExitOnForwardFailure=yes",
                    "-R", f"80:127.0.0.1:{self.local_port}",
                    "nokey@localhost.run",
                ],
            ))

        if not attempts:
            self.last_error = (
                "Tidak ditemukan cloudflared, ngrok, maupun ssh di perangkat ini. "
                "Install cloudflared (winget install Cloudflare.cloudflared) untuk link internet."
            )
            return None, None, self.last_error

        errors = []
        per_attempt_timeout = max(8.0, timeout / max(1, len(attempts)))

        for provider_name, cmd in attempts:
            if self._stop_event.is_set():
                return None, None, "Dibatalkan"
            url, err = self._launch_and_wait_url(provider_name, cmd, per_attempt_timeout)
            if url:
                self.public_url = url
                self.provider = provider_name
                self.last_error = None
                logging.info("[Tunnel] Aktif via %s: %s", provider_name, url)
                return url, provider_name, None
            errors.append(f"{provider_name}: {err}")
            self._terminate_process()

        self.last_error = " | ".join(errors)
        logging.warning("[Tunnel] Semua percobaan gagal: %s", self.last_error)
        return None, None, self.last_error

    def _launch_and_wait_url(
        self,
        provider_name: str,
        cmd: list[str],
        timeout: float,
    ) -> tuple[str | None, str | None]:
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                **_popen_hidden_kwargs(),
            )
        except Exception as exc:
            return None, str(exc)

        with self._lock:
            if self._stop_event.is_set():
                try:
                    proc.terminate()
                    proc.wait(timeout=0.5)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                return None, "Dibatalkan"
            self._process = proc

        found_url: list[str] = []
        found_event = threading.Event()
        recent_lines: list[str] = []

        def _reader():
            if proc.stdout is None:
                return
            try:
                for raw_line in proc.stdout:
                    if self._stop_event.is_set():
                        break
                    line = raw_line.strip()
                    if line:
                        recent_lines.append(line)
                        if len(recent_lines) > 12:
                            recent_lines.pop(0)
                    extracted = extract_tunnel_url(line)
                    if extracted and not found_url:
                        found_url.append(extracted)
                        found_event.set()
            except Exception:
                pass
            finally:
                found_event.set()

        reader_thread = threading.Thread(target=_reader, daemon=True)
        reader_thread.start()

        deadline = time.monotonic() + timeout
        while not found_event.is_set():
            if self._stop_event.is_set():
                return None, "Dibatalkan"
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None, "Timeout menunggu link HTTPS publik"
            found_event.wait(min(0.25, remaining))

        if found_url:
            return found_url[0], None

        tail = recent_lines[-1] if recent_lines else "Proses tunnel berhenti lebih awal"
        return None, tail

    def _terminate_process(self):
        with self._lock:
            proc = self._process
            self._process = None
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    proc.kill()
        except Exception:
            pass

    def stop(self):
        """Hentikan proses tunnel dengan aman."""
        self._stop_event.set()
        self._terminate_process()
        self.public_url = None
        self.provider = None
