"""Assistant loop for tool planning, deterministic execution, and guarded replies."""

import json
import os
import logging
import time
from pathlib import Path
from typing import Any, Optional, TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from agent import fallbacks
from agent.aliases import AliasIndex, Resolution, load_aliases
from agent.context import CURRENT_MAX_CHARS, slim, trim_history
from agent.guardrails import NumericGuardrailError, verify_numeric_claims
from agent.llm import (
    LLMClient,
    LLMProviderError,
    LLMResponseError,
    LLMToolCall,
    create_llm_client,
)
from agent.memory import MemoryStore, SessionMemory, SessionState
from agent.planner import Planner
from agent.tools.compare_plans import compare_plans
from agent.tools.installment_calc import installment_calc
from agent.tools.make_chart import ChartType, make_chart
from agent.tools.roi_estimator import roi_estimator
from agent.tools.save_search import save_search
from agent.tools.search_listings import search_listings
from agent.tools.stats import developer_stats, market_stats
from data.schemas import (
    ChatRequest,
    ChatResponse,
    Listing,
    PlanComparison,
    PlanComparisonInput,
    PlanComparisonOption,
    PlanResult,
    RetrievedItem,
    SavedSearch,
)
from rag.retriever import HybridRetriever

logger = logging.getLogger(__name__)
SYSTEM_PROMPT_PATH = Path(__file__).parent / "prompts" / "system.md"
_LLM_UNAVAILABLE = (LLMProviderError, LLMResponseError)
_MAX_DEGRADED_LISTINGS = 5
_MAX_PLAN_STEPS = 3


class _ToolArguments(BaseModel):
    """Base class that rejects unexpected model-generated tool parameters."""

    model_config = ConfigDict(extra="forbid")


class _SearchArguments(_ToolArguments):
    query: str
    filters: dict[str, Any] = Field(default_factory=dict)


class _InstallmentArguments(_ToolArguments):
    price: float
    down_payment_pct: float
    years: float
    annual_rate_pct: Optional[float] = None


class _ROIArguments(_ToolArguments):
    purchase_price: float
    monthly_rent: float
    annual_appreciation_pct: float
    horizon_years: int


class _CompareOptionArguments(_ToolArguments):
    listing_id: str
    label: Optional[str] = None


class _CompareArguments(_ToolArguments):
    options: list[_CompareOptionArguments] = Field(min_length=2, max_length=4)


class _SaveSearchArguments(_ToolArguments):
    filters: dict[str, Any]


class _MarketStatsArguments(_ToolArguments):
    city: Optional[str] = None
    area: Optional[str] = None
    property_type: Optional[str] = None


class _DeveloperStatsArguments(_ToolArguments):
    developer: Optional[str] = None
    metric: str = "listing_count"
    top_n: int = Field(default=10, ge=1, le=32)


class _MakeChartArguments(_ToolArguments):
    chart_type: ChartType
    x: str
    y: Optional[str] = None
    city: Optional[str] = None
    area: Optional[str] = None
    property_type: Optional[str] = None
    title: Optional[str] = None


_ArgumentsT = TypeVar("_ArgumentsT", bound=_ToolArguments)


class ToolExecutionError(ValueError):
    """Raised when a planned tool call is invalid or cannot be fulfilled."""


class AgentExecutionError(RuntimeError):
    """Raised when the model or agent cannot safely complete a turn."""


class _PlaceNotes:
    """Names the user gave that are not in the data, and close spellings to suggest."""

    def __init__(self) -> None:
        self.unrecognized: list[str] = []
        self.did_you_mean: dict[str, list[str]] = {}


class Agent:
    """Run one user turn against the configured LLM and deterministic tools."""

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        memory: Optional[MemoryStore] = None,
        retriever: Optional[HybridRetriever] = None,
        aliases: Optional[AliasIndex] = None,
    ) -> None:
        self._llm_client = llm_client if llm_client is not None else create_llm_client()
        self._memory = memory if memory is not None else SessionMemory()
        self._retriever = retriever if retriever is not None else HybridRetriever()
        self._aliases = aliases if aliases is not None else load_aliases()
        self._planner = Planner(self._llm_client)
        self._system_prompt = SYSTEM_PROMPT_PATH.read_text(encoding="utf-8")

    def chat(self, request: ChatRequest) -> ChatResponse:
        """Plan and execute tools iteratively, synthesize only from outputs, then verify."""
        if not request.message.strip():
            raise ValueError("message must not be empty")
        started = time.perf_counter()
        state = self._memory.get_state(request.session_id)
        resolution = self._aliases.resolve(request.message)

        plan_s = 0.0
        tools_s = 0.0
        notes = _PlaceNotes()
        all_calls: list[LLMToolCall] = []
        tool_outputs: list[Any] = []
        seen_signatures: set[str] = set()
        user_logged = False

        for step in range(_MAX_PLAN_STEPS):
            plan_start = time.perf_counter()
            try:
                calls = self._planner.plan(
                    request.message,
                    request.language,
                    state,
                    entities=resolution.by_kind or None,
                    intermediate_outputs=[self._json_value(o) for o in tool_outputs]
                    if tool_outputs
                    else None,
                )
            except _LLM_UNAVAILABLE:
                if not tool_outputs:
                    logger.warning("Planner model unavailable; answering from retrieval only")
                    return self._degraded_reply(request, resolution, started)
                break
            plan_s += time.perf_counter() - plan_start

            if not user_logged:
                self._memory.add_message(request.session_id, "user", request.message)
                user_logged = True

            if not calls:
                break

            fresh_calls: list[LLMToolCall] = []
            for call in calls:
                sig = f"{call.name}:{json.dumps(call.arguments, sort_keys=True, ensure_ascii=False)}"
                if sig not in seen_signatures:
                    seen_signatures.add(sig)
                    fresh_calls.append(call)

            if not fresh_calls:
                break

            t_start = time.perf_counter()
            for call in fresh_calls:
                try:
                    output = self._execute(call, request, state, resolution, notes)
                except ToolExecutionError as exc:
                    logger.warning(
                        "Skipping invalid tool call %s: %s", call.name, exc
                    )
                    continue
                all_calls.append(call)
                tool_outputs.append(output)
                serialized = self._json_value(output)
                self._memory.add_message(
                    request.session_id,
                    "tool",
                    json.dumps(serialized, ensure_ascii=False, sort_keys=True),
                    tool_name=call.name,
                )
            tools_s += time.perf_counter() - t_start

            # Single-step queries finish after one round unless multi-step chaining is needed
            if step == 0 and not any(
                c.name == "search_listings" for c in fresh_calls
            ):
                break
            if step == 0 and not any(
                word in request.message.lower()
                for word in ("compare", "installment", "plan", "chart", "plot", "قارن", "تقسيط", "رسم")
            ):
                break

        summary = self._retrieval_summary(all_calls, tool_outputs, resolution, notes)
        previous_outputs = self._previous_tool_outputs(state)
        verified_outputs = previous_outputs + tool_outputs + [summary]
        answer_start = time.perf_counter()
        try:
            reply = self._synthesize(request, verified_outputs)
            if not reply:
                reply = self._fallback_text(request, summary)
            verification = verify_numeric_claims(reply, verified_outputs)
            if not verification.verified:
                logger.warning(
                    "Regenerating reply with unsupported numeric claims",
                    extra={"unsupported_count": len(verification.unsupported_numbers)},
                )
                reply = self._regenerate(
                    request, verified_outputs, reply, verification.unsupported_numbers
                )
                verification = verify_numeric_claims(reply, verified_outputs)
        except _LLM_UNAVAILABLE:
            logger.warning("Answer model unavailable; answering from retrieval only")
            return self._degraded_reply(
                request,
                resolution,
                started,
                calls=all_calls,
                tool_outputs=tool_outputs,
                user_message_logged=user_logged,
            )
        if not verification.verified:
            raise NumericGuardrailError(verification.unsupported_numbers)

        self._memory.add_message(request.session_id, "assistant", reply)
        listings, plans, charts, sources = self._collect_results(tool_outputs)
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        if os.getenv("AQARAK_DEBUG") == "1":
            print(
                f"[timing] plan={plan_s:.1f}s tools={tools_s:.1f}s "
                f"answer={time.perf_counter() - answer_start:.1f}s total={latency_ms / 1000:.1f}s",
                flush=True,
            )
        logger.info(
            "Completed assistant turn",
            extra={
                "session_id": request.session_id,
                "tool_call_count": len(all_calls),
                "listing_count": len(listings),
                "latency_ms": latency_ms,
            },
        )
        return ChatResponse(
            reply=reply,
            tool_calls_used=[call.name for call in all_calls],
            sources=sources,
            listings=listings,
            plans=plans,
            charts=charts,
            cached=False,
            latency_ms=latency_ms,
        )

    def _fallback_text(self, request: ChatRequest, summary: dict[str, Any]) -> str:
        """Fixed reply for an empty model answer: 'nothing found' or a rephrase request."""
        info = summary["retrieval_summary"]
        if info["status"] == "no_results":
            return fallbacks.no_results_message(
                request.language, info["understood_as"], info["did_you_mean"]
            )
        return fallbacks.empty_reply_message(request.language)

    def _degraded_reply(
        self,
        request: ChatRequest,
        resolution: Resolution,
        started: float,
        calls: Optional[list[LLMToolCall]] = None,
        tool_outputs: Optional[list[Any]] = None,
        user_message_logged: bool = False,
    ) -> ChatResponse:
        """No language model is reachable: show retrieval results with a fixed message."""
        if tool_outputs is None:
            calls, tool_outputs = [], []
            filters: dict[str, Any] = {}
            if resolution.by_kind.get("neighborhood"):
                filters["areas"] = resolution.by_kind["neighborhood"]
            for kind, key in (
                ("city", "city"),
                ("developer", "developer"),
                ("property_type", "property_type"),
            ):
                values = resolution.by_kind.get(kind)
                if values:
                    filters[key] = values[0]
            query = self._aliases.augment_query(request.message, resolution)
            try:
                tool_outputs = [search_listings(query, filters, self._retriever)]
                calls = [
                    LLMToolCall(
                        name="search_listings",
                        arguments={"query": query, "filters": filters},
                    )
                ]
            except Exception:  # noqa: BLE001
                logger.exception("Retrieval failed while the model was unavailable")
        listings, plans, charts, sources = self._collect_results(tool_outputs)
        reply = fallbacks.llm_unavailable_message(
            request.language, bool(listings or sources)
        )
        if not user_message_logged:
            self._memory.add_message(request.session_id, "user", request.message)
        self._memory.add_message(request.session_id, "assistant", reply)
        return ChatResponse(
            reply=reply,
            tool_calls_used=[call.name for call in calls],
            sources=sources,
            listings=listings[:_MAX_DEGRADED_LISTINGS],
            plans=plans,
            charts=charts,
            cached=False,
            latency_ms=round((time.perf_counter() - started) * 1000, 2),
        )

    def _retrieval_summary(
        self,
        calls: list[LLMToolCall],
        outputs: list[Any],
        resolution: Resolution,
        notes: "_PlaceNotes",
    ) -> dict[str, Any]:
        """Describe what retrieval did, so the reply can state 'nothing found' truthfully."""
        searched = [
            output
            for call, output in zip(calls, outputs)
            if call.name == "search_listings" and isinstance(output, (list, tuple))
        ]
        total = sum(len(output) for output in searched)
        with_listing = sum(
            1
            for output in searched
            for item in output
            if getattr(item, "listing", None) is not None
        )
        status = "no_search" if not searched else ("ok" if total else "no_results")
        return {
            "retrieval_summary": {
                "status": status,
                "search_performed": bool(searched),
                "results_found": total,
                "listing_results": with_listing,
                "understood_as": resolution.by_kind,
                "unrecognized_places": list(notes.unrecognized),
                "did_you_mean": dict(notes.did_you_mean),
            }
        }

    def _canonical_value(self, value: Optional[str]) -> Optional[str]:
        if not value or not value.strip():
            return value
        canonical, _ = self._aliases.canonicalize(value)
        return canonical or value

    def _canonical_filters(
        self, filters: dict[str, Any], notes: "_PlaceNotes"
    ) -> dict[str, Any]:
        """Rewrite filter areas, cities, developers, and property types to canonical spellings."""
        updated = dict(filters)

        areas = updated.get("areas")
        if isinstance(areas, list) and areas:
            fixed: list[str] = []
            for area in areas:
                canonical, suggestions = self._aliases.canonicalize(str(area))
                if canonical is None:
                    fixed.append(str(area))
                    notes.unrecognized.append(str(area))
                    if suggestions:
                        notes.did_you_mean[str(area)] = suggestions
                elif canonical not in fixed:
                    fixed.append(canonical)
            updated["areas"] = fixed

        for field in ("city", "developer", "property_type"):
            raw = updated.get(field)
            if isinstance(raw, str) and raw.strip():
                canonical, suggestions = self._aliases.canonicalize(raw)
                if canonical is not None:
                    updated[field] = canonical
                elif field in ("city", "developer"):
                    notes.unrecognized.append(raw)
                    if suggestions:
                        notes.did_you_mean[raw] = suggestions

        return updated

    def _execute(
        self,
        call: LLMToolCall,
        request: ChatRequest,
        state: SessionState,
        resolution: Optional[Resolution] = None,
        notes: Optional["_PlaceNotes"] = None,
    ) -> Any:
        """Validate and dispatch one allow-listed tool call."""
        resolution = resolution if resolution is not None else Resolution()
        notes = notes if notes is not None else _PlaceNotes()
        if call.name == "search_listings":
            arguments = self._parse_arguments(_SearchArguments, call)
            self._verify_numeric_inputs(
                call,
                {"filters": arguments.filters},
                request,
                state,
            )
            filters = self._canonical_filters(arguments.filters, notes)
            query = self._aliases.augment_query(arguments.query, resolution)
            return search_listings(query, filters, self._retriever)
        if call.name == "installment_calc":
            arguments = self._parse_arguments(_InstallmentArguments, call)
            self._verify_numeric_inputs(call, call.arguments, request, state)
            annual_rate = (
                arguments.annual_rate_pct / 100
                if arguments.annual_rate_pct is not None
                else 0.0
            )
            return installment_calc(
                arguments.price,
                arguments.down_payment_pct,
                arguments.years,
                annual_rate=annual_rate,
            )
        if call.name == "roi_estimator":
            arguments = self._parse_arguments(_ROIArguments, call)
            self._verify_numeric_inputs(call, call.arguments, request, state)
            return roi_estimator(
                purchase_price=arguments.purchase_price,
                monthly_rent=arguments.monthly_rent,
                annual_appreciation_pct=arguments.annual_appreciation_pct,
                horizon_years=arguments.horizon_years,
            )
        if call.name == "compare_plans":
            arguments = self._parse_arguments(_CompareArguments, call)
            available: list[PlanComparisonInput] = []
            unavailable: list[dict[str, Any]] = []
            for option in arguments.options:
                listing = self._retriever.get_listing(option.listing_id)
                if listing is None:
                    unavailable.append(
                        {"listing_id": option.listing_id, "reason": "not found"}
                    )
                    continue
                if (
                    listing.price is None
                    or listing.down_payment_pct is None
                    or listing.installment_years is None
                ):
                    missing = [
                        field
                        for field in (
                            "price",
                            "down_payment_pct",
                            "installment_years",
                        )
                        if getattr(listing, field) is None
                    ]
                    unavailable.append(
                        {
                            "listing_id": option.listing_id,
                            "listing": listing,
                            "missing_fields": missing,
                        }
                    )
                    continue
                plan = installment_calc(
                    price=listing.price,
                    down_payment_pct=listing.down_payment_pct,
                    years=listing.installment_years,
                )
                available.append(
                    PlanComparisonInput(
                        label=option.label,
                        listing=listing,
                        plan=plan,
                    )
                )
            comparison: Optional[PlanComparison] = (
                compare_plans(available) if len(available) >= 2 else None
            )
            return {
                "comparison": comparison,
                "available_options": available if comparison is None else [],
                "unavailable_options": unavailable,
            }
        if call.name == "save_search":
            arguments = self._parse_arguments(_SaveSearchArguments, call)
            self._verify_numeric_inputs(
                call,
                {"filters": arguments.filters},
                request,
                state,
            )
            return save_search(
                request.session_id, arguments.filters, self._memory
            )
        if call.name == "market_stats":
            arguments = self._parse_arguments(_MarketStatsArguments, call)
            return market_stats(
                city=self._canonical_value(arguments.city),
                area=self._canonical_value(arguments.area),
                property_type=self._canonical_value(arguments.property_type),
                db_path=self._retriever._db_path,
            )
        if call.name == "developer_stats":
            arguments = self._parse_arguments(_DeveloperStatsArguments, call)
            return developer_stats(
                developer=self._canonical_value(arguments.developer),
                metric=arguments.metric,
                top_n=arguments.top_n,
                db_path=self._retriever._db_path,
            )
        if call.name == "make_chart":
            arguments = self._parse_arguments(_MakeChartArguments, call)
            return make_chart(
                chart_type=arguments.chart_type,
                x=arguments.x,
                y=arguments.y,
                city=self._canonical_value(arguments.city),
                area=self._canonical_value(arguments.area),
                property_type=self._canonical_value(arguments.property_type),
                title=arguments.title,
                db_path=self._retriever._db_path,
            )
        raise ToolExecutionError(f"Unsupported tool requested by planner: {call.name}")

    @staticmethod
    def _parse_arguments(
        model: type[_ArgumentsT], call: LLMToolCall
    ) -> _ArgumentsT:
        try:
            return model.model_validate(call.arguments)
        except ValidationError as exc:
            raise ToolExecutionError(
                f"Invalid arguments for tool {call.name}: {exc}"
            ) from exc

    @staticmethod
    def _verify_numeric_inputs(
        call: LLMToolCall,
        arguments: dict[str, Any],
        request: ChatRequest,
        state: SessionState,
    ) -> None:
        """Reject calculated or invented numeric tool inputs before execution."""
        sources: list[Any] = [
            request.message,
            state.preferences,
            state.saved_searches,
        ]
        sources.extend(
            item.content
            for item in state.message_history
            if item.role in ("user", "tool")
        )
        verification = verify_numeric_claims(
            json.dumps(arguments, ensure_ascii=False), sources
        )
        if not verification.verified:
            raise ToolExecutionError(
                f"Tool {call.name} included unsupported numeric inputs: "
                + ", ".join(verification.unsupported_numbers)
            )

    def _synthesize(
        self, request: ChatRequest, tool_outputs: list[Any]
    ) -> str:
        """Generate a reply from the request and verified current/prior tool data."""
        messages = self._synthesis_messages(request, tool_outputs)
        response = self._llm_client.chat(messages)
        if response.tool_calls:
            raise AgentExecutionError("Synthesis response unexpectedly requested tools")
        return response.content.strip()

    def _regenerate(
        self,
        request: ChatRequest,
        tool_outputs: list[Any],
        rejected_reply: str,
        unsupported_numbers: list[str],
    ) -> str:
        """Retry synthesis once with explicit guardrail feedback."""
        messages = self._synthesis_messages(request, tool_outputs)
        messages.extend(
            [
                {"role": "assistant", "content": rejected_reply},
                {
                    "role": "user",
                    "content": (
                        "Rewrite the reply using only supported facts and numbers. "
                        "Remove unsupported numeric claims and do not replace them "
                        f"with guesses. Unsupported claims: {unsupported_numbers}"
                    ),
                },
            ]
        )
        response = self._llm_client.chat(messages)
        if response.tool_calls:
            raise AgentExecutionError("Regenerated response unexpectedly requested tools")
        return response.content.strip()

    def _synthesis_messages(
        self, request: ChatRequest, tool_outputs: list[Any]
    ) -> list[dict[str, str]]:
        context = {
            "language": request.language,
            "user_request": request.message,
            "verified_tool_outputs": [
                slim(self._json_value(output), max_chars=CURRENT_MAX_CHARS)
                for output in tool_outputs
            ],
        }
        return [
            {"role": "system", "content": self._system_prompt},
            {
                "role": "user",
                "content": json.dumps(context, ensure_ascii=False, sort_keys=True),
            },
        ]

    @staticmethod
    def _previous_tool_outputs(state: SessionState) -> list[Any]:
        """Load only serialized prior tool results, never prior assistant claims."""
        return [
            slim(json.loads(item.content))
            for item in trim_history(state.message_history)
            if item.role == "tool"
        ]

    @classmethod
    def _json_value(cls, value: Any) -> Any:
        if isinstance(value, BaseModel):
            return value.model_dump(mode="json")
        if isinstance(value, dict):
            return {key: cls._json_value(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [cls._json_value(item) for item in value]
        return value

    @staticmethod
    def _collect_results(
        outputs: list[Any],
    ) -> tuple[list[Listing], list[PlanResult], list[dict[str, Any]], list[str]]:
        listings: dict[str, Listing] = {}
        plans: list[PlanResult] = []
        charts: list[dict[str, Any]] = []
        sources: list[str] = []

        def visit(value: Any) -> None:
            if isinstance(value, RetrievedItem):
                if value.source not in sources:
                    sources.append(value.source)
                if value.listing is not None:
                    listings[value.listing.id] = value.listing
                return
            if isinstance(value, Listing):
                listings[value.id] = value
                source = f"data/raw/listings.csv#{value.id}"
                if source not in sources:
                    sources.append(source)
                return
            if isinstance(value, PlanResult):
                plans.append(value)
                return
            if isinstance(value, PlanComparisonOption):
                if value.listing is not None:
                    visit(value.listing)
                visit(value.plan)
                return
            if isinstance(value, PlanComparison):
                for option in value.side_by_side:
                    visit(option)
                return
            if isinstance(value, PlanComparisonInput):
                if value.listing is not None:
                    visit(value.listing)
                visit(value.plan)
                return
            if isinstance(value, SavedSearch):
                return
            if isinstance(value, dict):
                if "chart_spec" in value and isinstance(value["chart_spec"], dict):
                    charts.append(value["chart_spec"])
                    return
                for item in value.values():
                    visit(item)
                return
            if isinstance(value, (list, tuple)):
                for item in value:
                    visit(item)

        for output in outputs:
            visit(output)
        return list(listings.values()), plans, charts, sources