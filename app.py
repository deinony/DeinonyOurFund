import json
import os
import re
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
from dotenv import load_dotenv
from markupsafe import Markup
from flask import Flask, Response, abort, flash, redirect, render_template, request, session, url_for
from psycopg.rows import dict_row

BASE_DIR = Path(__file__).resolve().parent
USERS_FILE = BASE_DIR / "data" / "users.json"
FUND_DATA_FILE = BASE_DIR / "data" / "fund_data.json"

# Untuk development lokal: baca .env.local (hasil `vercel env pull`) lalu .env.
# Environment variable asli (mis. di Vercel) tidak ditimpa.
load_dotenv(BASE_DIR / ".env.local")
load_dotenv(BASE_DIR / ".env")

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")
app.permanent_session_lifetime = timedelta(days=30)

# Gambar disimpan di Postgres (Vercel tidak punya disk permanen). Dibatasi 1 MB per gambar agar
# muat di kuota Neon dan jauh di bawah batas body request Vercel (4,5 MB). Browser mengecilkan
# gambar sebelum upload, jadi biasanya hasilnya jauh lebih kecil dari batas ini.
MAX_IMAGE_BYTES = 1024 * 1024
MAX_TARGET = 10**13
DEFAULT_GOAL_COLOR = "#3d6db5"
app.config["MAX_CONTENT_LENGTH"] = MAX_IMAGE_BYTES * 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    seq BIGSERIAL,
    name TEXT NOT NULL,
    role TEXT NOT NULL,
    avatar_initial TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS categories (
    id TEXT PRIMARY KEY,
    seq BIGSERIAL,
    name TEXT NOT NULL,
    target BIGINT NOT NULL DEFAULT 0
);
ALTER TABLE categories ADD COLUMN IF NOT EXISTS color TEXT;
ALTER TABLE categories ADD COLUMN IF NOT EXISTS image BYTEA;
ALTER TABLE categories ADD COLUMN IF NOT EXISTS image_mime TEXT;
CREATE TABLE IF NOT EXISTS transactions (
    id TEXT PRIMARY KEY,
    amount BIGINT NOT NULL,
    date DATE NOT NULL,
    source_id TEXT NOT NULL,
    source_name TEXT NOT NULL,
    category_id TEXT,
    category_name TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT ''
);
"""

USER_RENAMES = [
    ("ade", "Deinony", "Muhammad Aulia", "A"),
    ("dea", "Zeralia", "Rizki Ardelia", "d"),
]

_schema_ready = False


def database_url():
    url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL belum diatur. Salin .env.example menjadi .env lalu isi connection string Postgres, "
            "atau jalankan `vercel env pull .env.local`."
        )
    return url


@contextmanager
def get_conn():
    # Satu koneksi per operasi: cocok untuk serverless dan pooler Neon.
    with psycopg.connect(database_url(), row_factory=dict_row) as conn:
        ensure_schema(conn)
        yield conn


def ensure_schema(conn):
    global _schema_ready
    if _schema_ready:
        return
    conn.execute(SCHEMA)
    # Kembalikan nama pengguna jika database sempat memakai nama sementara (aman diulang).
    for user_id, old_name, new_name, initial in USER_RENAMES:
        renamed = conn.execute(
            "UPDATE users SET name = %s, avatar_initial = %s WHERE id = %s AND name = %s",
            (new_name, initial, user_id, old_name),
        ).rowcount
        if renamed:
            conn.execute("UPDATE transactions SET source_name = %s WHERE source_id = %s", (new_name, user_id))
    # Seed data awal dari file JSON hanya ketika database masih kosong.
    if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None:
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            users = json.load(f)
        with open(FUND_DATA_FILE, "r", encoding="utf-8") as f:
            fund = json.load(f)
        for u in users:
            conn.execute(
                "INSERT INTO users (id, name, role, avatar_initial, email, password) "
                "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (u["id"], u["name"], u["role"], u["avatar_initial"], u["email"], u["password"]),
            )
        for c in fund.get("categories", []):
            conn.execute(
                "INSERT INTO categories (id, name, target) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                (c["id"], c["name"], c["target"]),
            )
        for t in fund.get("transactions", []):
            conn.execute(
                "INSERT INTO transactions (id, amount, date, source_id, source_name, category_id, category_name, note) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (t["id"], t["amount"], t["date"], t["source_id"], t["source_name"],
                 t.get("category_id"), t["category_name"], t.get("note", "")),
            )
    conn.commit()
    _schema_ready = True


def load_users():
    with get_conn() as conn:
        return conn.execute("SELECT id, name, role, avatar_initial, email, password FROM users ORDER BY seq").fetchall()


def find_user_by_email(email):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM users WHERE lower(email) = lower(%s)", (email,)).fetchone()


def load_fund_data():
    with get_conn() as conn:
        categories = conn.execute(
            "SELECT id, name, target, color, (image IS NOT NULL) AS has_image FROM categories ORDER BY seq"
        ).fetchall()
        transactions = conn.execute(
            "SELECT id, amount, to_char(date, 'YYYY-MM-DD') AS date, source_id, source_name, "
            "category_id, category_name, note FROM transactions"
        ).fetchall()
    return {"categories": categories, "transactions": transactions}


def insert_transaction(transaction):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO transactions (id, amount, date, source_id, source_name, category_id, category_name, note) "
            "VALUES (%(id)s, %(amount)s, %(date)s, %(source_id)s, %(source_name)s, %(category_id)s, "
            "%(category_name)s, %(note)s)",
            transaction,
        )


def load_transaction(transaction_id):
    with get_conn() as conn:
        return conn.execute(
            "SELECT id, amount, to_char(date, 'YYYY-MM-DD') AS date, source_id, source_name, "
            "category_id, category_name, note FROM transactions WHERE id = %s",
            (transaction_id,),
        ).fetchone()


def update_transaction(transaction_id, values):
    with get_conn() as conn:
        conn.execute(
            "UPDATE transactions SET amount = %(amount)s, date = %(date)s, category_id = %(category_id)s, "
            "category_name = %(category_name)s, note = %(note)s WHERE id = %(id)s",
            {**values, "id": transaction_id},
        )


def remove_transaction(transaction_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM transactions WHERE id = %s", (transaction_id,))


def insert_category(category, initial_transaction=None):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO categories (id, name, target, color, image, image_mime) "
            "VALUES (%(id)s, %(name)s, %(target)s, %(color)s, %(image)s, %(image_mime)s)",
            category,
        )
        if initial_transaction:
            conn.execute(
                "INSERT INTO transactions (id, amount, date, source_id, source_name, category_id, category_name, note) "
                "VALUES (%(id)s, %(amount)s, %(date)s, %(source_id)s, %(source_name)s, %(category_id)s, "
                "%(category_name)s, %(note)s)",
                initial_transaction,
            )


def load_category_image(category_id):
    with get_conn() as conn:
        return conn.execute(
            "SELECT image, image_mime FROM categories WHERE id = %s AND image IS NOT NULL", (category_id,)
        ).fetchone()


def update_category(category_id, values, remove_image):
    with get_conn() as conn:
        conn.execute(
            "UPDATE categories SET name = %s, target = %s, color = %s WHERE id = %s",
            (values["name"], values["target"], values["color"], category_id),
        )
        if values["image"] is not None:
            conn.execute(
                "UPDATE categories SET image = %s, image_mime = %s WHERE id = %s",
                (values["image"], values["image_mime"], category_id),
            )
        elif remove_image:
            conn.execute("UPDATE categories SET image = NULL, image_mime = NULL WHERE id = %s", (category_id,))
        # Nama goals disalin ke setiap transaksi, jadi ikut diperbarui.
        conn.execute("UPDATE transactions SET category_name = %s WHERE category_id = %s", (values["name"], category_id))


def remove_category(category_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM categories WHERE id = %s", (category_id,))


@app.template_filter("goal_style")
def goal_style(goal):
    """Atribut style warna goals. Warna bawaan dibiarkan agar mengikuti tema."""
    color = (goal.get("color") or "").lower()
    if color == DEFAULT_GOAL_COLOR or not re.fullmatch(r"#[0-9a-f]{6}", color):
        return ""
    return Markup(f'style="--goal-color: {color}"')


BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


@app.template_filter("tanggal")
def format_tanggal(value):
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError):
        return value
    return f"{parsed.day} {BULAN[parsed.month - 1]} {parsed.year}"


def parse_rupiah(value):
    """Ambil angka dari input berformat seperti '1.000.000'. Kosong -> None."""
    digits = re.sub(r"\D", "", value or "")
    if not digits or len(digits) > 14:
        return None
    return int(digits)


def detect_image_mime(content):
    # Jenis file ditentukan dari isi file, bukan dari header dari klien.
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def prepare_categories(data):
    totals = {}
    for transaction in data["transactions"]:
        category_id = transaction.get("category_id")
        if category_id:
            totals[category_id] = totals.get(category_id, 0) + transaction["amount"]

    categories = []
    for category in data["categories"]:
        saved = totals.get(category["id"], 0)
        target = category["target"]
        categories.append({
            **category,
            "saved": saved,
            "percent": min(100, saved * 100 // target) if target > 0 else 0,
            "remaining": max(0, target - saved),
            "achieved": target > 0 and saved >= target,
        })
    return categories


@app.route("/")
def index():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))

    users = load_users()
    selected_email = users[0]["email"]
    suspect_name = None

    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        remember = request.form.get("remember") == "on"

        user = find_user_by_email(email)
        if user and user["password"] == password:
            session["user_id"] = user["id"]
            session.permanent = remember
            return redirect(url_for("dashboard"))

        # Popup lucu saat gagal masuk: sebut nama pemilik akun kalau emailnya dikenal.
        suspect_name = user["name"] if user else ""
        if user:
            selected_email = user["email"]

    return render_template("login.html", users=users, selected_email=selected_email, suspect_name=suspect_name)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


def month_key(year, month):
    return f"{year:04d}-{month:02d}"


def shift_month(year, month, offset):
    index = year * 12 + (month - 1) + offset
    return index // 12, index % 12 + 1


@app.template_filter("ringkas")
def format_ringkas(value):
    """Singkat nominal untuk label grafik: 2500000 -> '2,5 jt'."""
    for limit, suffix in ((10**9, "M"), (10**6, "jt"), (10**3, "rb")):
        if value >= limit:
            number = f"{value / limit:.1f}".rstrip("0").rstrip(".").replace(".", ",")
            return f"{number} {suffix}"
    return str(value)


def goal_chart_color(goal):
    color = (goal.get("color") or "").lower()
    return "var(--blue)" if not color or color == DEFAULT_GOAL_COLOR else color


def build_dashboard(data, goals):
    today = date.today()
    transactions = data["transactions"]
    totals = {}
    for item in transactions:
        totals[item["date"][:7]] = totals.get(item["date"][:7], 0) + item["amount"]

    months = []
    for offset in range(-5, 1):
        year, month = shift_month(today.year, today.month, offset)
        key = month_key(year, month)
        months.append({"label": BULAN[month - 1], "total": totals.get(key, 0), "current": offset == 0})
    peak = max((m["total"] for m in months), default=0)
    for m in months:
        m["height"] = round(m["total"] * 100 / peak) if peak else 0

    this_total = months[-1]["total"]
    last_total = months[-2]["total"]
    change = round((this_total - last_total) * 100 / last_total) if last_total else None

    # Rata-rata setoran per bulan dari maksimal 3 bulan terakhir, dihitung sejak setoran pertama.
    average = 0
    if transactions:
        first_year, first_month = map(int, min(t["date"] for t in transactions)[:7].split("-"))
        span = min(3, (today.year * 12 + today.month) - (first_year * 12 + first_month) + 1)
        span = max(span, 1)
        recent = 0
        for offset in range(-(span - 1), 1):
            year, month = shift_month(today.year, today.month, offset)
            recent += totals.get(month_key(year, month), 0)
        average = recent // span

    remaining = sum(g["remaining"] for g in goals)
    forecast = None
    if goals and remaining == 0:
        forecast = {"done": True}
    elif remaining > 0 and average > 0:
        months_left = -(-remaining // average)
        year, month = shift_month(today.year, today.month, months_left)
        forecast = {"done": False, "months": months_left, "label": f"{BULAN[month - 1]} {year}"}

    ongoing = [g for g in goals if not g["achieved"]]
    near = sorted((g for g in ongoing if g["target"] > 0), key=lambda g: g["percent"], reverse=True)[:3]

    saved_total = sum(t["amount"] for t in transactions)
    goal_ids = {g["id"] for g in goals}
    segments = [g for g in goals if g["saved"] > 0]
    unassigned = sum(t["amount"] for t in transactions if t["category_id"] not in goal_ids)
    composition = [
        {"name": g["name"], "amount": g["saved"], "color": goal_chart_color(g), "id": g["id"]}
        for g in segments
    ]
    if unassigned:
        composition.append({"name": "Tanpa goals", "amount": unassigned, "color": "#b8c5cc", "id": None})
    for part in composition:
        part["percent"] = max(1, round(part["amount"] * 100 / saved_total)) if saved_total else 0

    goals_saved = sum(g["saved"] for g in goals)
    total_target = sum(g["target"] for g in goals)
    return {
        "months": months,
        "this_total": this_total,
        "change": change,
        "average": average,
        "forecast": forecast,
        "near": near,
        "composition": composition,
        "saved_total": saved_total,
        "total_target": total_target,
        "percent": min(100, goals_saved * 100 // total_target) if total_target else 0,
        "ongoing_count": len(ongoing),
        "achieved_count": len(goals) - len(ongoing),
        "transactions_count": len(transactions),
        "recent": sorted(transactions, key=lambda t: (t["date"], t["id"]), reverse=True)[:5],
        "goal_ids": goal_ids,
    }


@app.route("/dashboard")
def dashboard():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    users = {u["id"]: u for u in load_users()}
    data = load_fund_data()
    goals = prepare_categories(data)
    return render_template(
        "dashboard.html",
        user=users.get(session["user_id"]),
        stats=build_dashboard(data, goals),
    )


@app.route("/goals")
def goals_page():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    status = request.args.get("status", "berlangsung")
    if status not in ("berlangsung", "tercapai"):
        status = "berlangsung"
    view = request.args.get("view")
    if view in ("list", "besar"):
        session["goal_view"] = view
    else:
        view = session.get("goal_view", "list")

    users = {u["id"]: u for u in load_users()}
    data = load_fund_data()
    categories = prepare_categories(data)
    return render_template(
        "goals.html",
        user=users.get(session["user_id"]),
        categories=[c for c in categories if c["achieved"] == (status == "tercapai")],
        status=status,
        view=view,
        total_saved=sum(item["amount"] for item in data["transactions"]),
        total_target=sum(item["target"] for item in data["categories"]),
        goals_count=len(categories),
        max_image_bytes=MAX_IMAGE_BYTES,
    )


@app.route("/goals/<goal_id>")
def goal_detail(goal_id):
    if not session.get("user_id"):
        return redirect(url_for("login"))

    data = load_fund_data()
    goal = next((c for c in prepare_categories(data) if c["id"] == goal_id), None)
    if not goal:
        abort(404)
    users = {u["id"]: u for u in load_users()}
    transactions = sorted(
        (t for t in data["transactions"] if t["category_id"] == goal_id),
        key=lambda item: (item["date"], item["id"]),
        reverse=True,
    )
    return render_template(
        "goal_detail.html",
        user=users.get(session["user_id"]),
        goal=goal,
        transactions=transactions,
        max_image_bytes=MAX_IMAGE_BYTES,
    )


def safe_back(default):
    """Alamat kembali dari form; hanya path internal yang diterima."""
    target = request.form.get("back", "")
    if target.startswith("/") and not target.startswith("//"):
        return target
    return default


@app.route("/goals/<goal_id>/setoran")
def goal_history(goal_id):
    if not session.get("user_id"):
        return redirect(url_for("login"))

    data = load_fund_data()
    goal = next((c for c in prepare_categories(data) if c["id"] == goal_id), None)
    if not goal:
        abort(404)
    users = {u["id"]: u for u in load_users()}
    transactions = sorted(
        (t for t in data["transactions"] if t["category_id"] == goal_id),
        key=lambda item: (item["date"], item["id"]),
        reverse=True,
    )
    return render_template(
        "goal_history.html",
        user=users.get(session["user_id"]),
        goal=goal,
        goals=data["categories"],
        transactions=transactions,
    )


@app.route("/transactions/<transaction_id>/edit", methods=["POST"])
def edit_transaction(transaction_id):
    if not session.get("user_id"):
        return redirect(url_for("login"))
    transaction = load_transaction(transaction_id)
    if not transaction:
        abort(404)

    default_back = (
        url_for("goal_history", goal_id=transaction["category_id"])
        if transaction["category_id"]
        else url_for("transactions_page")
    )
    amount = parse_rupiah(request.form.get("amount"))
    transaction_date = request.form.get("date", "")
    category_id = request.form.get("category", "")
    category = next((c for c in load_fund_data()["categories"] if c["id"] == category_id), None)
    try:
        date.fromisoformat(transaction_date)
        valid_date = True
    except ValueError:
        valid_date = False

    if amount is None or amount <= 0 or amount > MAX_TARGET:
        flash("Nominal setoran harus lebih dari Rp0.", "error")
    elif not valid_date:
        flash("Tanggal transaksi tidak valid.", "error")
    elif category_id and not category:
        flash("Goals tersebut sudah tidak tersedia.", "error")
    else:
        update_transaction(transaction_id, {
            "amount": amount,
            "date": transaction_date,
            "category_id": category_id or None,
            "category_name": category["name"] if category else "Tanpa goals",
            "note": request.form.get("note", "").strip()[:180],
        })
        flash("Setoran berhasil diperbarui.", "success")
    return redirect(safe_back(default_back))


@app.route("/transactions/<transaction_id>/delete", methods=["POST"])
def delete_transaction(transaction_id):
    if not session.get("user_id"):
        return redirect(url_for("login"))
    transaction = load_transaction(transaction_id)
    if not transaction:
        abort(404)

    remove_transaction(transaction_id)
    flash("Setoran dihapus.", "success")
    default_back = (
        url_for("goal_history", goal_id=transaction["category_id"])
        if transaction["category_id"]
        else url_for("transactions_page")
    )
    return redirect(safe_back(default_back))


@app.route("/transactions", methods=["GET", "POST"])
def transactions_page():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    data = load_fund_data()
    users = {user["id"]: user for user in load_users()}
    if request.method == "POST":
        amount = parse_rupiah(request.form.get("amount"))
        transaction_date = request.form.get("date", "")
        source_id = session["user_id"]
        category_id = request.form.get("category", "")
        category = next((item for item in data["categories"] if item["id"] == category_id), None)

        try:
            date.fromisoformat(transaction_date)
            valid_date = True
        except ValueError:
            valid_date = False

        if amount is None or amount <= 0 or amount > MAX_TARGET:
            flash("Nominal setoran harus lebih dari Rp0.", "error")
        elif not valid_date:
            flash("Tanggal transaksi tidak valid.", "error")
        elif source_id not in users:
            flash("Akun tidak valid. Silakan masuk kembali.", "error")
        elif category_id and not category:
            flash("Goals tersebut sudah tidak tersedia.", "error")
        else:
            insert_transaction({
                "id": uuid4().hex,
                "amount": amount,
                "date": transaction_date,
                "source_id": source_id,
                "source_name": users[source_id]["name"],
                "category_id": category_id or None,
                "category_name": category["name"] if category else "Tanpa goals",
                "note": request.form.get("note", "").strip()[:180],
            })
            flash("Setoran berhasil dicatat.", "success")
            if category:
                saved_before = sum(t["amount"] for t in data["transactions"] if t["category_id"] == category_id)
                if category["target"] > 0 and saved_before < category["target"] <= saved_before + amount:
                    flash(f"Selamat! Goals {category['name']} sudah tercapai.", "success")
            return redirect(url_for("transactions_page"))

    # Filter riwayat: per goals (atau "none" untuk tanpa goals) dan per penyetor.
    filter_goal = request.args.get("f_goal", "")
    filter_user = request.args.get("f_user", "")
    if filter_user not in users:
        filter_user = ""
    if filter_goal != "none" and not any(c["id"] == filter_goal for c in data["categories"]):
        filter_goal = ""

    history = sorted(data["transactions"], key=lambda item: (item["date"], item["id"]), reverse=True)
    if filter_goal == "none":
        history = [t for t in history if not t["category_id"]]
    elif filter_goal:
        history = [t for t in history if t["category_id"] == filter_goal]
    if filter_user:
        history = [t for t in history if t["source_id"] == filter_user]

    if request.method == "POST":
        selected_goal = request.form.get("category", "")
    else:
        selected_goal = request.args.get("goal", "")
    return render_template(
        "transactions.html",
        user=users.get(session["user_id"]),
        users=list(users.values()),
        categories=data["categories"],
        goals=prepare_categories(data),
        goal_ids={c["id"] for c in data["categories"]},
        transactions=history,
        filter_goal=filter_goal,
        filter_user=filter_user,
        total_saved=sum(item["amount"] for item in data["transactions"]),
        transactions_count=len(data["transactions"]),
        today=date.today().isoformat(),
        selected_goal=selected_goal,
    )


@app.errorhandler(413)
def upload_too_large(_error):
    flash("Gambar terlalu besar. Maksimal 1 MB.", "error")
    if request.endpoint == "edit_category":
        return redirect(url_for("goal_detail", goal_id=request.view_args["goal_id"]))
    return redirect(url_for("goals_page"))


def read_goal_form(with_collected=False):
    """Validasi form goals. Mengembalikan (pesan_error, nilai)."""
    name = request.form.get("name", "").strip()
    target = parse_rupiah(request.form.get("target"))
    collected = 0
    if with_collected:
        collected_input = request.form.get("collected", "").strip()
        collected = 0 if not collected_input else parse_rupiah(collected_input)
    color = request.form.get("color", "")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        color = DEFAULT_GOAL_COLOR

    image = None
    image_mime = None
    upload = request.files.get("image")
    if upload and upload.filename:
        image = upload.read(MAX_IMAGE_BYTES + 1)
        image_mime = detect_image_mime(image)

    error = None
    if not name or len(name) > 32:
        error = "Nama goals wajib diisi (maksimal 32 karakter)."
    elif target is None or target <= 0 or target > MAX_TARGET:
        error = "Target harus berupa angka lebih dari Rp0."
    elif collected is None or collected > MAX_TARGET:
        error = "Jumlah yang sudah terkumpul tidak valid."
    elif image is not None and len(image) > MAX_IMAGE_BYTES:
        error = "Gambar terlalu besar. Maksimal 1 MB."
    elif image is not None and image_mime is None:
        error = "Format gambar harus JPG, PNG, WEBP, atau GIF."
    values = {
        "name": name,
        "target": target,
        "collected": collected,
        "color": color,
        "image": image,
        "image_mime": image_mime,
    }
    return error, values


@app.route("/categories/add", methods=["POST"])
def add_category():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    error, values = read_goal_form(with_collected=True)
    if error:
        flash(error, "error")
        return redirect(url_for("goals_page"))

    category_id = uuid4().hex
    user = next((u for u in load_users() if u["id"] == user_id), None)
    initial_transaction = None
    if values["collected"] > 0 and user:
        initial_transaction = {
            "id": uuid4().hex,
            "amount": values["collected"],
            "date": date.today().isoformat(),
            "source_id": user["id"],
            "source_name": user["name"],
            "category_id": category_id,
            "category_name": values["name"],
            "note": "Saldo awal",
        }
    insert_category(
        {
            "id": category_id,
            "name": values["name"],
            "target": values["target"],
            "color": values["color"],
            "image": values["image"],
            "image_mime": values["image_mime"],
        },
        initial_transaction,
    )
    flash("Goals berhasil ditambahkan.", "success")
    return redirect(url_for("goals_page"))


@app.route("/goals/<goal_id>/edit", methods=["POST"])
def edit_category(goal_id):
    if not session.get("user_id"):
        return redirect(url_for("login"))
    if not any(c["id"] == goal_id for c in load_fund_data()["categories"]):
        abort(404)

    error, values = read_goal_form()
    if error:
        flash(error, "error")
    else:
        update_category(goal_id, values, remove_image=request.form.get("remove_image") == "1")
        flash("Goals berhasil diperbarui.", "success")
    return redirect(url_for("goal_detail", goal_id=goal_id))


@app.route("/categories/<category_id>/image")
def category_image(category_id):
    if not session.get("user_id"):
        abort(401)
    row = load_category_image(category_id)
    if not row:
        abort(404)
    return Response(
        bytes(row["image"]),
        mimetype=row["image_mime"],
        headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff"},
    )


@app.route("/categories/<category_id>/delete", methods=["POST"])
def delete_category(category_id):
    if not session.get("user_id"):
        return redirect(url_for("login"))

    remove_category(category_id)
    flash("Goals dihapus. Riwayat setoran tetap tersimpan.", "success")
    return redirect(url_for("goals_page"))


if __name__ == "__main__":
    app.run(debug=True)
