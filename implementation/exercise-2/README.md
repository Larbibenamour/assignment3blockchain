# Exercise 2 — Event Ticket Booking (Web2 + Web3)

## Run

```bash
# Web2 (Flask + SQLite)
cd implementation/exercise-2/app/web2
pip install -r requirements.txt
python app.py
```

- Open: `http://localhost:5002`
- Demo accounts: `alice / alice`, `bob / bob`, `admin / admin`

```bash
# Web3 (Flask + smart contract)
cd implementation/exercise-2
npm install
npx hardhat compile

# Terminal 1
npx ganache --port 8545

# Terminal 2
npx hardhat run scripts/deploy.ts --network ganache

cd app/web3
pip install -r requirements.txt
python app.py
```

 - Open: `http://localhost:5003` (connect wallet at `/wallet`)

## Pages (both versions)

- `GET /` events list (buy uses `POST /buy`)
- `GET /my-tickets` owned tickets (transfer + list/cancel resale)
- `GET /resale` resale market (buy uses `POST /buy-resale`)
- `GET /admin` admin event creation + summary

## Testing (web3 contract)

```bash
cd implementation/exercise-2
npx hardhat test
```

## Design choices (short)

- **Web2**: users/events/tickets stored in SQLite.
- **Web3**: users are wallet addresses; events/tickets/resale + ETH payments are on-chain.
