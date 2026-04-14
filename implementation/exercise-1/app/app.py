"""
Vending Machine dApp — Flask Web UI
Connects to a local Ganache node and interacts with the deployed VendingMachine contract.

Usage:
  1. Start Ganache on port 8545
  2. Deploy the contract:  npx hardhat run scripts/deploy.ts --network ganache
  3. Run this app:         python app.py
  4. Open:                 http://localhost:5001
"""

import json
import re
from pathlib import Path
from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, session
)

app = Flask(__name__)
app.secret_key = "vending-dev-secret-change-in-prod"

GANACHE_URL = "http://127.0.0.1:8545"
BASE_DIR = Path(__file__).parent

# Roles (Ganache deterministic accounts)
ADMIN_ADDRESS = "0x90F8bf6A479f320ead074411a4B0e7944Ea8c9C1"
USER_ADDRESS = "0xFFcf8FDEE72ac11b5c542428B35EEF5769C409f0"

DEPLOYED_JSON = BASE_DIR / "deployed.json"
ABI_PATH = (
    BASE_DIR.parent
    / "artifacts"
    / "contracts"
    / "VendingMachine.sol"
    / "VendingMachine.json"
)

# Lazy-loaded singletons so the module can be imported without Ganache running
_w3 = None
_contract = None
_accounts: list = []


# ─── Lazy loaders ─────────────────────────────────────────────────────────────

def get_w3():
    global _w3
    if _w3 is None:
        from web3 import Web3
        _w3 = Web3(Web3.HTTPProvider(GANACHE_URL))
    return _w3


def get_contract():
    global _contract, _accounts
    if _contract is not None:
        return _contract
    if not DEPLOYED_JSON.exists() or not ABI_PATH.exists():
        return None
    try:
        from web3 import Web3
        w3 = get_w3()
        with open(DEPLOYED_JSON) as f:
            info = json.load(f)
        with open(ABI_PATH) as f:
            artifact = json.load(f)
        addr = Web3.to_checksum_address(info["address"])
        _contract = w3.eth.contract(address=addr, abi=artifact["abi"])
        _accounts = list(w3.eth.accounts)
    except Exception:
        return None
    return _contract


# ─── Helpers ─────────────────────────────────────────────────────────────────

def current_address() -> str:
    return ADMIN_ADDRESS if session.get("role") == "admin" else USER_ADDRESS


def admin_address() -> str:
    return ADMIN_ADDRESS


def extract_revert(exc) -> str:
    msg = str(exc)
    # web3.py wraps revert messages in different formats across versions
    for pattern in [
        r"execution reverted:?\s*(.*)",
        r"revert(?:ed)?\s*(.*)",
        r"VM Exception.*revert\s*(.*)",
    ]:
        m = re.search(pattern, msg, re.IGNORECASE)
        if m and m.group(1).strip():
            return m.group(1).strip()
    # Fall back to trimmed raw message
    return msg[:180]


def wei_to_eth(wei: int) -> float:
    from web3 import Web3
    return float(Web3.from_wei(wei, "ether"))


@app.before_request
def init_session():
    session.setdefault("role", "user")


# ─── Routes ──────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    contract = get_contract()
    if contract is None:
        flash(
            "Contract not deployed or Ganache not running. "
            "Run: npx hardhat run scripts/deploy.ts --network ganache",
            "danger",
        )
        return render_template("index.html", items=[])

    addr = current_address()
    count = contract.functions.getItemCount().call()
    items = []
    for i in range(count):
        name, price, stock = contract.functions.getItem(i).call()
        owned = contract.functions.purchases(addr, i).call()
        items.append({
            "id": i,
            "name": name,
            "price_eth": wei_to_eth(price),
            "stock": stock,
            "owned": owned,
        })
    return render_template("index.html", items=items)


@app.route("/buy", methods=["POST"])
def buy():
    contract = get_contract()
    if contract is None:
        flash("Contract not available.", "danger")
        return redirect(url_for("index"))
    try:
        item_id = int(request.form["item_id"])
        qty = int(request.form["qty"])
        if qty <= 0:
            raise ValueError("Quantity must be positive")
        addr = current_address()
        _, price, _ = contract.functions.getItem(item_id).call()
        total = price * qty
        w3 = get_w3()
        tx_hash = contract.functions.purchase(item_id, qty).transact(
            {"from": addr, "value": total}
        )
        w3.eth.wait_for_transaction_receipt(tx_hash)
        flash(
            f"Purchased {qty}× item #{item_id}. Tx: {tx_hash.hex()[:16]}…",
            "success",
        )
    except Exception as e:
        flash(f"Purchase failed: {extract_revert(e)}", "danger")
    return redirect(url_for("index"))


@app.route("/admin")
def admin():
    if session.get("role") != "admin":
        flash("Switch to admin role to access this page.", "warning")
        return redirect(url_for("index"))
    contract = get_contract()
    if contract is None:
        flash("Contract not deployed.", "danger")
        return render_template("admin.html", items=[])
    count = contract.functions.getItemCount().call()
    items = []
    for i in range(count):
        name, price, stock = contract.functions.getItem(i).call()
        items.append({
            "id": i,
            "name": name,
            "price_eth": wei_to_eth(price),
            "stock": stock,
        })
    return render_template("admin.html", items=items)


@app.route("/restock", methods=["POST"])
def restock():
    if session.get("role") != "admin":
        flash("Admin access only.", "warning")
        return redirect(url_for("index"))
    contract = get_contract()
    if contract is None:
        flash("Contract not available.", "danger")
        return redirect(url_for("admin"))
    try:
        item_id = int(request.form["item_id"])
        qty = int(request.form["qty"])
        if qty <= 0:
            raise ValueError("Quantity must be positive")
        w3 = get_w3()
        tx_hash = contract.functions.restock(item_id, qty).transact(
            {"from": admin_address()}
        )
        w3.eth.wait_for_transaction_receipt(tx_hash)
        flash(
            f"Restocked {qty} units for item #{item_id}. Tx: {tx_hash.hex()[:16]}…",
            "success",
        )
    except Exception as e:
        flash(f"Restock failed: {extract_revert(e)}", "danger")
    return redirect(url_for("admin"))


@app.route("/add-item", methods=["POST"])
def add_item():
    if session.get("role") != "admin":
        flash("Admin access only.", "warning")
        return redirect(url_for("index"))
    contract = get_contract()
    if contract is None:
        flash("Contract not available.", "danger")
        return redirect(url_for("admin"))
    try:
        name = request.form["name"].strip()
        from web3 import Web3
        price_wei = Web3.to_wei(float(request.form["price_eth"]), "ether")
        stock = int(request.form["stock"])
        if stock <= 0:
            raise ValueError("Stock must be positive")
        w3 = get_w3()
        tx_hash = contract.functions.addItem(name, price_wei, stock).transact(
            {"from": admin_address()}
        )
        w3.eth.wait_for_transaction_receipt(tx_hash)
        flash(f"Item '{name}' added. Tx: {tx_hash.hex()[:16]}…", "success")
    except Exception as e:
        flash(f"Add item failed: {extract_revert(e)}", "danger")
    return redirect(url_for("admin"))


@app.route("/switch-role")
def switch_role():
    session["role"] = "admin" if session.get("role") == "user" else "user"
    return redirect(request.referrer or url_for("index"))


# ─── Run ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app.run(debug=True, port=5001)
