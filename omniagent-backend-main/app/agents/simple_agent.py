from typing import Any, Union

from langchain.agents import AgentExecutor
from langchain.agents.format_scratchpad.openai_tools import (
    format_to_openai_tool_messages,
)
from langchain.agents.output_parsers.openai_tools import OpenAIToolsAgentOutputParser
from langchain.prompts import MessagesPlaceholder
from langchain_core.messages import AIMessage, FunctionMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate
from llm_kit.langchain.model import ChatEnterpriseGPT
from pydantic import BaseModel, Field

from app.core.config import app_config
from app.tools.word_length_tool import word_length_tool
from app.utils.prompts import get_safe_final_prompt


class SimpleAgentInput(BaseModel):
    # This is the input message send to LLM
    input: str = Field(..., title="User input", example="Weather in New York?")
    # This is the chat history between the user and the agent.
    # If you don't need a short term memory,
    # You may remove this field and all `chat_history` references in the agent.
    chat_history: list[Union[HumanMessage, AIMessage, FunctionMessage]] = Field(
        ...,
        title="Chat history",
        example=[
            {"type": "human", "content": "Sum of 1+1?"},
            {"type": "ai", "content": "2"},
        ],
    )


class SimpleAgentOutput(BaseModel):
    output: Any


class SimpleAgent(AgentExecutor):
    def __init__(self) -> None:
        system_prompt = (
            # Change this system prompt to cater to your specific use case.
            # For guidance on how to craft effective prompts, visit: https://www.promptingguide.ai/
            # In this particular instance, the prompt portrays the system as a capable assistant with a calculative limitation.
            # The objective here is to instructed LLM to use word_length_tool if the user asks for the length of a word.
            "You are a powerful assistant, but bad at calculating lengths of words. "
            "Use a tool to help you calculate the length of words."
        )
        prompt = ChatPromptTemplate.from_messages(
            messages=[
                # Note: If you change the ordering, the agent will not work correctly since
                # the messages will be shown to the underlying LLM in the wrong order.
                # 1. system - a message from the agent to the user
                # 2. chat_history - the past messages between the user and the agent
                # 3. user - the user's current input
                # 4. agent_scratchpad - the agent's working space for thinking and
                #                       invoking tools to respond to the user's input.
                (
                    "system",
                    get_safe_final_prompt(system_prompt),
                ),
                MessagesPlaceholder(variable_name="chat_history"),
                ("user", "{input}"),
                MessagesPlaceholder(variable_name="agent_scratchpad"),
            ]
        )

        # For more information on tooling, please refer to https://python.langchain.com/v0.1/docs/modules/tools/custom_tools/
        tools = [word_length_tool]
        llm_with_tools = ChatEnterpriseGPT.with_unified_api(
            enterprisegpt_env=app_config.environment,
            tools=tools,
            api_key=app_config.enterprisegpt_api_key,
        )

        # The following pipe operators are essentially LangChain Expression Language (LCEL)
        # that used for defines the agent's behavior.
        # Refer https://python.langchain.com/v0.1/docs/expression_language/
        agent = (
            {
                "input": lambda x: x["input"],
                "agent_scratchpad": lambda x: format_to_openai_tool_messages(
                    x["intermediate_steps"]
                ),
                "chat_history": lambda x: x["chat_history"],
            }
            | prompt
            | llm_with_tools
            | OpenAIToolsAgentOutputParser()
        )

        super().__init__(
            agent=agent,
            tools=tools,
            max_execution_time=2 * 60,  # 2 minutes. To prevent infinite loops
            max_iterations=15,  # To prevent infinite loops, adjust as needed
            # verbose=True,  # noqa: ERA001, To print verbose logs yield by agent
        )
