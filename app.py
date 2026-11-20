import json
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

from flask import Flask, flash, redirect, render_template, request, session, url_for

BASE_DIR = Path(__file__).resolve().parent
USERS_FILE = BASE_DIR / "data" / "users.json"
FUND_DATA_FILE = BASE_DIR / "data" / "fund_data.json"

app = Flask(__name__)
app.secret_key = "dev-secret-key-change-me"  # TODO: pindahkan ke environment variable saat deploy
app.permanent_session_lifetime = timedelta(days=30)


def load_users():
    with open(USERS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def find_user_by_email(email):
    for user in load_users():
        if user["email"].lower() == email.lower():
            return user
    return None


def load_fund_data():
    with open(FUND_DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_fund_data(data):
    with open(FUND_DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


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
            data["transactions"].append({
                "id": uuid4().hex,
                "amount": amount,
                "date": transaction_date,
                "source_id": source_id,
                "source_name": users[source_id]["name"],
                "category_id": category_id or None,
                "category_name": category["name"] if category else "Tanpa kategori",
                "note": request.form.get("note", "").strip()[:180],
            })
            save_fund_data(data)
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
        data = load_fund_data()
        data["categories"].append({"id": uuid4().hex, "name": name, "target": target})
        save_fund_data(data)
        flash("Kategori berhasil ditambahkan.", "success")
    return redirect(url_for("dashboard"))


@app.route("/categories/<category_id>/delete", methods=["POST"])
def delete_category(category_id):
    if not session.get("user_id"):
        return redirect(url_for("login"))

    data = load_fund_data()
    data["categories"] = [item for item in data["categories"] if item["id"] != category_id]
    save_fund_data(data)
    flash("Kategori dihapus. Riwayat setoran tetap tersimpan.", "success")
    return redirect(url_for("dashboard"))


if __name__ == "__main__":
    app.run(debug=True)
