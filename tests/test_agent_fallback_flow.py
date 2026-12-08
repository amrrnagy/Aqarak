"""Agent behaviour when nothing is found and when no model is reachable (fake model + fake retriever)."""
import json

from agent.agent import Agent
from agent.aliases import AliasIndex
from agent.llm import LLMClient, LLMProviderError, LLMResponse, LLMToolCall
from data.schemas import ChatRequest

ALIASES = AliasIndex([
    ("type", "Villa", "Villa"), ("type", "Villa", "فيلا"),
    ("neighborhood", "Fifth Settlement", "Fifth Settlement"), ("neighborhood", "Fifth Settlement", "التجمع الخامس"),
])


class Retriever:
    def __init__(self):
        self.calls = []

    def retrieve(self, query, filters=None):
        self.calls.append((query, filters))
        return []

    def get_listing(self, listing_id):
        return None


class ScriptedLLM(LLMClient):
    """Plans one search; the answer step records what it was given."""

    def __init__(self, areas, answer="No matches."):
        self.areas, self.answer, self.seen = areas, answer, []

    def chat(self, messages, tools=()):
        if tools:
            args = {"query": "فيلا", "filters": {"areas": self.areas}}
            return LLMResponse(tool_calls=[LLMToolCall(name="search_listings", arguments=args)])
        self.seen.append(messages)
        return LLMResponse(content=self.answer)


class DownLLM(LLMClient):
    def chat(self, messages, tools=()):
        raise LLMProviderError("all models failed", status_code=429)


def request(message, language="ar"):
    return ChatRequest(session_id="s1", message=message, language=language)


def test_arabic_alias_is_resolved_and_empty_search_is_reported_as_no_results():
    retriever, llm = Retriever(), ScriptedLLM(areas=["التجمع الخامس"])
    agent = Agent(llm_client=llm, retriever=retriever, aliases=ALIASES)
    response = agent.chat(request("عايز فيلا في التجمع الخامس"))
    query, filters = retriever.calls[0]
    assert filters["areas"] == ["Fifth Settlement"]            # Arabic name mapped to the data's spelling
    assert "Villa" in query and "Fifth Settlement" in query    # canonical names added to the query
    context = json.loads(llm.seen[0][-1]["content"])
    summary = context["verified_tool_outputs"][-1]["retrieval_summary"]
    assert summary["status"] == "no_results" and summary["results_found"] == 0
    assert summary["understood_as"]["type"] == ["Villa"]
    assert response.reply == "No matches." and response.listings == []


def test_unknown_area_is_reported():
    llm = ScriptedLLM(areas=["Atlantis"])
    Agent(llm_client=llm, retriever=Retriever(), aliases=ALIASES).chat(request("villa in Atlantis", "en"))
    summary = json.loads(llm.seen[0][-1]["content"])["verified_tool_outputs"][-1]["retrieval_summary"]
    assert summary["unrecognized_places"] == ["Atlantis"]


def test_empty_model_answer_gets_a_fixed_no_results_message():
    agent = Agent(llm_client=ScriptedLLM(areas=["Fifth Settlement"], answer=""), retriever=Retriever(), aliases=ALIASES)
    reply = agent.chat(request("villa in Fifth Settlement", "en")).reply
    assert "couldn't find anything" in reply


def test_when_no_model_is_reachable_the_agent_still_answers():
    retriever = Retriever()
    agent = Agent(llm_client=DownLLM(), retriever=retriever, aliases=ALIASES)
    response = agent.chat(request("فيلا في التجمع الخامس", "ar"))
    assert "غير متاح" in response.reply
    assert retriever.calls and retriever.calls[0][1] == {"areas": ["Fifth Settlement"]}


def test_long_conversation_does_not_resend_all_old_tool_outputs():
    llm = ScriptedLLM(areas=["Fifth Settlement"])
    agent = Agent(llm_client=llm, retriever=Retriever(), aliases=ALIASES)
    for i in range(12):                                   # 12 earlier turns, each with a big tool output
        agent._memory.add_message("s1", "user", f"question {i}")
        agent._memory.add_message("s1", "tool", json.dumps({"items": ["x" * 2000] * 30}), tool_name="search_listings")
        agent._memory.add_message("s1", "assistant", f"answer {i}")
    agent.chat(request("villa in Fifth Settlement", "en"))
    context = json.loads(llm.seen[0][-1]["content"])
    prior = [o for o in context["verified_tool_outputs"] if isinstance(o, dict) and "items" in o]
    assert len(prior) <= 2                                # only the last two tool outputs
    assert all(len(o["items"]) <= 8 and len(o["items"][0]) <= 201 for o in prior)
    assert len(llm.seen[0][-1]["content"]) < 8000         # was hundreds of thousands of characters