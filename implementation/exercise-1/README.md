# Exercise 1 — Vending Machine dApp

## How to run

### Prerequisites
- Node.js + npm
- Python 3.9+
- Ganache (install with `npm install -g ganache` or use the Ganache desktop app)

### Steps

```bash
# 1. Install Hardhat dependencies
cd implementation/exercise-1
npm install

# 2. Start Ganache on port 8545 (default)
npx ganache --port 8545

# 3. Compile the contract
npx hardhat compile

# 4. Deploy to local Ganache
npx hardhat run scripts/deploy.ts --network ganache

# 5. Run the Flask web UI
cd app
pip install -r requirements.txt
python app.py

# 6. Open the UI
# http://localhost:5001
```

### Using the UI

- **Inventory**: `GET /` shows items, price, stock, and **You Own** for the current role address.
- **Buy**: submit the Buy form; the backend computes `msg.value = price * qty` automatically.
- **Admin**: use the **Switch to Admin** button in the navbar, then open `GET /admin` to restock/add items.
- **Role switch**: the UI uses a session variable `role = user|admin` and two deterministic Ganache accounts.

---

## Testing

```bash
npx hardhat test
```

### Test cases

| # | Test | What it checks |
|---|------|----------------|
| 1 | Successful purchase | A user buys one Cola and the purchase is recorded |
| 2 | Insufficient payment | Buying with too little ETH reverts with `InsufficientPayment` |
| 3 | Out of stock | Trying to buy after stock is depleted reverts with `OutOfStock` |
| 4 | Permission failure | A non-owner calling `restock` reverts with `OnlyOwner` |
| 5 | State changes | Stock decreases and ownership mapping increases correctly after purchase |
| 6 | Refund overpayment | Sending more ETH than needed returns the difference to the buyer |
| 7 | Owner restocks | Owner can add units to an existing item |
| 8 | Event emitted | `ItemPurchased` event fires with the correct arguments |
| 9 | Owner adds item | Owner can add a brand new product |
| 10 | Zero quantity | Buying 0 units reverts with `InvalidQuantity` |

---

## Design choices

### What is on-chain

- **Item catalog** (name, price, stock): stored directly in a Solidity array. This is the source of truth for the machine state. We need this on-chain so anyone can verify prices and stock without trusting a backend.
- **Ownership tracking**: a `mapping(address => mapping(uint256 => uint256))` records how many of each item each address has purchased. This is on-chain because ownership is a trust-sensitive piece of state — if it were off-chain, a user couldn't prove they bought something.
- **ETH payments and refunds**: handled by the contract so no party can intercept or manipulate payment amounts.

### What is off-chain

- **Item images, descriptions, marketing copy**: expensive to store on-chain and not needed for the machine to function correctly.
- **Purchase history / logs**: the `ItemPurchased` event is emitted for every purchase. Reading past events from off-chain (e.g. in the Python client or a frontend) is much cheaper than storing a purchase history array in contract storage.
- **User interface**: the Flask web UI is entirely off-chain. It reads from the contract state but adds no logic that affects correctness.

### Security considerations

- Only the `owner` can restock or add items, enforced with a `onlyOwner` modifier and a custom error rather than a simple `require` to save gas.
- Overpayment is refunded automatically so users don't lose ETH by accident.
- The `purchase` function validates item ID, quantity > 0, stock availability, and payment before making any state changes, following checks-effects-interactions.
- `withdraw` is owner-only so accumulated ETH can only go to the deployer.
