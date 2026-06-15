from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from evalshub.errors import NotFoundError

from app.services.evalshub_service import (
    BrickTargetRunner,
    EvalsHubService,
    extract_agent_text_output,
    fetch_run_and_results_with_polling,
    infer_trace_pass_fail,
    resolve_agent_name,
    summarize_trace_outcomes,
)
from app.tools.eval_tools import (
    generate_eval_scorecard,
    get_dataset_id,
    run_brick_evaluation,
)

MIN_RETRY_CALLS = 2


class TestResolveAgentName:
    def test_resolve_agent_name_exact_match(self):
        with patch("app.services.evalshub_service.agent_service") as mock_agent_service:
            mock_agent_service.exists.side_effect = lambda name: name == "insights_generation"
            mock_agent_service.get_agent_name_by_app_name.return_value = None

            assert resolve_agent_name("insights_generation") == "insights_generation"

    def test_resolve_agent_name_display_name(self):
        with patch("app.services.evalshub_service.agent_service") as mock_agent_service:
            mock_agent_service.exists.side_effect = lambda name: name == "insights_generation"
            mock_agent_service.get_agent_name_by_app_name.return_value = "insights_generation"

            assert resolve_agent_name("Insights Lab") == "insights_generation"

    def test_resolve_agent_name_unknown(self):
        with patch("app.services.evalshub_service.agent_service") as mock_agent_service:
            mock_agent_service.exists.return_value = False
            mock_agent_service.get_agent_name_by_app_name.return_value = None

            with pytest.raises(ValueError, match="Unknown brick"):
                resolve_agent_name("unknown-brick")


class TestTraceSummaries:
    def test_infer_trace_pass_fail_with_selected_values(self):
        trace = SimpleNamespace(
            evaluations=[SimpleNamespace(selectedValues=["pass"], numericScore=None)]
        )
        assert infer_trace_pass_fail(trace) is True

    def test_infer_trace_pass_fail_with_numeric_score(self):
        trace = SimpleNamespace(
            evaluations=[SimpleNamespace(selectedValues=[], numericScore=0.2)]
        )
        assert infer_trace_pass_fail(trace) is False

    def test_summarize_trace_outcomes(self):
        traces = [
            SimpleNamespace(id="t1", evaluations=[SimpleNamespace(selectedValues=["pass"], numericScore=1.0)]),
            SimpleNamespace(id="t2", evaluations=[SimpleNamespace(selectedValues=["fail"], numericScore=0.0)]),
            SimpleNamespace(id="t3", evaluations=[]),
        ]

        passed, failed, unevaluated, failed_ids = summarize_trace_outcomes(traces)

        assert passed == 1
        assert failed == 1
        assert unevaluated == 1
        assert failed_ids == ["t2"]


class TestOutputExtraction:
    def test_extract_agent_text_output_from_messages(self):
        result = {"messages": [SimpleNamespace(content="Hello")]}  # mimic final message shape
        assert extract_agent_text_output(result) == "Hello"


class TestEvalTools:
    @pytest.mark.asyncio
    async def test_get_dataset_id_tool(self):
        with patch("app.tools.eval_tools.EvalsHubService.get_dataset_id_by_name", return_value="ds_123"):
            output = await get_dataset_id.ainvoke({"dataset_name": "Golden"})
            assert output == "ds_123"

    @pytest.mark.asyncio
    async def test_run_brick_evaluation_tool(self):
        expected_total_cases = 10
        mock_result = SimpleNamespace(
            run_id="run_123",
            total_cases=expected_total_cases,
            uploaded=10,
            failed=1,
            error_count=0,
        )

        with patch(
            "app.tools.eval_tools.EvalsHubService.run_brick_evaluation",
            new=AsyncMock(return_value=mock_result),
        ) as mock_run_eval:
            output = await run_brick_evaluation.ainvoke(
                {
                    "dataset_id": "ds_123",
                    "brick_name": "insights_generation",
                    "run_name": "Test Run",
                }
            )

        mock_run_eval.assert_awaited_once()
        assert mock_run_eval.await_args.kwargs["evaluator"] == "omniagent_default"
        assert output["run_id"] == "run_123"
        assert output["total_cases"] == expected_total_cases
        assert output["status"].startswith("Evaluation Complete")

    @pytest.mark.asyncio
    async def test_run_brick_evaluation_tool_passes_custom_evaluator(self):
        mock_result = SimpleNamespace(
            run_id="run_456",
            total_cases=1,
            uploaded=1,
            failed=0,
            error_count=0,
        )

        with patch(
            "app.tools.eval_tools.EvalsHubService.run_brick_evaluation",
            new=AsyncMock(return_value=mock_result),
        ) as mock_run_eval:
            await run_brick_evaluation.ainvoke(
                {
                    "dataset_id": "ds_123",
                    "brick_name": "insights_generation",
                    "run_name": "Test Run",
                    "evaluator": "custom_eval",
                }
            )

        mock_run_eval.assert_awaited_once()
        assert mock_run_eval.await_args.kwargs["evaluator"] == "custom_eval"

    @pytest.mark.asyncio
    async def test_generate_eval_scorecard_tool(self):
        with patch(
            "app.tools.eval_tools.EvalsHubService.generate_scorecard",
            return_value="### Evaluation Scorecard\n- **Total Cases:** 1",
        ):
            output = await generate_eval_scorecard.ainvoke(
                {"dataset_id": "ds_123", "run_id": "run_123"}
            )

        assert "Evaluation Scorecard" in output


class TestEvalsHubService:
    def test_get_dataset_id_by_name_not_found(self):
        client = Mock()
        client.get_dataset_by_name.side_effect = NotFoundError("missing")

        with (
            patch.object(EvalsHubService, "get_client", return_value=client),
            pytest.raises(ValueError, match="No dataset found"),
        ):
            EvalsHubService.get_dataset_id_by_name("Missing Dataset")

    @pytest.mark.asyncio
    async def test_run_brick_evaluation_returns_summary(self):
        expected_total_cases = 2
        fake_runner = SimpleNamespace(
            run_case=AsyncMock(return_value="prediction"),
            close=AsyncMock(),
        )
        fake_results = SimpleNamespace(
            wait=AsyncMock(),
            get_summary=Mock(
                return_value=SimpleNamespace(
                    run_id="run_abc",
                    total_cases=expected_total_cases,
                    uploaded=2,
                    failed=0,
                    error_count=0,
                )
            ),
        )
        fake_evaluator = SimpleNamespace(id="42", slug="omniagent_default", name="OmniAgent Default")
        fake_client = Mock()
        fake_client.list_cases = AsyncMock(return_value=[])
        fake_client.list_evaluators = AsyncMock(return_value=[fake_evaluator])

        with (
            patch("app.services.evalshub_service.BrickTargetRunner.create", new=AsyncMock(return_value=fake_runner)),
            patch("evalshub.evaluate.aevaluate.aevaluate", new=AsyncMock(return_value=fake_results)),
            patch("evalshub.helpers.feedback_builders.create_feedback_builder", new=AsyncMock(return_value=AsyncMock())),
            patch.object(EvalsHubService, "get_async_client", return_value=fake_client),
        ):
            result = await EvalsHubService.run_brick_evaluation(
                dataset_id="ds_1",
                brick_name="insights_generation",
                run_name="test",
            )

        assert result.run_id == "run_abc"
        assert result.total_cases == expected_total_cases
        fake_runner.close.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_run_brick_evaluation_detaches_otel_context_before_aevaluate(self):
        """aevaluate must be called with no active OTel span so that asyncio tasks
        spawned inside it capture an empty context. Without the detachment, httpx
        auto-instrumentation injects traceparent into every call_tile_chat HTTP
        request, causing all evaluation cases to share the parent trace ID instead
        of each producing its own independent trace."""
        from opentelemetry import trace as otel_trace
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import SimpleSpanProcessor
        from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(InMemorySpanExporter()))
        tracer = provider.get_tracer(__name__)

        span_seen_inside_aevaluate = []

        fake_runner = SimpleNamespace(run_case=AsyncMock(return_value="out"), close=AsyncMock())
        fake_results = SimpleNamespace(
            wait=AsyncMock(),
            get_summary=Mock(
                return_value=SimpleNamespace(run_id="r1", total_cases=1, uploaded=1, failed=0, error_count=0)
            ),
        )
        fake_client = Mock()
        fake_client.list_cases = AsyncMock(return_value=[])
        fake_client.list_evaluators = AsyncMock(
            return_value=[SimpleNamespace(id="1", slug="omniagent_default", name="OmniAgent Default")]
        )

        async def capturing_aevaluate(**kwargs):
            span_seen_inside_aevaluate.append(otel_trace.get_current_span())
            return fake_results

        with (
            patch("app.services.evalshub_service.BrickTargetRunner.create", new=AsyncMock(return_value=fake_runner)),
            patch("evalshub.evaluate.aevaluate.aevaluate", new=AsyncMock(side_effect=capturing_aevaluate)),
            patch("evalshub.helpers.feedback_builders.create_feedback_builder", new=AsyncMock(return_value=AsyncMock())),
            patch.object(EvalsHubService, "get_async_client", return_value=fake_client),
        ):
            # Simulate a parent OTel span being active (as it would be during _execute_single_tool)
            with tracer.start_as_current_span("run_brick_evaluation"):
                assert otel_trace.get_current_span().is_recording(), "precondition: parent span should be active"
                await EvalsHubService.run_brick_evaluation(
                    dataset_id="ds_1", brick_name="insights_generation", run_name="test"
                )

        assert len(span_seen_inside_aevaluate) == 1, "aevaluate should have been called once"
        assert not span_seen_inside_aevaluate[0].is_recording(), (
            "OTel context should be detached when aevaluate is called — "
            "otherwise all cases inherit the parent trace ID via httpx auto-instrumentation"
        )

    @pytest.mark.asyncio
    async def test_target_brick_creates_recording_span_for_httpx_propagation(self):
        """target_brick must have a recording span active when call_tile_chat fires its
        HTTP request so httpx auto-instrumentation can inject traceparent.

        In production target_brick runs inside the SDK's evalshub.target span, so the
        span created here is a child (not a root). This test simulates the case where no
        parent is active (no SDK wrapper) to verify a recording span is created either way.
        The sub-agent's spans become children of evalshub.evaluation (same trace_id) so
        EvalHub can display the full conversation history."""
        from opentelemetry import trace as otel_trace
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import SimpleSpanProcessor
        from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

        exporter = InMemorySpanExporter()
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(exporter))
        # Install as the global provider so otel_trace.get_tracer() inside
        # target_brick picks up a real SDK tracer (matching production behaviour
        # where OTELInstrumentor installs the global provider on startup).
        otel_trace.set_tracer_provider(provider)

        # Capture span state while it's still alive (inside the with block in target_brick)
        span_state_during_run_case = []

        def capture_span(_):
            span = otel_trace.get_current_span()
            ctx = span.get_span_context()
            span_state_during_run_case.append({
                "is_recording": span.is_recording(),
                "trace_id": ctx.trace_id,
                "is_valid": ctx.is_valid,
                "parent": getattr(span, "parent", None),
            })
            return "out"

        fake_runner = SimpleNamespace(
            run_case=AsyncMock(side_effect=capture_span),
            close=AsyncMock(),
        )
        fake_case = SimpleNamespace(id="case-42", userInput="hello")
        fake_results = SimpleNamespace(
            wait=AsyncMock(),
            get_summary=Mock(
                return_value=SimpleNamespace(run_id="r1", total_cases=1, uploaded=1, failed=0, error_count=0)
            ),
        )
        fake_client = Mock()
        fake_client.list_cases = AsyncMock(return_value=[fake_case])
        fake_client.list_evaluators = AsyncMock(
            return_value=[SimpleNamespace(id="1", slug="omniagent_default", name="OmniAgent Default")]
        )

        # Patch aevaluate to actually call the target so we can inspect the span state
        async def fake_aevaluate(**kwargs):
            target = kwargs["target"]
            for case in kwargs.get("cases", []):
                await target(case)
            return fake_results

        with (
            patch("app.services.evalshub_service.BrickTargetRunner.create", new=AsyncMock(return_value=fake_runner)),
            patch("evalshub.evaluate.aevaluate.aevaluate", new=AsyncMock(side_effect=fake_aevaluate)),
            patch("evalshub.helpers.feedback_builders.create_feedback_builder", new=AsyncMock(return_value=AsyncMock())),
            patch.object(EvalsHubService, "get_async_client", return_value=fake_client),
        ):
            await EvalsHubService.run_brick_evaluation(
                dataset_id="ds_1", brick_name="insights_generation", run_name="test"
            )

        assert len(span_state_during_run_case) == 1, "run_case should have been called once"
        state = span_state_during_run_case[0]
        assert state["is_recording"], (
            "A recording span must be active during run_case so httpx auto-instrumentation "
            "can inject traceparent into the call_tile_chat HTTP request"
        )
        assert state["is_valid"], "Span context must be valid (non-zero trace_id)"
        # Must be a root span — no valid parent means each case gets its own new trace ID
        parent = state["parent"]
        assert parent is None or not parent.is_valid, (
            "The case span must be a root span so each case gets its own trace ID"
        )

    @pytest.mark.asyncio
    async def test_resolve_evaluator_matches_slug_name_or_id(self):
        evaluator = SimpleNamespace(id=123, slug="omniagent_default", name="OmniAgent Default")
        client = Mock()
        client.list_evaluators = AsyncMock(return_value=[evaluator])

        by_slug = await EvalsHubService._resolve_evaluator(client=client, evaluator="omniagent_default")
        by_name = await EvalsHubService._resolve_evaluator(client=client, evaluator="OmniAgent Default")
        by_id = await EvalsHubService._resolve_evaluator(client=client, evaluator="123")

        assert by_slug is evaluator
        assert by_name is evaluator
        assert by_id is evaluator

    @pytest.mark.asyncio
    async def test_resolve_evaluator_rejects_overall(self):
        client = Mock()
        client.list_evaluators = AsyncMock(return_value=[SimpleNamespace(id=1, slug="overall", name="Overall")])

        with pytest.raises(ValueError, match="system aggregator"):
            await EvalsHubService._resolve_evaluator(client=client, evaluator="overall")

    def test_generate_scorecard_uses_trace_feedback(self):
        client = Mock()
        client.get_run.return_value = SimpleNamespace(
            resultSummary=SimpleNamespace(totalExamples=3, passRate=0.66)
        )
        client.get_run_results.return_value = [
            SimpleNamespace(id="t1", evaluations=[SimpleNamespace(selectedValues=["pass"], numericScore=1.0)]),
            SimpleNamespace(id="t2", evaluations=[SimpleNamespace(selectedValues=["fail"], numericScore=0.0)]),
            SimpleNamespace(id="t3", evaluations=[]),
        ]

        with patch.object(EvalsHubService, "get_client", return_value=client):
            scorecard = EvalsHubService.generate_scorecard("ds_1", "run_1")

        assert "**Total Cases:** 3" in scorecard
        assert "**Passed:** 1" in scorecard
        assert "**Failed:** 1" in scorecard
        assert "**Unevaluated:** 1" in scorecard
        assert "#### What Went Well" in scorecard
        assert "#### Needs Improvement" in scorecard
        assert "#### Passed Case Samples" in scorecard
        assert "#### Failed Case Samples" in scorecard

    def test_fetch_run_and_results_with_polling_retries_until_data_available(self):
        client = Mock()
        client.get_run.return_value = SimpleNamespace(
            status="running",
            resultSummary=SimpleNamespace(totalExamples=1, uploadedExamples=0),
        )
        client.get_run_results.side_effect = [
            [],
            [SimpleNamespace(id="t1", evaluations=[SimpleNamespace(selectedValues=["pass"], numericScore=1.0)])],
        ]

        with patch("app.services.evalshub_service.time.sleep", return_value=None):
            run, traces, readiness_note = fetch_run_and_results_with_polling(
                client=client,
                dataset_id="ds_1",
                run_id="run_1",
                timeout_seconds=0.5,
                poll_interval_seconds=0.01,
            )

        assert run is not None
        assert len(traces) == 1
        assert readiness_note is None
        assert client.get_run_results.call_count >= MIN_RETRY_CALLS

    def test_fetch_run_and_results_with_polling_returns_readiness_note_after_timeout(self):
        client = Mock()
        client.get_run.return_value = SimpleNamespace(
            status="running",
            resultSummary=SimpleNamespace(totalExamples=10, uploadedExamples=0),
        )
        client.get_run_results.return_value = []

        with patch("app.services.evalshub_service.time.sleep", return_value=None):
            _, traces, readiness_note = fetch_run_and_results_with_polling(
                client=client,
                dataset_id="ds_1",
                run_id="run_2",
                timeout_seconds=0.01,
                poll_interval_seconds=0.0,
            )

        assert traces == []
        assert readiness_note is not None
        assert "still syncing" in readiness_note.lower()


class TestBrickTargetRunner:
    @pytest.mark.asyncio
    async def test_run_case_calls_coroutine_directly_with_runnable_config(self):
        """run_case must call call_tile_chat.coroutine() directly (not .ainvoke()).

        .ainvoke() runs through LangChain's callback/config machinery which detaches
        the current OTel context, preventing HTTPXClientInstrumentor from propagating
        traceparent into the sub-agent HTTP request. Calling .coroutine() directly
        preserves the OTel span context so the sub-agent's spans appear as children
        of the evalshub.case_evaluation span in EvalHub.

        The runnable_config must be included in the call kwargs as 'config' (which
        _build_tile_chat_payload already sets) so that auth_session_id is available.
        """
        runnable_config = {"configurable": {"auth_session_id": "test-session-abc"}}
        tile_config = {
            "app_name": "Insights Lab",
            "model_config": {"effective_llm_provider": "anthropic", "effective_model": "claude-3"},
            "mcp_config": {},
            "temperature_config": {"effective_temperature": 0.0},
            "extended_thinking_config": {},
        }
        runner = BrickTargetRunner(
            agent_name="insights_generation",
            runnable_config=runnable_config,
            tile_config=tile_config,
        )

        mock_coroutine = AsyncMock(return_value='{"success": true, "message": "Done"}')

        with patch("app.tools.tile_tools.call_tile_chat") as mock_tool:
            mock_tool.coroutine = mock_coroutine
            await runner.run_case("What is the trend?")

        mock_coroutine.assert_awaited_once()
        call_kwargs = mock_coroutine.call_args.kwargs
        assert call_kwargs.get("config") == runnable_config, (
            "config=self._runnable_config must be included in the coroutine call kwargs "
            "so auth_session_id is available for the sub-agent HTTP request"
        )
        assert call_kwargs.get("agent_type") == "insights_generation"
        assert call_kwargs.get("user_input") == "What is the trend?"
