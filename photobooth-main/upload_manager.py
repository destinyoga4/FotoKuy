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
import webbrowser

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
        self.landing_base_url = os.getenv("LANDING_BASE_URL", "").strip().rstrip("/")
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

        if not self.landing_base_url:
            missing.append("LANDING_BASE_URL")
        elif not self.landing_base_url.startswith(("http://", "https://")):
            raise RuntimeError(
                "LANDING_BASE_URL tidak valid. Formatnya harus https://domain-anda.com"
         )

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

    def get_public_url(self, remote_path: str) -> str:
        clean_path = str(remote_path).lstrip("/")
        return (
            f"{self.supabase_url}/storage/v1/object/public/"
            f"{self.supabase_bucket}/{clean_path}"
        )

    def insert_photo_session(
        self,
        session_id: str,
        owner_name: str,
        mode: str,
        template: str,
        final_path: str,
        gif_path: str | None = None,
        raw_paths: list[str] | None = None,
    ) -> bool:
        url = f"{self.supabase_url}/rest/v1/photo_sessions"
        headers = {
            "apikey": self.supabase_key,
            "Content-Type": "application/json",
            "Prefer": "return=minimal,resolution=ignore-duplicates",
        }
        is_modern_key = self.supabase_key.startswith(("sb_secret_", "sb_publishable_"))
        if not is_modern_key:
            headers["Authorization"] = f"Bearer {self.supabase_key}"

        payload = {
            "session_id": session_id,
            "owner_name": (owner_name or "").strip() or "guest",
            "mode": "together" if mode == "together" else "solo",
            "template": template,
            "final_path": final_path,
            "gif_path": gif_path,
            "raw_paths": list(raw_paths or []),
        }
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=(10, 20))
            if (
                is_modern_key
                and resp.status_code in (400, 401, 403)
                and "authorization" in self._extract_error_detail(resp).lower()
            ):
                headers["Authorization"] = f"Bearer {self.supabase_key}"
                resp = requests.post(url, headers=headers, json=payload, timeout=(10, 20))
            if resp.status_code in (200, 201, 204, 409):
                return True
            self.last_error = (
                f"Insert photo_sessions gagal (HTTP {resp.status_code}): "
                f"{self._extract_error_detail(resp)}"
            )
            logging.error("[Supabase] %s", self.last_error)
            return False
        except requests.RequestException as err:
            self.last_error = f"Insert photo_sessions error: {err}"
            logging.error("[Supabase] %s", self.last_error)
            return False
    # ─────────────────────────────────────────────────────────────
    # UPLOAD
    # ─────────────────────────────────────────────────────────────

    def upload_file(self, filepath, remote_path=None, upsert=True):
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
        remote_filename = str(remote_path).lstrip("/") if remote_path else f"{uuid.uuid4().hex}{extension}"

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
            "x-upsert": "true" if upsert else "false",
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
                    public_url = self.get_public_url(remote_filename)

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
                        public_url = self.get_public_url(remote_filename)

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

    def build_landing_url(self, session_id: str) -> str:
      clean_sid = str(session_id or "").strip()
      return f"{self.landing_base_url}/?s={clean_sid}"

    def show_qr_window(
      self,
      qr_path,
      url,
      timeout=None,
      reupload_callback=None,
      close_callback=None,
      download_label="Foto",
      timeout_callback=None,
      wait=True,
      parent=None,
      owner_name=None,
    ):
        """Tampilkan QR code landing page tanpa countdown otomatis."""
        del timeout, timeout_callback

        from ui.theme import (
            ACCENT,
            ACCENT_HOVER,
            BG_CARD,
            BG_DARK,
            BG_SURFACE,
            BG_SURFACE_HOVER,
            BLUE,
            BLUE_HOVER,
            BLUE_LIGHT,
            BORDER,
            CYAN,
            FG_MUTED,
            FG_SOFT,
            FG_TEXT,
            GREEN,
        )

        with Image.open(qr_path) as source:
            qr_img_raw = source.resize((256, 256), Image.LANCZOS)

        is_embedded = parent is not None
        if is_embedded:
<<<<<<< HEAD
            root = tk.Frame(parent, bg="#07102B")
=======
            root = tk.Frame(parent, bg=BG_DARK)
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
            root.place(x=0, y=0, relwidth=1, relheight=1)
            root.lift()
        else:
            root = tk.Toplevel()
            root.title(f"Scan untuk Download {download_label}")
<<<<<<< HEAD
            root.configure(bg="#07102B")
=======
            root.configure(bg=BG_DARK)
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
            root.resizable(False, False)
            root.grab_set()

        closed = False

        def on_destroy(event):
            nonlocal closed
            if event.widget is root:
                closed = True

        root.bind("<Destroy>", on_destroy, add="+")

        def destroy_window():
            nonlocal closed
            if closed:
                return False
            closed = True
            root.destroy()
            return True

        def close_window():
            if not destroy_window():
                return
            if close_callback:
                close_callback()

        def on_reupload():
            if not destroy_window():
                return
            if reupload_callback:
                reupload_callback()

<<<<<<< HEAD
        top_bar = tk.Frame(root, bg="#07102B")
        top_bar.pack(fill="x", padx=18, pady=(14, 0))
        tk.Button(
            top_bar,
            text="✕",
            font=("Segoe UI", 12, "bold"),
            bg="#142D80",
            fg="#f8fbff",
            activebackground="#F43F5E",
=======
        top_bar = tk.Frame(root, bg=BG_DARK)
        top_bar.pack(fill="x", padx=20, pady=(14, 0))
        tk.Button(
            top_bar,
            text="✕",
            font=("Segoe UI", 11, "bold"),
            bg=BG_SURFACE,
            fg=FG_TEXT,
            activebackground=ACCENT,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
            activeforeground="white",
            relief="flat",
            cursor="hand2",
            width=3,
            pady=2,
            command=close_window,
        ).pack(side="right")

        card = tk.Frame(
            root,
            bg=BG_CARD,
            highlightthickness=1,
            highlightbackground=BORDER,
            padx=28,
            pady=22,
        )
        card.pack(expand=True, padx=24, pady=(8, 22))

        tk.Label(
            card,
            text="LANDING PAGE HASIL",
            font=("Segoe UI", 9, "bold"),
            bg=BG_CARD,
            fg=CYAN,
        ).pack(pady=(0, 2))

        tk.Label(
            card,
            text="Scan QR untuk Mengunduh",
            font=("Segoe UI", 18, "bold"),
<<<<<<< HEAD
            bg="#07102B",
            fg="#f8fbff",
        ).pack(pady=(6, 2))

        display_owner = (owner_name or "").strip() or "guest"
        tk.Label(
            root,
            text=f"👤 {display_owner}  •  {download_label}",
            font=("Segoe UI", 12, "bold"),
            bg="#07102B",
            fg="#10B981",
        ).pack(pady=4)
=======
            bg=BG_CARD,
            fg=FG_TEXT,
        ).pack(pady=(0, 4))

        display_owner = (owner_name or "").strip() or "guest"
        tk.Label(
            card,
            text=f"{display_owner}  •  {download_label}",
            font=("Segoe UI", 11, "bold"),
            bg=BG_CARD,
            fg=BLUE_LIGHT,
        ).pack(pady=(0, 4))
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00

        tk.Label(
            card,
            text="Scan dengan kamera HP untuk unduh foto, GIF, atau tambah stiker.",
            font=("Segoe UI", 10),
<<<<<<< HEAD
            bg="#07102B",
            fg="#c9dcff",
        ).pack(padx=20)
=======
            bg=BG_CARD,
            fg=FG_SOFT,
        ).pack(padx=8, pady=(0, 14))
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00

        qr_tk = ImageTk.PhotoImage(qr_img_raw, master=root)
        qr_frame = tk.Label(card, image=qr_tk, bg="white", relief="flat", bd=12)
        qr_frame.image = qr_tk
        qr_frame.pack(pady=(0, 12))

        url_display = url if len(url) < 56 else url[:53] + "…"
        url_lbl = tk.Label(
            card,
            text=url_display,
            font=("Consolas", 10, "underline"),
<<<<<<< HEAD
            bg="#07102B",
            fg="#60b0ff",
=======
            bg=BG_CARD,
            fg=CYAN,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
            cursor="hand2",
            wraplength=400,
        )
        url_lbl.pack(pady=(0, 4))
        url_lbl.bind("<Button-1>", lambda _e: webbrowser.open(url))

        copy_status = tk.Label(
            card,
            text="",
            font=("Segoe UI", 9, "bold"),
<<<<<<< HEAD
            bg="#07102B",
            fg="#10B981",
=======
            bg=BG_CARD,
            fg=GREEN,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
        )
        copy_status.pack(pady=(0, 8))

        def copy_url():
            try:
                root.clipboard_clear()
                root.clipboard_append(url)
                root.update()
                copy_status.configure(text="✓ Link berhasil disalin ke clipboard")
            except Exception:
                copy_status.configure(text="Gagal menyalin link")

<<<<<<< HEAD
        btn_frame = tk.Frame(root, bg="#07102B")
        btn_frame.pack(pady=12)

        tk.Button(
            btn_frame,
            text="📋  Salin Link",
            font=("Segoe UI", 11, "bold"),
            bg="#142D80",
            fg="#f8fbff",
            activebackground="#1D40AD",
            activeforeground="white",
=======
        btn_frame = tk.Frame(card, bg=BG_CARD)
        btn_frame.pack(pady=(4, 2))

        tk.Button(
            btn_frame,
            text="Salin Link",
            font=("Segoe UI", 10, "bold"),
            bg=BLUE,
            fg=FG_TEXT,
            activebackground=BLUE_HOVER,
            activeforeground=FG_TEXT,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
            relief="flat",
            cursor="hand2",
            padx=18,
            pady=8,
            command=copy_url,
        ).grid(row=0, column=0, padx=6)

        if reupload_callback:
            tk.Button(
                btn_frame,
<<<<<<< HEAD
                text="🔄  Upload Ulang",
                font=("Segoe UI", 11, "bold"),
                bg="#0E2266",
                fg="#10B981",
                activebackground="#10B981",
                activeforeground="#07102B",
=======
                text="Upload Ulang",
                font=("Segoe UI", 10, "bold"),
                bg=BG_SURFACE,
                fg=FG_SOFT,
                activebackground=BG_SURFACE_HOVER,
                activeforeground=FG_TEXT,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
                relief="flat",
                cursor="hand2",
                padx=16,
                pady=8,
                command=on_reupload,
            ).grid(row=0, column=1, padx=6)

        tk.Button(
            btn_frame,
            text="Tutup",
<<<<<<< HEAD
            font=("Segoe UI", 11, "bold"),
            bg="#F43F5E",
            fg="white",
            activebackground="#EC4899",
=======
            font=("Segoe UI", 10, "bold"),
            bg=BG_SURFACE,
            fg=FG_MUTED,
            activebackground=ACCENT_HOVER,
            activeforeground=FG_TEXT,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
            relief="flat",
            cursor="hand2",
            padx=18,
            pady=8,
            command=close_window,
        ).grid(row=0, column=2, padx=6)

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

