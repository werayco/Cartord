from langgraph.graph import END, START, StateGraph

from langgraph.prebuilt import tools_condition


from app.nodes.customer_agent import Agent

from app.nodes.intent_classifier import classify_intent
from app.nodes.order_detail_flow import order_detail_node

from app.nodes.order_flow import (
    check_wallet,
    collect_order_details,
    confirm_order,
    place_order_node,
    validate_item,
    wallet_balance_node,
)

from app.nodes.rencie_flow import (
    check_transfer_wallet,
    collect_transfer_details,
    confirm_transfer,
    request_transfer_otp,
    validate_recipient,
)

from app.nodes.tool_node import tool_node

from app.services.agent_checkpointer import get_checkpointer

from app.services.agent_state import AgentState


async def node_registry():

    graph_builder = StateGraph(AgentState)

    graph_builder.add_node("classify_intent", classify_intent)

    graph_builder.add_node("order_detail", order_detail_node)

    graph_builder.add_node("collect_order_details", collect_order_details)

    graph_builder.add_node("validate_item", validate_item)

    graph_builder.add_node("check_wallet", check_wallet)

    graph_builder.add_node("confirm_order", confirm_order)

    graph_builder.add_node("place_order", place_order_node)

    graph_builder.add_node("wallet_balance", wallet_balance_node)

    graph_builder.add_node("rencie_flow", collect_transfer_details)

    graph_builder.add_node("collect_transfer_details", collect_transfer_details)

    graph_builder.add_node("validate_recipient", validate_recipient)

    graph_builder.add_node("check_transfer_wallet", check_transfer_wallet)

    graph_builder.add_node("request_transfer_otp", request_transfer_otp)

    graph_builder.add_node("confirm_transfer", confirm_transfer)

    graph_builder.add_node("general_agent", Agent)

    graph_builder.add_node("tools", tool_node)

    graph_builder.add_edge(START, "classify_intent")

    graph_builder.add_conditional_edges(
        "general_agent",
        tools_condition,
        {"tools": "tools", END: END},
    )


    checkpointer = await get_checkpointer()

    return graph_builder.compile(checkpointer=checkpointer)
