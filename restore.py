"""
Восстановление базы данных и файлового хранилища из резервной копии .zip.
Перед восстановлением автоматически создаёт защитную копию текущего состояния.
Использование:
    python3 restore.py <путь_к_архиву.zip>
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import zipfile

from backup import DATA_DIR, DB_PATH, UPLOAD_DIR, BACKUP_DIR, create_backup


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def verify_and_restore(archive_path, db_path=DB_PATH, upload_dir=UPLOAD_DIR, backup_dir=BACKUP_DIR):
    if not os.path.exists(archive_path):
        raise FileNotFoundError(f"Архив не найден: {archive_path}")

    with zipfile.ZipFile(archive_path, "r") as zf:
        if "manifest.json" not in zf.namelist():
            raise ValueError("В архиве отсутствует manifest.json")
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))

        # Проверка целостности БД
        if "portal.db" in zf.namelist():
            db_bytes = zf.read("portal.db")
            expected = manifest.get("db_checksum", "")
            if expected and sha256_bytes(db_bytes) != expected:
                raise ValueError("Контрольная сумма portal.db не совпадает!")

        # Проверка целостности всех файлов
        for fn, expected_hash in manifest.get("files", {}).items():
            arc_name = f"uploads/{fn}"
            if arc_name not in zf.namelist():
                raise ValueError(f"Файл отсутствует в архиве: {arc_name}")
            if sha256_bytes(zf.read(arc_name)) != expected_hash:
                raise ValueError(f"Контрольная сумма не совпадает для файла: {fn}")

        # Защитная копия текущего состояния
        safety = create_backup(db_path=db_path, upload_dir=upload_dir, backup_dir=backup_dir, label="pre_restore")

        # Восстановление во временную папку и атомарная замена
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        os.makedirs(upload_dir, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            if "portal.db" in zf.namelist():
                tmp_db = os.path.join(tmp, "portal.db")
                with open(tmp_db, "wb") as f:
                    f.write(zf.read("portal.db"))
                shutil.move(tmp_db, db_path)
            for fn in manifest.get("files", {}):
                dest = os.path.join(upload_dir, fn)
                with open(dest, "wb") as f:
                    f.write(zf.read(f"uploads/{fn}"))

    return {"restored_from": archive_path, "safety_backup": safety["filename"], "manifest": manifest}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Использование: python3 restore.py <путь_к_архиву.zip>")
        sys.exit(1)
    result = verify_and_restore(sys.argv[1])
    print("Восстановление выполнено успешно:", json.dumps(result, ensure_ascii=False, indent=2))
