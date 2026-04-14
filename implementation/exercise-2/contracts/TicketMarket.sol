// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title TicketMarket
/// @notice On-chain event ticket system. Admin creates events, users buy tickets,
///         transfer them, and list / buy them on a resale market.
///         ETH payments flow directly between buyers and sellers for resale.
contract TicketMarket {
    address public admin;

    struct Event {
        string  name;
        string  date;
        uint256 ticketPrice;   // in wei
        uint256 totalTickets;
        uint256 ticketsSold;
        bool    active;
    }

    struct Ticket {
        uint256 eventId;
        address owner;
        bool    forSale;
        uint256 resalePrice; // only meaningful when forSale == true
    }

    Event[]  public events;
    Ticket[] public tickets;

    // owner => ticket IDs they hold
    mapping(address => uint256[]) private _ownerTickets;

    // ── Events ────────────────────────────────────────────────────────────
    event EventCreated(
        uint256 indexed eventId,
        string  name,
        uint256 ticketPrice,
        uint256 totalTickets
    );
    event TicketPurchased(
        uint256 indexed ticketId,
        uint256 indexed eventId,
        address indexed buyer,
        uint256 price
    );
    event TicketTransferred(
        uint256 indexed ticketId,
        address indexed from,
        address indexed to
    );
    event TicketListedForResale(
        uint256 indexed ticketId,
        address indexed seller,
        uint256 resalePrice
    );
    event TicketResold(
        uint256 indexed ticketId,
        address indexed from,
        address indexed to,
        uint256 price
    );

    // ── Custom errors ─────────────────────────────────────────────────────
    error OnlyAdmin();
    error InvalidEvent(uint256 eventId);
    error EventNotActive(uint256 eventId);
    error EventSoldOut(uint256 eventId);
    error InsufficientPayment(uint256 required, uint256 sent);
    error InvalidTicket(uint256 ticketId);
    error NotTicketOwner(uint256 ticketId);
    error TicketNotForSale(uint256 ticketId);
    error CannotBuyOwnTicket(uint256 ticketId);
    error ZeroAddress();

    modifier onlyAdmin() {
        if (msg.sender != admin) revert OnlyAdmin();
        _;
    }

    constructor() {
        admin = msg.sender;
    }

    // ── Admin functions ───────────────────────────────────────────────────

    /// @notice Create a new ticketed event. Only the admin can do this.
    function createEvent(
        string  calldata name,
        string  calldata date,
        uint256 ticketPrice,
        uint256 totalTickets
    ) external onlyAdmin {
        require(totalTickets > 0, "Must have at least one ticket");
        uint256 eventId = events.length;
        events.push(Event(name, date, ticketPrice, totalTickets, 0, true));
        emit EventCreated(eventId, name, ticketPrice, totalTickets);
    }

    /// @notice Deactivate an event so no more tickets can be sold. Admin only.
    function deactivateEvent(uint256 eventId) external onlyAdmin {
        if (eventId >= events.length) revert InvalidEvent(eventId);
        events[eventId].active = false;
    }

    /// @notice Withdraw ETH collected from primary ticket sales. Admin only.
    function withdraw() external onlyAdmin {
        payable(admin).transfer(address(this).balance);
    }

    // ── User functions ────────────────────────────────────────────────────

    /// @notice Buy a primary ticket for an event. Refunds excess ETH.
    function buyTicket(uint256 eventId) external payable {
        if (eventId >= events.length) revert InvalidEvent(eventId);
        Event storage evt = events[eventId];
        if (!evt.active)                       revert EventNotActive(eventId);
        if (evt.ticketsSold >= evt.totalTickets) revert EventSoldOut(eventId);
        if (msg.value < evt.ticketPrice)
            revert InsufficientPayment(evt.ticketPrice, msg.value);

        evt.ticketsSold++;
        uint256 ticketId = tickets.length;
        tickets.push(Ticket(eventId, msg.sender, false, 0));
        _ownerTickets[msg.sender].push(ticketId);

        // Refund overpayment
        if (msg.value > evt.ticketPrice) {
            payable(msg.sender).transfer(msg.value - evt.ticketPrice);
        }

        emit TicketPurchased(ticketId, eventId, msg.sender, evt.ticketPrice);
    }

    /// @notice Transfer a ticket to another address for free.
    function transferTicket(uint256 ticketId, address to) external {
        if (ticketId >= tickets.length) revert InvalidTicket(ticketId);
        if (to == address(0))           revert ZeroAddress();
        Ticket storage t = tickets[ticketId];
        if (t.owner != msg.sender) revert NotTicketOwner(ticketId);

        _removeFromOwner(msg.sender, ticketId);

        t.owner      = to;
        t.forSale    = false;
        t.resalePrice = 0;
        _ownerTickets[to].push(ticketId);

        emit TicketTransferred(ticketId, msg.sender, to);
    }

    /// @notice List a ticket for resale at a given price in wei.
    function listForResale(uint256 ticketId, uint256 resalePrice) external {
        if (ticketId >= tickets.length) revert InvalidTicket(ticketId);
        Ticket storage t = tickets[ticketId];
        if (t.owner != msg.sender) revert NotTicketOwner(ticketId);
        require(resalePrice > 0, "Resale price must be positive");

        t.forSale     = true;
        t.resalePrice = resalePrice;

        emit TicketListedForResale(ticketId, msg.sender, resalePrice);
    }

    /// @notice Cancel a resale listing. Only the ticket owner can do this.
    function cancelResale(uint256 ticketId) external {
        if (ticketId >= tickets.length) revert InvalidTicket(ticketId);
        Ticket storage t = tickets[ticketId];
        if (t.owner != msg.sender) revert NotTicketOwner(ticketId);
        t.forSale     = false;
        t.resalePrice = 0;
    }

    /// @notice Buy a ticket that is listed for resale. ETH goes to the seller.
    function buyResaleTicket(uint256 ticketId) external payable {
        if (ticketId >= tickets.length) revert InvalidTicket(ticketId);
        Ticket storage t = tickets[ticketId];
        if (!t.forSale) revert TicketNotForSale(ticketId);
        if (t.owner == msg.sender) revert CannotBuyOwnTicket(ticketId);
        if (msg.value < t.resalePrice)
            revert InsufficientPayment(t.resalePrice, msg.value);

        address seller = t.owner;
        uint256 price  = t.resalePrice;

        _removeFromOwner(seller, ticketId);

        t.owner       = msg.sender;
        t.forSale     = false;
        t.resalePrice = 0;
        _ownerTickets[msg.sender].push(ticketId);

        // Pay the seller directly
        payable(seller).transfer(price);

        // Refund buyer overpayment
        if (msg.value > price) {
            payable(msg.sender).transfer(msg.value - price);
        }

        emit TicketResold(ticketId, seller, msg.sender, price);
    }

    // ── View helpers ──────────────────────────────────────────────────────

    /// @notice Returns ticket details.
    function getTicket(uint256 ticketId)
        external
        view
        returns (
            uint256 eventId,
            address owner,
            bool    forSale,
            uint256 resalePrice
        )
    {
        if (ticketId >= tickets.length) revert InvalidTicket(ticketId);
        Ticket storage t = tickets[ticketId];
        return (t.eventId, t.owner, t.forSale, t.resalePrice);
    }

    /// @notice Returns the ticket IDs currently owned by an address.
    function getTicketsOf(address user) external view returns (uint256[] memory) {
        return _ownerTickets[user];
    }

    /// @notice Returns total number of events.
    function getEventCount() external view returns (uint256) {
        return events.length;
    }

    /// @notice Returns total number of tickets ever minted.
    function getTicketCount() external view returns (uint256) {
        return tickets.length;
    }

    // ── Internal ──────────────────────────────────────────────────────────

    /// @dev Removes `ticketId` from the owner's list using swap-and-pop.
    function _removeFromOwner(address user, uint256 ticketId) internal {
        uint256[] storage list = _ownerTickets[user];
        for (uint256 i = 0; i < list.length; i++) {
            if (list[i] == ticketId) {
                list[i] = list[list.length - 1];
                list.pop();
                break;
            }
        }
    }
}
