import asyncio
from fractions import Fraction
import logging
import os
import socket
import sys
import threading
import time

import cv2
import numpy as np

try:
    import aioice.ice as _aioice_ice
    from aiortc import (
        RTCConfiguration,
        RTCIceServer,
        RTCPeerConnection,
        RTCSessionDescription,
        VideoStreamTrack,
    )
    from aiortc.sdp import candidate_from_sdp
    from av import VideoFrame

    HAS_AIORTC = True
except ImportError:
    HAS_AIORTC = False
    _aioice_ice = None
    RTCConfiguration = None
    RTCIceServer = None
    RTCPeerConnection = None
    RTCSessionDescription = None
    VideoStreamTrack = object
    candidate_from_sdp = None
    VideoFrame = None


def _detect_primary_ipv4() -> str | None:
    """Cari IPv4 adapter jaringan utama yang punya rute internet (hindari adapter virtual WSL/Hyper-V)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith(("127.", "169.254.")):
            return ip
    except OSError:
        pass
    finally:
        sock.close()
    return None


def _install_fast_ice_host_filter():
    """
    Di Windows, adapter virtual (WSL/Hyper-V 172.x.x.1 dan APIPA 169.254.x.x) tidak memiliki
    rute internet sehingga aioice menunggu timeout STUN 5 detik penuh pada setiap adapter mati.
    Dengan memfokuskan ICE pada adapter jaringan utama yang aktif, waktu pembuatan SDP Answer
    turun dari ~5000 ms menjadi ~30-150 ms.
    """
    if _aioice_ice is None or getattr(_aioice_ice, "_fotoskuy_patched", False):
        return
    orig_get_host_addresses = _aioice_ice.get_host_addresses

    def _fast_get_host_addresses(use_ipv4: bool, use_ipv6: bool) -> list[str]:
        if use_ipv4:
            primary = _detect_primary_ipv4()
            if primary:
                return [primary]
        addrs = orig_get_host_addresses(use_ipv4, use_ipv6)
        filtered = [a for a in addrs if not str(a).startswith("169.254.")]
        return filtered or addrs

    _aioice_ice.get_host_addresses = _fast_get_host_addresses
    _aioice_ice._fotoskuy_patched = True


if HAS_AIORTC:
    _install_fast_ice_host_filter()


DEFAULT_STUN_URLS = [
    "stun:stun.l.google.com:19302",
    "stun:stun1.l.google.com:19302",
    "stun:stun.cloudflare.com:3478",
]


def get_ice_servers_dict() -> list[dict]:
    """Konfigurasi STUN (dan TURN opsional dari .env) untuk Host Python & Browser Guest."""
    servers: list[dict] = [{"urls": list(DEFAULT_STUN_URLS)}]
    turn_url = os.getenv("WEBRTC_TURN_URL", "").strip()
    if turn_url:
        entry: dict = {"urls": [u.strip() for u in turn_url.split(",") if u.strip()]}
        turn_user = os.getenv("WEBRTC_TURN_USER", "").strip()
        turn_cred = os.getenv("WEBRTC_TURN_CREDENTIAL", "").strip()
        if turn_user:
            entry["username"] = turn_user
        if turn_cred:
            entry["credential"] = turn_cred
        servers.append(entry)
    return servers


def _build_rtc_configuration():
    ice_servers = []
    for item in get_ice_servers_dict():
        kwargs = {"urls": item["urls"]}
        if "username" in item:
            kwargs["username"] = item["username"]
        if "credential" in item:
            kwargs["credential"] = item["credential"]
        ice_servers.append(RTCIceServer(**kwargs))
    return RTCConfiguration(iceServers=ice_servers)


def strip_mdns_candidates(sdp: str) -> str:
    """
    Hapus baris kandidat mDNS (*.local) dari SDP Offer browser.
    Browser modern mengirim kandidat .local untuk privasi LAN, namun aioice mencoba
    me-resolve .local via multicast DNS yang bisa menggantung 10-30 detik di Windows.
    """
    lines = []
    for line in sdp.splitlines():
        if line.startswith("a=candidate:") and ".local " in line:
            continue
        lines.append(line)
    return "\r\n".join(lines) + "\r\n"


def _crop_even_frame(frame_bgr: np.ndarray, target_w: int, target_h: int) -> np.ndarray:
    """Crop tengah & resize cepat ke dimensi genap (wajib untuk encoder YUV420p WebRTC)."""
    target_w = max(16, target_w - (target_w % 2))
    target_h = max(16, target_h - (target_h % 2))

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

    return cv2.resize(cropped, (target_w, target_h), interpolation=cv2.INTER_LINEAR)


class HostVideoTrack(VideoStreamTrack):
    """VideoStreamTrack hingga 60 FPS untuk live kamera Host melalui WebRTC."""

    kind = "video"

    def __init__(
        self,
        frame_provider,
        target_size: tuple[int, int] = (480, 480),
        fps: int = 30,
        unified_provider=None,
        unified_size: tuple[int, int] | None = None,
    ):
        super().__init__()
        self._frame_provider = frame_provider
        self._unified_provider = unified_provider
        self._fps = max(10, min(60, int(fps)))
        self._frame_interval = 1.0 / self._fps
        w, h = target_size
        self._target_w = max(160, w - (w % 2))
        self._target_h = max(160, h - (h % 2))
        if unified_size is not None:
            uw, uh = unified_size
            self._unified_w = max(240, uw - (uw % 2))
            self._unified_h = max(160, uh - (uh % 2))
        else:
            self._unified_w = self._target_w
            self._unified_h = self._target_h
        self._clock_rate = 90000
        self._time_base = Fraction(1, self._clock_rate)
        self._start_time: float | None = None
        self._frame_count = 0
        self._blank = np.full((self._target_h, self._target_w, 3), (32, 18, 11), dtype=np.uint8)

    async def recv(self):
        if self._start_time is None:
            self._start_time = time.monotonic()
            pts = 0
        else:
            self._frame_count += 1
            target_time = self._start_time + self._frame_count * self._frame_interval
            delay = target_time - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            pts = int(round((time.monotonic() - self._start_time) * self._clock_rate))

        raw_bgr = None
        is_unified = False
        if self._unified_provider is not None:
            raw_bgr, is_unified = self._unified_provider()
        else:
            raw_bgr = self._frame_provider()

        if raw_bgr is not None and raw_bgr.size > 0:
            if is_unified:
                bgr = _crop_even_frame(raw_bgr, self._unified_w, self._unified_h)
            else:
                bgr = _crop_even_frame(raw_bgr, self._target_w, self._target_h)
        else:
            bgr = self._blank

        frame = VideoFrame.from_ndarray(bgr, format="bgr24")
        frame.pts = pts
        frame.time_base = self._time_base
        return frame


class WebRTCHostManager:
    """
    Mengelola RTCPeerConnection di background asyncio loop untuk 1 room Play Together.
    - Menerima SDP Offer & trickle ICE dari Guest browser
    - Mengirim live video Host (hingga 60 FPS) via WebRTC
    - Menerima live video Guest (25-30 FPS) dan langsung meneruskannya ke TogetherRoom
    - Jika koneksi WebRTC gagal/putus, TogetherRoom otomatis fallback ke WebSocket biner.
    """

    def __init__(self, room):
        self.room = room
        self.available = HAS_AIORTC
        self.guest_mirrored = True

        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._pc = None
        self._recv_task: asyncio.Task | None = None
        self._pending_ice: list[dict] = []
        self._closed = False

        if self.available:
            logging.info("[WebRTC] aiortc aktif (%s)", sys.executable)
            self._start_loop_thread()
        else:
            logging.warning(
                "[WebRTC] aiortc belum terpasang di interpreter %s — memakai WebSocket Fallback.",
                sys.executable,
            )

    def _start_loop_thread(self):
        ready = threading.Event()

        def _runner():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            self._loop = loop
            ready.set()
            try:
                loop.run_forever()
            finally:
                pending = asyncio.all_tasks(loop)
                for task in pending:
                    task.cancel()
                if pending:
                    try:
                        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                    except Exception:
                        pass
                loop.close()

        self._thread = threading.Thread(target=_runner, daemon=True, name="WebRTCLoop")
        self._thread.start()
        ready.wait(timeout=3.0)

    def _compute_stream_full_size(self) -> tuple[int, int]:
        """Ukuran stream gabungan 1 tempat (genap, ~640px sisi terpanjang mengikuti rasio frame penuh)."""
        full_w, full_h = self.room.frame_size
        ratio = full_w / max(1, full_h)
        if ratio >= 1.0:
            w = 640
            h = max(240, int(round(w / ratio)))
        else:
            h = 640
            w = max(240, int(round(h * ratio)))
        return w - (w % 2), h - (h % 2)

    def _compute_stream_half_size(self) -> tuple[int, int]:
        """Ukuran stream sisi Host (genap, ~480px sisi terpanjang untuk balance kualitas & CPU)."""
        full_w, full_h = self.room.frame_size
        if getattr(self.room, "split_vertical", False):
            half_w = max(1, full_w)
            half_h = max(1, full_h // 2)
        else:
            half_w = max(1, full_w // 2)
            half_h = max(1, full_h)
        ratio = half_w / half_h
        if ratio >= 1.0:
            w = 480
            h = max(240, int(round(w / ratio)))
        else:
            h = 480
            w = max(240, int(round(h * ratio)))
        return w - (w % 2), h - (h % 2)

    def handle_offer_async(self, sdp: str, sdp_type: str = "offer"):
        """Proses SDP Offer dari Guest di background asyncio loop."""
        if not self.available or self._closed or self._loop is None:
            self.room.send_to_guest({
                "type": "webrtc_unavailable",
                "reason": "aiortc tidak terpasang di Host; menggunakan fallback WebSocket.",
            })
            return
        asyncio.run_coroutine_threadsafe(self._handle_offer(sdp, sdp_type), self._loop)

    def handle_ice_candidate_async(self, candidate_payload: dict | None):
        """Terima trickle ICE candidate dari Guest browser."""
        if not self.available or self._closed or self._loop is None or not candidate_payload:
            return
        asyncio.run_coroutine_threadsafe(self._handle_ice_candidate(candidate_payload), self._loop)

    def reset_peer_async(self):
        """Tutup peer connection saat Guest disconnect agar siap menerima reconnect."""
        if not self.available or self._loop is None:
            return
        if not self._loop.is_closed():
            asyncio.run_coroutine_threadsafe(self._close_current_pc(), self._loop)

    async def _close_current_pc(self):
        if self._recv_task is not None:
            self._recv_task.cancel()
            try:
                await self._recv_task
            except (asyncio.CancelledError, Exception):
                pass
            self._recv_task = None

        pc = self._pc
        self._pc = None
        self._pending_ice.clear()
        self.room.set_webrtc_negotiating(False)
        self.room.set_webrtc_state(False)
        if pc is not None:
            try:
                await pc.close()
            except Exception:
                pass

    async def _send_signal_nonblocking(self, payload: dict):
        """Kirim pesan signaling lewat executor agar asyncio WebRTCLoop tidak pernah terblokir I/O."""
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self.room.send_to_guest, payload)

    async def _handle_offer(self, sdp: str, sdp_type: str):
        t_start = time.monotonic()
        logging.info("[WebRTC] Menerima SDP offer dari Guest (%d bytes)", len(sdp))
        try:
            await self._close_current_pc()
            self.room.set_webrtc_negotiating(True)

            pc = RTCPeerConnection(configuration=_build_rtc_configuration())
            self._pc = pc

            @pc.on("connectionstatechange")
            async def _on_conn_state():
                state = pc.connectionState
                logging.info("[WebRTC] Connection state: %s (ICE: %s)", state, pc.iceConnectionState)
                if state == "connected":
                    self.room.set_webrtc_negotiating(False)
                    self.room.set_webrtc_state(True)
                elif state in ("failed", "closed", "disconnected"):
                    self.room.set_webrtc_negotiating(False)
                    self.room.set_webrtc_state(False)

            @pc.on("iceconnectionstatechange")
            async def _on_ice_state():
                ice_state = pc.iceConnectionState
                logging.info("[WebRTC] ICE state: %s", ice_state)
                if ice_state in ("connected", "completed"):
                    self.room.set_webrtc_negotiating(False)
                    self.room.set_webrtc_state(True)
                elif ice_state in ("failed", "closed"):
                    self.room.set_webrtc_negotiating(False)
                    self.room.set_webrtc_state(False)

            @pc.on("track")
            def _on_track(track):
                logging.info("[WebRTC] Menerima track %s dari Guest", track.kind)
                if track.kind == "video":
                    if self._recv_task is not None:
                        self._recv_task.cancel()
                    self._recv_task = asyncio.ensure_future(self._consume_guest_track(track))

            # Tambahkan track kamera Host (25 FPS) untuk dikirim ke Guest
            stream_size = self._compute_stream_half_size()
            full_stream_size = self._compute_stream_full_size()
            host_track = HostVideoTrack(
                frame_provider=self.room.get_latest_host_frame,
                target_size=stream_size,
                fps=30,
                unified_provider=self.room.get_guest_stream_frame,
                unified_size=full_stream_size,
            )
            pc.addTrack(host_track)

            clean_sdp = strip_mdns_candidates(sdp)
            offer = RTCSessionDescription(sdp=clean_sdp, type=sdp_type or "offer")
            await pc.setRemoteDescription(offer)

            # Terapkan ICE candidate yang sempat masuk lebih dulu
            queued = list(self._pending_ice)
            self._pending_ice.clear()
            for cand_payload in queued:
                await self._apply_ice_candidate(pc, cand_payload)

            if pc.connectionState == "closed" or self._pc is not pc:
                return

            answer = await pc.createAnswer()
            await pc.setLocalDescription(answer)
            if self._closed or self._pc is not pc or pc.connectionState == "closed":
                return
            gather_ms = int((time.monotonic() - t_start) * 1000)

            answer_payload = {
                "type": "webrtc_answer",
                "sdp": pc.localDescription.sdp,
                "sdp_type": pc.localDescription.type,
            }
            # Kirim answer di thread executor agar event loop ICE langsung berjalan tanpa jeda
            asyncio.ensure_future(self._send_signal_nonblocking(answer_payload))
            logging.info("[WebRTC] Answer disiapkan dalam %d ms dan dikirim ke Guest", gather_ms)
        except Exception as exc:
            if self._pc is None:
                logging.info("[WebRTC] Negosiasi dibatalkan karena peer sudah ditutup.")
                return
            logging.exception("[WebRTC] Gagal memproses SDP offer")
            self.room.set_webrtc_negotiating(False)
            self.room.set_webrtc_state(False)
            asyncio.ensure_future(self._send_signal_nonblocking({
                "type": "webrtc_unavailable",
                "reason": f"WebRTC gagal dinegosiasi ({exc}); menggunakan WebSocket.",
            }))

    async def _handle_ice_candidate(self, payload: dict):
        pc = self._pc
        if pc is None or pc.remoteDescription is None:
            self._pending_ice.append(payload)
            return
        await self._apply_ice_candidate(pc, payload)

    async def _apply_ice_candidate(self, pc, payload: dict):
        cand_str = str(payload.get("candidate", "")).strip()
        if not cand_str or ".local " in cand_str:
            return
        try:
            # Browser mengirim string diawali "candidate:..."
            if cand_str.startswith("candidate:"):
                cand_str = cand_str[len("candidate:") :]
            candidate = candidate_from_sdp(cand_str)
            candidate.sdpMid = payload.get("sdpMid")
            candidate.sdpMLineIndex = payload.get("sdpMLineIndex")
            await pc.addIceCandidate(candidate)
        except Exception:
            logging.debug("[WebRTC] Mengabaikan ICE candidate yang tidak valid: %s", cand_str)

    async def _consume_guest_track(self, track):
        """Terima frame video Guest 25-30 FPS dari WebRTC dan teruskan ke preview Host."""
        try:
            while not self._closed:
                frame = await track.recv()
                bgr = frame.to_ndarray(format="bgr24")
                if bgr is None or bgr.size == 0:
                    continue
                if self.guest_mirrored:
                    bgr = cv2.flip(bgr, 1)
                self.room.update_guest_frame(bgr)
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logging.info("[WebRTC] Track Guest berakhir: %s", exc)
        finally:
            self.room.set_webrtc_state(False)

    def close(self):
        if self._closed:
            return
        self._closed = True
        loop = self._loop
        if loop is not None and not loop.is_closed():
            try:
                fut = asyncio.run_coroutine_threadsafe(self._close_current_pc(), loop)
                fut.result(timeout=2.0)
            except Exception:
                pass
            try:
                loop.call_soon_threadsafe(loop.stop)
            except Exception:
                pass
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
