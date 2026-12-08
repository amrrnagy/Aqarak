"""End-to-end bilingual and tool-upgrade regression tests for Aqarak."""

from decimal import Decimal
import sqlite3
from pathlib import Path

from agent.agent import Agent
from agent.aliases import load_aliases
from agent.llm import LLMResponse, LLMToolCall
from agent.memory import SessionMemory
from agent.tools.installment_calc import installment_calc
from agent.tools.make_chart import make_chart
from agent.tools.roi_estimator import roi_estimator
from agent.tools.stats import developer_stats, market_stats
from data.schemas import ChatRequest, RetrievedItem
from rag.ingest import _create_listing_table
from rag.retriever import HybridRetriever


class _StubVectorStore:
    def upsert(self, ids, documents, metadatas) -> None:
        return None

    def query(self, query_text: str, n_results: int, where=None) -> list[RetrievedItem]:
        if where and where.get("kind") == {"$in": ["area_guide", "developer"]}:
            return []
        listing_ids = []
        if where and "$and" in where:
            for clause in where["$and"]:
                if "listing_id" in clause:
                    listing_ids = clause["listing_id"]["$in"]
        return [
            RetrievedItem(
                id=f"listing:{lid}",
                content=f"Listing {lid}",
                source=f"data/raw/listings.csv#{lid}",
                kind="listing",
                score=0.95,
            )
            for lid in listing_ids[:n_results]
        ]


def _seed_db(db_path: Path) -> None:
    with sqlite3.connect(db_path) as conn:
        _create_listing_table(conn)
        rows = [
            (
                "REAL-1",
                "Villa in New Cairo",
                "New Cairo",
                "Cairo",
                "Talaat Mostafa Group",
                12000000.0,
                400.0,
                4,
                4,
                "2026-12-01",
                10.0,
                8.0,
                "Garden villa",
                "Villa",
                0,
            ),
            (
                "DM-101",
                "Demo Chalet North Coast",
                "North Coast",
                "Matrouh",
                "Palm Hills Developments",
                6500000.0,
                130.0,
                3,
                2,
                "2027-06-01",
                15.0,
                7.0,
                "Synthetic demo listing",
                "Chalet",
                1,
            ),
        ]
        conn.executemany(
            """
            INSERT INTO listings (
                id, title, area, city, developer, price, area_sqm,
                bedrooms, bathrooms, delivery_date, down_payment_pct,
                installment_years, description, property_type, is_synthetic
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )


class _ScriptedLLM:
    def __init__(self, responses: list[LLMResponse]) -> None:
        self._responses = list(responses)

    def chat(self, messages, tools=()) -> LLMResponse:
        return self._responses.pop(0)


def test_case_insensitive_sql_filters_and_aliases(tmp_path: Path) -> None:
    db_path = tmp_path / "listings.db"
    _seed_db(db_path)
    retriever = HybridRetriever(db_path=db_path, vector_store=_StubVectorStore())

    matches = retriever.retrieve(
        "فيلا طلعت مصطفى",
        filters={
            "city": "cairo",
            "developer": "talaat mostafa group",
            "property_type": "villa",
        },
    )
    assert len(matches) == 1
    assert matches[0].listing is not None
    assert matches[0].listing.id == "REAL-1"

    aliases = load_aliases()
    resolution = aliases.resolve("فيلا في التجمع")
    assert "Villa" in resolution.by_kind.get("type", []) or "Villa" in resolution.by_kind.get("property_type", [])


def test_decimal_calculators_exactness() -> None:
    plan = installment_calc(price=1000000, down_payment_pct=10, years=5, annual_rate=0.0)
    assert Decimal(str(plan.down_payment)) == Decimal("100000.0")
    assert Decimal(str(plan.financed_amount)) == Decimal("900000.0")
    assert Decimal(str(plan.monthly_payment)) == Decimal("15000.0")
    assert Decimal(str(plan.total_paid)) == Decimal("1000000.0")

    roi = roi_estimator(
        purchase_price=3000000,
        monthly_rent=25000,
        annual_appreciation_pct=10,
        horizon_years=2,
    )
    assert Decimal(str(roi.estimated_annual_rent)) == Decimal("300000.0")
    assert Decimal(str(roi.gross_yield_pct)) == Decimal("10.0")
    assert Decimal(str(roi.projected_value)) == Decimal("3630000.0")


def test_stats_and_chart_tools(tmp_path: Path) -> None:
    db_path = tmp_path / "listings.db"
    _seed_db(db_path)

    stats = market_stats(city="Cairo", db_path=db_path)
    assert stats["real_listing_count"] == 1
    assert stats["median_price_egp"] == 12000000.0

    dev = developer_stats(db_path=db_path)
    assert dev["real_developer_scorecard"][0]["developer"] == "Talaat Mostafa Group"
    assert dev["demo_financial_rankings"]["is_synthetic"] is True

    chart = make_chart("histogram", "price", city="Cairo", db_path=db_path)
    assert chart["data_points"] == 1
    assert chart["chart_spec"]["data"][0]["type"] == "histogram"


def test_agent_chart_and_persistent_memory(tmp_path: Path) -> None:
    db_path = tmp_path / "listings.db"
    session_db = tmp_path / "sessions.db"
    _seed_db(db_path)

    retriever = HybridRetriever(db_path=db_path, vector_store=_StubVectorStore())
    llm = _ScriptedLLM(
        [
            LLMResponse(
                content="",
                tool_calls=[
                    LLMToolCall(
                        name="make_chart",
                        arguments={"chart_type": "histogram", "x": "price", "city": "Cairo"},
                    )
                ],
            ),
            LLMResponse(
                content="Here is the price distribution chart for 1 real listing in Cairo.",
                tool_calls=[],
            ),
        ]
    )
    memory = SessionMemory(db_path=session_db)
    agent = Agent(llm_client=llm, memory=memory, retriever=retriever)

    response = agent.chat(
        ChatRequest(session_id="s-1", message="Plot Cairo prices", language="en")
    )
    assert len(response.charts) == 1
    assert response.charts[0]["data"][0]["type"] == "histogram"