import os
import uuid
import mimetypes
import logging
import socket
import requests
import qrcode
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
from dotenv import load_dotenv
import threading
import time
import zipfile
import math

# Membaca konfigurasi dari file .env di folder aplikasi (dan fallback cwd)
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
load_dotenv()

_MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".zip": "application/zip",
}


class UploadManager:
    MAX_RETRIES = 2

    def __init__(self):
        self.supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
        self.supabase_key = os.getenv("SUPABASE_KEY", "").strip()
        self.supabase_bucket = os.getenv("SUPABASE_BUCKET", "").strip()
        self.last_error = ""

        self._validate_config()

    def _validate_config(self):
        """Periksa apakah konfigurasi Supabase berhasil dibaca."""
        missing = []

        if not self.supabase_url:
            missing.append("SUPABASE_URL")

        if not self.supabase_key:
            missing.append("SUPABASE_KEY")

        if not self.supabase_bucket:
            missing.append("SUPABASE_BUCKET")

        if missing:
            raise RuntimeError(
                "Konfigurasi Supabase belum lengkap: "
                + ", ".join(missing)
                + ". Periksa file .env."
            )

        if not self.supabase_url.startswith("https://"):
            raise RuntimeError(
                "SUPABASE_URL tidak valid. "
                "Formatnya harus https://PROJECT_ID.supabase.co"
            )

        print("[Supabase] Konfigurasi berhasil dibaca.")
        print(f"[Supabase] URL: {self.supabase_url}")
        print(f"[Supabase] Bucket: {self.supabase_bucket}")
        print("[Supabase] Key: berhasil dibaca")

    @staticmethod
    def _has_ipv4_route() -> bool:
        """Periksa cepat lewat tabel routing OS apakah laptop memiliki rute IPv4 keluar."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("1.1.1.1", 53))
            local_ip = sock.getsockname()[0]
            return bool(local_ip) and not local_ip.startswith("169.254.")
        except OSError:
            return False
        finally:
            sock.close()

    @staticmethod
    def _extract_error_detail(response) -> str:
        try:
            payload = response.json()
            if isinstance(payload, dict):
                parts = [
                    str(payload.get(k)).strip()
                    for k in ("error", "message")
                    if payload.get(k)
                ]
                if parts:
                    return " - ".join(dict.fromkeys(parts))
        except Exception:
            pass
        return (response.text or "").strip()[:300]

    # ─────────────────────────────────────────────────────────────
    # UPLOAD
    # ─────────────────────────────────────────────────────────────

    def upload_file(self, filepath):
        """
        Upload file ke Supabase Storage.

        Mendukung gambar, GIF, dan ZIP.
        Return URL publik jika berhasil atau None jika gagal.
        """
        self.last_error = ""
        if not os.path.isfile(filepath):
            self.last_error = f"File tidak ditemukan: {filepath}"
            logging.error("[Supabase] %s", self.last_error)
            print(f"Upload gagal: {self.last_error}")
            return None

        original_filename = os.path.basename(filepath)
        file_size = os.path.getsize(filepath)

        # Ambil ekstensi file, misalnya .jpg, .gif, atau .zip
        extension = os.path.splitext(original_filename)[1].lower()

        # Nama acak agar file tidak menimpa file sebelumnya
        remote_filename = f"{uuid.uuid4().hex}{extension}"

        # Deteksi Content-Type standar (hindari MIME non-standar dari registry Windows)
        content_type = _MIME_TYPES.get(extension)
        if content_type is None:
            content_type, _ = mimetypes.guess_type(filepath)
        if content_type is None:
            content_type = "application/octet-stream"

        # Endpoint upload Supabase Storage
        upload_url = (
            f"{self.supabase_url}/storage/v1/object/"
            f"{self.supabase_bucket}/{remote_filename}"
        )

        headers = {
            "apikey": self.supabase_key,
            "Content-Type": content_type,
            "x-upsert": "false",
        }
        # Key format baru Supabase (sb_secret_ / sb_publishable_) bukan JWT,
        # sehingga dikirim melalui header `apikey` saja; legacy JWT (eyJ...)
        # tetap dikirim juga melalui `Authorization: Bearer`.
        is_modern_key = self.supabase_key.startswith(("sb_secret_", "sb_publishable_"))
        if not is_modern_key:
            headers["Authorization"] = f"Bearer {self.supabase_key}"

        retried_with_bearer = False

        for attempt in range(1, self.MAX_RETRIES + 1):
            try:
                print(
                    f"[Upload Attempt {attempt}] "
                    f"{original_filename} ({file_size // 1024} KB)"
                )

                print(f"[Supabase] Endpoint: {upload_url}")
                print(f"[Supabase] Content-Type: {content_type}")
                print("[Supabase] Mulai mengirim file...")

                with open(filepath, "rb") as file:
                    response = requests.post(
                        upload_url,
                        headers=headers,
                        data=file,
                        timeout=(10, 45),
                    )

                print(f"[Supabase] Respons diterima: HTTP {response.status_code}")

                if response.status_code in (200, 201):
                    public_url = (
                        f"{self.supabase_url}/storage/v1/object/public/"
                        f"{self.supabase_bucket}/{remote_filename}"
                    )

                    self.last_error = ""
                    logging.info("[Supabase] Upload berhasil: %s", public_url)
                    print("Upload ke Supabase berhasil!")
                    print(f"Link publik: {public_url}")

                    return public_url

                detail = self._extract_error_detail(response)
                logging.error(
                    "[Supabase] Upload gagal (HTTP %s): %s",
                    response.status_code,
                    detail,
                )
                print(
                    f"Upload gagal (HTTP {response.status_code}): "
                    f"{detail}"
                )

                # Fallback bila gateway Supabase Storage meminta header Authorization
                if (
                    is_modern_key
                    and not retried_with_bearer
                    and response.status_code in (400, 401, 403)
                    and "authorization" in detail.lower()
                ):
                    retried_with_bearer = True
                    headers["Authorization"] = f"Bearer {self.supabase_key}"
                    logging.info("[Supabase] Mencoba ulang dengan header Authorization Bearer...")
                    with open(filepath, "rb") as file:
                        response = requests.post(
                            upload_url,
                            headers=headers,
                            data=file,
                            timeout=(10, 45),
                        )
                    if response.status_code in (200, 201):
                        public_url = (
                            f"{self.supabase_url}/storage/v1/object/public/"
                            f"{self.supabase_bucket}/{remote_filename}"
                        )
                        self.last_error = ""
                        logging.info("[Supabase] Upload berhasil (fallback Bearer): %s", public_url)
                        return public_url
                    detail = self._extract_error_detail(response)

                # Error konfigurasi tidak perlu dicoba berulang
                if response.status_code == 400:
                    self.last_error = (
                        f"Permintaan ditolak Supabase (HTTP 400): {detail}\n"
                        "Periksa format file dan pengaturan bucket."
                    )
                    return None

                if response.status_code == 401:
                    self.last_error = (
                        f"Key Supabase tidak valid (HTTP 401): {detail}\n"
                        "Periksa SUPABASE_KEY di file .env."
                    )
                    return None

                if response.status_code == 403:
                    self.last_error = (
                        f"Akses ke Storage ditolak (HTTP 403): {detail}\n"
                        "Periksa key Supabase dan policy/izin bucket."
                    )
                    return None

                if response.status_code == 404:
                    self.last_error = (
                        f"Project atau bucket '{self.supabase_bucket}' tidak ditemukan (HTTP 404): {detail}\n"
                        "Periksa SUPABASE_URL dan SUPABASE_BUCKET di file .env."
                    )
                    return None

                if response.status_code == 413:
                    self.last_error = (
                        f"Ukuran file ({file_size // 1024} KB) melebihi batas bucket Supabase (HTTP 413)."
                    )
                    return None

                self.last_error = f"Server Supabase mengembalikan HTTP {response.status_code}: {detail}"

            except requests.Timeout:
                self.last_error = (
                    "Koneksi ke Supabase timeout saat mengupload file. "
                    "Periksa kecepatan/kestabilan internet lalu coba lagi."
                )
                logging.warning("[Supabase] Upload timeout pada percobaan %s.", attempt)
                print(f"Upload timeout pada percobaan {attempt}.")

            except requests.ConnectionError as error:
                err_str = str(error)
                if not self._has_ipv4_route() and (
                    "getaddrinfo" in err_str.lower()
                    or "11001" in err_str
                    or "11004" in err_str
                    or "10051" in err_str
                    or "nameresolutionerror" in err_str.lower()
                ):
                    self.last_error = (
                        "Jaringan Wi-Fi laptop saat ini tidak memiliki koneksi IPv4 "
                        "(hanya IPv6 / gagal mendapat IP dari DHCP), sedangkan server "
                        "Supabase Storage membutuhkan koneksi IPv4.\n\n"
                        "Solusi: putuskan lalu sambungkan ulang Wi-Fi, jalankan 'ipconfig /renew', "
                        "atau ganti ke hotspot/Wi-Fi lain."
                    )
                    logging.error("[Supabase] Tidak ada rute IPv4 ke Supabase: %s", error)
                    print(f"Tidak dapat terhubung ke Supabase (IPv4 tidak tersedia): {error}")
                    return None
                self.last_error = (
                    f"Tidak dapat terhubung ke server Supabase ({self.supabase_url}).\n"
                    f"Detail: {error}"
                )
                logging.error("[Supabase] Gagal koneksi (percobaan %s): %s", attempt, error)
                print(f"Tidak dapat terhubung ke Supabase: {error}")

            except requests.RequestException as error:
                self.last_error = f"Request upload gagal: {error}"
                logging.error("[Supabase] Request upload gagal: %s", error)
                print(f"Request upload gagal: {error}")

            except OSError as error:
                self.last_error = f"File tidak dapat dibaca: {error}"
                logging.error("[Supabase] %s", self.last_error)
                print(self.last_error)
                return None

            if attempt < self.MAX_RETRIES:
                print("Mencoba ulang dalam 2 detik...")
                time.sleep(2)

        logging.error("[Supabase] Upload gagal setelah semua percobaan: %s", self.last_error)
        print("Upload gagal setelah semua percobaan.")
        return None

    # ─────────────────────────────────────────────────────────────
    # QR CODE
    # ─────────────────────────────────────────────────────────────

    def generate_qr(self, url, output_path="qr_share_internet.png"):
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=4,
        )
        qr.add_data(url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        img.save(output_path)
        return output_path

    # ─────────────────────────────────────────────────────────────
    # QR WINDOW (Tkinter — lebih cantik dari OpenCV)
    # ─────────────────────────────────────────────────────────────

    def show_qr_window(
        self, qr_path, url, timeout=40, reupload_callback=None, close_callback=None,
        download_label="Foto",
        timeout_callback=None, wait=True, parent=None,
    ):
        """Tampilkan QR dengan countdown visual, tombol Tutup & Upload Ulang."""
        with Image.open(qr_path) as source:
            qr_img_raw = source.resize((280, 280), Image.LANCZOS)
        is_embedded = parent is not None
        if is_embedded:
            root = tk.Frame(parent, bg="#0f3460")
            root.place(x=0, y=0, relwidth=1, relheight=1)
            root.lift()
        else:
            root = tk.Toplevel()
            root.title(f"Scan untuk Download {download_label}")
            root.configure(bg="#0f3460")
            root.resizable(False, False)
            root.grab_set()

        # ── Title ──────────────────────────────────────────────
        tk.Label(
            root,
            text="📸 SCAN UNTUK DOWNLOAD",
            font=("Segoe UI", 18, "bold"),
            bg="#0f3460",
            fg="#e94560",
        ).pack(pady=(18, 2))

        tk.Label(
            root, text=download_label, font=("Segoe UI", 12, "bold"),
            bg="#0f3460", fg="#00d4aa",
        ).pack(pady=4)

        tk.Label(
            root, text="Scan QR, lalu tekan Download di halaman yang terbuka.",
            font=("Segoe UI", 10), bg="#0f3460", fg="#a8a8b3",
        ).pack(padx=16)

        tk.Label(
            root,
            text="Foto tersimpan di Supabase Storage",
            font=("Segoe UI", 10),
            bg="#0f3460",
            fg="#a8a8b3",
        ).pack()

        # ── QR Image ───────────────────────────────────────────
        qr_tk = ImageTk.PhotoImage(qr_img_raw, master=root)

        qr_frame = tk.Label(
            root, image=qr_tk, bg="white", relief="flat", bd=8
        )
        qr_frame.image = qr_tk  # prevent GC
        qr_frame.pack(padx=28, pady=14)

        # ── URL Label ──────────────────────────────────────────
        url_display = url if len(url) < 52 else url[:49] + "…"
        tk.Label(
            root,
            text=url_display,
            font=("Consolas", 9),
            bg="#0f3460",
            fg="#00d4aa",
            wraplength=320,
        ).pack(pady=(0, 6))

        # ── Countdown ─────────────────────────────────────────
        count_var = tk.StringVar(value=f"⏱ {timeout} detik")
        count_label = tk.Label(
            root,
            textvariable=count_var,
            font=("Segoe UI", 14),
            bg="#0f3460",
            fg="#f5a623",
        )
        count_label.pack(pady=4)

        # ── Buttons ────────────────────────────────────────────
        btn_frame = tk.Frame(root, bg="#0f3460")
        btn_frame.pack(pady=14)

        timer_id = None
        closed = False

        def cancel_timer():
            nonlocal timer_id
            if timer_id is not None:
                root.after_cancel(timer_id)
                timer_id = None

        def on_destroy(event):
            nonlocal closed
            if event.widget is root:
                closed = True
                cancel_timer()

        root.bind("<Destroy>", on_destroy, add="+")

        def destroy_window():
            nonlocal closed
            if closed:
                return False
            closed = True
            cancel_timer()
            root.destroy()
            return True

        def close_window():
            if not destroy_window():
                return
            if close_callback:
                close_callback()

        def on_close():
            close_window()

        def on_reupload():
            if not destroy_window():
                return
            if reupload_callback:
                reupload_callback()

        btn_close = tk.Button(
            btn_frame,
            text="✖  Tutup",
            font=("Segoe UI", 11, "bold"),
            bg="#e94560",
            fg="white",
            activebackground="#c73652",
            relief="flat",
            cursor="hand2",
            padx=18,
            pady=8,
            command=on_close,
        )
        btn_close.grid(row=0, column=0, padx=10)

        if reupload_callback:
            btn_reup = tk.Button(
                btn_frame,
                text="🔄  Upload Ulang",
                font=("Segoe UI", 11, "bold"),
                bg="#16213e",
                fg="#00d4aa",
                activebackground="#00d4aa",
                activeforeground="#16213e",
                relief="flat",
                cursor="hand2",
                padx=18,
                pady=8,
                command=on_reupload,
            )
            btn_reup.grid(row=0, column=1, padx=10)

        # ── Countdown timer loop ───────────────────────────────
        deadline = time.monotonic() + timeout

        def _tick():
            nonlocal timer_id
            timer_id = None
            if closed:
                return
            remaining = max(0, math.ceil(deadline - time.monotonic()))
            if remaining <= 0:
                if destroy_window():
                    callback = timeout_callback or close_callback
                    if callback:
                        callback()
                return
            count_var.set(f"⏱ {remaining} detik")
            timer_id = root.after(1000, _tick)

        timer_id = root.after(1000, _tick)
        if not is_embedded:
            root.protocol("WM_DELETE_WINDOW", close_window)
            if wait:
                root.wait_window()
        return root
    def create_bundle(self, photo_path, gif_path):
        """Paket satu sesi saja agar satu link dapat mengunduh foto dan GIF."""
        if not os.path.isfile(photo_path) or not os.path.isfile(gif_path):
            raise FileNotFoundError("Foto atau GIF untuk paket download tidak ditemukan.")
        bundle_path = os.path.splitext(photo_path)[0] + ".zip"
        with zipfile.ZipFile(bundle_path, "w", compression=zipfile.ZIP_STORED) as bundle:
            bundle.write(photo_path, arcname="foto.jpg")
            bundle.write(gif_path, arcname="animasi.gif")
        return bundle_path

