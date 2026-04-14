"""
TicketApp — Web2 version
Flask + SQLite application for event ticket booking, transfer, and resale.

Usage:
    cd implementation/exercise-2/app/web2
    pip install -r requirements.txt
    python app.py
    # open http://127.0.0.1:5000
"""

import sqlite3
import os
from pathlib import Path
from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, session, g
)

app = Flask(__name__, template_folder="../templates")
app.secret_key = "dev-secret-key-change-in-prod"

# Tell templates which mode we're running
app.jinja_env.globals["mode"] = "web2"

DB_PATH = Path(__file__).parent / "tickets.db"

# ─── Database helpers ─────────────────────────────────────────────────────────

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id       INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT    UNIQUE NOT NULL,
            password TEXT    NOT NULL,
            is_admin INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS events (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            name           TEXT    NOT NULL,
            date           TEXT    NOT NULL,
            price_eth      REAL    NOT NULL,
            total_tickets  INTEGER NOT NULL,
            tickets_sold   INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS tickets (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id        INTEGER NOT NULL REFERENCES events(id),
            owner_id        INTEGER NOT NULL REFERENCES users(id),
            for_sale        INTEGER NOT NULL DEFAULT 0,
            resale_price_eth REAL   NOT NULL DEFAULT 0
        );
    """)
    # Seed users
    try:
        db.execute("INSERT INTO users (username, password, is_admin) VALUES (?,?,?)", ("admin", "admin", 1))
        db.execute("INSERT INTO users (username, password, is_admin) VALUES (?,?,?)", ("alice", "alice", 0))
        db.execute("INSERT INTO users (username, password, is_admin) VALUES (?,?,?)", ("bob", "bob", 0))
    except sqlite3.IntegrityError:
        pass  # already seeded

    # Seed two default events
    count = db.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    if count == 0:
        db.execute(
            "INSERT INTO events (name, date, price_eth, total_tickets) VALUES (?,?,?,?)",
            ("Rock Night", "2025-06-15", 0.05, 50)
        )
        db.execute(
            "INSERT INTO events (name, date, price_eth, total_tickets) VALUES (?,?,?,?)",
            ("Jazz Evening", "2025-07-20", 0.03, 30)
        )

    db.commit()
    db.close()


# ─── Auth helpers ─────────────────────────────────────────────────────────────

def current_user():
    uid = session.get("user_id")
    if uid is None:
        return None
    return get_db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


def login_required(fn):
    from functools import wraps
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in first.", "error")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper


# ─── Routes ──────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    db = get_db()
    events = db.execute("SELECT * FROM events ORDER BY id").fetchall()
    return render_template("index.html", events=events)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"].strip()
        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE username=? AND password=?",
            (username, password)
        ).fetchone()
        if user:
            session["user_id"]   = user["id"]
            session["user_name"] = user["username"]
            session["is_admin"]  = bool(user["is_admin"])
            return redirect(url_for("index"))
        flash("Invalid credentials.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/events/create", methods=["POST"])
@login_required
def create_event():
    if not session.get("is_admin"):
        flash("Only admins can create events.", "error")
        return redirect(url_for("index"))

    name           = request.form["name"].strip()
    date           = request.form["date"].strip()
    total_tickets  = int(request.form["total_tickets"])
    price_eth      = float(request.form["price_eth"])

    if total_tickets <= 0 or price_eth <= 0:
        flash("Invalid event parameters.", "error")
        return redirect(url_for("index"))

    db = get_db()
    db.execute(
        "INSERT INTO events (name, date, price_eth, total_tickets) VALUES (?,?,?,?)",
        (name, date, price_eth, total_tickets)
    )
    db.commit()
    flash(f"Event '{name}' created.", "success")
    return redirect(url_for("index"))

@app.route("/buy", methods=["POST"])
@login_required
def buy():
    try:
        event_id = int(request.form["event_id"])
    except Exception:
        flash("Invalid event_id.", "danger")
        return redirect(url_for("index"))
    return buy_ticket(event_id)


@app.route("/events/<int:event_id>/buy", methods=["POST"])
@login_required
def buy_ticket(event_id):
    db  = get_db()
    ev  = db.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    if not ev:
        flash("Event not found.", "error")
        return redirect(url_for("index"))

    if ev["tickets_sold"] >= ev["total_tickets"]:
        flash("This event is sold out.", "error")
        return redirect(url_for("index"))

    uid = session["user_id"]
    db.execute("UPDATE events SET tickets_sold = tickets_sold + 1 WHERE id=?", (event_id,))
    db.execute("INSERT INTO tickets (event_id, owner_id) VALUES (?,?)", (event_id, uid))
    db.commit()
    flash("Ticket purchased!", "success")
    return redirect(url_for("my_tickets"))


@app.route("/my-tickets")
@login_required
def my_tickets():
    db  = get_db()
    uid = session["user_id"]

    tickets = db.execute("""
        SELECT t.id, t.for_sale, t.resale_price_eth,
               e.name AS event_name, e.date AS event_date
        FROM tickets t JOIN events e ON t.event_id = e.id
        WHERE t.owner_id = ?
        ORDER BY t.id
    """, (uid,)).fetchall()

    resale = db.execute("""
        SELECT t.id, t.resale_price_eth,
               e.name AS event_name,
               u.username AS seller_name
        FROM tickets t
        JOIN events e ON t.event_id = e.id
        JOIN users u ON t.owner_id = u.id
        WHERE t.for_sale = 1 AND t.owner_id != ?
        ORDER BY t.id
    """, (uid,)).fetchall()

    return render_template("my_tickets.html", tickets=tickets, resale_tickets=resale)


@app.route("/tickets/<int:ticket_id>/transfer", methods=["POST"])
@login_required
def transfer_ticket(ticket_id):
    db  = get_db()
    uid = session["user_id"]

    ticket = db.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
    if not ticket or ticket["owner_id"] != uid:
        flash("Ticket not found or you don't own it.", "error")
        return redirect(url_for("my_tickets"))

    to_username = request.form["to_user"].strip()
    recipient   = db.execute("SELECT * FROM users WHERE username=?", (to_username,)).fetchone()
    if not recipient:
        flash(f"User '{to_username}' not found.", "error")
        return redirect(url_for("my_tickets"))

    if recipient["id"] == uid:
        flash("You can't transfer to yourself.", "error")
        return redirect(url_for("my_tickets"))

    db.execute(
        "UPDATE tickets SET owner_id=?, for_sale=0, resale_price_eth=0 WHERE id=?",
        (recipient["id"], ticket_id)
    )
    db.commit()
    flash(f"Ticket #{ticket_id} transferred to {to_username}.", "success")
    return redirect(url_for("my_tickets"))


@app.route("/tickets/<int:ticket_id>/list-resale", methods=["POST"])
@login_required
def list_resale(ticket_id):
    db  = get_db()
    uid = session["user_id"]

    ticket = db.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
    if not ticket or ticket["owner_id"] != uid:
        flash("Ticket not found or you don't own it.", "error")
        return redirect(url_for("my_tickets"))

    try:
        price = float(request.form["resale_price_eth"])
        if price <= 0:
            raise ValueError
    except ValueError:
        flash("Invalid resale price.", "error")
        return redirect(url_for("my_tickets"))

    db.execute(
        "UPDATE tickets SET for_sale=1, resale_price_eth=? WHERE id=?",
        (price, ticket_id)
    )
    db.commit()
    flash(f"Ticket #{ticket_id} listed for resale at {price} ETH.", "success")
    return redirect(url_for("my_tickets"))


@app.route("/tickets/<int:ticket_id>/cancel-resale", methods=["POST"])
@login_required
def cancel_resale(ticket_id):
    db  = get_db()
    uid = session["user_id"]

    ticket = db.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
    if not ticket or ticket["owner_id"] != uid:
        flash("Ticket not found or you don't own it.", "error")
        return redirect(url_for("my_tickets"))

    db.execute("UPDATE tickets SET for_sale=0, resale_price_eth=0 WHERE id=?", (ticket_id,))
    db.commit()
    flash(f"Resale listing for ticket #{ticket_id} cancelled.", "success")
    return redirect(url_for("my_tickets"))


@app.route("/tickets/<int:ticket_id>/buy-resale", methods=["POST"])
@login_required
def buy_resale(ticket_id):
    db  = get_db()
    uid = session["user_id"]

    ticket = db.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
    if not ticket or not ticket["for_sale"]:
        flash("Ticket is not listed for resale.", "error")
        return redirect(url_for("my_tickets"))

    if ticket["owner_id"] == uid:
        flash("You can't buy your own ticket.", "error")
        return redirect(url_for("my_tickets"))

    db.execute(
        "UPDATE tickets SET owner_id=?, for_sale=0, resale_price_eth=0 WHERE id=?",
        (uid, ticket_id)
    )
    db.commit()
    flash(f"You purchased resale ticket #{ticket_id}!", "success")
    return redirect(url_for("my_tickets"))

@app.route("/buy-resale", methods=["POST"])
@login_required
def buy_resale_post():
    try:
        ticket_id = int(request.form["ticket_id"])
    except Exception:
        flash("Invalid ticket_id.", "danger")
        return redirect(url_for("resale"))
    return buy_resale(ticket_id)


# ─── Extra routes ─────────────────────────────────────────────────────────────

@app.route("/resale")
def resale():
    db  = get_db()
    uid = session.get("user_id", -1)
    resale_tickets = db.execute("""
        SELECT t.id, t.resale_price_eth, t.owner_id,
               e.name  AS event_name,
               u.username AS seller_name
        FROM tickets t
        JOIN events e ON t.event_id = e.id
        JOIN users  u ON t.owner_id = u.id
        WHERE t.for_sale = 1
        ORDER BY t.id
    """).fetchall()
    return render_template("resale.html", resale_tickets=resale_tickets, current_uid=uid)


@app.route("/admin")
@login_required
def admin():
    if not session.get("is_admin"):
        flash("Admin access only.", "warning")
        return redirect(url_for("index"))
    db     = get_db()
    events = db.execute("SELECT * FROM events ORDER BY id").fetchall()
    return render_template("admin.html", events=events)


# ─── Bootstrap & run ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    if not DB_PATH.exists():
        init_db()
        print(f"Database initialised at {DB_PATH}")
    app.run(debug=True, port=5002)
