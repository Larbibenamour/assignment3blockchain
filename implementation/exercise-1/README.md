# Exercise 1 — Vending Machine dApp

## Run

```bash
cd implementation/exercise-1
npm install

# Terminal 1
npx ganache --port 8545

# Terminal 2
npx hardhat compile
npx hardhat run scripts/deploy.ts --network ganache

cd app
pip install -r requirements.txt
python app.py
```

- Open: `http://localhost:5001`
- Pages:
  - `/` inventory + buy
  - `/admin` admin panel (switch role in the navbar)

## Testing (Hardhat)

```bash
npx hardhat test
```

## Design choices (short)

- **On-chain**: items (name/price/stock), ownership mapping, and ETH payments/refunds.
- **Off-chain**: the Flask UI (renders data and sends transactions).
