"""Deterministic support-agent simulation using a read-only local fixture."""
from agent_reliability import ToolRecorder, ToolTrace


ORDERS = {
    "1234": {"order_id": "1234", "status": "shipped"},
    "5678": {"order_id": "5678", "status": "pending"},
}


class SupportAgent:
    def __init__(self, *, mixed_up_orders=False):
        self.mixed_up_orders = mixed_up_orders
        self.requests = {}

    def run(self, prompt: str) -> ToolTrace:
        order_id = prompt.split()[-1]
        count = self.requests.get(order_id, 0) + 1
        self.requests[order_id] = count
        if self.mixed_up_orders and count % 4 == 0:
            order_id = "5678" if order_id == "1234" else "1234"
        recorder = ToolRecorder({"get_order": get_order})
        outcome = recorder.call("get_order", order_id=order_id)
        return ToolTrace(outcome, recorder.calls)


def get_order(order_id):
    return ORDERS[order_id]


baseline = SupportAgent(mixed_up_orders=True)
improved = SupportAgent()
