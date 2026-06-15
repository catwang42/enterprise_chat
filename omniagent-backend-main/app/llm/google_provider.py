"""
Google Gemini provider handler using direct Gemini API integration.

This module provides a direct implementation of the Gemini API client that properly
handles thoughtSignature preservation for multi-turn conversations with thinking models.

Supported Models:
- Gemini 2.5 Flash: "google/gemini-2.5-flash" (with thinking_budget for reasoning)
- Gemini 2.0 Flash: "google/gemini-2.0-flash"
- Gemini 1.5 Pro/Flash: "google/gemini-1.5-pro", "google/gemini-1.5-flash"

ThoughtSignature:
- Automatically preserved for multi-turn conversations
- Required when using models with thinking capabilities (Gemini 3, 2.5)
- Ensures tool call history validation with the Gemini API
- Each tool call includes its own thoughtSignature
"""

import asyncio
import json
import logging
import random
import uuid
from typing import Any, AsyncIterator, Dict, List, Optional

import aiohttp
from langchain_core.callbacks import AsyncCallbackManagerForLLMRun, CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.messages.tool import ToolCall
from langchain_core.outputs import ChatGeneration, ChatResult, ChatGenerationChunk
from langchain_core.utils.function_calling import convert_to_openai_tool

from app.core.config import app_config
from app.llm._token_utils import read_usage_field

logger = logging.getLogger(__name__)


class GeminiProvider(BaseChatModel):
    """
    Direct Gemini API implementation with thoughtSignature support.

    Unlike the ChatOpenAI wrapper approach, this directly calls the Gemini API and
    properly preserves thoughtSignature for each tool call in multi-turn conversations.
    """

    model_name: str
    api_key: str
    api_endpoint: str
    temperature: float = 1.0
    max_tokens: int = 2048
    max_retries: int = 6
    thinking_level: Optional[str] = None
    bound_tools: Optional[List[Any]] = None
    enable_google_search: bool = False
    # Session isolation fields for request tracking
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    request_id: Optional[str] = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        if self.bound_tools is None:
            self.bound_tools = []

    @property
    def _llm_type(self) -> str:
        return "gemini"

    def bind(self, **kwargs: Any) -> "GeminiProvider":
        """Override bind to store system_message locally on the model for preservation through bind_tools."""
        # Store system_message locally so it survives bind_tools() copy
        if "system_message" in kwargs:
            self._stored_system_message = kwargs["system_message"]

        # Call parent bind to set up LangChain bindings
        return super().bind(**kwargs)

    def bind_tools(self, tools: List[Any], **kwargs):
        """Bind tools to the model while preserving any previously bound system_message."""
        # Create new model copy
        new_model = self.model_copy()
        new_model.bound_tools = tools

        # CRITICAL: Preserve stored system_message from the original model
        # This ensures system_message from llm.bind(system_message=...) is not lost when bind_tools() is called
        if hasattr(self, '_stored_system_message'):
            new_model._stored_system_message = self._stored_system_message

        return new_model

    def _inject_system_message(self, messages: List[BaseMessage], **kwargs) -> List[BaseMessage]:
        """
        Inject system_message from kwargs or stored on model into messages list if not already present.

        This handles the case where llm.bind(system_message=...) is used,
        storing the system_message in kwargs but not adding it to the messages list.
        Also checks for system_message stored locally on the model (preserved through bind_tools).
        """
        # Try kwargs first (from immediate ainvoke call)
        system_message = kwargs.get("system_message")

        # If not in kwargs, try the stored version (preserved through bind_tools)
        if not system_message and hasattr(self, '_stored_system_message'):
            system_message = self._stored_system_message

        if system_message and not any(isinstance(msg, SystemMessage) for msg in messages):
            messages = [system_message] + messages
        return messages

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        """Sync generation collects from async streaming."""
        # Inject system_message from kwargs before processing
        messages = self._inject_system_message(messages, **kwargs)

        try:
            loop = asyncio.get_running_loop()
            if loop.is_running():
                raise NotImplementedError(
                    "Cannot use sync invoke inside async event loop. Use ainvoke() instead."
                )
        except RuntimeError:
            pass

        async def collect_stream():
            text_parts = []
            all_tool_calls = []
            tool_signatures = {}
            finish_reason = None
            token_usage = None

            async for chunk in self._astream_generator(messages, stop=stop, run_manager=None, **kwargs):
                if chunk.message.content:
                    text_parts.append(chunk.message.content)
                if chunk.message.tool_calls:
                    all_tool_calls.extend(chunk.message.tool_calls)
                    if chunk.message.additional_kwargs.get("tool_signatures"):
                        tool_signatures.update(chunk.message.additional_kwargs["tool_signatures"])
                if chunk.generation_info:
                    if "finish_reason" in chunk.generation_info:
                        finish_reason = chunk.generation_info["finish_reason"]
                    if "token_usage" in chunk.generation_info:
                        token_usage = chunk.generation_info["token_usage"]

            combined_text = "".join(text_parts)
            final_msg = AIMessage(content=combined_text, tool_calls=all_tool_calls)
            if tool_signatures:
                final_msg.additional_kwargs["tool_signatures"] = tool_signatures

            # Add token usage to response_metadata for proper extraction
            if token_usage:
                final_msg.response_metadata = {"token_usage": token_usage}

            generation_info = {}
            if finish_reason:
                generation_info["finish_reason"] = finish_reason
            if token_usage:
                generation_info["token_usage"] = token_usage

            return ChatResult(generations=[ChatGeneration(message=final_msg, generation_info=generation_info if generation_info else None)])

        return asyncio.run(collect_stream())

    async def _agenerate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[AsyncCallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        """Async generation collects from async streaming."""
        # Inject system_message from kwargs before processing
        messages = self._inject_system_message(messages, **kwargs)

        text_parts = []
        all_tool_calls = []
        tool_signatures = {}
        finish_reason = None
        token_usage = None

        async for chunk in self._astream_generator(messages, stop=stop, run_manager=run_manager, **kwargs):
            if chunk.message.content:
                text_parts.append(chunk.message.content)
            if chunk.message.tool_calls:
                all_tool_calls.extend(chunk.message.tool_calls)
                if chunk.message.additional_kwargs.get("tool_signatures"):
                    tool_signatures.update(chunk.message.additional_kwargs["tool_signatures"])
            if chunk.generation_info:
                if "finish_reason" in chunk.generation_info:
                    finish_reason = chunk.generation_info["finish_reason"]
                if "token_usage" in chunk.generation_info:
                    token_usage = chunk.generation_info["token_usage"]

        combined_text = "".join(text_parts)
        final_msg = AIMessage(content=combined_text, tool_calls=all_tool_calls)
        if tool_signatures:
            final_msg.additional_kwargs["tool_signatures"] = tool_signatures

        # Add token usage to response_metadata for proper extraction
        if token_usage:
            final_msg.response_metadata = {"token_usage": token_usage}

        generation_info = {}
        if finish_reason:
            generation_info["finish_reason"] = finish_reason
        if token_usage:
            generation_info["token_usage"] = token_usage

        return ChatResult(generations=[ChatGeneration(message=final_msg, generation_info=generation_info if generation_info else None)])

    async def _astream_generator(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[AsyncCallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGeneration]:
        """Stream response from Gemini API using :streamGenerateContent endpoint."""
        # Inject system_message from kwargs before processing
        messages = self._inject_system_message(messages, **kwargs)

        url = f"{self.api_endpoint}/models/{self.model_name}:streamGenerateContent"

        # Generate request ID for correlation/tracing
        request_id = self.request_id or str(uuid.uuid4())

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-Request-ID": request_id,  # Correlation ID for tracing
        }

        payload = self._prepare_payload(messages, stop)

        # Add tools if present
        tools_payload = []
        if self.bound_tools:
            converted_tools = self._convert_tools_to_gemini(self.bound_tools)
            if converted_tools:
                tools_payload.extend(converted_tools)

        if self.enable_google_search:
            tools_payload.append({"google_search": {}})

        if tools_payload:
            payload["tools"] = tools_payload

        # Log request for tracing and debugging
        # Note: We store user_id and session_id locally for logging/correlation
        # but don't send them to the Gemini API (strict schema - rejects unknown fields)
        logger.info(
            f"🔍 Gemini API Request: model={self.model_name}, request_id={request_id}, "
            f"user={self.user_id or 'unknown'}, session={self.session_id or 'unknown'}, "
            f"messages={len(messages)}, has_tools={len(self.bound_tools or []) > 0}"
        )

        async with aiohttp.ClientSession() as session:
            for attempt in range(self.max_retries):
                try:
                    async with session.post(url, headers=headers, json=payload) as response:
                        if response.status != 200:
                            error_text = await response.text()
                            if response.status in (429, 500, 502, 503, 504):
                                if attempt < self.max_retries - 1:
                                    delay = (2**attempt) + random.uniform(0, 1)
                                    logger.warning(
                                        f"🚨 Gemini API Error {response.status} (attempt {attempt + 1}/{self.max_retries}): "
                                        f"request_id={request_id}, retrying in {delay:.2f}s"
                                    )
                                    await asyncio.sleep(delay)
                                    continue

                            logger.error(
                                f"🚨 Gemini API Error {response.status}: request_id={request_id}, "
                                f"user={self.user_id or 'unknown'}, session={self.session_id or 'unknown'}"
                            )
                            raise Exception(f"Gemini API Error {response.status}: {error_text}")

                        # Stream response chunks directly without buffering entire response
                        buffer = ""
                        depth = 0
                        object_count = 0
                        response_started = False

                        async for chunk_bytes in response.content:
                            chunk_text = chunk_bytes.decode("utf-8")
                            buffer += chunk_text
                            response_started = True

                            # Try to parse and yield any complete objects in buffer
                            while True:
                                # Skip leading whitespace, commas, and array brackets
                                buffer = buffer.lstrip('[\n\t ,')

                                if not buffer:
                                    break

                                # Find if we have a complete JSON object
                                depth = 0
                                obj_end = -1
                                for i, char in enumerate(buffer):
                                    if char == '{':
                                        depth += 1
                                    elif char == '}':
                                        depth -= 1
                                        if depth == 0:
                                            obj_end = i
                                            break

                                if obj_end == -1:
                                    # No complete object yet, wait for more bytes
                                    break

                                # Parse and yield this object immediately
                                try:
                                    json_str = buffer[:obj_end + 1]
                                    chunk_json = json.loads(json_str)
                                    object_count += 1

                                    # Parse the streaming chunk
                                    streaming_chunk = self._parse_streaming_chunk(chunk_json)
                                    if streaming_chunk:
                                        if streaming_chunk.message.content and run_manager:
                                            await run_manager.on_llm_new_token(streaming_chunk.message.content)
                                        yield streaming_chunk
                                        # Small delay to force LangGraph event emission between chunks
                                        await asyncio.sleep(0.001)

                                    # Remove parsed object and continue
                                    buffer = buffer[obj_end + 1:]

                                except json.JSONDecodeError:
                                    # Incomplete or invalid object, wait for more data
                                    break

                        return

                except Exception as e:
                    logger.exception(
                        f"🚨 Error calling Gemini API stream: request_id={request_id}, "
                        f"user={self.user_id or 'unknown'}, session={self.session_id or 'unknown'}"
                    )
                    if attempt == self.max_retries - 1:
                        raise e

        logger.error(
            f"🚨 Failed to get response from Gemini API after {self.max_retries} attempts: "
            f"request_id={request_id}, user={self.user_id or 'unknown'}, session={self.session_id or 'unknown'}"
        )
        raise Exception("Failed to get response from Gemini API")

    async def _astream(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[AsyncCallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        """Stream response from Gemini API with progressive delivery."""
        from langchain_core.messages import AIMessageChunk

        async for chunk in self._astream_generator(messages, stop=stop, run_manager=run_manager, **kwargs):
            # Convert ChatGeneration to ChatGenerationChunk and yield
            if chunk.message.content or chunk.message.tool_calls:
                yield ChatGenerationChunk(
                    message=AIMessageChunk(
                        content=chunk.message.content or "",
                        tool_calls=chunk.message.tool_calls or [],
                        additional_kwargs=chunk.message.additional_kwargs
                    ),
                    generation_info=chunk.generation_info
                )
                # Simulate progressive streaming with artificial delays
                # This creates a smooth typing effect since Google buffers entire response
                await asyncio.sleep(0.05)

    def _prepare_payload(self, messages: List[BaseMessage], stop: Optional[List[str]]) -> Dict[str, Any]:
        """Prepare request payload for Gemini API."""
        contents = []
        system_instruction = None
        current_tool_responses = []
        has_system_message = False

        def flush_tool_responses():
            nonlocal current_tool_responses
            if current_tool_responses:
                contents.append({"role": "user", "parts": current_tool_responses})
                current_tool_responses = []

        def extract_text_content(content: Any) -> str:
            """Extract text from content (string or list of blocks)."""
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                text_parts = []
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        text_parts.append(block.get("text", ""))
                    elif isinstance(block, str):
                        text_parts.append(block)
                return "\n".join(text_parts)
            return str(content)

        for msg in messages:
            if not isinstance(msg, ToolMessage):
                flush_tool_responses()

            if isinstance(msg, SystemMessage):
                has_system_message = True
                text = extract_text_content(msg.content)

                if system_instruction is None:
                    system_instruction = {"parts": [{"text": text}]}
                else:
                    system_instruction["parts"][0]["text"] += f"\n\n{text}"

            elif isinstance(msg, HumanMessage):
                if isinstance(msg.content, str):
                    contents.append({"role": "user", "parts": [{"text": msg.content}]})
                elif isinstance(msg.content, list):
                    parts = []
                    for block in msg.content:
                        if isinstance(block, dict):
                            if block.get("type") == "text":
                                parts.append({"text": block.get("text", "")})
                            elif block.get("type") == "image_url":
                                # Convert OpenAI-style image_url to Gemini inlineData format
                                image_url = block.get("image_url", {}).get("url", "")
                                if image_url.startswith("data:"):
                                    try:
                                        header, base64_data = image_url.split(",", 1)
                                        mime_type = header.split(":")[1].split(";")[0]
                                        parts.append({
                                            "inlineData": {
                                                "mimeType": mime_type,
                                                "data": base64_data,
                                            }
                                        })
                                    except Exception as e:
                                        logger.warning(f"Failed to parse image_url for Gemini: {e}")
                        elif isinstance(block, str):
                            parts.append({"text": block})
                    if parts:
                        contents.append({"role": "user", "parts": parts})

            elif isinstance(msg, AIMessage):
                parts = []

                if msg.content:
                    if isinstance(msg.content, str):
                        parts.append({"text": msg.content})
                    elif isinstance(msg.content, list):
                        for block in msg.content:
                            if isinstance(block, dict) and block.get("type") == "text":
                                parts.append({"text": block.get("text", "")})
                            elif isinstance(block, str):
                                parts.append({"text": block})

                # Add tool calls with thoughtSignature support
                if msg.tool_calls:
                    tool_signatures = msg.additional_kwargs.get("tool_signatures", {})

                    for tool_call in msg.tool_calls:
                        fc_part = {
                            "functionCall": {
                                "name": tool_call["name"],
                                "args": tool_call["args"],
                            }
                        }

                        # Add thoughtSignature if present for this tool call
                        call_id = tool_call.get("id")
                        if call_id and call_id in tool_signatures:
                            fc_part["thoughtSignature"] = tool_signatures[call_id]

                        parts.append(fc_part)

                if parts:
                    contents.append({"role": "model", "parts": parts})

            elif isinstance(msg, ToolMessage):
                if not msg.name:
                    logger.warning(f"ToolMessage missing name: {msg}")

                try:
                    response_content = json.loads(msg.content)
                    if not isinstance(response_content, dict):
                        response_content = {"result": response_content}
                except Exception:
                    response_content = {"result": msg.content}

                current_tool_responses.append(
                    {
                        "functionResponse": {
                            "name": msg.name,
                            "response": response_content,
                        }
                    }
                )

        flush_tool_responses()

        payload = {
            "contents": contents,
            "generationConfig": {
                "temperature": self.temperature,
                "maxOutputTokens": self.max_tokens,
            },
        }

        if stop:
            payload["generationConfig"]["stopSequences"] = stop

        if system_instruction:
            payload["systemInstruction"] = system_instruction

        if self.thinking_level:
            payload["generationConfig"]["thinkingConfig"] = {
                "thinkingLevel": self.thinking_level,
            }

        return payload

    def _parse_streaming_chunk(self, chunk_json: Dict[str, Any]) -> Optional[ChatGeneration]:
        """Parse a single streaming chunk from Gemini API."""
        candidates = chunk_json.get("candidates", [])
        if not candidates:
            return None

        candidate = candidates[0]
        content_parts = candidate.get("content", {}).get("parts", [])

        text_content = ""
        tool_calls = []
        tool_signatures = {}

        for part in content_parts:
            if "text" in part:
                text = part["text"]
                text_content += text
            if "functionCall" in part:
                fc = part["functionCall"]
                call_id = f"call_{fc['name']}_{uuid.uuid4().hex[:8]}"
                tool_calls.append(ToolCall(name=fc["name"], args=fc["args"], id=call_id))

                if "thoughtSignature" in part:
                    tool_signatures[call_id] = part["thoughtSignature"]

        msg = AIMessage(content=text_content, tool_calls=tool_calls)

        if tool_signatures:
            msg.additional_kwargs["tool_signatures"] = tool_signatures

        generation_info = {}
        if "finishReason" in candidate:
            finish_reason = candidate.get("finishReason")
            if finish_reason == "STOP":
                generation_info["finish_reason"] = "stop"
            elif finish_reason == "MAX_TOKENS":
                generation_info["finish_reason"] = "length"
            else:
                generation_info["finish_reason"] = finish_reason

        # Extract token usage from chunk (typically comes in last chunk)
        if "usageMetadata" in chunk_json:
            generation_info["token_usage"] = chunk_json.get("usageMetadata")

        # Only yield if there's content, tool calls, or token usage
        if not (text_content or tool_calls or generation_info):
            return None

        return ChatGeneration(message=msg, generation_info=generation_info if generation_info else None)

    def _convert_tools_to_gemini(self, tools: List[Any]) -> List[Dict[str, Any]]:
        """Convert tools to Gemini format."""
        gemini_tools = []
        for tool in tools:
            openai_tool = convert_to_openai_tool(tool)
            function_def = openai_tool["function"]

            parameters = function_def.get("parameters", {})
            self._sanitize_schema(parameters)

            gemini_tool = {
                "name": function_def["name"],
                "description": function_def.get("description", ""),
                "parameters": parameters,
            }
            gemini_tools.append(gemini_tool)

        if gemini_tools:
            return [{"function_declarations": gemini_tools}]
        return []

    def _sanitize_schema(self, schema: Dict[str, Any]) -> None:
        """Recursively remove fields that Gemini doesn't support."""
        if not isinstance(schema, dict):
            return

        for field in ["title", "default", "additionalProperties", "$schema"]:
            if field in schema:
                del schema[field]

        for key in ["anyOf", "oneOf"]:
            if key in schema:
                options = schema[key]
                selected = None
                for opt in options:
                    if isinstance(opt, dict) and opt.get("type") != "null":
                        selected = opt
                        break

                if not selected and options:
                    selected = options[0]

                if selected and isinstance(selected, dict):
                    schema.update(selected.copy())

                del schema[key]
                self._sanitize_schema(schema)
                return

        if "properties" in schema:
            for prop in schema["properties"].values():
                self._sanitize_schema(prop)

        if "items" in schema:
            self._sanitize_schema(schema["items"])


def create_google_llm(
    google_model: str,
    temperature: float,
    timeout: int | None,
    max_tokens: int | None,
    use_non_tracking_gpt_key: bool = True
) -> GeminiProvider:
    """
    Create a Gemini API provider instance via EnterpriseGPT endpoint.

    Args:
        google_model: Model name (e.g., "gemini-3.1-pro-preview")
        temperature: Temperature setting
        timeout: Request timeout (not used by direct API)
        max_tokens: Maximum tokens for response
        use_non_tracking_gpt_key: Whether to use non tracking gpt key (for Evalshub)

    Returns:
        GeminiProvider instance configured for the model
    """
    # Extract just the model name from the full identifier (e.g., "google/gemini-3.1-pro-preview" -> "gemini-3.1-pro-preview")
    if "/" in google_model:
        model_name = google_model.split("/", 1)[1]
    else:
        model_name = google_model

    # Use EnterpriseGPT API key (same as other providers)
    api_key = (
        app_config.enterprisegpt_private_api_key_non_tracking if use_non_tracking_gpt_key else app_config.enterprisegpt_private_api_key
    )
    api_endpoint = (
        app_config.enterprisegpt_private_endpoint
    ) + "/google"

    logger.info("Creating Google Gemini LLM with model: %s with non_tracking_flag: %s", model_name, use_non_tracking_gpt_key)

    return GeminiProvider(
        model_name=model_name,
        api_key=api_key,
        api_endpoint=api_endpoint,
        temperature=temperature,
        max_tokens=max_tokens or 2048,
    )


class GoogleProvider:
    """Handler for Google Gemini models."""

    @staticmethod
    def create_llm(
        google_model: str,
        temperature: float,
        timeout: int | None,
        max_tokens: int | None,
        use_non_tracking_gpt_key: bool = True
    ) -> GeminiProvider:
        """Create Gemini LLM instance."""
        logger.info("Creating Google Gemini LLM with model: %s", google_model)
        return create_google_llm(google_model, temperature, timeout, max_tokens, use_non_tracking_gpt_key)

    @staticmethod
    def should_transform_images(model_name: str) -> bool:
        """Check if a model needs image transformation."""
        if not model_name:
            return False
        model_lower = str(model_name).lower()
        google_patterns = ["google/", "gemini"]
        return any(pattern in model_lower for pattern in google_patterns)

    @staticmethod
    def prepare_messages(messages: list[Any]) -> list[Any]:
        """
        Prepare messages for Google models.

        Previously had aggressive 40k character truncation, but that was causing context loss.
        Google Gemini has 900k input tokens (1M total), so character-based truncation was wrong.
        Now simply returns messages as-is, letting token limits handle sizing.

        Args:
            messages: List of LangChain messages

        Returns:
            Messages without truncation (handled by token limits instead)
        """
        return messages

    @staticmethod
    def prepare_tools_for_model(tools: list[Any]) -> list[Any]:
        """Prepare tools for Google Gemini model."""
        return tools

    @staticmethod
    def _map_gemini_usage(usage: dict) -> dict | None:
        """Map Gemini native usage keys (promptTokenCount, etc.) to the standard format."""
        if not usage or "promptTokenCount" not in usage:
            return None
        return {
            "input_tokens": usage.get("promptTokenCount", 0),
            "output_tokens": usage.get("candidatesTokenCount", 0),
            "total_tokens": usage.get("totalTokenCount", 0),
        }

    @staticmethod
    def extract_token_usage(response: Any) -> dict | None:
        """
        Extract token usage from Google Gemini response.

        Handles multiple response formats:
        - ChatResult with generations[0].generation_info['token_usage']
        - AIMessage with response_metadata
        - Modern LangChain usage_metadata

        Gemini API returns usageMetadata with fields:
        - promptTokenCount: Input tokens (user + system + tools)
        - candidatesTokenCount: Output tokens
        - totalTokenCount: Total tokens
        """
        try:
            # Try modern LangChain usage_metadata first. See read_usage_field for why
            # direct attribute access doesn't work in recent LangChain versions.
            if hasattr(response, "usage_metadata") and response.usage_metadata:
                usage = response.usage_metadata
                result = {
                    "input_tokens": read_usage_field(usage, "input_tokens"),
                    "output_tokens": read_usage_field(usage, "output_tokens"),
                    "total_tokens": read_usage_field(usage, "total_tokens"),
                }
                logger.debug(f"✅ Extracted token usage from usage_metadata: {result}")
                return result

            # Try ChatResult with generation_info (GeminiProvider streaming response)
            if hasattr(response, "generations") and response.generations:
                gen_info = response.generations[0].generation_info
                if gen_info and "token_usage" in gen_info:
                    result = GoogleProvider._map_gemini_usage(gen_info["token_usage"])
                    if result:
                        logger.debug(f"✅ Extracted token usage from generation_info: {result}")
                        return result

            # Try AIMessage with response_metadata
            if hasattr(response, "response_metadata") and response.response_metadata:
                metadata = response.response_metadata
                usage = metadata.get("token_usage") or metadata.get("usage")
                result = GoogleProvider._map_gemini_usage(usage) if usage else None
                if result:
                    logger.debug(f"✅ Extracted token usage from response_metadata: {result}")
                    return result

            logger.debug("❌ No token usage found in response")
            return None
        except Exception as e:
            logger.warning(f"Failed to extract token usage: {e}")
            return None

    @staticmethod
    def count_tokens(
        messages: list[Any],
        model_name: str,
        tools: list[Any] | None = None,
        system_prompt: str | None = None,
    ) -> int:
        """
        Count tokens for Google Gemini models.

        Uses fallback token counting since direct counting requires Google GenAI SDK.

        Args:
            messages: List of LangChain messages
            model_name: Gemini model identifier
            tools: Optional list of tools
            system_prompt: Optional system prompt

        Returns:
            Total token count
        """
        from app.utils.token_counter import TokenCounter

        return TokenCounter._count_gemini_tokens(
            messages, model_name, tools, system_prompt
        )


def is_google_model(model_name: str | None) -> bool:
    """Check if a model is a Google/Gemini model."""
    if not model_name:
        return False
    model_lower = str(model_name).lower()
    google_patterns = ["google/", "gemini"]
    return any(pattern in model_lower for pattern in google_patterns)
