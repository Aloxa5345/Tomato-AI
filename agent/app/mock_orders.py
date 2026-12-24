"""Mock orders database for the refund-resolution agent."""

ORDERS: dict = {
    "ORD-001": {
        "order_id": "ORD-001",
        "customer_name": "Priya Sharma",
        "item": "Wireless Headphones",
        "amount_inr": 2999.00,
        "status": "delivered",
        "delivery_date": "2024-12-15",
        "refund_status": None,
        "reason_for_contact": None,
    },
    "ORD-002": {
        "order_id": "ORD-002",
        "customer_name": "Rahul Verma",
        "item": "Running Shoes",
        "amount_inr": 4500.00,
        "status": "delivered",
        "delivery_date": "2024-12-10",
        "refund_status": None,
        "reason_for_contact": None,
    },
    "ORD-003": {
        "order_id": "ORD-003",
        "customer_name": "Anjali Singh",
        "item": "Smartwatch",
        "amount_inr": 8999.00,
        "status": "in_transit",
        "delivery_date": None,
        "refund_status": None,
        "reason_for_contact": None,
    },
    "ORD-004": {
        "order_id": "ORD-004",
        "customer_name": "Vikram Patel",
        "item": "Laptop Stand",
        "amount_inr": 1200.00,
        "status": "delivered",
        "delivery_date": "2024-12-01",
        "refund_status": "pending",
        "reason_for_contact": "wrong item delivered",
    },
}

REFUND_WINDOW_DAYS = 30


def get_order(order_id: str) -> dict | None:
    return ORDERS.get(order_id.upper())


def check_refund_eligibility(order_id: str) -> dict:
    order = get_order(order_id)
    if not order:
        return {"eligible": False, "reason": "Order not found"}
    if order["status"] != "delivered":
        return {"eligible": False, "reason": f"Order status is '{order['status']}', not delivered"}
    if order["refund_status"] == "completed":
        return {"eligible": False, "reason": "Refund already processed"}
    return {"eligible": True, "order": order}


def process_refund(order_id: str, reason: str) -> dict:
    order = get_order(order_id)
    if not order:
        return {"success": False, "message": "Order not found"}
    eligibility = check_refund_eligibility(order_id)
    if not eligibility["eligible"]:
        return {"success": False, "message": eligibility["reason"]}

    # Approve refund (mock)
    ORDERS[order_id.upper()]["refund_status"] = "approved"
    ORDERS[order_id.upper()]["reason_for_contact"] = reason
    return {
        "success": True,
        "refund_id": f"REF-{order_id}-001",
        "amount_inr": order["amount_inr"],
        "message": f"Refund of ₹{order['amount_inr']} approved. Will be credited in 3-5 business days.",
    }
