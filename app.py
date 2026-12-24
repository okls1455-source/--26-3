import os
import sqlite3
import uuid
import shutil
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, request, jsonify, send_from_directory, session, abort, Response
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

import supabase_storage
import db_adapter

from migrations import run_migrations
from backup import create_backup, list_backups, sha256_file

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("TX_DATA_DIR") or BASE_DIR
DB_PATH = os.environ.get("TX_DB_PATH") or os.path.join(DATA_DIR, "portal.db")
UPLOAD_DIR = os.environ.get("TX_UPLOAD_DIR") or os.path.join(DATA_DIR, "uploads")
BACKUP_DIR = os.environ.get("TX_BACKUP_DIR") or os.path.join(DATA_DIR, "backups")
STATIC_DIR = os.path.join(BASE_DIR, "static") if os.path.isdir(os.path.join(BASE_DIR, "static")) else BASE_DIR

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(BACKUP_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)

ALLOWED_EXTENSIONS = {
    "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
    "txt", "md", "csv", "rtf", "odt", "ods", "odp",
    "jpg", "jpeg", "png", "gif", "webp", "svg",
    "zip", "rar", "7z"
}
MAX_CONTENT_LENGTH = 25 * 1024 * 1024  # 25 MB
INVITE_CODE = os.environ.get("TX_INVITE_CODE", "TX263")

app = Flask(__name__, static_folder=STATIC_DIR, static_url_path="/static")
app.secret_key = os.environ.get("TX_SECRET_KEY", "tx-26-3-portal-secret-change-in-prod-2026")
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

import speed_boost
speed_boost.attach(app)


def get_db():
    return db_adapter.connect_db(DB_PATH)


def allowed_file(filename):
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in ALLOWED_EXTENSIONS


def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    row = conn.execute(
        "SELECT id, username, full_name, role, status, created_at FROM users WHERE id = ?",
        (uid,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        u = current_user()
        if not u:
            return jsonify({"error": "Требуется авторизация"}), 401
        return f(*args, **kwargs)
    return wrapper


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            u = current_user()
            if not u:
                return jsonify({"error": "Требуется авторизация"}), 401
            if u["role"] not in roles:
                return jsonify({"error": "Недостаточно прав"}), 403
            return f(*args, **kwargs)
        return wrapper
    return decorator


def add_notification(conn, title, message, ntype, entity_id=None):
    conn.execute(
        "INSERT INTO notifications (title, message, type, entity_id, created_at) VALUES (?, ?, ?, ?, ?)",
        (title, message, ntype, entity_id, datetime.now().strftime("%Y-%m-%d %H:%M"))
    )


def save_uploaded_files(conn, entity_type, entity_id, files, user_id):
    saved = []
    for f in files:
        if not f or not f.filename:
            continue
        orig = f.filename
        if not allowed_file(orig):
            continue
        ext = orig.rsplit(".", 1)[1].lower()
        safe_name = f"{uuid.uuid4().hex}.{ext}"
        raw_bytes = f.read()
        size_b = len(raw_bytes)
        file_hash = ""
        try:
            import hashlib
            file_hash = hashlib.sha256(raw_bytes).hexdigest()
        except Exception:
            pass
        if supabase_storage.is_enabled():
            try:
                supabase_storage.upload_bytes(safe_name, raw_bytes, f.mimetype or "application/octet-stream")
            except Exception as e:
                print("Supabase upload failed, falling back to local disk:", e)
                dest = os.path.join(UPLOAD_DIR, safe_name)
                with open(dest, "wb") as out_f:
                    out_f.write(raw_bytes)
        else:
            dest = os.path.join(UPLOAD_DIR, safe_name)
            with open(dest, "wb") as out_f:
                out_f.write(raw_bytes)
        conn.execute(
            """INSERT INTO attachments
               (entity_type, entity_id, original_name, stored_name, mime_type, size_bytes, sha256, uploaded_by, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (entity_type, entity_id, orig, safe_name, f.mimetype or "application/octet-stream",
             size_b, file_hash, user_id, datetime.now().strftime("%Y-%m-%d %H:%M"))
        )
        saved.append(orig)
    return saved


def safe_delete_attachments(conn, entity_type, entity_id):
    """Удаляет записи вложений и удаляет физический файл только если он больше нигде не используется."""
    rows = conn.execute(
        "SELECT id, stored_name FROM attachments WHERE entity_type=? AND entity_id=?",
        (entity_type, entity_id)
    ).fetchall()
    conn.execute("DELETE FROM attachments WHERE entity_type=? AND entity_id=?", (entity_type, entity_id))
    for r in rows:
        refs = conn.execute("SELECT COUNT(*) FROM attachments WHERE stored_name=?", (r["stored_name"],)).fetchone()[0]
        if refs == 0:
            fp = os.path.join(UPLOAD_DIR, r["stored_name"])
            if os.path.isfile(fp):
                try:
                    os.remove(fp)
                except OSError:
                    pass


def init_db():
    conn = get_db()
    if db_adapter.IS_POSTGRES:
        db_adapter.init_postgres_schema(conn)
    else:
        run_migrations(conn)

    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    # Seed users if empty
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        conn.execute(
            "INSERT INTO users (username, password_hash, full_name, role, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("starosta", generate_password_hash("TX263Admin!"), "Староста ТХ 26-3", "admin", "Староста / Администратор", now)
        )
        conn.execute(
            "INSERT INTO users (username, password_hash, full_name, role, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("student", generate_password_hash("TX263Student!"), "Иван Петров", "student", "Участник группы", now)
        )

    # Seed current week setting (odd = первая неделя, even = вторая неделя)
    if not conn.execute("SELECT value FROM settings WHERE key='current_week'").fetchone():
        conn.execute("INSERT INTO settings (key, value) VALUES ('current_week', 'odd')")

    # Seed EXACT verified schedule for ТХ 26-3 from тх.pdf
    if conn.execute("SELECT COUNT(*) FROM schedule").fetchone()[0] == 0:
        seed_schedule = [
            # Понедельник (1)
            (1, 1, "8.50–10.20", "every", "Высшая математика", "Доц. Яковлева А.А.", "№536", "", ""),
            (1, 2, "10.35–12.05", "every", "История России", "Доц. Подольский С.И.", "пр. №611", "", ""),
            # Вторник (2)
            (2, 3, "12.35–14.05", "every", "Иностранный язык", "Не указан в исходном файле", "пр. №312, пр. №311", "", "Две аудитории (вероятно, по подгруппам)"),
            (2, 4, "14.15–15.45", "every", "Начертательная геометрия", "Доц. Фоломкин А.И.", "№832", "", ""),
            (2, 5, "15.55–17.20", "odd", "Введение в информационные технологии", "Доц. Овчинникова Е.Н.", "№536", "", "I неделя (нечётная)"),
            (2, 5, "15.55–17.20", "even", "Риторика и деловой этикет", "Доц. Бондарева О.Н.", "№536", "", "II неделя (чётная)"),
            # Среда (3)
            (3, 1, "8.50–10.20", "odd", "Основы экономики", "Доц. Черниговский М.З.", "пр. №626", "", "I неделя (нечётная)"),
            (3, 1, "8.50–10.20", "even", "Введение в информ. технол.", "Вакансия 2 / Асс. Давардуст Хади", "пр. №316 / пр. №315", "", "II неделя (чётная)"),
            (3, 2, "10.35–12.05", "odd", "Риторика и деловой этикет", "Доц. Бойко Ж.В.", "пр. №613", "", "I неделя (нечётная)"),
            (3, 2, "10.35–12.05", "even", "Основы экономики", "Доц. Черниговский М.З.", "пр. №627", "", "II неделя (чётная)"),
            (3, 3, "12.35–14.05", "odd", "Основы российской государственности", "Доц. Вахнин Н.А.", "№824", "", "I неделя (нечётная)"),
            (3, 3, "12.35–14.05", "even", "Концепции современного естествознания", "Проф. Бричкин В.Н.", "№824", "", "II неделя (чётная)"),
            # Четверг (4)
            (4, 1, "8.50–10.20", "every", "История России", "Доц. Рудник С.Н.", "№633", "", ""),
            (4, 2, "10.35–12.05", "every", "Начертательная геометрия", "Доц. Меркулова В.А. / Доц. Исаев А.И.", "пр. №728 / пр. №727", "", ""),
            (4, 3, "12.35–14.05", "odd", "Концепции современного естествознания", "Проф. Бричкин В.Н.", "пр. №528", "", "I неделя (нечётная)"),
            (4, 3, "12.35–14.05", "even", "Основы российской государственности", "Асс. Ярочкин Д.А.", "пр. №827", "", "II неделя (чётная)"),
            (4, 4, "14.15–15.45", "every", "Физическая культура и спорт", "Не указан", "Не указана", "", "Обязательная факультативная дисциплина"),
            # Пятница (5)
            (5, 3, "12.35–14.05", "every", "Высшая математика", "Доц. Зацепин М.А.", "пр. №516", "", ""),
            (5, 4, "14.15–15.45", "every", "Введение в информационные технологии", "Асс. Давардуст Хади / Вакансия 2", "пр. №614 / пр. №319", "", ""),
            (5, 5, "15.55–17.20", "every", "Основы экономики", "Доц. Никифоров А.А.", "№624", "", ""),
        ]
        for row in seed_schedule:
            conn.execute(
                """INSERT INTO schedule
                   (day_of_week, pair_num, time_range, week_type, subject, teacher, room, campus, notes, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (*row, now)
            )

    # Seed initial announcement from starosta
    if conn.execute("SELECT COUNT(*) FROM announcements").fetchone()[0] == 0:
        conn.execute(
            """INSERT INTO announcements (title, body, urgency, pinned, expires_at, author_id, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "Добро пожаловать на портал группы ТХ 26-3!",
                "Здесь собрано актуальное расписание с разделением на первую (нечётную) и вторую (чётную) недели, домашние задания, учебные файлы и важные объявления.\n\nПо всем вопросам и изменениям расписания пишите старосте. Добавлять домашние задания и полезные материалы может каждый участник группы.",
                "important", 1, "", 1, now, now
            )
        )

    # Seed one sample material pointing to our generated PDF schedule
    src_pdf = os.path.join(os.path.dirname(BASE_DIR), "Raspisanie_TX_26-3.pdf")
    if conn.execute("SELECT COUNT(*) FROM materials").fetchone()[0] == 0 and os.path.exists(src_pdf):
        cur = conn.execute(
            """INSERT INTO materials (title, category, subject, description, author_id, downloads, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                "Расписание занятий ТХ 26-3 (PDF для печати)",
                "методические указания",
                "Общие материалы",
                "Актуальное расписание группы ТХ 26-3 на весенний семестр 2026–2027 учебного года. Одна страница A4.",
                1, 0, now
            )
        )
        mid = cur.lastrowid
        stored = f"{uuid.uuid4().hex}.pdf"
        shutil.copy2(src_pdf, os.path.join(UPLOAD_DIR, stored))
        size_b = os.path.getsize(os.path.join(UPLOAD_DIR, stored))
        conn.execute(
            """INSERT INTO attachments (entity_type, entity_id, original_name, stored_name, mime_type, size_bytes, uploaded_by, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            ("material", mid, "Raspisanie_TX_26-3.pdf", stored, "application/pdf", size_b, 1, now)
        )

    conn.commit()
    conn.close()


# ============================================================
# ROUTES — PAGES & STATIC ASSETS
# ============================================================
@app.route("/")
def index():
    return send_from_directory(STATIC_DIR, "index.html")


@app.route("/download/schedule-pdf")
def download_schedule_pdf():
    parent = os.path.dirname(BASE_DIR)
    return send_from_directory(parent, "Raspisanie_TX_26-3.pdf", as_attachment=True)


@app.route("/download/schedule-xlsx")
def download_schedule_xlsx():
    parent = os.path.dirname(BASE_DIR)
    return send_from_directory(parent, "Raspisanie_TX_26-3.xlsx", as_attachment=True)


# ============================================================
# ROUTES — AUTH
# ============================================================
@app.route("/api/me")
def api_me():
    conn = get_db()
    cw = conn.execute("SELECT value FROM settings WHERE key='current_week'").fetchone()
    conn.close()
    return jsonify({
        "user": current_user(),
        "current_week": cw["value"] if cw else "odd",
        "invite_required": True,
    })


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json() or {}
    username = (data.get("username") or "").strip().lower()
    password = data.get("password") or ""
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE lower(username) = ?", (username,)).fetchone()
    conn.close()
    if not row or not check_password_hash(row["password_hash"], password):
        return jsonify({"error": "Неверный логин или пароль"}), 401
    session["user_id"] = row["id"]
    return jsonify({"user": {
        "id": row["id"], "username": row["username"],
        "full_name": row["full_name"], "role": row["role"], "status": row["status"]
    }})


@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json() or {}
    username = (data.get("username") or "").strip().lower()
    password = data.get("password") or ""
    full_name = (data.get("full_name") or "").strip()
    invite = (data.get("invite_code") or "").strip()
    if invite.upper() != INVITE_CODE.upper():
        return jsonify({"error": "Неверный код приглашения группы"}), 403
    if not username or len(username) < 3:
        return jsonify({"error": "Логин должен быть не короче 3 символов"}), 400
    if not password or len(password) < 6:
        return jsonify({"error": "Пароль должен быть не короче 6 символов"}), 400
    if not full_name:
        return jsonify({"error": "Укажите имя и фамилию"}), 400
    conn = get_db()
    try:
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, full_name, role, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (username, generate_password_hash(password), full_name, "student", "Участник группы",
             datetime.now().strftime("%Y-%m-%d %H:%M"))
        )
        conn.commit()
        uid = cur.lastrowid
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"error": "Такой логин уже занят"}), 409
    conn.close()
    session["user_id"] = uid
    return jsonify({"user": {"id": uid, "username": username, "full_name": full_name, "role": "student", "status": "Участник группы"}})


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"ok": True})


# ============================================================
# ROUTES — DASHBOARD
# ============================================================
@app.route("/api/dashboard")
def api_dashboard():
    conn = get_db()
    cw_row = conn.execute("SELECT value FROM settings WHERE key='current_week'").fetchone()
    current_week = cw_row["value"] if cw_row else "odd"

    # Next classes for today or Monday
    wd = datetime.now().isoweekday()
    target_day = wd if 1 <= wd <= 5 else 1
    classes = [dict(r) for r in conn.execute(
        """SELECT * FROM schedule
           WHERE day_of_week = ? AND (week_type = 'every' OR week_type = ?)
           ORDER BY pair_num ASC LIMIT 3""",
        (target_day, current_week)
    ).fetchall()]

    anns = [dict(r) for r in conn.execute(
        """SELECT a.*, u.full_name as author_name
           FROM announcements a JOIN users u ON a.author_id = u.id
           ORDER BY a.pinned DESC, a.id DESC LIMIT 3"""
    ).fetchall()]

    mats = [dict(r) for r in conn.execute(
        """SELECT m.*, u.full_name as author_name
           FROM materials m JOIN users u ON m.author_id = u.id
           ORDER BY m.id DESC LIMIT 4"""
    ).fetchall()]
    for m in mats:
        m["attachments"] = [dict(a) for a in conn.execute(
            "SELECT id, original_name, size_bytes FROM attachments WHERE entity_type='material' AND entity_id=?",
            (m["id"],)
        ).fetchall()]

    hw_count = conn.execute("SELECT COUNT(*) FROM homework").fetchone()[0]
    mat_count = conn.execute("SELECT COUNT(*) FROM materials").fetchone()[0]
    user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    notifs = [dict(r) for r in conn.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT 6").fetchall()]
    conn.close()

    return jsonify({
        "current_week": current_week,
        "target_day": target_day,
        "upcoming_classes": classes,
        "announcements": anns,
        "materials": mats,
        "stats": {"homework": hw_count, "materials": mat_count, "members": user_count},
        "notifications": notifs,
    })


# ============================================================
# ROUTES — SCHEDULE
# ============================================================
@app.route("/api/schedule")
def api_schedule_list():
    conn = get_db()
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM schedule ORDER BY day_of_week ASC, pair_num ASC, week_type ASC"
    ).fetchall()]
    cw = conn.execute("SELECT value FROM settings WHERE key='current_week'").fetchone()
    conn.close()
    return jsonify({"items": rows, "current_week": cw["value"] if cw else "odd"})


@app.route("/api/settings/week", methods=["POST"])
@role_required("admin", "starosta")
def api_set_week():
    data = request.get_json() or {}
    w = data.get("current_week")
    if w not in ("odd", "even"):
        return jsonify({"error": "Неверное значение недели"}), 400
    conn = get_db()
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('current_week', ?)", (w,))
    conn.commit()
    conn.close()
    return jsonify({"current_week": w})


@app.route("/api/schedule", methods=["POST"])
@role_required("admin", "starosta")
def api_schedule_add():
    d = request.get_json() or {}
    conn = get_db()
    cur = conn.execute(
        """INSERT INTO schedule (day_of_week, pair_num, time_range, week_type, subject, teacher, room, campus, notes, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (int(d.get("day_of_week", 1)), int(d.get("pair_num", 1)), d.get("time_range", ""),
         d.get("week_type", "every"), d.get("subject", ""), d.get("teacher", ""),
         d.get("room", ""), d.get("campus", ""), d.get("notes", ""),
         datetime.now().strftime("%Y-%m-%d %H:%M"))
    )
    add_notification(conn, "Изменение расписания", f"Добавлено занятие: {d.get('subject','')}", "schedule", cur.lastrowid)
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": cur.lastrowid})


@app.route("/api/schedule/<int:sid>", methods=["PUT"])
@role_required("admin", "starosta")
def api_schedule_update(sid):
    d = request.get_json() or {}
    conn = get_db()
    conn.execute(
        """UPDATE schedule SET day_of_week=?, pair_num=?, time_range=?, week_type=?,
           subject=?, teacher=?, room=?, campus=?, notes=?, updated_at=? WHERE id=?""",
        (int(d.get("day_of_week", 1)), int(d.get("pair_num", 1)), d.get("time_range", ""),
         d.get("week_type", "every"), d.get("subject", ""), d.get("teacher", ""),
         d.get("room", ""), d.get("campus", ""), d.get("notes", ""),
         datetime.now().strftime("%Y-%m-%d %H:%M"), sid)
    )
    add_notification(conn, "Изменение расписания", f"Обновлено занятие: {d.get('subject','')}", "schedule", sid)
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/schedule/<int:sid>", methods=["DELETE"])
@role_required("admin", "starosta")
def api_schedule_delete(sid):
    conn = get_db()
    conn.execute("DELETE FROM schedule WHERE id=?", (sid,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


# ============================================================
# ROUTES — HOMEWORK
# ============================================================
@app.route("/api/homework")
def api_homework_list():
    subject = (request.args.get("subject") or "").strip()
    status = (request.args.get("status") or "").strip()
    q = (request.args.get("q") or "").strip().lower()
    conn = get_db()
    rows = [dict(r) for r in conn.execute(
        """SELECT h.*, u.full_name as author_name
           FROM homework h JOIN users u ON h.author_id = u.id
           ORDER BY h.id DESC"""
    ).fetchall()]
    for h in rows:
        h["attachments"] = [dict(a) for a in conn.execute(
            "SELECT id, original_name, size_bytes, mime_type FROM attachments WHERE entity_type='homework' AND entity_id=?",
            (h["id"],)
        ).fetchall()]
        h["comments"] = [dict(c) for c in conn.execute(
            """SELECT c.id, c.body, c.created_at, u.full_name as author_name
               FROM comments c JOIN users u ON c.author_id = u.id
               WHERE c.entity_type='homework' AND c.entity_id=? ORDER BY c.id ASC""",
            (h["id"],)
        ).fetchall()]
    conn.close()
    if subject:
        rows = [r for r in rows if r["subject"].lower() == subject.lower()]
    if status:
        rows = [r for r in rows if r["status"] == status]
    if q:
        rows = [r for r in rows if q in r["title"].lower() or q in r["subject"].lower() or q in r["description"].lower()]
    return jsonify({"items": rows})


@app.route("/api/homework", methods=["POST"])
@login_required
def api_homework_create():
    u = current_user()
    title = (request.form.get("title") or "").strip()
    subject = (request.form.get("subject") or "").strip()
    issue_date = (request.form.get("issue_date") or datetime.now().strftime("%Y-%m-%d")).strip()
    due_date = (request.form.get("due_date") or "").strip()
    description = (request.form.get("description") or "").strip()
    teacher = (request.form.get("teacher") or "").strip()
    status = (request.form.get("status") or "новое задание").strip()
    if not title or not subject:
        return jsonify({"error": "Укажите название и дисциплину"}), 400
    conn = get_db()
    cur = conn.execute(
        """INSERT INTO homework (title, subject, issue_date, due_date, description, teacher, status, author_id, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (title, subject, issue_date, due_date, description, teacher, status, u["id"],
         datetime.now().strftime("%Y-%m-%d %H:%M"))
    )
    hid = cur.lastrowid
    save_uploaded_files(conn, "homework", hid, request.files.getlist("files"), u["id"])
    add_notification(conn, "Новое домашнее задание", f"{subject}: {title}", "homework", hid)
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": hid})


@app.route("/api/homework/<int:hid>", methods=["DELETE"])
@login_required
def api_homework_delete(hid):
    u = current_user()
    conn = get_db()
    row = conn.execute("SELECT author_id FROM homework WHERE id=?", (hid,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Не найдено"}), 404
    if row["author_id"] != u["id"] and u["role"] not in ("admin", "starosta"):
        conn.close()
        return jsonify({"error": "Недостаточно прав"}), 403
    conn.execute("DELETE FROM homework WHERE id=?", (hid,))
    conn.execute("DELETE FROM attachments WHERE entity_type='homework' AND entity_id=?", (hid,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/homework/<int:hid>/status", methods=["POST"])
@login_required
def api_homework_status(hid):
    d = request.get_json() or {}
    st = d.get("status", "новое задание")
    conn = get_db()
    conn.execute("UPDATE homework SET status=? WHERE id=?", (st, hid))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


# ============================================================
# ROUTES — MATERIALS
# ============================================================
@app.route("/api/materials")
def api_materials_list():
    category = (request.args.get("category") or "").strip()
    q = (request.args.get("q") or "").strip().lower()
    sort = (request.args.get("sort") or "date").strip()
    order_sql = {
        "date": "m.id DESC",
        "title": "m.title ASC",
        "subject": "m.subject ASC",
        "downloads": "m.downloads DESC",
    }.get(sort, "m.id DESC")
    conn = get_db()
    rows = [dict(r) for r in conn.execute(
        f"""SELECT m.*, u.full_name as author_name
            FROM materials m JOIN users u ON m.author_id = u.id
            ORDER BY {order_sql}"""
    ).fetchall()]
    for m in rows:
        m["attachments"] = [dict(a) for a in conn.execute(
            "SELECT id, original_name, size_bytes, mime_type FROM attachments WHERE entity_type='material' AND entity_id=?",
            (m["id"],)
        ).fetchall()]
    conn.close()
    if category:
        rows = [r for r in rows if r["category"].lower() == category.lower()]
    if q:
        rows = [r for r in rows if q in r["title"].lower() or q in r["subject"].lower() or q in r["category"].lower() or q in r["description"].lower()]
    return jsonify({"items": rows})


@app.route("/api/materials", methods=["POST"])
@login_required
def api_materials_create():
    u = current_user()
    title = (request.form.get("title") or "").strip()
    category = (request.form.get("category") or "прочее").strip()
    subject = (request.form.get("subject") or "").strip()
    description = (request.form.get("description") or "").strip()
    if not title or not subject:
        return jsonify({"error": "Укажите название и дисциплину"}), 400
    conn = get_db()
    cur = conn.execute(
        """INSERT INTO materials (title, category, subject, description, author_id, downloads, created_at)
           VALUES (?, ?, ?, ?, ?, 0, ?)""",
        (title, category, subject, description, u["id"], datetime.now().strftime("%Y-%m-%d %H:%M"))
    )
    mid = cur.lastrowid
    save_uploaded_files(conn, "material", mid, request.files.getlist("files"), u["id"])
    add_notification(conn, "Новый учебный материал", f"{subject}: {title}", "material", mid)
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": mid})


@app.route("/api/materials/<int:mid>", methods=["DELETE"])
@login_required
def api_materials_delete(mid):
    u = current_user()
    conn = get_db()
    row = conn.execute("SELECT author_id FROM materials WHERE id=?", (mid,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Не найдено"}), 404
    if row["author_id"] != u["id"] and u["role"] not in ("admin", "starosta"):
        conn.close()
        return jsonify({"error": "Недостаточно прав"}), 403
    conn.execute("DELETE FROM materials WHERE id=?", (mid,))
    conn.execute("DELETE FROM attachments WHERE entity_type='material' AND entity_id=?", (mid,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


# ============================================================
# ROUTES — ANNOUNCEMENTS (СТАРОСТА)
# ============================================================
@app.route("/api/announcements")
def api_announcements_list():
    conn = get_db()
    rows = [dict(r) for r in conn.execute(
        """SELECT a.*, u.full_name as author_name
           FROM announcements a JOIN users u ON a.author_id = u.id
           ORDER BY a.pinned DESC, a.id DESC"""
    ).fetchall()]
    for a in rows:
        a["attachments"] = [dict(at) for at in conn.execute(
            "SELECT id, original_name, size_bytes FROM attachments WHERE entity_type='announcement' AND entity_id=?",
            (a["id"],)
        ).fetchall()]
    conn.close()
    return jsonify({"items": rows})


@app.route("/api/announcements", methods=["POST"])
@role_required("admin", "starosta")
def api_announcements_create():
    u = current_user()
    title = (request.form.get("title") or "").strip()
    body = (request.form.get("body") or "").strip()
    urgency = (request.form.get("urgency") or "normal").strip()
    pinned = 1 if request.form.get("pinned") in ("1", "true", "on") else 0
    expires_at = (request.form.get("expires_at") or "").strip()
    if not title or not body:
        return jsonify({"error": "Заполните заголовок и текст объявления"}), 400
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    conn = get_db()
    cur = conn.execute(
        """INSERT INTO announcements (title, body, urgency, pinned, expires_at, author_id, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (title, body, urgency, pinned, expires_at, u["id"], now, now)
    )
    aid = cur.lastrowid
    save_uploaded_files(conn, "announcement", aid, request.files.getlist("files"), u["id"])
    add_notification(conn, "Объявление от старосты", title, "announcement", aid)
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": aid})


@app.route("/api/announcements/<int:aid>/pin", methods=["POST"])
@role_required("admin", "starosta")
def api_announcement_pin(aid):
    conn = get_db()
    row = conn.execute("SELECT pinned FROM announcements WHERE id=?", (aid,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Не найдено"}), 404
    new_val = 0 if row["pinned"] else 1
    conn.execute("UPDATE announcements SET pinned=? WHERE id=?", (new_val, aid))
    conn.commit()
    conn.close()
    return jsonify({"pinned": new_val})


@app.route("/api/announcements/<int:aid>", methods=["DELETE"])
@role_required("admin", "starosta")
def api_announcement_delete(aid):
    conn = get_db()
    conn.execute("DELETE FROM announcements WHERE id=?", (aid,))
    conn.execute("DELETE FROM attachments WHERE entity_type='announcement' AND entity_id=?", (aid,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


# ============================================================
# ROUTES — ATTACHMENTS / DOWNLOAD / COMMENTS / MEMBERS / SEARCH
# ============================================================
import mimetypes
from urllib.parse import quote


def _build_content_disposition(disposition, filename):
    """Формирует RFC 5987 заголовок Content-Disposition с поддержкой кириллицы (ASCII-безопасно для WSGI/Gunicorn)."""
    safe_orig = (filename or "file").replace("\r", "").replace("\n", "").replace('"', "'")
    ext = ""
    if "." in safe_orig:
        ext = "." + safe_orig.rsplit(".", 1)[1].lower()
    ascii_fallback = safe_orig.encode("ascii", "ignore").decode("ascii").strip()
    if not ascii_fallback or ascii_fallback == ext:
        ascii_fallback = f"document{ext}"
    encoded = quote(safe_orig, safe="")
    return f'{disposition}; filename="{ascii_fallback}"; filename*=UTF-8\'\'{encoded}'


def _detect_mime(filename, fallback="application/octet-stream"):
    if filename:
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if ext == "pdf":
            return "application/pdf"
        guessed, _ = mimetypes.guess_type(filename)
        if guessed:
            return guessed
    return fallback or "application/octet-stream"


def _serve_binary_with_range(data, mime_type, disposition_header):
    """Отдаёт бинарный поток с поддержкой HTTP Range Requests (206 Partial Content) для PDF."""
    total = len(data)
    range_header = request.headers.get("Range")
    if range_header and range_header.startswith("bytes="):
        try:
            spec = range_header.replace("bytes=", "").split(",")[0].strip()
            start_s, end_s = spec.split("-", 1)
            start = int(start_s) if start_s else 0
            end = int(end_s) if end_s else total - 1
            start = max(0, min(start, total - 1))
            end = max(start, min(end, total - 1))
            chunk = data[start:end + 1]
            return Response(
                chunk,
                status=206,
                mimetype=mime_type,
                headers={
                    "Content-Disposition": disposition_header,
                    "Accept-Ranges": "bytes",
                    "Content-Range": f"bytes {start}-{end}/{total}",
                    "Content-Length": str(len(chunk)),
                },
            )
        except Exception:
            pass
    return Response(
        data,
        status=200,
        mimetype=mime_type,
        headers={
            "Content-Disposition": disposition_header,
            "Accept-Ranges": "bytes",
            "Content-Length": str(total),
        },
    )


def _fetch_attachment_bytes(att):
    if supabase_storage.is_enabled():
        try:
            return supabase_storage.download_bytes(att["stored_name"])
        except Exception as e:
            print(f"[storage] Supabase download failed for id={att['id']} ({att['stored_name']}): {e}")
    fp = os.path.join(UPLOAD_DIR, att["stored_name"])
    if os.path.isfile(fp):
        with open(fp, "rb") as f:
            return f.read()
    return None


@app.route("/api/attachments/<int:att_id>/view")
def api_attachment_view(att_id):
    return _serve_attachment(att_id, inline=True)


@app.route("/api/attachments/<int:att_id>/download")
def api_attachment_download(att_id):
    inline = request.args.get("inline") in ("1", "true")
    return _serve_attachment(att_id, inline=inline)


def _serve_attachment(att_id, inline=False):
    conn = get_db()
    att = conn.execute("SELECT * FROM attachments WHERE id=?", (att_id,)).fetchone()
    if not att:
        conn.close()
        return jsonify({"error": "Файл не найден в базе данных"}), 404
    if not inline and att["entity_type"] == "material":
        conn.execute("UPDATE materials SET downloads = downloads + 1 WHERE id=?", (att["entity_id"],))
        conn.commit()
    conn.close()

    try:
        data = _fetch_attachment_bytes(att)
        if data is None:
            print(f"[storage] File missing for attachment id={att_id} stored={att['stored_name']}")
            return jsonify({"error": "Файл физически не найден в хранилище. Возможно, он был загружен до подключения постоянного хранилища."}), 404
        mime = _detect_mime(att["original_name"], att["mime_type"])
        disp_type = "inline" if (inline and (mime == "application/pdf" or mime.startswith("image/"))) else "attachment"
        disp_hdr = _build_content_disposition(disp_type, att["original_name"])
        return _serve_binary_with_range(data, mime, disp_hdr)
    except Exception as e:
        print(f"[storage] Error serving attachment id={att_id} stored={att['stored_name']}: {e}")
        return jsonify({"error": "Не удалось открыть файл. Попробуйте позже или обратитесь к старосте."}), 500


@app.route("/api/comments", methods=["POST"])
@login_required
def api_comment_add():
    u = current_user()
    d = request.get_json() or {}
    body = (d.get("body") or "").strip()
    if not body:
        return jsonify({"error": "Комментарий не может быть пустым"}), 400
    conn = get_db()
    conn.execute(
        "INSERT INTO comments (entity_type, entity_id, author_id, body, created_at) VALUES (?, ?, ?, ?, ?)",
        (d.get("entity_type", "homework"), int(d.get("entity_id", 0)), u["id"], body,
         datetime.now().strftime("%Y-%m-%d %H:%M"))
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/members")
def api_members():
    conn = get_db()
    rows = [dict(r) for r in conn.execute(
        "SELECT id, username, full_name, role, status, created_at FROM users ORDER BY role ASC, full_name ASC"
    ).fetchall()]
    conn.close()
    return jsonify({"items": rows})


@app.route("/api/members/<int:uid>/role", methods=["POST"])
@role_required("admin")
def api_member_role(uid):
    d = request.get_json() or {}
    role = d.get("role")
    if role not in ("admin", "starosta", "student"):
        return jsonify({"error": "Неверная роль"}), 400
    conn = get_db()
    conn.execute("UPDATE users SET role=? WHERE id=?", (role, uid))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/search")
def api_search():
    q = (request.args.get("q") or "").strip().lower()
    if not q:
        return jsonify({"homework": [], "materials": [], "announcements": [], "schedule": []})
    conn = get_db()
    like = f"%{q}%"
    hw = [dict(r) for r in conn.execute(
        "SELECT id, title, subject, due_date, status FROM homework WHERE lower(title) LIKE ? OR lower(subject) LIKE ? OR lower(description) LIKE ? LIMIT 10",
        (like, like, like)
    ).fetchall()]
    mats = [dict(r) for r in conn.execute(
        "SELECT id, title, subject, category FROM materials WHERE lower(title) LIKE ? OR lower(subject) LIKE ? OR lower(category) LIKE ? LIMIT 10",
        (like, like, like)
    ).fetchall()]
    anns = [dict(r) for r in conn.execute(
        "SELECT id, title, urgency, created_at FROM announcements WHERE lower(title) LIKE ? OR lower(body) LIKE ? LIMIT 10",
        (like, like)
    ).fetchall()]
    sch = [dict(r) for r in conn.execute(
        "SELECT id, day_of_week, pair_num, time_range, week_type, subject, teacher, room FROM schedule WHERE lower(subject) LIKE ? OR lower(teacher) LIKE ? LIMIT 10",
        (like, like)
    ).fetchall()]
    conn.close()
    return jsonify({"homework": hw, "materials": mats, "announcements": anns, "schedule": sch})


# ============================================================
# ROUTES — POLLS (ОПРОСЫ ОТ СТАРОСТЫ)
# ============================================================
def _ensure_polls_tables(conn):
    if db_adapter.IS_POSTGRES:
        return
    conn.execute("""
        CREATE TABLE IF NOT EXISTS polls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT NOT NULL,
            options_json TEXT NOT NULL,
            author_id INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS poll_votes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            poll_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            option_index INTEGER NOT NULL,
            UNIQUE(poll_id, user_id)
        )
    """)
    conn.commit()


@app.route("/api/polls")
def api_polls_list():
    import json as _json
    conn = get_db()
    _ensure_polls_tables(conn)
    u = current_user()
    polls = [dict(r) for r in conn.execute(
        "SELECT p.*, u.full_name as author_name FROM polls p JOIN users u ON p.author_id = u.id ORDER BY p.id DESC"
    ).fetchall()]
    for p in polls:
        opts = _json.loads(p["options_json"])
        votes = conn.execute("SELECT option_index, user_id FROM poll_votes WHERE poll_id=?", (p["id"],)).fetchall()
        counts = [0] * len(opts)
        my_vote = None
        for v in votes:
            idx = int(v["option_index"])
            if 0 <= idx < len(counts):
                counts[idx] += 1
            if u and v["user_id"] == u["id"]:
                my_vote = idx
        p["options"] = opts
        p["counts"] = counts
        p["total_votes"] = sum(counts)
        p["my_vote"] = my_vote
    conn.close()
    return jsonify({"items": polls})


@app.route("/api/polls", methods=["POST"])
@role_required("admin", "starosta")
def api_polls_create():
    import json as _json
    d = request.get_json() or {}
    question = (d.get("question") or "").strip()
    options = [str(o).strip() for o in (d.get("options") or []) if str(o).strip()]
    if not question or len(options) < 2:
        return jsonify({"error": "Укажите вопрос и минимум 2 варианта ответа"}), 400
    u = current_user()
    conn = get_db()
    _ensure_polls_tables(conn)
    cur = conn.execute(
        "INSERT INTO polls (question, options_json, author_id, created_at) VALUES (?, ?, ?, ?)",
        (question, _json.dumps(options, ensure_ascii=False), u["id"], datetime.now().strftime("%Y-%m-%d %H:%M"))
    )
    add_notification(conn, "Новый опрос от старосты", question, "announcement", cur.lastrowid)
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": cur.lastrowid})


@app.route("/api/polls/<int:pid>/vote", methods=["POST"])
@login_required
def api_polls_vote(pid):
    d = request.get_json() or {}
    idx = int(d.get("option_index", -1))
    u = current_user()
    conn = get_db()
    _ensure_polls_tables(conn)
    if db_adapter.IS_POSTGRES:
        conn.execute(
            "INSERT INTO poll_votes (poll_id, user_id, option_index) VALUES (?, ?, ?) "
            "ON CONFLICT (poll_id, user_id) DO UPDATE SET option_index = EXCLUDED.option_index",
            (pid, u["id"], idx)
        )
    else:
        conn.execute(
            "INSERT OR REPLACE INTO poll_votes (poll_id, user_id, option_index) VALUES (?, ?, ?)",
            (pid, u["id"], idx)
        )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/polls/<int:pid>", methods=["DELETE"])
@role_required("admin", "starosta")
def api_polls_delete(pid):
    conn = get_db()
    _ensure_polls_tables(conn)
    conn.execute("DELETE FROM poll_votes WHERE poll_id=?", (pid,))
    conn.execute("DELETE FROM polls WHERE id=?", (pid,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


# ============================================================
# ROUTES — HEALTH & ADMIN BACKUPS (PERSISTENCE)
# ============================================================
@app.route("/api/health")
def api_health():
    conn = get_db()
    counts = {}
    for t in ("users", "schedule", "homework", "materials", "announcements", "attachments", "comments", "settings"):
        counts[t] = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    conn.close()
    uploads_count = len([f for f in os.listdir(UPLOAD_DIR) if os.path.isfile(os.path.join(UPLOAD_DIR, f))]) if os.path.isdir(UPLOAD_DIR) else 0
    return jsonify({
        "status": "ok",
        "database_engine": "postgresql (supabase)" if db_adapter.IS_POSTGRES else "sqlite",
        "supabase_storage_enabled": supabase_storage.is_enabled(),
        "persistent_data_dir_configured": db_adapter.IS_POSTGRES or bool(os.environ.get("TX_DATA_DIR")),
        "data_dir": DATA_DIR,
        "db_exists": db_adapter.IS_POSTGRES or os.path.exists(DB_PATH),
        "db_counts": counts,
        "uploads_count": uploads_count,
        "backups_count": len(list_backups(BACKUP_DIR)),
    })


@app.route("/api/admin/backups")
@role_required("admin", "starosta")
def api_admin_backups():
    return jsonify({"items": list_backups(BACKUP_DIR)})


@app.route("/api/admin/backup", methods=["POST"])
@role_required("admin", "starosta")
def api_admin_backup_create():
    res = create_backup(db_path=DB_PATH, upload_dir=UPLOAD_DIR, backup_dir=BACKUP_DIR, label="manual")
    return jsonify({"ok": True, "filename": res["filename"], "size_bytes": res["size_bytes"], "manifest": res["manifest"]})


@app.route("/api/admin/backups/<filename>/download")
@role_required("admin", "starosta")
def api_admin_backup_download(filename):
    safe = secure_filename(filename)
    return send_from_directory(BACKUP_DIR, safe, as_attachment=True)


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
