"""
Structured response schema for thinking block detection using LangChain structured outputs.
"""

from typing import Optional

from pydantic import BaseModel, Field


class StructuredAgentResponse(BaseModel):
    """
    Structured response schema for agent responses with thinking and response sections.
    
    This schema is used with LangChain's with_structured_output() to ensure
    consistent response format across all LLM models.
    """

    class Config:
        extra = "forbid"  # This is equivalent to additionalProperties: false

    thinking: str = Field(
        description="Your internal reasoning, planning, and decision-making process. "
                   "Include step-by-step analysis, tool selection reasoning, and approach planning. "
                   "This should contain ALL internal thoughts and reasoning.",
        examples=[
            "I need to get the schema for the ocd_adw.d_city table. I'll call get_table_definition to retrieve the table structure and column details.",
            "The user wants me to generate another random plot. I'll create a dataset with random values and use the python_visualization tool to create a line chart.",
            "I need to search for metrics related to user engagement. I'll call the search_metric tool to find relevant metrics first."
        ]
    )

    response: str = Field(
        description="Your final answer to the user. This should contain ONLY the actual results, "
                   "findings, and direct answers. Do not include any internal reasoning, planning, "
                   "or introductory text like 'I'll get the schema for you'. Start directly with "
                   "the results or findings.",
        examples=[
            "Here's the schema for the ocd_adw.d_city table:\n\n[TABLE CONTENT]",
            "Here is a line chart showing random time series data over a week...",
            "I found the following metrics related to user engagement: [METRIC LIST]"
        ]
    )

    # Optional field for additional metadata - simplified to avoid anyOf issues
    metadata: Optional[str] = Field(
        default=None,
        description="Optional metadata about the response as a JSON string (e.g., tools used, data sources, etc.)"
    )


def create_structured_output_model(llm, enable_extended_thinking: bool = False):
    """
    Create a model with structured output for thinking block detection.
    
    Args:
        llm: The base language model (ChatOpenAI instance)
        enable_extended_thinking: Whether extended thinking is enabled
        
    Returns:
        Model with structured output bound to StructuredAgentResponse schema
    """
    if enable_extended_thinking:
        # For extended thinking models, return the original model
        # as they handle thinking differently
        return llm

    # For regular models, bind the structured output schema
    try:
        # Note: with_structured_output returns a RunnableSequence, not a ChatOpenAI
        # We'll handle this in the agent creation logic
        return llm.with_structured_output(StructuredAgentResponse)
    except Exception as e:
        # Fallback to original model if structured output fails
        import logging
        logger = logging.getLogger(__name__)
        logger.warning(f"Failed to bind structured output to model: {e}. Using original model.")
        return llm


def is_structured_output_model(llm) -> bool:
    """
    Check if the model has structured output applied.
    
    Args:
        llm: The language model to check
        
    Returns:
        True if structured output is applied, False otherwise
    """
    # Check if it's a RunnableSequence (which is what with_structured_output returns)
    from langchain_core.runnables import RunnableSequence
    return isinstance(llm, RunnableSequence)


def extract_thinking_and_response_from_structured_output(structured_output) -> tuple[str, str]:
    """
    Extract thinking and response from structured output.
    
    Args:
        structured_output: The structured output from the model
        
    Returns:
        Tuple of (thinking_content, response_content)
    """
    if hasattr(structured_output, "thinking") and hasattr(structured_output, "response"):
        # Direct structured output object
        return structured_output.thinking, structured_output.response
    if isinstance(structured_output, dict):
        # Dictionary format
        return structured_output.get("thinking", ""), structured_output.get("response", "")
    # Fallback: treat as regular response
    return "", str(structured_output)


def is_structured_output_available(llm) -> bool:
    """
    Check if structured output is available for the given model.
    
    Args:
        llm: The language model to check
        
    Returns:
        True if structured output is available, False otherwise
    """
    try:
        # Try to bind a simple schema to test availability
        from pydantic import BaseModel

        class TestSchema(BaseModel):
            test: str = "test"

        test_model = llm.with_structured_output(TestSchema)
        return True
    except Exception:
        return False
