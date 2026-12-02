import asyncio
import base64
import hashlib
import json
import os
import socket
import struct
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from background_engine import (
    PersonSegmenter,
    compose_unified_scene,
    load_available_backgrounds,
    load_background_bgr,
)
from together_server import (
    TogetherRoom,
    TogetherServer,
    compose_split_frame,
    encode_jpeg_b64,
    encode_jpeg_bytes,
    get_together_frame_size,
)
from tunnel_manager import extract_tunnel_url
from webrtc_peer import HAS_AIORTC, HostVideoTrack, strip_mdns_candidates


def _ws_connect(host: str, port: int, path: str) -> socket.socket:
    """Buka koneksi klien WebSocket RFC 6455 mentah untuk pengujian."""
    sock = socket.create_connection((host, port), timeout=5)
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    req = (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n"
        "\r\n"
    )
    sock.sendall(req.encode("ascii"))
    buf = bytearray()
    while not buf.endswith(b"\r\n\r\n"):
        ch = sock.recv(1)
        if not ch:
            raise RuntimeError("Handshake WebSocket terputus")
        buf.extend(ch)
    header_text = bytes(buf[:-4]).decode("ascii")
    expected = base64.b64encode(
        hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()
    ).decode("ascii")
    if "101 Switching Protocols" not in header_text or expected not in header_text:
        raise AssertionError(f"Handshake gagal: {header_text}")
    return sock


def _ws_send_json(sock: socket.socket, obj: dict):
    """Kirim frame teks WebSocket bermask (client -> server) sesuai RFC 6455."""
    payload = json.dumps(obj).encode("utf-8")
    mask = os.urandom(4)
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    header = bytearray([0x81])
    length = len(payload)
    if length < 126:
        header.append(0x80 | length)
    elif length < 65536:
        header.append(0x80 | 126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack("!Q", length))
    sock.sendall(bytes(header) + mask + masked)


def _ws_send_binary(sock: socket.socket, payload: bytes):
    """Kirim frame biner WebSocket bermask (client -> server) sesuai RFC 6455."""
    mask = os.urandom(4)
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    header = bytearray([0x82])
    length = len(payload)
    if length < 126:
        header.append(0x80 | length)
    elif length < 65536:
        header.append(0x80 | 126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack("!Q", length))
    sock.sendall(bytes(header) + mask + masked)


def _ws_recv_raw(sock: socket.socket) -> tuple[int, bytes]:
    """Baca satu frame WebSocket (opcode, payload)."""
    def _exact(n: int) -> bytes:
        out = bytearray()
        while len(out) < n:
            part = sock.recv(n - len(out))
            if not part:
                raise EOFError("Socket tertutup")
            out.extend(part)
        return bytes(out)

    b1, b2 = _exact(2)
    opcode = b1 & 0x0F
    length = b2 & 0x7F
    if length == 126:
        length = struct.unpack("!H", _exact(2))[0]
    elif length == 127:
        length = struct.unpack("!Q", _exact(8))[0]
    return opcode, _exact(length)


def _ws_recv_json(sock: socket.socket) -> dict:
    """Baca satu frame teks WebSocket (server -> client)."""
    opcode, data = _ws_recv_raw(sock)
    if opcode != 0x1:
        raise AssertionError(f"Ekspektasi frame teks (0x1), dapat 0x{opcode:x}")
    return json.loads(data.decode("utf-8"))


class SplitFrameTests(unittest.TestCase):
    def test_compose_split_frame_places_host_left_and_guest_right(self):
        # Host merah (BGR: 0, 0, 255), Guest biru (BGR: 255, 0, 0)
        host = np.full((480, 640, 3), (0, 0, 255), dtype=np.uint8)
        guest = np.full((480, 640, 3), (255, 0, 0), dtype=np.uint8)

        merged = compose_split_frame(host, guest, target_size=(800, 500), draw_divider=False)
        self.assertEqual(merged.shape, (500, 800, 3))

        left_pixel = merged[250, 100]
        right_pixel = merged[250, 700]
        self.assertEqual(tuple(left_pixel), (0, 0, 255))
        self.assertEqual(tuple(right_pixel), (255, 0, 0))

    def test_frame_size_follows_template_slot_ratio_with_even_width(self):
        tpl_wide = {"layout": [[60, 174, 480, 300]]}
        w, h = get_together_frame_size(tpl_wide)
        self.assertEqual(w % 2, 0)
        self.assertAlmostEqual(w / h, 480 / 300, places=2)

        tpl_portrait = {"layout": [[368, 499, 344, 433]]}
        pw, ph = get_together_frame_size(tpl_portrait)
        self.assertEqual(pw % 2, 0)
        self.assertLess(pw, ph)


class TunnelRegexTests(unittest.TestCase):
    def test_extracts_supported_https_tunnel_urls(self):
        samples = [
            "INF |  https://gentle-river-42.trycloudflare.com  |",
            "abc123.lhr.life tunneled with tls termination, https://abc123.lhr.life",
            "started tunnel url=https://cool-demo.ngrok-free.app",
            '{"address": "xyz789.lhr.life", "status": "success"}',
        ]
        expected = [
            "https://gentle-river-42.trycloudflare.com",
            "https://abc123.lhr.life",
            "https://cool-demo.ngrok-free.app",
            "https://xyz789.lhr.life",
        ]
        for line, exp in zip(samples, expected):
            got = extract_tunnel_url(line)
            self.assertEqual(got, exp, msg=f"Gagal mencocokkan: {line}")

    def test_ignores_admin_and_banner_urls(self):
        ignored = [
            "authenticated as anonymous user, manage tunnels at https://admin.localhost.run",
            "see docs at https://localhost.run/docs",
            "https://admin.lhr.life",
        ]
        for line in ignored:
            self.assertIsNone(extract_tunnel_url(line), msg=f"Seharusnya diabaikan: {line}")

    def test_strip_mdns_candidates_removes_only_local_hostnames(self):
        sdp = (
            "v=0\r\n"
            "a=candidate:1 1 udp 2122260223 abcdef-1234.local 54321 typ host\r\n"
            "a=candidate:2 1 udp 1686052607 103.130.167.208 54321 typ srflx raddr 192.168.1.2 rport 54321\r\n"
        )
        cleaned = strip_mdns_candidates(sdp)
        self.assertNotIn(".local", cleaned)
        self.assertIn("103.130.167.208", cleaned)


class TogetherServerIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.overlay_path = os.path.join(self.tmpdir.name, "overlay.png")
        Image.new("RGBA", (600, 1500), (20, 40, 80, 255)).save(self.overlay_path)

        self.template_data = {
            "name": "Template Uji 3 Take",
            "width": 600,
            "height": 1500,
            "photo_count": 3,
            "layout": [
                [60, 174, 480, 300],
                [60, 514, 480, 300],
                [60, 854, 480, 300],
            ],
            "overlay_full_path": self.overlay_path,
            "thumbnail_path": self.overlay_path,
        }
        self.room = TogetherRoom(self.template_data, timer_seconds=4)
        self.server = TogetherServer(self.room, host="127.0.0.1", port=0)
        self.port = self.server.start()

    def tearDown(self):
        self.server.stop()
        self.tmpdir.cleanup()

    def test_http_routes_and_websocket_sync_capture_and_result(self):
        base = f"http://127.0.0.1:{self.port}"

        # 1. Room HTML & API Info
        with urllib.request.urlopen(f"{base}/room/{self.room.room_id}") as resp:
            html = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            self.assertIn("Fotoskuy Play Together", html)

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(f"{base}/room/INVALID")
        self.assertEqual(ctx.exception.code, 404)

        with urllib.request.urlopen(f"{base}/api/room/{self.room.room_id}/info") as resp:
            info = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(info["photo_count"], 3)
            self.assertEqual(info["template_name"], "Template Uji 3 Take")

        with urllib.request.urlopen(f"{base}/api/room/{self.room.room_id}/template-preview") as resp:
            self.assertEqual(resp.status, 200)
            self.assertTrue(resp.read().startswith(b"\x89PNG"))

        # 2. WebSocket Guest join, live preview, synchronized HD capture, room full, final result
        events = []
        self.room.on_guest_change = lambda conn, name: events.append((conn, name))

        ws = _ws_connect("127.0.0.1", self.port, f"/ws/{self.room.room_id}")
        try:
            welcome = _ws_recv_json(ws)
            self.assertEqual(welcome["type"], "welcome")
            self.assertEqual(welcome["photo_count"], 3)
            self.assertTrue(self.room.guest_connected)

            # Guest kedua ditolak dengan room_full
            ws2 = _ws_connect("127.0.0.1", self.port, f"/ws/{self.room.room_id}")
            try:
                msg2 = _ws_recv_json(ws2)
                self.assertEqual(msg2["type"], "room_full")
            finally:
                ws2.close()

            # Uji jalur WebSocket Fallback biner (simulasi selesai/batal negosiasi WebRTC)
            self.room.set_webrtc_negotiating(False)
            guest_img = np.full((360, 320, 3), (40, 200, 120), dtype=np.uint8)
            _ws_send_binary(ws, encode_jpeg_bytes(guest_img, quality=52))

            host_img = np.full((360, 320, 3), (120, 40, 200), dtype=np.uint8)
            self.room.send_host_preview(host_img)
            op, bin_payload = _ws_recv_raw(ws)
            self.assertEqual(op, 0x2)
            self.assertTrue(bin_payload.startswith(b"\xff\xd8"))  # Header JPEG valid
            self.assertGreaterEqual(self.room.guest_frame_seq, 1)

            # Sinkronisasi capture HD (tes payload > 64KB agar jalur 16-bit/64-bit teruji)
            self.room.prepare_take_capture(1)
            self.room.notify_capture_now(1, 3)
            cap_cmd = _ws_recv_json(ws)
            self.assertEqual(cap_cmd["type"], "capture_now")
            self.assertEqual(cap_cmd["take"], 1)

            rng = np.random.default_rng(42)
            hd_guest = rng.integers(0, 255, size=(720, 640, 3), dtype=np.uint8)
            hd_b64 = encode_jpeg_b64(hd_guest, quality=92)
            self.assertGreater(len(hd_b64), 70000)
            _ws_send_json(ws, {"type": "guest_capture", "take": 1, "jpeg_b64": hd_b64})

            received_hd = self.room.wait_guest_capture(1, timeout=4.0)
            self.assertIsNotNone(received_hd)
            self.assertEqual(received_hd.shape, (720, 640, 3))

            # Kirim hasil akhir ke Guest, lalu kirim link Supabase bersama & pastikan identik
            res_jpg = os.path.join(self.tmpdir.name, "final.jpg")
            Image.new("RGB", (600, 1500), (240, 98, 123)).save(res_jpg)
            self.room.set_final_result(res_jpg, None, uploading=True)

            res_msg = _ws_recv_json(ws)
            self.assertEqual(res_msg["type"], "result")
            self.assertIn("/result.jpg", res_msg["photo_url"])
            self.assertTrue(res_msg["uploading"])

            shared_supabase_url = "https://demo.supabase.co/storage/v1/object/public/photos/shared123.jpg"
            shared_landing_url = "https://landing.fotoskuy.test/?s=abc12345"
            self.room.set_shared_download_links({
                "landing": shared_landing_url,
                "photo": shared_supabase_url,
            })
            links_msg = _ws_recv_json(ws)
            self.assertEqual(links_msg["type"], "download_links")
            self.assertEqual(links_msg["links"]["landing"], shared_landing_url)
            self.assertEqual(links_msg["links"]["photo"], shared_supabase_url)
            self.assertEqual(self.room.shared_download_links["landing"], shared_landing_url)
            self.assertEqual(self.room.shared_download_links["photo"], shared_supabase_url)

            with urllib.request.urlopen(f"{base}/api/room/{self.room.room_id}/info") as info_resp:
                info_after = json.loads(info_resp.read().decode("utf-8"))
                self.assertTrue(info_after["has_result"])
                self.assertEqual(info_after["result"]["download_links"]["landing"], shared_landing_url)

            with urllib.request.urlopen(f"{base}{res_msg['photo_url']}&download=1") as dl:
                self.assertEqual(dl.status, 200)
                self.assertIn("attachment", dl.headers.get("Content-Disposition", ""))
                self.assertGreater(len(dl.read()), 500)
        finally:
            ws.close()

    @unittest.skipUnless(HAS_AIORTC, "aiortc tidak terpasang")
    def test_webrtc_bidirectional_video_via_websocket_signaling(self):
        from aiortc import RTCPeerConnection, RTCSessionDescription

        # Siapkan frame Host agar HostVideoTrack mengirim gambar berwarna nyata
        host_sample = np.full((360, 480, 3), (30, 180, 220), dtype=np.uint8)
        self.room.send_host_preview(host_sample)

        ws = _ws_connect("127.0.0.1", self.port, f"/ws/{self.room.room_id}")
        try:
            welcome = _ws_recv_json(ws)
            self.assertEqual(welcome["type"], "welcome")
            self.assertTrue(welcome["webrtc_enabled"])

            async def _run_guest_peer():
                # Gunakan konfigurasi lokal (tanpa STUN eksternal) agar tes berjalan offline di sandbox
                pc = RTCPeerConnection()
                received_host_frame = asyncio.Event()
                host_frames = []

                @pc.on("track")
                def _on_track(track):
                    if track.kind == "video":
                        async def _read_one():
                            frm = await track.recv()
                            host_frames.append(frm.to_ndarray(format="bgr24"))
                            received_host_frame.set()

                        asyncio.ensure_future(_read_one())

                guest_sample = np.full((360, 480, 3), (210, 60, 40), dtype=np.uint8)
                guest_track = HostVideoTrack(lambda: guest_sample, target_size=(320, 240), fps=20)
                pc.addTrack(guest_track)

                offer = await pc.createOffer()
                await pc.setLocalDescription(offer)

                _ws_send_json(ws, {
                    "type": "webrtc_offer",
                    "sdp": pc.localDescription.sdp,
                    "sdp_type": pc.localDescription.type,
                })

                # Baca sampai dapat webrtc_answer (abaikan frame biner fallback jika sempat lewat)
                answer_msg = None
                for _ in range(15):
                    op, payload = _ws_recv_raw(ws)
                    if op == 0x1:
                        data = json.loads(payload.decode("utf-8"))
                        if data.get("type") == "webrtc_answer":
                            answer_msg = data
                            break

                self.assertIsNotNone(answer_msg, "Tidak menerima webrtc_answer dari Host")
                await pc.setRemoteDescription(
                    RTCSessionDescription(sdp=answer_msg["sdp"], type=answer_msg["sdp_type"])
                )

                await asyncio.wait_for(received_host_frame.wait(), timeout=8.0)

                # Tunggu frame Guest sampai ke Host lewat WebRTC
                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline and (
                    not self.room.webrtc_connected or self.room.guest_frame_seq == 0
                ):
                    await asyncio.sleep(0.1)

                await pc.close()
                return host_frames

            host_frames = asyncio.run(_run_guest_peer())
            self.assertGreater(len(host_frames), 0)
            self.assertGreater(self.room.guest_frame_seq, 0)
            self.assertIsNotNone(self.room.get_latest_guest_frame())
        finally:
            ws.close()


    def test_shared_upload_reuses_same_supabase_link_for_host_and_guest(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from app import App

        res_jpg = os.path.join(self.tmpdir.name, "shared.jpg")
        Image.new("RGB", (600, 900), (10, 200, 150)).save(res_jpg)

        mock_upload_manager = Mock()
        mock_upload_manager.upload_file.return_value = (
            "https://demo.supabase.co/storage/v1/object/public/photos/same_file.jpg"
        )
        mock_upload_manager.insert_photo_session.return_value = True
        mock_upload_manager.build_landing_url.side_effect = (
            lambda sid: f"https://landing.fotoskuy.test/?s={sid}"
        )
        engine = SimpleNamespace(
            upload_manager=mock_upload_manager,
            together_room=self.room,
            is_together=True,
            config={"name": "Template Uji"},
            raw_photo_paths=[],
        )
        fake_app = App.__new__(App)

        first = fake_app._upload_shared_asset(engine, "photo", res_jpg, None)
        second = fake_app._upload_shared_asset(engine, "photo", res_jpg, None)

        expected_landing = f"https://landing.fotoskuy.test/?s={engine.session_sid}"
        self.assertEqual(first, second)
        self.assertEqual(self.room.shared_download_links["photo"], first)
        self.assertEqual(self.room.shared_download_links["landing"], expected_landing)
        self.assertEqual(engine.shared_links["landing"], expected_landing)
        self.assertEqual(mock_upload_manager.upload_file.call_count, 1)
        mock_upload_manager.insert_photo_session.assert_called_once()

    def test_closing_together_room_notifies_guest_and_allows_restarting_room(self):
        from unittest.mock import patch
        import app as app_mod

        with patch("ui.togetherRoom.list_available_cameras", return_value=["Camera 0"]), \
             patch("ui.togetherRoom.TogetherRoomPage._start_camera"), \
             patch("ui.togetherRoom.TogetherRoomPage._start_tunnel"):
            a = app_mod.App()
            try:
                a.withdraw()
                a.update()
                a.start_together_mode()
                a.update()
                tpl = a._load_templates()[0]

                # 1. Masuk Room #1 dan sambungkan Guest via WebSocket
                a.show_template_preview_page(tpl)
                a.update()
                a.start_selected_template(tpl)
                a.update()
                room1 = a._together_page.room
                port1 = a._together_page.port

                ws = _ws_connect("127.0.0.1", port1, f"/ws/{room1.room_id}")
                try:
                    welcome = _ws_recv_json(ws)
                    self.assertEqual(welcome["type"], "welcome")
                    self.assertTrue(room1.guest_connected)

                    # 2. Host klik Kembali -> room langsung ditutup non-blocking & Guest dapat room_closed
                    t0 = time.monotonic()
                    a._together_page._handle_back()
                    a.update()
                    elapsed = time.monotonic() - t0
                    self.assertLess(elapsed, 1.5)
                    self.assertIsNone(a._together_page)
                    self.assertIsNone(a._together_host_bar)
                    # Pastikan tidak ada host_bar bocor di page_container
                    self.assertEqual(len(a.page_container.winfo_children()), 1)

                    closed_msg = _ws_recv_json(ws)
                    self.assertEqual(closed_msg["type"], "room_closed")
                    self.assertTrue(room1._closed_event.is_set())
                finally:
                    ws.close()

                # 3. Kembali ke pemilihan template lalu buka Room #2 -> harus berhasil & ID baru
                a.show_template_page()
                a.update()
                self.assertEqual(len(a.page_container.winfo_children()), 1)

                a.show_template_preview_page(tpl)
                a.update()
                a.start_selected_template(tpl)
                a.update()
                room2 = a._together_page.room
                self.assertNotEqual(room1.room_id, room2.room_id)
                self.assertEqual(len(a.page_container.winfo_children()), 2)

                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(f"http://127.0.0.1:{a._together_page.port}/api/room/{room2.room_id}/info") as resp:
                    self.assertEqual(resp.status, 200)
            finally:
                a.on_closing()


class BackgroundRemovalTests(unittest.TestCase):
    def test_load_available_backgrounds_and_segmenter_ready(self):
        bgs = load_available_backgrounds()
        self.assertGreaterEqual(len(bgs), 1)
        first_bgr = load_background_bgr(bgs[0].path)
        self.assertIsNotNone(first_bgr)
        self.assertEqual(first_bgr.ndim, 3)
        self.assertEqual(first_bgr.shape[2], 3)

        seg = PersonSegmenter()
        self.assertTrue(seg.available, "Model PP-HumanSeg ONNX harus tersedia di models/")

    def test_compose_unified_scene_fast_and_hd_without_cache_drift(self):
        seg = PersonSegmenter()
        self.assertTrue(seg.available)
        bg = np.full((400, 640, 3), (20, 210, 40), dtype=np.uint8)
        host = np.full((360, 480, 3), (200, 40, 30), dtype=np.uint8)
        guest = np.full((360, 480, 3), (30, 50, 220), dtype=np.uint8)

        # Tanpa Guest (waiting hint)
        solo = compose_unified_scene(host, None, bg, seg, target_size=(640, 400), fast=True, host_seq=1)
        self.assertEqual(solo.shape, (400, 640, 3))
        self.assertEqual(solo.dtype, np.uint8)

        # Dengan Host + Guest (cached host_seq tidak boleh menyusut karena mutasi in-place)
        first = compose_unified_scene(
            host, guest, bg, seg, target_size=(640, 400), fast=True, host_seq=1, guest_seq=1
        )
        second = compose_unified_scene(
            host, guest, bg, seg, target_size=(640, 400), fast=True, host_seq=1, guest_seq=1
        )
        self.assertTrue(np.array_equal(first, second))

        # Mode HD capture
        hd = compose_unified_scene(
            host, guest, bg, seg, target_size=(960, 600), fast=False, show_waiting_hint=False
        )
        self.assertEqual(hd.shape, (600, 960, 3))
        self.assertEqual(hd.dtype, np.uint8)

    def test_room_virtual_background_toggle_syncs_guest_ws_and_stream(self):
        template = {
            "name": "Bg Test",
            "photo_count": 2,
            "layout": [(0, 0, 800, 500), (0, 520, 800, 500)],
        }
        room = TogetherRoom(template, timer_seconds=3)
        server = TogetherServer(room)
        port = server.start()
        sock = None
        try:
            sock = _ws_connect("127.0.0.1", port, f"/ws/{room.room_id}")
            welcome = _ws_recv_json(sock)
            self.assertEqual(welcome.get("type"), "welcome")
            self.assertFalse(welcome.get("bg_removal_enabled"))

            bg = np.full((400, 640, 3), (30, 180, 240), dtype=np.uint8)
            host = np.full((360, 480, 3), (220, 60, 40), dtype=np.uint8)
            guest = np.full((360, 480, 3), (40, 220, 90), dtype=np.uint8)
            room.send_host_preview(host)
            room.update_guest_frame(guest)

            # Default OFF: stream ke Guest adalah frame Host saja (is_unified=False)
            stream_off, unified_off = room.get_guest_stream_frame()
            self.assertIsNotNone(stream_off)
            self.assertFalse(unified_off)

            def _recv_next_json() -> dict:
                for _ in range(12):
                    opcode, payload = _ws_recv_raw(sock)
                    if opcode == 0x1:
                        return json.loads(payload.decode("utf-8"))
                raise AssertionError("Tidak menerima pesan JSON dari server")

            # Aktifkan background removal -> Guest WS menerima event bg_mode
            room.set_virtual_background(True, bg_bgr=bg, bg_name="Sunset Beach")
            bg_on_msg = _recv_next_json()
            self.assertEqual(bg_on_msg.get("type"), "bg_mode")
            self.assertTrue(bg_on_msg.get("enabled"))
            self.assertEqual(bg_on_msg.get("bg_name"), "Sunset Beach")

            composed = room.compose_frame(host, guest, target_size=(640, 400), fast=True, host_seq=1, guest_seq=1)
            self.assertEqual(composed.shape, (400, 640, 3))
            stream_on, unified_on = room.get_guest_stream_frame()
            self.assertIsNotNone(stream_on)
            self.assertTrue(unified_on)

            # Endpoint /info melaporkan state aktif
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(f"http://127.0.0.1:{port}/api/room/{room.room_id}/info") as resp:
                info = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(info.get("bg_removal_enabled"))
            self.assertEqual(info.get("bg_name"), "Sunset Beach")

            # Nonaktifkan kembali -> Guest WS menerima enabled=False
            room.set_virtual_background(False)
            bg_off_msg = _recv_next_json()
            self.assertEqual(bg_off_msg.get("type"), "bg_mode")
            self.assertFalse(bg_off_msg.get("enabled"))
            _, unified_after = room.get_guest_stream_frame()
            self.assertFalse(unified_after)
        finally:
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
            server.stop()

    def test_together_room_ui_background_toggle_and_picker(self):
        from unittest import mock
        import customtkinter as ctk
        from ui.togetherRoom import TogetherRoomPage

        root = ctk.CTk()
        root.withdraw()
        page = None
        try:
            template = {
                "name": "UI Bg Test",
                "photo_count": 2,
                "layout": [(0, 0, 800, 500), (0, 520, 800, 500)],
            }
            with mock.patch.object(TogetherRoomPage, "_start_camera", lambda self: None), \
                 mock.patch.object(TogetherRoomPage, "_start_tunnel", lambda self: None):
                page = TogetherRoomPage(root, template)
                root.update_idletasks()

                # Default OFF: pemilih background tersembunyi
                self.assertFalse(page.bg_removal_var.get())
                self.assertFalse(page.room.bg_removal_enabled)
                self.assertFalse(page.bg_picker_frame.winfo_ismapped())
                self.assertGreaterEqual(len(page._bg_map), 1)

                # Aktifkan switch -> room aktif & background terpilih
                page.bg_removal_var.set(True)
                page._on_bg_toggle()
                root.update_idletasks()
                self.assertTrue(page.room.bg_removal_enabled)
                self.assertIsNotNone(page.room._bg_image_bgr)
                self.assertIn("1 Tempat", page.stage_title_lbl.cget("text"))

                # Ganti ke pilihan background lain bila ada >1
                labels = list(page._bg_map.keys())
                if len(labels) > 1:
                    page.bg_choice_var.set(labels[1])
                    page._on_bg_selected(labels[1])
                    self.assertEqual(page.room.bg_name, labels[1])

                # Muat ulang folder tetap menjaga state aktif
                page._reload_backgrounds()
                self.assertTrue(page.room.bg_removal_enabled)

                # Nonaktifkan kembali -> kembali ke Split-2
                page.bg_removal_var.set(False)
                page._on_bg_toggle()
                root.update_idletasks()
                self.assertFalse(page.room.bg_removal_enabled)
                self.assertIn("Split-2", page.stage_title_lbl.cget("text"))
        finally:
            if page is not None:
                page.cleanup()
            root.destroy()


if __name__ == "__main__":
    unittest.main()
