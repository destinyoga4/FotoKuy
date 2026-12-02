import re
import unicodedata
import secrets
import string
from datetime import datetime


def slug(s, n=24, fallback="guest"):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:n].strip("-")
    return s or fallback


def new_sid():
    return "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(10))


def build_paths(nama, mode, template, now=None, sid=None):
    now = now or datetime.now()
    sid = sid or new_sid()
    owner_name = (nama or "").strip() or "guest"
    nama_slug = slug(owner_name, fallback="guest")
    mode_clean = "together" if str(mode or "").strip().lower() == "together" else "solo"
    template_slug = slug(template, fallback="default")
    folder = f"{now:%Y}/{now:%m}/{now:%d}/{nama_slug}_{sid}/"
    prefix = f"{now:%Y%m%d}-{now:%H%M%S}_{mode_clean}_{nama_slug}_{template_slug}_{sid}"
    return {
        "sid": sid,
        "owner_name": owner_name,
        "nama_slug": nama_slug,
        "mode": mode_clean,
        "template_slug": template_slug,
        "folder": folder,
        "prefix": prefix,
        "file_path": lambda tipe, ext: f"{folder}{prefix}_{tipe}.{ext.lstrip('.')}",
    }