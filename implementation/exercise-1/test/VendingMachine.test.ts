import { expect } from "chai";
import { ethers } from "hardhat";
import { VendingMachine } from "../typechain-types";
import { HardhatEthersSigner } from "@nomicfoundation/hardhat-ethers/signers";

describe("VendingMachine", function () {
  let vm: VendingMachine;
  let owner: HardhatEthersSigner;
  let user1: HardhatEthersSigner;
  let user2: HardhatEthersSigner;

  // Item 0 = Cola  @ 0.001 ETH, stock 10
  // Item 1 = Chips @ 0.002 ETH, stock 5
  // Item 2 = Water @ 0.0005 ETH, stock 20

  beforeEach(async function () {
    [owner, user1, user2] = await ethers.getSigners();
    const Factory = await ethers.getContractFactory("VendingMachine");
    vm = await Factory.deploy();
  });

  // -------------------------------------------------------------------------
  // Test 1 – Successful purchase
  // -------------------------------------------------------------------------
  it("should let a user purchase an item successfully", async function () {
    const price = ethers.parseEther("0.001"); // Cola price
    const tx = await vm.connect(user1).purchase(0, 1, { value: price });
    await tx.wait();

    const owned = await vm.purchases(user1.address, 0);
    expect(owned).to.equal(1);
  });

  // -------------------------------------------------------------------------
  // Test 2 – Failed purchase: insufficient payment
  // -------------------------------------------------------------------------
  it("should revert when payment is too low", async function () {
    const tooLow = ethers.parseEther("0.0001"); // Cola costs 0.001
    await expect(
      vm.connect(user1).purchase(0, 1, { value: tooLow })
    ).to.be.revertedWithCustomError(vm, "InsufficientPayment");
  });

  // -------------------------------------------------------------------------
  // Test 3 – Failed purchase: out of stock
  // -------------------------------------------------------------------------
  it("should revert when item stock is exhausted", async function () {
    // Cola has stock 10 — buy all of them first
    const price = ethers.parseEther("0.01"); // 10 × 0.001
    await vm.connect(user1).purchase(0, 10, { value: price });

    // Next purchase should fail
    await expect(
      vm.connect(user2).purchase(0, 1, { value: ethers.parseEther("0.001") })
    ).to.be.revertedWithCustomError(vm, "OutOfStock");
  });

  // -------------------------------------------------------------------------
  // Test 4 – Permission failure: non-owner tries to restock
  // -------------------------------------------------------------------------
  it("should revert when a non-owner tries to restock", async function () {
    await expect(
      vm.connect(user1).restock(0, 5)
    ).to.be.revertedWithCustomError(vm, "OnlyOwner");
  });

  // -------------------------------------------------------------------------
  // Test 5 – State changes after a successful purchase
  // -------------------------------------------------------------------------
  it("should decrease stock and increase ownership after purchase", async function () {
    const { stock: stockBefore } = await vm.items(0); // Cola stock starts at 10

    const price = ethers.parseEther("0.002"); // buy 2 Colas
    await vm.connect(user1).purchase(0, 2, { value: price });

    const { stock: stockAfter } = await vm.items(0);
    expect(stockAfter).to.equal(stockBefore - 2n);

    const owned = await vm.purchases(user1.address, 0);
    expect(owned).to.equal(2);
  });

  // -------------------------------------------------------------------------
  // Test 6 – Refund of excess payment
  // -------------------------------------------------------------------------
  it("should refund overpayment to the buyer", async function () {
    const colaPrice = ethers.parseEther("0.001");
    const overpay = ethers.parseEther("1"); // way too much

    const balBefore = await ethers.provider.getBalance(user1.address);
    const tx = await vm.connect(user1).purchase(0, 1, { value: overpay });
    const receipt = await tx.wait();
    const gasSpent = receipt!.gasUsed * receipt!.gasPrice;
    const balAfter = await ethers.provider.getBalance(user1.address);

    // Should only lose price + gas, not the whole 1 ETH
    const lost = balBefore - balAfter;
    expect(lost).to.be.closeTo(
      colaPrice + gasSpent,
      ethers.parseEther("0.0001")
    );
  });

  // -------------------------------------------------------------------------
  // Test 7 – Admin restocks an item successfully
  // -------------------------------------------------------------------------
  it("should let the owner restock an item", async function () {
    await vm.connect(owner).restock(0, 5);
    const { stock } = await vm.items(0);
    expect(stock).to.equal(15n); // 10 initial + 5 restocked
  });

  // -------------------------------------------------------------------------
  // Test 8 – ItemPurchased event is emitted with correct args
  // -------------------------------------------------------------------------
  it("should emit ItemPurchased event with correct arguments", async function () {
    const price = ethers.parseEther("0.001");
    await expect(vm.connect(user1).purchase(0, 1, { value: price }))
      .to.emit(vm, "ItemPurchased")
      .withArgs(user1.address, 0n, 1n, price);
  });

  // -------------------------------------------------------------------------
  // Test 9 – Admin adds a new item
  // -------------------------------------------------------------------------
  it("should allow owner to add a new product", async function () {
    const countBefore = await vm.getItemCount();
    await vm
      .connect(owner)
      .addItem("Candy", ethers.parseEther("0.0015"), 30);
    const countAfter = await vm.getItemCount();
    expect(countAfter).to.equal(countBefore + 1n);
  });

  // -------------------------------------------------------------------------
  // Test 10 – Buying with quantity 0 should revert
  // -------------------------------------------------------------------------
  it("should revert when quantity is zero", async function () {
    await expect(
      vm.connect(user1).purchase(0, 0, { value: 0 })
    ).to.be.revertedWithCustomError(vm, "InvalidQuantity");
  });
});
