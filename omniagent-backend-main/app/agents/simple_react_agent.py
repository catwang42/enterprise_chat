import operator
from collections.abc import Sequence
from typing import Annotated, Literal, Union

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    FunctionMessage,
    HumanMessage,
)
from langgraph.graph import StateGraph
from langgraph.graph.graph import CompiledGraph
from langgraph.prebuilt import ToolNode
from langgraph.pregel import RetryPolicy
from llm_kit.langchain.model import ChatEnterpriseGPT
from llm_kit.langgraph.util import export_graph_as_mermaid
from pydantic import BaseModel, Field
from typing_extensions import TypedDict

from app.core.config import app_config
from app.tools.word_length_tool import word_length_tool
from app.utils.prompts import get_messages_runnable


class ReActAgentInput(BaseModel):
    messages: list[Union[HumanMessage, AIMessage, FunctionMessage]] = Field(
        ...,
        title="messages",
        example=[
            {"type": "human", "content": "Sum of 1+1?"},
        ],
    )


ReActAgentInput.model_rebuild()


class ReActAgentState(TypedDict):
    # Messages contain a sequence of BaseMessage
    # (in this case, it appends messages to the list, rather than overwriting them)
    messages: Annotated[Sequence[BaseMessage], operator.add]


tools = [word_length_tool]
tool_node = ToolNode(tools=tools)
model_with_tools = ChatEnterpriseGPT.with_unified_api(
    enterprisegpt_env=app_config.environment,
    tools=tools,
    api_key=app_config.enterprisegpt_api_key,
)


def should_continue(state: ReActAgentState) -> Literal["tools", "__end__"]:
    """Determines whether the agent should continue to the next node or end the conversation.

    Returns:
        Literal["tools", "__end__"]: The next node to go to.
    """
    messages = state["messages"]
    last_message = messages[-1]
    if last_message.tool_calls:
        return "tools"
    return "__end__"


def create_simple_react_agent() -> CompiledGraph:
    """Creates a simple [ReAct](https://arxiv.org/pdf/2210.03629) agent using LangGraph.

    The implementation identical to LangGraph's prebuilt [ReAct agent](https://langchain-ai.github.io/langgraph/reference/prebuilt/#create_react_agent),
    but with lower-level nodes and conditions for easy customization.
    It consists of a single LLM Agent (node) that able to invoke tools (node):
        1. If the Agent required a tool to perform a specific task, it will invoke the tool, and the tool will return the result.
        2. If the Agent doesn't require a tool, it will return the result directly.

    In this example, we add a `word_length_tool`, for the Agent to calculate the length of words.

    Checkout the following resources for more use cases and customization:
    https://langchain-ai.github.io/langgraph/how-tos/
    https://github.com/langchain-ai/langgraph/tree/main/examples

    Returns:
        CompiledGraph: The compiled ReAct Agent graph.
    """

    graph = StateGraph(state_schema=ReActAgentState)

    # Define the two nodes we will cycle between
    graph.add_node("agent", agent, retry=RetryPolicy(max_attempts=3))
    graph.add_node("tools", tool_node)

    # Set the entrypoint as `agent`
    # This means that this node is the first one called
    graph.set_entry_point("agent")

    # Add the conditional edge between the two nodes
    # The `should_continue` function will determine which node to go to next
    graph.add_conditional_edges("agent", should_continue)
    # This means that after `tools` is called, `agent` node is called next.
    graph.add_edge("tools", "agent")

    compiled_graph = graph.compile()
    compiled_graph.step_timeout = 30  # Set the timeout for each step in seconds
    compiled_graph.debug = True  # Set to False to disable debug mode

    if app_config.is_dev():
        # Draw the graph for visualization
        # This will create a .png file in the same directory as the agent file
        # See ./app/agents/simple_react_agent.png
        export_graph_as_mermaid(compiled_graph, __file__)

    return compiled_graph


def agent(state: ReActAgentState, config: dict) -> ReActAgentState:
    """The agent function that invokes the model.

    Args:
        state (ReActAgentState): The agent state.
        config (dict): The agent configuration (if any).

    Returns:
        ReActAgentState: The updated agent state.
    """
    system_prompt = (
        # Change this system prompt to cater to your specific use case.
        # For guidance on how to craft effective prompts, visit: https://www.promptingguide.ai/
        # In this particular instance, the prompt portrays the system as a capable assistant with a calculative limitation.
        # The objective here is to instructed LLM to use word_length_tool if the user asks for the length of a word.
        "You are a powerful assistant, but bad at calculating lengths of words. "
        "Use a tool to help you calculate the length of words."
    )
    messages_runnable = get_messages_runnable(system_prompt)
    model_runnable = messages_runnable | model_with_tools
    message = model_runnable.invoke(input=state["messages"], config=config)

    return {"messages": [message]}
