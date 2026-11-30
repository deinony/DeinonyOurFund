import json
import os
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template, request, session, url_for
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
        categories = conn.execute("SELECT id, name, target FROM categories ORDER BY seq").fetchall()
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


def insert_category(category):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO categories (id, name, target) VALUES (%(id)s, %(name)s, %(target)s)",
            category,
        )


def remove_category(category_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM categories WHERE id = %s", (category_id,))


def rupiah_number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def prepare_categories(data):
    totals = {}
    for transaction in data["transactions"]:
        category_id = transaction.get("category_id")
        if category_id:
            totals[category_id] = totals.get(category_id, 0) + transaction["amount"]

    categories = []
    for category in data["categories"]:
        categories.append({
            **category,
            "saved": totals.get(category["id"], 0),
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

    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        remember = request.form.get("remember") == "on"

        user = find_user_by_email(email)
        if user and user["password"] == password:
            session["user_id"] = user["id"]
            session.permanent = remember
            return redirect(url_for("dashboard"))

        flash("Email atau kata sandi salah. Silakan coba lagi.", "error")

    return render_template("login.html", users=users)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
def dashboard():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    users = {u["id"]: u for u in load_users()}
    current_user = users.get(session["user_id"])
    data = load_fund_data()
    transactions = sorted(data["transactions"], key=lambda item: (item["date"], item["id"]), reverse=True)
    return render_template(
        "dashboard_placeholder.html",
        user=current_user,
        categories=prepare_categories(data),
        transactions=transactions[:5],
        transactions_count=len(data["transactions"]),
        total_saved=sum(item["amount"] for item in data["transactions"]),
    )


@app.route("/transactions", methods=["GET", "POST"])
def transactions_page():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    data = load_fund_data()
    users = {user["id"]: user for user in load_users()}
    if request.method == "POST":
        amount = rupiah_number(request.form.get("amount"))
        transaction_date = request.form.get("date", "")
        source_id = request.form.get("source", "")
        category_id = request.form.get("category", "")
        category = next((item for item in data["categories"] if item["id"] == category_id), None)

        try:
            date.fromisoformat(transaction_date)
            valid_date = True
        except ValueError:
            valid_date = False

        if amount is None or amount <= 0:
            flash("Nominal setoran harus lebih dari Rp0.", "error")
        elif not valid_date:
            flash("Tanggal transaksi tidak valid.", "error")
        elif source_id not in users:
            flash("Pilih nama penyetor yang valid.", "error")
        elif category_id and not category:
            flash("Kategori tersebut sudah tidak tersedia.", "error")
        else:
            insert_transaction({
                "id": uuid4().hex,
                "amount": amount,
                "date": transaction_date,
                "source_id": source_id,
                "source_name": users[source_id]["name"],
                "category_id": category_id or None,
                "category_name": category["name"] if category else "Tanpa kategori",
                "note": request.form.get("note", "").strip()[:180],
            })
            flash("Setoran berhasil dicatat.", "success")
            return redirect(url_for("transactions_page"))

    transactions = sorted(data["transactions"], key=lambda item: (item["date"], item["id"]), reverse=True)
    return render_template(
        "transactions.html",
        user=users.get(session["user_id"]),
        users=list(users.values()),
        categories=data["categories"],
        transactions=transactions,
        total_saved=sum(item["amount"] for item in data["transactions"]),
        today=date.today().isoformat(),
    )


@app.route("/categories/add", methods=["POST"])
def add_category():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    name = request.form.get("name", "").strip()
    target_input = request.form.get("target", "").strip()
    target = 0 if not target_input else rupiah_number(target_input)
    if not name or len(name) > 32:
        flash("Nama kategori wajib diisi (maksimal 32 karakter).", "error")
    elif target is None or target < 0:
        flash("Target kategori harus berupa angka nol atau lebih.", "error")
    else:
        insert_category({"id": uuid4().hex, "name": name, "target": target})
        flash("Kategori berhasil ditambahkan.", "success")
    return redirect(url_for("dashboard"))


@app.route("/categories/<category_id>/delete", methods=["POST"])
def delete_category(category_id):
    if not session.get("user_id"):
        return redirect(url_for("login"))

    remove_category(category_id)
    flash("Kategori dihapus. Riwayat setoran tetap tersimpan.", "success")
    return redirect(url_for("dashboard"))


if __name__ == "__main__":
    app.run(debug=True)
