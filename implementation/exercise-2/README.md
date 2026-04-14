# Exercise 2 — Event Ticket Booking (Web2 + Web3)

## How to run

### Web2 version (Flask + SQLite)

```bash
cd implementation/exercise-2/app/web2
pip install -r requirements.txt
python app.py
# open http://localhost:5002
```

Demo accounts: `alice / alice`, `bob / bob`, `admin / admin`.

### Web3 version (Flask + smart contract)

```bash
# 1. Install Hardhat deps and compile
cd implementation/exercise-2
npm install
npx hardhat compile

# 2. Start Ganache
npx ganache --port 8545

# 3. Deploy the contract
npx hardhat run scripts/deploy.ts --network ganache

# 4. Run the web3 Flask app
cd app/web3
pip install -r requirements.txt
python app.py
# open http://localhost:5003
# Connect at /wallet by picking a Ganache account (account 0 is the admin)
```

### UI pages (both versions)

- **Events**: `GET /` list events, buy via `POST /buy` with `event_id`
- **My Tickets**: `GET /my-tickets` (transfer, list/cancel resale)
- **Resale Market**: `GET /resale`, buy via `POST /buy-resale` with `ticket_id`
- **Admin**: `GET /admin` (create event + summary) — requires admin role

### Running the tests (web3 contract)

```bash
cd implementation/exercise-2
npx hardhat test
```

---

## Test cases

| # | Test | What it checks |
|---|------|----------------|
| 1 | Successful purchase | User buys a ticket and owns it |
| 2 | Payment too low | `InsufficientPayment` is thrown |
| 3 | Event sold out | `EventSoldOut` is thrown after all tickets are gone |
| 4 | Successful transfer | Ticket moves from user1 to user2 |
| 5 | Unauthorized transfer | Non-owner trying to transfer reverts with `NotTicketOwner` |
| 6 | Full resale flow | User1 lists, user2 buys, ownership changes and seller receives ETH |
| 7 | Admin-only create event | Non-admin calling `createEvent` reverts with `OnlyAdmin` |
| 8 | Buying unlisted ticket | Trying to buy a ticket not on resale reverts with `TicketNotForSale` |
| 9 | Ownership after sequence | buy → transfer → resale → final owner is correct |
| 10 | Self-purchase on resale | Seller trying to buy their own listing reverts with `CannotBuyOwnTicket` |
| 11 | Event emitted | `TicketPurchased` fires with correct arguments |

---

## Design choices

### What is on-chain (web3 version)

- **Event data** (name, date, price, capacity, tickets sold): the contract is the single source of truth. No one can secretly add tickets or change prices without a transaction that everyone can see.
- **Ticket ownership**: each ticket is stored in the contract as a struct with its current owner address. The `_ownerTickets` mapping lets us query what tickets an address holds without scanning the whole list.
- **Payments**: ETH moves directly between buyer and seller during resale, enforced by the contract. No intermediary can hold or intercept funds.
- **Access control**: `createEvent` and `deactivateEvent` are guarded by `onlyAdmin`, which checks `msg.sender` — this can't be faked.

### What is off-chain (web3 version)

- **Event descriptions, images, venue maps**: not needed for correctness, too expensive to store on-chain. A real dApp would put these in IPFS or a regular web server.
- **User-facing labels**: in our demo, users are identified by their Ethereum address. A real frontend would cache address-to-username mappings off-chain (like ENS or a simple database).
- **Resale market indexing**: the web3 Flask app scans all ticket IDs to build the resale list. A production app would use an event indexer (e.g. The Graph) to do this efficiently without looping over everything on every page load.
- **UI logic**: all the HTML rendering and session management is off-chain Flask code. It just calls the contract for state.

---

## Web2 vs Web3 comparison

| Aspect | Web2 (Flask + SQLite) | Web3 (Flask + Smart contract) |
|--------|----------------------|-------------------------------|
| **Trust** | You trust the server operator not to tamper with the database. | Nobody needs to trust anyone — rules are enforced by the EVM. |
| **Auth** | Username + password stored in SQLite. | User signs transactions with their private key (simulated here by Ganache unlocked accounts). |
| **Payments** | Simulated — we just record "you paid", no actual money moves. | Real ETH moves on-chain; seller gets paid atomically with ownership transfer. |
| **State** | SQLite rows — easy to query, easy to modify by whoever has DB access. | Contract storage — permanent, public, immutable without an explicit transaction. |
| **Admin** | `is_admin` flag in the DB. The server operator can grant/revoke this. | Admin is the deployer address, hardcoded into the contract. Can't be changed without a new deployment. |
| **Data availability** | Goes away if the server goes down. | Lives on the blockchain as long as the network exists. |
| **Cost** | Cheap — adding events and selling tickets has no gas cost. | Every write (create event, buy ticket, transfer) costs gas. |
| **Complexity** | Simple, familiar, easy to debug. | More moving parts (Ganache, contract ABI, transactions, gas). |
| **Shared frontend** | Flask renders with SQLite data. | Same templates, same routes — only the backend calls change (DB queries → contract calls). |

The main reason to go with the web3 version is that it removes the need to trust a central operator. Ticket ownership is verifiable by anyone, and the resale payment is guaranteed to go to the seller — no one in between can intercept it. The trade-off is that every state change costs gas and the UX is more complicated.
