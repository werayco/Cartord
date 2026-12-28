from langgraph.prebuilt import ToolNode
from app.core.utils import route_tool_result


from app.services.agent_tools import tools


tool_executor = ToolNode(tools)


async def tool_node(state, config):
    return route_tool_result(await tool_executor.ainvoke(state, config))
