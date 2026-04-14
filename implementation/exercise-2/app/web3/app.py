"""
TicketApp — Web3 version
Same Flask frontend (shared templates) but the backend reads/writes from the
TicketMarket smart contract on a local Ganache node instead of SQLite.

Users are identified by their Ganache account index — they "log in" by picking
an account from the list (simulating connecting a wallet in a real dApp).

Usage:
    cd implementation/exercise-2
    npm install && npx hardhat compile
    ganache --port 8545
    npx hardhat run scripts/deploy.ts --network ganache
    cd app/web3
    pip install -r requirements.txt
    python app.py
    # open http://127.0.0.1:5001
"""

import json
import sys
from pathlib import Path
from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, session
)
from web3 import Web3

# ─── Setup ───────────────────────────────────────────────────────────────────

app = Flask(__name__, template_folder="../templates")
app.secret_key = "web3-dev-secret"
app.jinja_env.globals["mode"] = "web3"

GANACHE_URL = "http://127.0.0.1:8545"
BASE_DIR    = Path(__file__).parent.parent  # app/
DEPLOYED    = BASE_DIR / "deployed.json"
ABI_PATH    = (
    BASE_DIR.parent
    / "artifacts"
    / "contracts"
    / "TicketMarket.sol"
    / "TicketMarket.json"
)

w3 = Web3(Web3.HTTPProvider(GANACHE_URL))
if not w3.is_connected():
    print(f"[ERROR] Cannot connect to Ganache at {GANACHE_URL}")
    sys.exit(1)


def load_contract():
    if not DEPLOYED.exists():
        print("[ERROR] app/deployed.json missing. Deploy the contract first.")
        sys.exit(1)
    if not ABI_PATH.exists():
        print("[ERROR] ABI not found. Run: npx hardhat compile")
        sys.exit(1)
    with open(DEPLOYED) as f:
        info = json.load(f)
    with open(ABI_PATH) as f:
        artifact = json.load(f)
    addr = Web3.to_checksum_address(info["address"])
    return w3.eth.contract(address=addr, abi=artifact["abi"])


contract = load_contract()
ADMIN_ACCOUNT = contract.functions.admin().call()


# ─── Helpers ─────────────────────────────────────────────────────────────────

def current_account() -> str | None:
    """Return the checksummed address the user is logged in as."""
    return session.get("address")


def login_required(fn):
    from functools import wraps
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_account():
            flash("Connect your wallet (pick an account) first.", "error")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper


def send_tx(fn, from_addr, value=0):
    """Build, sign (via Ganache unlocked account), and wait for a tx."""
    tx_hash = fn.transact({"from": from_addr, "value": value})
    return w3.eth.wait_for_transaction_receipt(tx_hash)


def wei_to_eth(wei: int) -> float:
    return float(Web3.from_wei(wei, "ether"))


def eth_to_wei(eth: float) -> int:
    return Web3.to_wei(eth, "ether")


# ─── Routes — auth ────────────────────────────────────────────────────────────

@app.route("/wallet", methods=["GET", "POST"])
def login():
    accounts = w3.eth.accounts
    if request.method == "POST":
        idx = int(request.form["account_index"])
        acc = accounts[idx]
        session["address"]   = acc
        session["user_id"]   = idx
        session["user_name"] = f"{acc[:6]}…{acc[-4:]}"
        session["is_admin"]  = acc.lower() == ADMIN_ACCOUNT.lower()
        return redirect(url_for("index"))

    balances = [
        {"idx": i, "address": a,
         "balance": wei_to_eth(w3.eth.get_balance(a))}
        for i, a in enumerate(accounts)
    ]
    return render_template("wallet.html", accounts=balances)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


# ─── Routes — events ─────────────────────────────────────────────────────────

@app.route("/")
def index():
    count  = contract.functions.getEventCount().call()
    events = []
    for i in range(count):
        ev = contract.functions.events(i).call()
        # tuple: (name, date, ticketPrice, totalTickets, ticketsSold, active)
        events.append({
            "id":            i,
            "name":          ev[0],
            "date":          ev[1],
            "price_eth":     wei_to_eth(ev[2]),
            "total_tickets": ev[3],
            "tickets_sold":  ev[4],
            "active":        ev[5],
        })
    return render_template("index.html", events=events)


@app.route("/events/create", methods=["POST"])
@login_required
def create_event():
    if not session.get("is_admin"):
        flash("Only the contract admin can create events.", "error")
        return redirect(url_for("index"))

    name          = request.form["name"].strip()
    date          = request.form["date"].strip()
    total_tickets = int(request.form["total_tickets"])
    price_wei     = eth_to_wei(float(request.form["price_eth"]))

    try:
        send_tx(
            contract.functions.createEvent(name, date, price_wei, total_tickets),
            current_account()
        )
        flash(f"Event '{name}' created on-chain.", "success")
    except Exception as e:
        flash(f"Transaction failed: {e}", "error")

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
    ev        = contract.functions.events(event_id).call()
    price_wei = ev[2]
    try:
        send_tx(
            contract.functions.buyTicket(event_id),
            current_account(),
            value=price_wei
        )
        flash("Ticket purchased on-chain!", "success")
    except Exception as e:
        flash(f"Transaction failed: {e}", "error")
    return redirect(url_for("my_tickets"))


# ─── Routes — tickets ─────────────────────────────────────────────────────────

@app.route("/my-tickets")
@login_required
def my_tickets():
    acc    = current_account()
    t_ids  = contract.functions.getTicketsOf(acc).call()
    event_count = contract.functions.getEventCount().call()

    # Fetch event names for display
    event_cache = {}
    for i in range(event_count):
        ev = contract.functions.events(i).call()
        event_cache[i] = {"name": ev[0], "date": ev[1]}

    tickets = []
    for tid in t_ids:
        ev_id, owner, for_sale, resale_price = contract.functions.getTicket(tid).call()
        tickets.append({
            "id":              tid,
            "event_name":      event_cache.get(ev_id, {}).get("name", "?"),
            "event_date":      event_cache.get(ev_id, {}).get("date", "?"),
            "for_sale":        for_sale,
            "resale_price_eth": wei_to_eth(resale_price) if for_sale else 0,
        })

    # Resale market — all tickets listed, not owned by current user
    total_tickets = contract.functions.getTicketCount().call()
    resale_tickets = []
    for tid in range(total_tickets):
        ev_id, owner, for_sale, resale_price = contract.functions.getTicket(tid).call()
        if for_sale and owner.lower() != acc.lower():
            resale_tickets.append({
                "id":              tid,
                "event_name":      event_cache.get(ev_id, {}).get("name", "?"),
                "seller_name":     f"{owner[:10]}…",
                "resale_price_eth": wei_to_eth(resale_price),
            })

    return render_template("my_tickets.html", tickets=tickets, resale_tickets=resale_tickets)


@app.route("/tickets/<int:ticket_id>/transfer", methods=["POST"])
@login_required
def transfer_ticket(ticket_id):
    to_addr = request.form["to_user"].strip()
    try:
        to_checksum = Web3.to_checksum_address(to_addr)
        send_tx(
            contract.functions.transferTicket(ticket_id, to_checksum),
            current_account()
        )
        flash(f"Ticket #{ticket_id} transferred to {to_addr}.", "success")
    except Exception as e:
        flash(f"Transfer failed: {e}", "error")
    return redirect(url_for("my_tickets"))


@app.route("/tickets/<int:ticket_id>/list-resale", methods=["POST"])
@login_required
def list_resale(ticket_id):
    try:
        price_wei = eth_to_wei(float(request.form["resale_price_eth"]))
        send_tx(
            contract.functions.listForResale(ticket_id, price_wei),
            current_account()
        )
        flash(f"Ticket #{ticket_id} listed for resale.", "success")
    except Exception as e:
        flash(f"Listing failed: {e}", "error")
    return redirect(url_for("my_tickets"))


@app.route("/tickets/<int:ticket_id>/cancel-resale", methods=["POST"])
@login_required
def cancel_resale(ticket_id):
    try:
        send_tx(contract.functions.cancelResale(ticket_id), current_account())
        flash(f"Resale listing for ticket #{ticket_id} cancelled.", "success")
    except Exception as e:
        flash(f"Cancel failed: {e}", "error")
    return redirect(url_for("my_tickets"))


@app.route("/tickets/<int:ticket_id>/buy-resale", methods=["POST"])
@login_required
def buy_resale(ticket_id):
    try:
        _, _, _, resale_price = contract.functions.getTicket(ticket_id).call()
        send_tx(
            contract.functions.buyResaleTicket(ticket_id),
            current_account(),
            value=resale_price
        )
        flash(f"You purchased resale ticket #{ticket_id}!", "success")
    except Exception as e:
        flash(f"Purchase failed: {e}", "error")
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


# ─── Extra routes ────────────────────────────────────────────────────────────

@app.route("/resale")
def resale():
    acc         = current_account() or ""
    total_tix   = contract.functions.getTicketCount().call()
    event_count = contract.functions.getEventCount().call()

    event_cache = {}
    for i in range(event_count):
        ev = contract.functions.events(i).call()
        event_cache[i] = {"name": ev[0], "date": ev[1]}

    resale_tickets = []
    for tid in range(total_tix):
        ev_id, owner, for_sale, resale_price = contract.functions.getTicket(tid).call()
        if for_sale:
            resale_tickets.append({
                "id":              tid,
                "event_name":      event_cache.get(ev_id, {}).get("name", "?"),
                "seller_name":     f"{owner[:6]}…{owner[-4:]}",
                "resale_price_eth": wei_to_eth(resale_price),
                "is_own":          owner.lower() == acc.lower(),
            })
    return render_template("resale.html", resale_tickets=resale_tickets, current_uid=None)


@app.route("/admin")
@login_required
def admin():
    if not session.get("is_admin"):
        flash("Admin access only.", "warning")
        return redirect(url_for("index"))
    count  = contract.functions.getEventCount().call()
    events = []
    for i in range(count):
        ev = contract.functions.events(i).call()
        events.append({
            "id":           i,
            "name":         ev[0],
            "date":         ev[1],
            "price_eth":    wei_to_eth(ev[2]),
            "total_tickets": ev[3],
            "tickets_sold":  ev[4],
        })
    return render_template("admin.html", events=events)


# ─── Run ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app.run(debug=True, port=5003)
