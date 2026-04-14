import { expect } from "chai";
import { ethers } from "hardhat";
import { TicketMarket } from "../typechain-types";
import { HardhatEthersSigner } from "@nomicfoundation/hardhat-ethers/signers";

describe("TicketMarket", function () {
  let tm: TicketMarket;
  let admin: HardhatEthersSigner;
  let user1: HardhatEthersSigner;
  let user2: HardhatEthersSigner;
  let user3: HardhatEthersSigner;

  const TICKET_PRICE = ethers.parseEther("0.05");
  const RESALE_PRICE = ethers.parseEther("0.08");

  // Helper: deploy a fresh contract and create two events before each test
  beforeEach(async function () {
    [admin, user1, user2, user3] = await ethers.getSigners();
    const Factory = await ethers.getContractFactory("TicketMarket");
    tm = await Factory.deploy();

    // Event 0: "Rock Night" — 10 tickets @ 0.05 ETH
    await tm.connect(admin).createEvent(
      "Rock Night", "2025-06-15", TICKET_PRICE, 10
    );
    // Event 1: "Jazz Evening" — 3 tickets @ 0.05 ETH (small supply for sold-out test)
    await tm.connect(admin).createEvent(
      "Jazz Evening", "2025-07-20", TICKET_PRICE, 3
    );
  });

  // ───────────────────────────────────────────────────────────────────────────
  // Test 1 – Successful ticket purchase
  // ───────────────────────────────────────────────────────────────────────────
  it("should let a user buy a ticket successfully", async function () {
    await tm.connect(user1).buyTicket(0, { value: TICKET_PRICE });

    const tickets = await tm.getTicketsOf(user1.address);
    expect(tickets.length).to.equal(1);

    const [eventId, owner] = await tm.getTicket(tickets[0]);
    expect(eventId).to.equal(0n);
    expect(owner).to.equal(user1.address);
  });

  // ───────────────────────────────────────────────────────────────────────────
  // Test 2 – Failed purchase: payment too low
  // ───────────────────────────────────────────────────────────────────────────
  it("should revert when payment is insufficient", async function () {
    const tooLow = ethers.parseEther("0.01");
    await expect(
      tm.connect(user1).buyTicket(0, { value: tooLow })
    ).to.be.revertedWithCustomError(tm, "InsufficientPayment");
  });

  // ───────────────────────────────────────────────────────────────────────────
  // Test 3 – Failed purchase: event sold out
  // ───────────────────────────────────────────────────────────────────────────
  it("should revert when event is sold out", async function () {
    // Buy all 3 Jazz Evening tickets
    await tm.connect(user1).buyTicket(1, { value: TICKET_PRICE });
    await tm.connect(user2).buyTicket(1, { value: TICKET_PRICE });
    await tm.connect(user3).buyTicket(1, { value: TICKET_PRICE });

    // 4th attempt should fail
    await expect(
      tm.connect(admin).buyTicket(1, { value: TICKET_PRICE })
    ).to.be.revertedWithCustomError(tm, "EventSoldOut");
  });

  // ───────────────────────────────────────────────────────────────────────────
  // Test 4 – Successful ticket transfer
  // ───────────────────────────────────────────────────────────────────────────
  it("should transfer a ticket from one user to another", async function () {
    await tm.connect(user1).buyTicket(0, { value: TICKET_PRICE });
    const ticketId = (await tm.getTicketsOf(user1.address))[0];

    await tm.connect(user1).transferTicket(ticketId, user2.address);

    const [, newOwner] = await tm.getTicket(ticketId);
    expect(newOwner).to.equal(user2.address);

    // user1 should no longer hold it
    const user1Tickets = await tm.getTicketsOf(user1.address);
    expect(user1Tickets).to.not.include(ticketId);
  });

  // ───────────────────────────────────────────────────────────────────────────
  // Test 5 – Failed transfer: caller is not the owner
  // ───────────────────────────────────────────────────────────────────────────
  it("should revert when a non-owner tries to transfer a ticket", async function () {
    await tm.connect(user1).buyTicket(0, { value: TICKET_PRICE });
    const ticketId = (await tm.getTicketsOf(user1.address))[0];

    await expect(
      tm.connect(user2).transferTicket(ticketId, user3.address)
    ).to.be.revertedWithCustomError(tm, "NotTicketOwner");
  });

  // ───────────────────────────────────────────────────────────────────────────
  // Test 6 – Successful resale flow (list → buy)
  // ───────────────────────────────────────────────────────────────────────────
  it("should allow a ticket to be listed and bought on the resale market", async function () {
    // user1 buys primary, lists for resale
    await tm.connect(user1).buyTicket(0, { value: TICKET_PRICE });
    const ticketId = (await tm.getTicketsOf(user1.address))[0];
    await tm.connect(user1).listForResale(ticketId, RESALE_PRICE);

    // user2 buys the resale ticket
    const sellerBalBefore = await ethers.provider.getBalance(user1.address);
    await tm.connect(user2).buyResaleTicket(ticketId, { value: RESALE_PRICE });

    // Ownership should have moved to user2
    const [, owner, forSale] = await tm.getTicket(ticketId);
    expect(owner).to.equal(user2.address);
    expect(forSale).to.equal(false);

    // Seller (user1) should have received the resale price
    const sellerBalAfter = await ethers.provider.getBalance(user1.address);
    expect(sellerBalAfter - sellerBalBefore).to.be.closeTo(
      RESALE_PRICE,
      ethers.parseEther("0.001") // small tolerance for gas
    );
  });

  // ───────────────────────────────────────────────────────────────────────────
  // Test 7 – Permission failure: non-admin creates an event
  // ───────────────────────────────────────────────────────────────────────────
  it("should revert when a non-admin tries to create an event", async function () {
    await expect(
      tm.connect(user1).createEvent("Unauthorized", "2025-01-01", TICKET_PRICE, 5)
    ).to.be.revertedWithCustomError(tm, "OnlyAdmin");
  });

  // ───────────────────────────────────────────────────────────────────────────
  // Test 8 – Edge case: buying a ticket that is not for sale
  // ───────────────────────────────────────────────────────────────────────────
  it("should revert when buying a resale ticket that is not listed", async function () {
    await tm.connect(user1).buyTicket(0, { value: TICKET_PRICE });
    const ticketId = (await tm.getTicketsOf(user1.address))[0];

    // ticket is NOT listed — should revert
    await expect(
      tm.connect(user2).buyResaleTicket(ticketId, { value: RESALE_PRICE })
    ).to.be.revertedWithCustomError(tm, "TicketNotForSale");
  });

  // ───────────────────────────────────────────────────────────────────────────
  // Test 9 – Final ownership after a chain of transfers
  // ───────────────────────────────────────────────────────────────────────────
  it("should correctly track ownership after a sequence of transfers", async function () {
    // user1 buys → transfers to user2 → user2 resells to user3
    await tm.connect(user1).buyTicket(0, { value: TICKET_PRICE });
    const ticketId = (await tm.getTicketsOf(user1.address))[0];

    await tm.connect(user1).transferTicket(ticketId, user2.address);
    await tm.connect(user2).listForResale(ticketId, RESALE_PRICE);
    await tm.connect(user3).buyResaleTicket(ticketId, { value: RESALE_PRICE });

    const [, finalOwner] = await tm.getTicket(ticketId);
    expect(finalOwner).to.equal(user3.address);

    const user3Tickets = await tm.getTicketsOf(user3.address);
    expect(user3Tickets).to.include(ticketId);

    // user1 and user2 should hold nothing
    expect(await tm.getTicketsOf(user1.address)).to.be.empty;
    expect(await tm.getTicketsOf(user2.address)).to.be.empty;
  });

  // ───────────────────────────────────────────────────────────────────────────
  // Test 10 – Edge case: owner cannot buy their own resale listing
  // ───────────────────────────────────────────────────────────────────────────
  it("should revert when a seller tries to buy their own resale ticket", async function () {
    await tm.connect(user1).buyTicket(0, { value: TICKET_PRICE });
    const ticketId = (await tm.getTicketsOf(user1.address))[0];
    await tm.connect(user1).listForResale(ticketId, RESALE_PRICE);

    await expect(
      tm.connect(user1).buyResaleTicket(ticketId, { value: RESALE_PRICE })
    ).to.be.revertedWithCustomError(tm, "CannotBuyOwnTicket");
  });

  // ───────────────────────────────────────────────────────────────────────────
  // Test 11 – TicketPurchased event emitted with correct args
  // ───────────────────────────────────────────────────────────────────────────
  it("should emit TicketPurchased event on primary purchase", async function () {
    await expect(tm.connect(user1).buyTicket(0, { value: TICKET_PRICE }))
      .to.emit(tm, "TicketPurchased")
      .withArgs(0n, 0n, user1.address, TICKET_PRICE);
  });
});
