# Cartord AI agent

Cartord's agent helps customers find products, place orders, check wallet balances, transfer wallet funds, update shipping addresses, review order analytics, retrieve store information, and manage personal memories.

## How requests flow

[intent_classifier.py](../../../services/ai_service/app/nodes/intent_classifier.py) routes messages to order placement, wallet balance, money transfer, or general assistance. [entry_point.py](../../../services/ai_service/app/nodes/entry_point.py) assembles the LangGraph workflow. Interrupts pause a flow for customer input; checkpoints preserve conversation state.

For general assistance, [customer_agent.py](../../../services/ai_service/app/nodes/customer_agent.py) binds the registered tools to the model. [tool_node.py](../../../services/ai_service/app/nodes/tool_node.py) executes tool calls and returns their results to the agent.

## Order flow

[order_flow.py](../../../services/ai_service/app/nodes/order_flow.py) collects order details, searches for the product, validates the item, checks the wallet, and presents an order summary. Customer confirmation advances to `place_order_node`, which calls the Order Service with the SKU, quantity, optional delivery address, and an idempotency key. Declining clears the draft. Submission is distinct from downstream payment completion.

## Rencie transfer flow

[rencie_flow.py](../../../services/ai_service/app/nodes/rencie_flow.py) collects the recipient and amount, searches Auth Service, excludes the sender, and validates the amount. The current lookup selects the first returned recipient match.

The flow generates an OTP and persists `transfer.initiate.requested` and `transfer.otp.requested` through [outbox.py](../../../services/ai_service/app/services/outbox.py). Debezium publishes these events to Kafka. Notification Service sends the OTP email; Payment Service creates the pending transfer.

The agent pauses for OTP entry, validates the code, and emits `transfer.confirm.requested`. [payment_controller.py](../../../services/payment_service/app/controllers/payment_controller.py) locks the transfer and wallets, checks authorization and funds, updates balances, and emits `transfer.completed` or `transfer.failed`. The AI [consumer.py](../../../services/ai_service/app/kafka/consumer.py) handles the correlated result. Cancel and resend requests are emitted by the graph; their end-to-end behavior depends on corresponding consumer handlers.

## Prompt injection protection

[prompt_injection_guard.py](../../../services/ai_service/app/services/prompt_injection_guard.py) uses `meta-llama/Llama-Prompt-Guard-2-22M` to classify text. It splits long input into overlapping 500-token chunks and flags injection-class predictions scoring at least 0.5. `PROMPT_INJECTION_GUARD_ENABLED` controls detection, and startup warms the model. This detector complements service authorization; it does not replace it or guarantee that every malicious prompt is detected.

## Agent tools

All registered tools below are defined in [agent_tools.py](../../../services/ai_service/app/services/agent_tools.py) and listed in `CUSTOMER_TOOLS`.

| Tool | Purpose |
| --- | --- |
| `search_products_by_price` | Find in-stock products within a naira price range, optionally filtered by query. |
| `change_delivery_address` | Ask for a missing address and update the customer's default shipping address. |
| `get_order_summary` | Retrieve customer order totals, spending, and history; emit an order-history card. |
| `get_wallet_balance` | Fetch the signed-in customer's wallet balance. |
| `get_faq_response` | Retrieve relevant store knowledge through the RAG pipeline. |
| `remember_user_preference` | Save a personal fact or preference when explicitly requested. |
| `search_user_memory` | Search the current user's saved memories. |
| `forget_user_memory` | Delete the closest matching saved memory. |

`fetch_item_details` and `call_service` are helper functions, not decorated agent tools. `call_service` uses scoped delegated tokens, retries authentication once, and applies a circuit breaker to service calls. Order placement and transfers use graph nodes rather than entries in `CUSTOMER_TOOLS`.

## Add a tool

Create a typed function in `agent_tools.py`, decorate it with `@tool`, and implement its logic. Provide a description so the model knows when to call it:

```python
@tool(description="Find catalogue products by name.")
async def search_catalogue(
    query: str,
    user_id: Annotated[str, InjectedState("user_id")],
) -> dict:
    return await fetch_item_details(query, user_id)
```

Add `search_catalogue` to `CUSTOMER_TOOLS`. The existing model binding and `ToolNode` then expose and execute it. Use injected identity for account operations, `call_service` with the appropriate scope for service requests, and explicit confirmation before transactional actions. Test successful results, invalid input, and service failures.
