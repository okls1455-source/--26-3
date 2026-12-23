"""
Минимальный клиент Supabase Storage через REST API.
Активируется автоматически, если заданы SUPABASE_URL и SUPABASE_SERVICE_KEY.
"""
import os
import requests

SUPABASE_URL = (os.environ.get("SUPABASE_URL") or "").rstrip("/")
SUPABASE_SERVICE_KEY = os.environ.get("SUPABASE_SERVICE_KEY") or ""
SUPABASE_BUCKET = os.environ.get("SUPABASE_BUCKET") or "tx-uploads"


def is_enabled():
    return bool(SUPABASE_URL and SUPABASE_SERVICE_KEY)


def _headers(content_type=None):
    h = {
        "apikey": SUPABASE_SERVICE_KEY,
    }
    # Legacy service_role JWT keys start with 'eyJ' and use Bearer auth;
    # new sb_secret_... keys are authenticated via apikey header directly.
    if SUPABASE_SERVICE_KEY.startswith("eyJ"):
        h["Authorization"] = f"Bearer {SUPABASE_SERVICE_KEY}"
    if content_type:
        h["Content-Type"] = content_type
    return h


def upload_bytes(stored_name, data, mime_type="application/octet-stream"):
    url = f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_BUCKET}/{stored_name}"
    r = requests.post(url, headers={**_headers(mime_type), "x-upsert": "true"}, data=data, timeout=30)
    r.raise_for_status()
    return stored_name


def download_bytes(stored_name):
    url = f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_BUCKET}/{stored_name}"
    r = requests.get(url, headers=_headers(), timeout=30)
    r.raise_for_status()
    return r.content


def delete_object(stored_name):
    url = f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_BUCKET}/{stored_name}"
    r = requests.delete(url, headers=_headers(), timeout=20)
    return r.status_code in (200, 204, 404)
