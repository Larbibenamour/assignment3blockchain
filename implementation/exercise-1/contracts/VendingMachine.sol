// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title VendingMachine
/// @notice A simple on-chain vending machine that sells items for ETH.
///         The owner can restock items and add new ones.
///         Users can purchase items and track what they own.
contract VendingMachine {
    address public owner;

    struct Item {
        string name;
        uint256 price; // in wei
        uint256 stock;
    }

    Item[] public items;

    // buyer address => itemId => quantity owned
    mapping(address => mapping(uint256 => uint256)) public purchases;

    // --- Events ---
    event ItemPurchased(
        address indexed buyer,
        uint256 indexed itemId,
        uint256 quantity,
        uint256 totalPaid
    );
    event ItemRestocked(
        uint256 indexed itemId,
        uint256 addedQuantity,
        uint256 newStock
    );
    event ItemAdded(
        uint256 indexed itemId,
        string name,
        uint256 price,
        uint256 stock
    );

    // --- Custom errors ---
    error OnlyOwner();
    error InvalidItemId(uint256 itemId);
    error InsufficientPayment(uint256 required, uint256 sent);
    error OutOfStock(uint256 itemId);
    error InvalidQuantity();

    modifier onlyOwner() {
        if (msg.sender != owner) revert OnlyOwner();
        _;
    }

    /// @notice Deploy the contract and seed it with four starting products.
    constructor() {
        owner = msg.sender;

        // Seed initial inventory
        _addItem("Cola",      0.001 ether,  10);
        _addItem("Chips",     0.002 ether,   5);
        _addItem("Water",     0.0005 ether, 20);
        _addItem("Chocolate", 0.003 ether,   8);
    }

    // -------------------------------------------------------------------------
    // Public / external functions
    // -------------------------------------------------------------------------

    /// @notice Returns the total number of product types in the machine.
    function getItemCount() external view returns (uint256) {
        return items.length;
    }

    /// @notice Returns the details of a single item.
    function getItem(uint256 itemId)
        external
        view
        returns (
            string memory name,
            uint256 price,
            uint256 stock
        )
    {
        if (itemId >= items.length) revert InvalidItemId(itemId);
        Item storage item = items[itemId];
        return (item.name, item.price, item.stock);
    }

    /// @notice Buy `quantity` units of item `itemId`.
    ///         Excess ETH is refunded to the caller.
    function purchase(uint256 itemId, uint256 quantity) external payable {
        if (itemId >= items.length) revert InvalidItemId(itemId);
        if (quantity == 0) revert InvalidQuantity();

        Item storage item = items[itemId];
        if (item.stock < quantity) revert OutOfStock(itemId);

        uint256 totalCost = item.price * quantity;
        if (msg.value < totalCost)
            revert InsufficientPayment(totalCost, msg.value);

        item.stock -= quantity;
        purchases[msg.sender][itemId] += quantity;

        // Refund overpayment
        if (msg.value > totalCost) {
            payable(msg.sender).transfer(msg.value - totalCost);
        }

        emit ItemPurchased(msg.sender, itemId, quantity, totalCost);
    }

    /// @notice Admin-only: add more stock to an existing item.
    function restock(uint256 itemId, uint256 quantity) external onlyOwner {
        if (itemId >= items.length) revert InvalidItemId(itemId);
        if (quantity == 0) revert InvalidQuantity();

        items[itemId].stock += quantity;
        emit ItemRestocked(itemId, quantity, items[itemId].stock);
    }

    /// @notice Admin-only: add a brand-new product to the machine.
    function addItem(
        string calldata name,
        uint256 price,
        uint256 initialStock
    ) external onlyOwner {
        _addItem(name, price, initialStock);
    }

    /// @notice Returns how many of `itemId` the caller has purchased in total.
    function getMyPurchases(uint256 itemId) external view returns (uint256) {
        if (itemId >= items.length) revert InvalidItemId(itemId);
        return purchases[msg.sender][itemId];
    }

    /// @notice Admin-only: withdraw accumulated ETH from the contract.
    function withdraw() external onlyOwner {
        payable(owner).transfer(address(this).balance);
    }

    // -------------------------------------------------------------------------
    // Internal helpers
    // -------------------------------------------------------------------------

    function _addItem(
        string memory name,
        uint256 price,
        uint256 initialStock
    ) internal {
        uint256 newId = items.length;
        items.push(Item(name, price, initialStock));
        emit ItemAdded(newId, name, price, initialStock);
    }
}
