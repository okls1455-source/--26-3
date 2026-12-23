"""
Резервное копирование базы данных (SQLite online backup API) и файлового хранилища uploads.
Создаёт .zip архив с manifest.json и SHA-256 контрольными суммами всех файлов.
Использование:
    python3 backup.py
"""
import hashlib
import json
import os
import sqlite3
import tempfile
import zipfile
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("TX_DATA_DIR") or BASE_DIR
DB_PATH = os.environ.get("TX_DB_PATH") or os.path.join(DATA_DIR, "portal.db")
UPLOAD_DIR = os.environ.get("TX_UPLOAD_DIR") or os.path.join(DATA_DIR, "uploads")
BACKUP_DIR = os.environ.get("TX_BACKUP_DIR") or os.path.join(DATA_DIR, "backups")
KEEP_COUNT = int(os.environ.get("TX_BACKUP_KEEP", "10"))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def create_backup(db_path=DB_PATH, upload_dir=UPLOAD_DIR, backup_dir=BACKUP_DIR, label="auto", keep=KEEP_COUNT):
    os.makedirs(backup_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    archive_name = f"tx263_backup_{label}_{ts}.zip"
    archive_path = os.path.join(backup_dir, archive_name)

    manifest = {
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "label": label,
        "db_checksum": "",
        "tables": {},
        "files": {},
    }

    with tempfile.TemporaryDirectory() as tmp:
        tmp_db = os.path.join(tmp, "portal.db")
        if os.path.exists(db_path):
            src = sqlite3.connect(db_path)
            dst = sqlite3.connect(tmp_db)
            src.backup(dst)
            for row in dst.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
                t = row[0]
                manifest["tables"][t] = dst.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            dst.close()
            src.close()
            manifest["db_checksum"] = sha256_file(tmp_db)

        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as zf:
            if os.path.exists(tmp_db):
                zf.write(tmp_db, "portal.db")
            if os.path.isdir(upload_dir):
                for fn in sorted(os.listdir(upload_dir)):
                    fp = os.path.join(upload_dir, fn)
                    if os.path.isfile(fp):
                        zf.write(fp, f"uploads/{fn}")
                        manifest["files"][fn] = sha256_file(fp)
            zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))

    # Ротация: оставляем последние `keep` копий
    if keep > 0:
        archives = sorted(
            [f for f in os.listdir(backup_dir) if f.startswith("tx263_backup_") and f.endswith(".zip")]
        )
        for old in archives[:-keep]:
            try:
                os.remove(os.path.join(backup_dir, old))
            except OSError:
                pass

    return {
        "filename": archive_name,
        "path": archive_path,
        "size_bytes": os.path.getsize(archive_path),
        "manifest": manifest,
    }


def list_backups(backup_dir=BACKUP_DIR):
    if not os.path.isdir(backup_dir):
        return []
    out = []
    for fn in sorted(os.listdir(backup_dir), reverse=True):
        if not (fn.startswith("tx263_backup_") and fn.endswith(".zip")):
            continue
        fp = os.path.join(backup_dir, fn)
        info = {"filename": fn, "size_bytes": os.path.getsize(fp), "valid": False, "created_at": "", "tables": {}}
        try:
            with zipfile.ZipFile(fp, "r") as zf:
                if "manifest.json" in zf.namelist():
                    m = json.loads(zf.read("manifest.json").decode("utf-8"))
                    info["valid"] = True
                    info["created_at"] = m.get("created_at", "")
                    info["tables"] = m.get("tables", {})
                    info["files_count"] = len(m.get("files", {}))
        except Exception:
            info["valid"] = False
        out.append(info)
    return out


if __name__ == "__main__":
    res = create_backup(label="manual")
    print(f"Backup created: {res['path']} ({res['size_bytes']} bytes)")
    print("Tables:", json.dumps(res["manifest"]["tables"], ensure_ascii=False))
    print("Files:", len(res["manifest"]["files"]))
