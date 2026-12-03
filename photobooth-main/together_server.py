import base64
import hashlib
import json
import logging
import mimetypes
import os
import secrets
import socket
import struct
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import cv2
import numpy as np

from background_engine import PersonSegmenter, compose_unified_scene
from webrtc_peer import WebRTCHostManager, get_ice_servers_dict


_WS_MAGIC_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_ROOM_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "together_web")


def generate_room_id(length: int = 6) -> str:
    """Hasilkan kode room 6 karakter yang mudah dibaca."""
    return "".join(secrets.choice(_ROOM_ALPHABET) for _ in range(length))


def get_together_frame_size(template_data: dict, max_side: int = 1280) -> tuple[int, int]:
    """
    Hitung resolusi target (width, height) untuk 1 frame split-2 berdasarkan
    rasio slot foto pada template yang dipilih agar hasil masuk slot tanpa terpotong aneh.
    """
    layout = template_data.get("layout") or []
    slot_w, slot_h = 16, 10
    if layout and isinstance(layout[0], (list, tuple)) and len(layout[0]) >= 4:
        w, h = layout[0][2], layout[0][3]
        if w > 0 and h > 0:
            slot_w, slot_h = w, h

    ratio = slot_w / slot_h
    # Batasi rasio ekstrem agar kedua sisi split tetap lega
    ratio = max(0.75, min(2.2, ratio))

    if ratio >= 1.0:
        out_w = max_side
        out_h = max(320, round(max_side / ratio))
    else:
        out_h = max_side
        out_w = max(480, round(max_side * ratio))

    # Pastikan lebar genap agar pembagian kiri/kanan presisi 50:50
    out_w = out_w - (out_w % 2)
    out_h = out_h - (out_h % 2)
    return out_w, out_h


def _center_crop_resize(
    frame_bgr: np.ndarray,
    target_w: int,
    target_h: int,
    fast: bool = False,
) -> np.ndarray:
    """Crop tengah secara proporsional lalu resize agar mengisi bidang tanpa distorsi."""
    h, w = frame_bgr.shape[:2]
    if w <= 0 or h <= 0:
        return np.zeros((target_h, target_w, 3), dtype=np.uint8)

    target_ratio = target_w / target_h
    src_ratio = w / h

    if src_ratio > target_ratio:
        crop_w = max(1, int(round(h * target_ratio)))
        x0 = max(0, (w - crop_w) // 2)
        cropped = frame_bgr[:, x0 : x0 + crop_w]
    else:
        crop_h = max(1, int(round(w / target_ratio)))
        y0 = max(0, (h - crop_h) // 2)
        cropped = frame_bgr[y0 : y0 + crop_h, :]

    if fast:
        interp = cv2.INTER_LINEAR
    else:
        interp = cv2.INTER_AREA if (cropped.shape[1] > target_w or cropped.shape[0] > target_h) else cv2.INTER_CUBIC
    return cv2.resize(cropped, (target_w, target_h), interpolation=interp)


def _make_placeholder_half(width: int, height: int, title: str, subtitle: str) -> np.ndarray:
    """Buat panel sisi kosong saat kamera lawan belum tersambung."""
    panel = np.full((height, width, 3), (32, 18, 11), dtype=np.uint8)  # BGR dari #0b1220
    cx, cy = width // 2, height // 2
    cv2.circle(panel, (cx, cy - 26), min(32, max(16, width // 14)), (99, 65, 43), 2, cv2.LINE_AA)
    cv2.putText(
        panel,
        title,
        (max(12, cx - len(title) * 5), cy + 28),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55 if width >= 300 else 0.42,
        (235, 240, 248),
        1,
        cv2.LINE_AA,
    )
    cv2.putText(
        panel,
        subtitle,
        (max(12, cx - len(subtitle) * 4), cy + 54),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.42 if width >= 300 else 0.34,
        (187, 162, 145),
        1,
        cv2.LINE_AA,
    )
    return panel


def compose_split_frame(host_bgr, guest_bgr, target_size=(1280, 800),
                        draw_divider=False, fast=False, vertical=False):
    out_w, out_h = target_size
    out_w = max(4, out_w - (out_w % 2))
    out_h = max(4, out_h - (out_h % 2))

    if vertical:                       # Host atas, Guest bawah
        half = out_h // 2
        hs, gs = (out_w, half), (out_w, out_h - half)
    else:                              # Host kiri, Guest kanan
        half = out_w // 2
        hs, gs = (half, out_h), (out_w - half, out_h)

    if host_bgr is not None and host_bgr.size > 0:
        a = _center_crop_resize(host_bgr, hs[0], hs[1], fast=fast)
    else:
        a = _make_placeholder_half(hs[0], hs[1], "HOST", "Menyiapkan kamera...")
    if guest_bgr is not None and guest_bgr.size > 0:
        b = _center_crop_resize(guest_bgr, gs[0], gs[1], fast=fast)
    else:
        b = _make_placeholder_half(gs[0], gs[1], "GUEST", "Menunggu teman masuk...")

    merged = np.concatenate([a, b], axis=0 if vertical else 1)
    if draw_divider:
        if vertical:
            cv2.line(merged, (0, half), (out_w, half), (255, 255, 255), 2, cv2.LINE_AA)
        else:
            cv2.line(merged, (half, 0), (half, out_h), (255, 255, 255), 2, cv2.LINE_AA)
    return merged


def encode_jpeg_bytes(frame_bgr: np.ndarray, quality: int = 55, max_width: int | None = None) -> bytes:
    """Kompres frame BGR menjadi bytes JPEG langsung (lebih hemat ~33% dibanding base64)."""
    img = frame_bgr
    if max_width and img.shape[1] > max_width:
        scale = max_width / img.shape[1]
        new_h = max(1, int(round(img.shape[0] * scale)))
        img = cv2.resize(img, (max_width, new_h), interpolation=cv2.INTER_LINEAR)
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise RuntimeError("Gagal mengodekan frame JPEG.")
    return buf.tobytes()


def encode_jpeg_b64(frame_bgr: np.ndarray, quality: int = 70, max_width: int | None = None) -> str:
    """Kompres frame BGR menjadi string JPEG base64 (untuk live preview / transfer cepat)."""
    return base64.b64encode(encode_jpeg_bytes(frame_bgr, quality=quality, max_width=max_width)).decode("ascii")


def decode_jpeg_bytes(raw: bytes) -> np.ndarray | None:
    """Dekode bytes JPEG langsung menjadi frame BGR."""
    if not raw:
        return None
    try:
        arr = np.frombuffer(raw, dtype=np.uint8)
        return cv2.imdecode(arr, cv2.IMREAD_COLOR)
    except Exception:
        return None


def decode_jpeg_b64(data_b64: str) -> np.ndarray | None:
    """Dekode string base64 (atau data URL data:image/jpeg;base64,...) menjadi frame BGR."""
    if not data_b64:
        return None
    if "," in data_b64:
        data_b64 = data_b64.split(",", 1)[1]
    try:
        return decode_jpeg_bytes(base64.b64decode(data_b64))
    except Exception:
        return None


def _recv_exact(sock, n, idle_ok=False):
    chunks = bytearray()
    deadline = time.monotonic() + 10.0
    while len(chunks) < n:
        try:
            part = sock.recv(n - len(chunks))
        except socket.timeout:
            if idle_ok and not chunks:
                return b""            # idle biasa, bukan koneksi putus
            if time.monotonic() < deadline:
                continue
            return None
        except OSError:
            return None
        if not part:
            return None
        chunks.extend(part)
    return bytes(chunks)


def _unmask_payload(payload: bytes, mask_key: bytes) -> bytes:
    """Buka mask RFC 6455 secara cepat menggunakan NumPy XOR."""
    if not payload:
        return b""
    data = np.frombuffer(payload, dtype=np.uint8)
    mask = np.frombuffer(mask_key, dtype=np.uint8)
    idx = np.arange(len(data)) & 3
    return np.bitwise_xor(data, mask[idx]).tobytes()


class WebSocketConnection:
    """Implementasi WebSocket RFC 6455 ringan berbasis stdlib Python (tanpa dependensi luar)."""

    MAX_MESSAGE_BYTES = 12 * 1024 * 1024  # 12 MB cukup untuk foto HD base64

    def __init__(self, sock: socket.socket):
        self.sock = sock
        try:
            self.sock.settimeout(5.0)
        except OSError:
            pass
        try:
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        self._send_lock = threading.Lock()
        self.closed = False

    def send_frame(self, opcode: int, payload: bytes = b"") -> bool:
        if self.closed:
            return False
        length = len(payload)
        header = bytearray([0x80 | (opcode & 0x0F)])
        if length < 126:
            header.append(length)
        elif length < 65536:
            header.append(126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(127)
            header.extend(struct.pack("!Q", length))

        with self._send_lock:
            if self.closed:
                return False
            try:
                self.sock.sendall(bytes(header) + payload)
                return True
            except OSError:
                self.closed = True
                return False

    def send_json(self, data: dict) -> bool:
        payload = json.dumps(data, separators=(",", ":")).encode("utf-8")
        return self.send_frame(0x1, payload)

    def send_binary(self, payload: bytes) -> bool:
        return self.send_frame(0x2, payload)

    def recv_message(self) -> tuple[int, bytes] | None:
        """Baca satu pesan utuh (mendukung fragmented frame + auto-pong)."""
        fragments = bytearray()
        message_opcode = None

        idle_ticks = 0
        while not self.closed:
            first_two = _recv_exact(self.sock, 2, idle_ok=True)
            if first_two is None:
                self.closed = True
                return None
            if first_two == b"":
                idle_ticks += 1
                # Kirim ping tiap ~20 detik idle agar koneksi mati/tunnel putus cepat terdeteksi
                if idle_ticks >= 4:
                    idle_ticks = 0
                    if not self.send_frame(0x9, b"ping"):
                        self.closed = True
                        return None
                continue
            idle_ticks = 0

            b1, b2 = first_two[0], first_two[1]
            fin = bool(b1 & 0x80)
            opcode = b1 & 0x0F
            masked = bool(b2 & 0x80)
            payload_len = b2 & 0x7F

            if payload_len == 126:
                ext = _recv_exact(self.sock, 2)
                if ext is None:
                    self.closed = True
                    return None
                payload_len = struct.unpack("!H", ext)[0]
            elif payload_len == 127:
                ext = _recv_exact(self.sock, 8)
                if ext is None:
                    self.closed = True
                    return None
                payload_len = struct.unpack("!Q", ext)[0]

            if payload_len > self.MAX_MESSAGE_BYTES:
                self.close(1009, "Pesan terlalu besar")
                return None

            mask_key = None
            if masked:
                mask_key = _recv_exact(self.sock, 4)
                if mask_key is None:
                    self.closed = True
                    return None

            payload = _recv_exact(self.sock, payload_len) if payload_len > 0 else b""
            if payload is None:
                self.closed = True
                return None

            if masked and mask_key is not None:
                payload = _unmask_payload(payload, mask_key)

            if opcode == 0x8:  # Close
                self.closed = True
                return None
            if opcode == 0x9:  # Ping -> balas Pong
                self.send_frame(0xA, payload)
                continue
            if opcode == 0xA:  # Pong
                continue

            if opcode in (0x1, 0x2):
                message_opcode = opcode
                fragments = bytearray(payload)
            elif opcode == 0x0 and message_opcode is not None:
                fragments.extend(payload)
                if len(fragments) > self.MAX_MESSAGE_BYTES:
                    self.close(1009, "Pesan terlalu besar")
                    return None
            else:
                continue

            if fin and message_opcode is not None:
                return message_opcode, bytes(fragments)

        return None

    def close(self, code: int = 1000, reason: str = ""):
        if self.closed:
            return
        try:
            payload = struct.pack("!H", code) + reason.encode("utf-8")[:120]
            self.send_frame(0x8, payload)
        except Exception:
            pass
        self.closed = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


class TogetherRoom:
    """State bersama untuk 1 sesi Play Together (Host Desktop ↔ Guest Browser)."""

    def __init__(self, template_data: dict, timer_seconds: int = 5):
        self.room_id = generate_room_id()
        self.template_data = template_data
        self.template_name = template_data.get("name", "Template")
        self.photo_count = max(1, int(template_data.get("photo_count", len(template_data.get("layout", [])) or 1)))
        self.frame_size = get_together_frame_size(template_data)
        self.split_vertical = False  # selalu berdampingan: Host kiri | Guest kanan
        self.webrtc_media_ok = False   # lihat catatan di bawah
        self.slot_ratio = round(self.frame_size[0] / self.frame_size[1], 4)
        self.timer_seconds = max(2, min(10, int(timer_seconds)))

        self._lock = threading.Lock()
        self._guest_ws: WebSocketConnection | None = None
        self.guest_connected = False
        self.guest_name = "Teman"
        self.host_name = "guest"
        self.state = "waiting"  # waiting | ready | capturing | processing | result
        self.capture_in_progress = False

        self._latest_guest_frame: np.ndarray | None = None
        self._latest_guest_ts: float = 0.0
        self.guest_frame_seq: int = 0

        # Frame terbaru Host (dipakai baik oleh WebRTC 25fps track maupun fallback WebSocket)
        self._latest_host_frame: np.ndarray | None = None
        self.webrtc_connected: bool = False
        self.webrtc_media_ok: bool = False
        self.webrtc_negotiating: bool = False
        self._webrtc_negotiate_until: float = 0.0

        # Background sender thread khusus fallback preview WebSocket Host -> Guest
        self._pending_host_frame: np.ndarray | None = None
        self._host_send_event = threading.Event()
        self._closed_event = threading.Event()
        self._sender_thread = threading.Thread(target=self._host_sender_loop, daemon=True)
        self._sender_thread.start()

        # Sinkronisasi capture HD untuk setiap take
        self._capture_events: dict[int, threading.Event] = {}
        self._captured_guest_frames: dict[int, np.ndarray] = {}

        # Hasil akhir & link Landing Page / Supabase bersama (identik untuk Host dan Guest)
        self.result_photo_path: str | None = None
        self.result_gif_path: str | None = None
        self._result_version: int = 0
        self.shared_download_links: dict[str, str | None] = {
            "landing": None,
            "photo": None,
            "gif": None,
            "bundle": None,
        }
        self.upload_error: str | None = None

        # Virtual background bersama (hapus background Host + Guest -> gabung 1 tempat)
        self.bg_removal_enabled: bool = False
        self.bg_name: str = ""
        self._bg_image_bgr: np.ndarray | None = None
        self.bg_version: int = 0
        self._latest_unified_frame: np.ndarray | None = None
        self.segmenter = PersonSegmenter()

        # Callback opsional ke UI Host
        self.on_guest_change = None
        self.on_transport_change = None
        self.on_guest_upload_request = None

        # WebRTC peer manager (otomatis fallback ke WebSocket jika tidak tersedia/gagal)
        self.webrtc = WebRTCHostManager(self)

    def set_host_name(self, name: str):
        cleaned = (name or "").strip() or "guest"
        with self._lock:
            self.host_name = cleaned

    def set_virtual_background(
        self,
        enabled: bool,
        bg_bgr: np.ndarray | None = None,
        bg_name: str = "",
    ):
        """Aktifkan/nonaktifkan mode hapus background (gabung 1 tempat) & sinkronkan ke Guest."""
        active = bool(enabled) and self.segmenter.available
        with self._lock:
            self.bg_removal_enabled = active
            if bg_bgr is not None:
                self._bg_image_bgr = bg_bgr
            if bg_name:
                self.bg_name = bg_name
            elif not active:
                self.bg_name = ""
            self.bg_version += 1
            if not active:
                self._latest_unified_frame = None
            name_snapshot = self.bg_name

        if not active:
            self.segmenter.reset_temporal()

        threading.Thread(
            target=self.send_to_guest,
            args=({
                "type": "bg_mode",
                "enabled": active,
                "bg_name": name_snapshot,
            },),
            daemon=True,
        ).start()

    def compose_frame(
        self,
        host_bgr: np.ndarray | None,
        guest_bgr: np.ndarray | None,
        target_size: tuple[int, int] | None = None,
        draw_divider: bool = True,
        fast: bool = False,
        host_seq: int | None = None,
        guest_seq: int | None = None,
        show_waiting_hint: bool = True,
    ) -> np.ndarray:
        """Susun frame live/HD: mode gabung 1 background (bila aktif) atau Split-2 standar."""
        size = target_size or self.frame_size
        with self._lock:
            enabled = self.bg_removal_enabled
            bg_bgr = self._bg_image_bgr

        if enabled and self.segmenter.available:
            merged = compose_unified_scene(
                host_bgr,
                guest_bgr,
                bg_bgr,
                self.segmenter,
                target_size=size,
                fast=fast,
                host_seq=host_seq,
                guest_seq=guest_seq,
                show_waiting_hint=show_waiting_hint,
            )
            if fast:
                with self._lock:
                    self._latest_unified_frame = merged
            return merged

        return compose_split_frame(
            host_bgr,
            guest_bgr,
            target_size=size,
            draw_divider=draw_divider,
            fast=fast,
            vertical=self.split_vertical,
        )

    def get_guest_stream_frame(self) -> tuple[np.ndarray | None, bool]:
        """Frame yang dikirim ke Guest (WebRTC/WS): 1 tempat gabungan bila BG removal aktif, atau Host saja."""
        with self._lock:
            enabled = self.bg_removal_enabled
            unified = self._latest_unified_frame
            host_bgr = self._latest_host_frame
            guest_bgr = self._latest_guest_frame
            bg_bgr = self._bg_image_bgr
            g_seq = self.guest_frame_seq

        if enabled and self.segmenter.available:
            if unified is not None:
                return unified, True
            if host_bgr is not None:
                full_w, full_h = self.frame_size
                sw = 560
                sh = max(220, int(round(sw * (full_h / max(1, full_w)))))
                sh -= sh % 2
                composed = compose_unified_scene(
                    host_bgr,
                    guest_bgr,
                    bg_bgr,
                    self.segmenter,
                    target_size=(sw, sh),
                    fast=True,
                    guest_seq=g_seq,
                    show_waiting_hint=False,
                )
                with self._lock:
                    self._latest_unified_frame = composed
                return composed, True
        return host_bgr, False

    def attach_guest(self, ws: WebSocketConnection) -> bool:
        with self._lock:
            if self._guest_ws is not None and not self._guest_ws.closed:
                return False
            self._guest_ws = ws
            self.guest_connected = True
            if self.state == "waiting":
                self.state = "ready"
            if self.webrtc.available:
                self.webrtc_negotiating = True
                self._webrtc_negotiate_until = time.monotonic() + 18.0
        self._notify_guest_change(True)
        return True

    def detach_guest(self, ws: WebSocketConnection):
        changed = False
        with self._lock:
            if self._guest_ws is ws:
                self._guest_ws = None
                self.guest_connected = False
                self.webrtc_media_ok = False
                self._latest_guest_frame = None
                if self.state == "ready":
                    self.state = "waiting"
                changed = True
        if changed:
            self.webrtc.reset_peer_async()
            self._notify_guest_change(False)

    def set_webrtc_negotiating(self, active: bool, max_seconds: float = 18.0):
        """Jeda stream JPEG WebSocket selama negosiasi WebRTC agar signaling tidak macet."""
        with self._lock:
            self.webrtc_negotiating = bool(active)
            self._webrtc_negotiate_until = (time.monotonic() + max_seconds) if active else 0.0

    def _is_ws_preview_paused(self) -> bool:
        if self.webrtc_connected:
            return True
        if self.webrtc_negotiating:
            if time.monotonic() < self._webrtc_negotiate_until:
                return True
            self.webrtc_negotiating = False
        return False

    def set_webrtc_state(self, connected: bool):
        changed = False
        with self._lock:
            if not connected:
                self.webrtc_media_ok = False
            if self.webrtc_connected != connected:
                self.webrtc_connected = connected
                changed = True
        if changed:
            cb = self.on_transport_change
            if cb:
                try:
                    cb("webrtc" if connected else "websocket")
                except Exception:
                    logging.exception("Callback on_transport_change gagal")


    def compose(self, host, guest, target_size, draw_divider=False, fast=False):
        return compose_split_frame(host, guest, target_size=target_size,
                                draw_divider=draw_divider, fast=fast,
                                vertical=self.split_vertical)
    def get_latest_host_frame(self) -> np.ndarray | None:
        with self._lock:
            return self._latest_host_frame

    def _notify_guest_change(self, connected: bool):
        cb = self.on_guest_change
        if cb:
            try:
                cb(connected, self.guest_name)
            except Exception:
                logging.exception("Callback on_guest_change gagal")

    def update_guest_frame(self, frame_bgr: np.ndarray):
        with self._lock:
            self._latest_guest_frame = frame_bgr
            self._latest_guest_ts = time.monotonic()
            self.guest_frame_seq += 1

    def get_latest_guest_frame(self) -> np.ndarray | None:
        with self._lock:
            return self._latest_guest_frame

    def send_to_guest(self, message: dict) -> bool:
        with self._lock:
            ws = self._guest_ws
        if ws is None or ws.closed:
            return False
        ok = ws.send_json(message)
        if not ok:
            self.detach_guest(ws)
        return ok

    def send_host_preview(self, host_bgr: np.ndarray, min_interval: float = 0.085):
        """Simpan frame terbaru Host untuk WebRTC & fallback WebSocket (drop-oldest, non-blocking)."""
        if self._closed_event.is_set():
            return
        with self._lock:
            self._latest_host_frame = host_bgr
            if not self.guest_connected or self._is_ws_preview_paused():
                return
            self._pending_host_frame = host_bgr
        self._host_send_event.set()

    def _host_sender_loop(self):
        """Fallback: kirim frame preview biner JPEG ringan jika WebRTC belum/tidak aktif."""
        min_interval = 0.085
        last_sent = 0.0
        while not self._closed_event.is_set():
            self._host_send_event.wait(timeout=0.5)
            self._host_send_event.clear()
            if self._closed_event.is_set():
                break

            now = time.monotonic()
            wait_left = min_interval - (now - last_sent)
            if wait_left > 0:
                time.sleep(wait_left)

            with self._lock:
                frame = self._pending_host_frame
                self._pending_host_frame = None
                ws = self._guest_ws
                connected = self.guest_connected
                paused = self._is_ws_preview_paused()

            if frame is None or not connected or paused or ws is None or ws.closed:
                continue
            if self.capture_in_progress:
                continue

            try:
                stream_frame, is_unified = self.get_guest_stream_frame()
                if stream_frame is None:
                    continue
                if is_unified:
                    full_w, full_h = self.frame_size
                    preview_w = 420
                    preview_h = max(160, int(round(preview_w * (full_h / max(1, full_w)))))
                    cropped = _center_crop_resize(stream_frame, preview_w, preview_h, fast=True)
                    jpeg_bytes = encode_jpeg_bytes(cropped, quality=54)
                else:
                    if self.split_vertical:
                        half_w = self.frame_size[0]
                        half_h = max(1, self.frame_size[1] // 2)
                    else:
                        half_w = max(1, self.frame_size[0] // 2)
                        half_h = self.frame_size[1]
                    preview_w = 320
                    preview_h = max(140, int(round(preview_w * (half_h / max(1, half_w)))))
                    cropped = _center_crop_resize(stream_frame, preview_w, preview_h, fast=True)
                    jpeg_bytes = encode_jpeg_bytes(cropped, quality=55)
                ok = ws.send_binary(jpeg_bytes)
                last_sent = time.monotonic()
                if not ok:
                    self.detach_guest(ws)
            except Exception:
                pass

    def prepare_take_capture(self, take_number: int) -> threading.Event:
        """Siapkan sinkronisasi penerimaan foto HD dari Guest untuk take ke-N."""
        ev = threading.Event()
        with self._lock:
            self._capture_events[take_number] = ev
            self._captured_guest_frames.pop(take_number, None)
        return ev

    def submit_guest_capture(self, take_number: int, frame_bgr: np.ndarray):
        with self._lock:
            self._captured_guest_frames[take_number] = frame_bgr
            ev = self._capture_events.get(take_number)
        if ev is not None:
            ev.set()

    def wait_guest_capture(self, take_number: int, timeout: float = 4.0) -> np.ndarray | None:
        with self._lock:
            ev = self._capture_events.get(take_number)
        if ev is not None:
            ev.wait(timeout=timeout)
        with self._lock:
            frame = self._captured_guest_frames.pop(take_number, None)
            self._capture_events.pop(take_number, None)
            if frame is not None:
                return frame
            if self._latest_guest_frame is not None:
                return self._latest_guest_frame.copy()
        return None

    def notify_countdown(self, take: int, total: int, seconds_left: int, pose_title: str | None = None):
        self.state = "capturing"
        self.capture_in_progress = True

        threading.Thread(
            target=self.send_to_guest,
            args=({
                "type": "countdown",
                "take": take,
                "total": total,
                "seconds_left": seconds_left,
                "pose_title": pose_title,
            },),
            daemon=True,
        ).start()

    def notify_pose(self, pose: dict, take: int, total: int, hold_ms: int = 2000):
        """Kirim challenge pose ke Guest agar layar pose tampil sinkron dengan Host."""
        self.state = "capturing"
        self.capture_in_progress = True
        pose = pose or {}
        threading.Thread(
            target=self.send_to_guest,
            args=({
                "type": "pose",
                "take": take,
                "total": total,
                "hold_ms": hold_ms,
                "title": pose.get("title", ""),
                "desc": pose.get("desc", ""),
                "emoji": pose.get("emoji", ""),
            },),
            daemon=True,
        ).start()

    def notify_capture_now(self, take: int, total: int):
        message = {
            "type": "capture_now",
            "take": take,
            "total": total,
        }

        threading.Thread(
            target=self.send_to_guest,
            args=(message,),
            daemon=True,
        ).start()

    def notify_take_saved(self, take: int, total: int, merged_bgr: np.ndarray):
        try:
            preview_b64 = encode_jpeg_b64(merged_bgr, quality=72, max_width=640)
        except Exception:
            preview_b64 = ""
        self.send_to_guest({
            "type": "take_saved",
            "take": take,
            "total": total,
            "preview_b64": preview_b64,
        })

    def notify_processing(self, message: str = "Host sedang memproses template & AI Upscale..."):
        self.state = "processing"
        self.capture_in_progress = False
        self.send_to_guest({"type": "processing", "message": message})

    def set_final_result(
        self,
        composite_path: str,
        gif_path: str | None = None,
        uploading: bool = True,
    ):
        with self._lock:
            self.result_photo_path = composite_path
            self.result_gif_path = gif_path if (gif_path and os.path.exists(gif_path)) else None
            self._result_version += 1
            ver = self._result_version
            self.shared_download_links = {"landing": None, "photo": None, "gif": None, "bundle": None}
            self.upload_error = None
            self.state = "result"
            self.capture_in_progress = False
            has_gif = self.result_gif_path is not None
        self.send_to_guest({
            "type": "result",
            "photo_preview_url": f"/api/room/{self.room_id}/result.jpg?v={ver}",
            "gif_preview_url": f"/api/room/{self.room_id}/result.gif?v={ver}" if has_gif else None,
            "photo_url": f"/api/room/{self.room_id}/result.jpg?v={ver}",
            "gif_url": f"/api/room/{self.room_id}/result.gif?v={ver}" if has_gif else None,
            "download_links": dict(self.shared_download_links),
            "uploading": bool(uploading),
        })

    def set_shared_download_links(
        self,
        links: dict[str, str | None],
        uploading: bool = False,
        error: str | None = None,
    ):
        """Simpan & kirim kumpulan link hasil bersama (termasuk Landing Page) ke Guest dalam satu pesan."""
        with self._lock:
            has_any = False
            for kind, url in (links or {}).items():
                if kind in self.shared_download_links and url:
                    self.shared_download_links[kind] = url
                    has_any = True
            if error:
                self.upload_error = error
            elif has_any:
                self.upload_error = None
            links_snapshot = dict(self.shared_download_links)
            err_snapshot = self.upload_error
        self.send_to_guest({
            "type": "download_links",
            "links": links_snapshot,
            "uploading": bool(uploading),
            "error": err_snapshot,
        })

    def set_shared_download_link(self, kind: str, url: str | None, error: str | None = None):
        """Simpan & kirim link publik bersama (Landing Page / Supabase) ke Guest agar identik dengan Host."""
        self.set_shared_download_links({kind: url} if url else {}, uploading=False, error=error)

    def broadcast_download_links(self, uploading: bool = False, error: str | None = None):
        with self._lock:
            if error is not None:
                self.upload_error = error
            links_snapshot = dict(self.shared_download_links)
            err_snapshot = self.upload_error
        self.send_to_guest({
            "type": "download_links",
            "links": links_snapshot,
            "uploading": bool(uploading),
            "error": err_snapshot,
        })

    def reset_for_retake(self):
        with self._lock:
            self.state = "ready" if self.guest_connected else "waiting"
            self.capture_in_progress = False
            self._capture_events.clear()
            self._captured_guest_frames.clear()
            self.shared_download_links = {"landing": None, "photo": None, "gif": None, "bundle": None}
            self.upload_error = None
        self.send_to_guest({"type": "reset"})

    def close(self, reason: str = "Room telah ditutup oleh Host."):
        self._closed_event.set()
        self._host_send_event.set()
        self.on_guest_change = None
        self.on_transport_change = None
        self.on_guest_upload_request = None

        with self._lock:
            ws = self._guest_ws
            self._guest_ws = None
            self.guest_connected = False
            self.state = "closed"
            self.capture_in_progress = False
            self._pending_host_frame = None
            capture_events = list(self._capture_events.values())
            self._capture_events.clear()
            self._captured_guest_frames.clear()

        for ev in capture_events:
            ev.set()

        # Kirim notifikasi room_closed ke Guest terlebih dahulu dengan timeout singkat
        # sebelum menutup WebRTC & tunnel agar browser Guest segera menerima status tutup.
        if ws is not None:
            try:
                ws.sock.settimeout(0.4)
            except OSError:
                pass
            try:
                ws.send_json({"type": "room_closed", "reason": reason})
            except Exception:
                pass
            ws.close(1000, reason)

        try:
            self.webrtc.close()
        except Exception:
            pass


class _TogetherHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address, room: TogetherRoom):
        self.room = room
        super().__init__(server_address, _TogetherRequestHandler)


class _TogetherRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        pass  # Jaga konsol tetap bersih

    @property
    def room(self) -> TogetherRoom:
        return self.server.room

    def do_HEAD(self):
        parsed = urlparse(self.path)
        if self.room._closed_event.is_set():
            status = HTTPStatus.GONE
        elif parsed.path.startswith("/room/"):
            req_room_id = parsed.path[len("/room/") :].strip("/").upper()
            status = HTTPStatus.OK if req_room_id == self.room.room_id else HTTPStatus.NOT_FOUND
        else:
            status = HTTPStatus.OK
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if self.room._closed_event.is_set():
            if path.startswith("/api/"):
                self._send_json({"error": "Room telah ditutup oleh Host."}, status=HTTPStatus.GONE)
            else:
                self._send_text(
                    "Room telah ditutup oleh Host.",
                    status=HTTPStatus.GONE,
                )
            return

        # WebSocket upgrade: /ws/<room_id>
        if path.startswith("/ws/"):
            req_room_id = path[len("/ws/") :].strip("/").upper()
            self._handle_websocket(req_room_id)
            return

        # Halaman Guest Room: /room/<room_id>
        if path.startswith("/room/"):
            req_room_id = path[len("/room/") :].strip("/").upper()
            if req_room_id != self.room.room_id:
                self._send_text(
                    "Room tidak ditemukan atau sudah ditutup oleh Host.",
                    status=HTTPStatus.NOT_FOUND,
                )
                return
            self._serve_file(os.path.join(_WEB_DIR, "index.html"), "text/html; charset=utf-8")
            return

        # File statis web: /static/<file>
        if path.startswith("/static/"):
            rel = os.path.basename(path[len("/static/") :])
            file_path = os.path.join(_WEB_DIR, rel)
            if not os.path.isfile(file_path):
                self._send_text("File tidak ditemukan", status=HTTPStatus.NOT_FOUND)
                return
            mime, _ = mimetypes.guess_type(file_path)
            if file_path.endswith(".css"):
                mime = "text/css; charset=utf-8"
            elif file_path.endswith(".js"):
                mime = "application/javascript; charset=utf-8"
            self._serve_file(file_path, mime or "application/octet-stream")
            return

        # API info room
        if path == f"/api/room/{self.room.room_id}/info":
            has_result = bool(self.room.result_photo_path and os.path.exists(self.room.result_photo_path))
            result_payload = None
            if has_result:
                ver = self.room._result_version
                has_gif = bool(self.room.result_gif_path and os.path.exists(self.room.result_gif_path))
                result_payload = {
                    "photo_preview_url": f"/api/room/{self.room.room_id}/result.jpg?v={ver}",
                    "gif_preview_url": f"/api/room/{self.room.room_id}/result.gif?v={ver}" if has_gif else None,
                    "download_links": dict(self.room.shared_download_links),
                    "uploading": self.room.shared_download_links.get("landing") is None and not self.room.upload_error,
                    "error": self.room.upload_error or "",
                }
            self._send_json({
                "room_id": self.room.room_id,
                "template_name": self.room.template_name,
                "photo_count": self.room.photo_count,
                "slot_ratio": self.room.slot_ratio,
                "frame_size": list(self.room.frame_size),
                "timer_seconds": self.room.timer_seconds,
                "guest_connected": self.room.guest_connected,
                "state": self.room.state,
                "bg_removal_enabled": self.room.bg_removal_enabled,
                "bg_name": self.room.bg_name,
                "has_result": has_result,
                "result": result_payload,
            })
            return

        # Preview template terpilih
        if path == f"/api/room/{self.room.room_id}/template-preview":
            tpl = self.room.template_data
            preview_path = tpl.get("overlay_full_path") or tpl.get("thumbnail_path")
            if not preview_path or not os.path.isfile(preview_path):
                preview_path = tpl.get("thumbnail_path")
            if preview_path and os.path.isfile(preview_path):
                self._serve_file(preview_path, "image/png")
            else:
                self._send_text("Preview template tidak tersedia", status=HTTPStatus.NOT_FOUND)
            return

        # Hasil foto final JPG
        if path == f"/api/room/{self.room.room_id}/result.jpg":
            res_path = self.room.result_photo_path
            if res_path and os.path.isfile(res_path):
                download = "download=1" in (parsed.query or "")
                self._serve_file(
                    res_path,
                    "image/jpeg",
                    download_name=f"fotoskuy_together_{self.room.room_id}.jpg" if download else None,
                )
            else:
                self._send_text("Hasil foto belum siap", status=HTTPStatus.NOT_FOUND)
            return

        # Hasil GIF final
        if path == f"/api/room/{self.room.room_id}/result.gif":
            gif_path = self.room.result_gif_path
            if gif_path and os.path.isfile(gif_path):
                download = "download=1" in (parsed.query or "")
                self._serve_file(
                    gif_path,
                    "image/gif",
                    download_name=f"fotoskuy_together_{self.room.room_id}.gif" if download else None,
                )
            else:
                self._send_text("GIF tidak tersedia", status=HTTPStatus.NOT_FOUND)
            return

        # Root redirect ke room aktif jika diakses langsung
        if path in ("/", ""):
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", f"/room/{self.room.room_id}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        self._send_text("Halaman tidak ditemukan", status=HTTPStatus.NOT_FOUND)

    def _send_text(self, text: str, status: HTTPStatus = HTTPStatus.OK):
        data = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, obj: dict, status: HTTPStatus = HTTPStatus.OK):
        data = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _serve_file(self, filepath: str, content_type: str, download_name: str | None = None):
        try:
            with open(filepath, "rb") as f:
                data = f.read()
        except OSError:
            self._send_text("Gagal membaca file", status=HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if download_name:
            self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
        self.end_headers()
        self.wfile.write(data)

    def _handle_websocket(self, req_room_id: str):
        key = self.headers.get("Sec-WebSocket-Key")
        if not key:
            self._send_text("Header Sec-WebSocket-Key tidak ditemukan", status=HTTPStatus.BAD_REQUEST)
            return

        accept = base64.b64encode(
            hashlib.sha1((key.strip() + _WS_MAGIC_GUID).encode("ascii")).digest()
        ).decode("ascii")

        # Lakukan upgrade WebSocket RFC 6455
        response = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n"
            "\r\n"
        )
        self.connection.sendall(response.encode("ascii"))
        self.close_connection = True

        ws = WebSocketConnection(self.connection)

        if req_room_id != self.room.room_id:
            ws.send_json({"type": "error", "message": "Room tidak ditemukan atau sudah ditutup."})
            ws.close(1008, "Room tidak ditemukan")
            return

        if not self.room.attach_guest(ws):
            ws.send_json({"type": "room_full", "message": "Room ini sudah penuh (2/2 peserta)."})
            ws.close(1008, "Room penuh")
            return

        try:
            ws.send_json({
                "type": "welcome",
                "room_id": self.room.room_id,
                "template_name": self.room.template_name,
                "photo_count": self.room.photo_count,
                "slot_ratio": self.room.slot_ratio,
                "frame_size": list(self.room.frame_size),
                "timer_seconds": self.room.timer_seconds,
                "webrtc_enabled": self.room.webrtc.available,
                "ice_servers": get_ice_servers_dict(),
                "bg_removal_enabled": self.room.bg_removal_enabled,
                "bg_name": self.room.bg_name,
            })

            while True:
                msg = ws.recv_message()
                if msg is None:
                    break
                opcode, payload = msg
                if opcode == 0x2:
                    # Frame preview JPEG biner langsung dari Guest (hemat bandwidth & CPU)
                    frame = decode_jpeg_bytes(payload)
                    if frame is not None:
                        self.room.update_guest_frame(frame)
                    continue
                if opcode != 0x1:
                    continue
                try:
                    data = json.loads(payload.decode("utf-8"))
                except Exception:
                    continue
                self._process_guest_message(data)
        finally:
            self.room.detach_guest(ws)
            ws.close()

    def _process_guest_message(self, data: dict):
        msg_type = data.get("type")
        if msg_type == "guest_frame":
            frame = decode_jpeg_b64(data.get("jpeg_b64", ""))
            if frame is not None:
                self.room.update_guest_frame(frame)
        elif msg_type == "guest_capture":
            take = int(data.get("take", 1))
            frame = decode_jpeg_b64(data.get("jpeg_b64", ""))
            if frame is not None:
                self.room.submit_guest_capture(take, frame)
        elif msg_type == "guest_ready":
            name = str(data.get("name", "Teman")).strip()[:24] or "Teman"
            self.room.guest_name = name
            self.room._notify_guest_change(True)
        elif msg_type == "guest_mirror":
            self.room.webrtc.guest_mirrored = bool(data.get("mirrored", True))
        elif msg_type == "webrtc_offer":
            self.room.webrtc.handle_offer_async(
                str(data.get("sdp", "")),
                str(data.get("sdp_type", "offer")),
            )
        elif msg_type == "webrtc_ice":
            self.room.webrtc.handle_ice_candidate_async(data.get("candidate"))
        elif msg_type == "webrtc_media_ok":
            self.room.webrtc_media_ok = True
        elif msg_type == "webrtc_fallback":
            logging.info("[WebRTC] Guest beralih ke WebSocket fallback: %s", data.get("reason", ""))
            self.room.set_webrtc_negotiating(False)
            self.room.set_webrtc_state(False)
            self.room.webrtc.reset_peer_async()
            latest = self.room.get_latest_host_frame()
            if latest is not None:
                self.room.send_host_preview(latest)
        elif msg_type == "request_upload":
            kind = str(data.get("kind", "photo")).strip().lower()
            cb = self.room.on_guest_upload_request
            if cb and kind in ("photo", "gif", "bundle"):
                try:
                    cb(kind)
                except Exception:
                    logging.exception("Callback on_guest_upload_request gagal")


class TogetherServer:
    """Server HTTP + WebSocket lokal untuk 1 room Play Together."""

    def __init__(self, room: TogetherRoom, host: str = "0.0.0.0", port: int = 0):
        self.room = room
        self.host = host
        self._requested_port = port
        self.port: int = 0
        self._httpd: _TogetherHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> int:
        if self._httpd is not None:
            return self.port
        self._httpd = _TogetherHTTPServer((self.host, self._requested_port), self.room)
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        logging.info("[TogetherServer] Aktif di port %d (Room %s)", self.port, self.room.room_id)
        return self.port

    def room_path(self) -> str:
        return f"/room/{self.room.room_id}"

    def local_url(self) -> str:
        return f"http://127.0.0.1:{self.port}{self.room_path()}"

    def stop(self):
        self.room.close()
        httpd = self._httpd
        self._httpd = None
        if httpd is not None:
            try:
                httpd.shutdown()
            except Exception:
                pass
            try:
                httpd.server_close()
            except Exception:
                pass
