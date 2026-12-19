from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from typing import Any, Optional
from zoneinfo import ZoneInfo

from .db import Database
from .llm import GeminiLLMProvider, LLMProvider
from .mcp_client import MCPClientManager
from .models import ChatHistoryNote, ChatResponse, ChatSource
from .qa import (
    QA_SYSTEM_PROMPT,
    _extract_grounded_sentences,
    _keywords,
    build_delimited_qa_prompt,
    classify_question,
)
from .rag import strip_prompt_injection_sentences


def _filter_items_for_question(
    question: str,
    raw_items: list[dict[str, Any]],
    today: date,
) -> list[dict[str, Any]]:
    lower = question.lower()
    if any(p in lower for p in ("overdue", "past due")):
        return [i for i in raw_items if i.get("priority") == "Overdue"]
    if any(p in lower for p in ("this week", "next 7 days", "due soon", "upcoming")):
        horizon = (today + timedelta(days=7 if "7" in lower or "week" in lower else 3)).isoformat()
        today_str = today.isoformat()
        return [
            i
            for i in raw_items
            if i.get("due_date") and today_str <= i["due_date"] <= horizon
        ]
    if "needs review" in lower or "review" in lower:
        return [i for i in raw_items if i.get("needs_review")]

    q_words = _keywords(question)
    if not q_words:
        return []
    min_hits = 1 if len(q_words) <= 1 else 2
    scored: list[tuple[int, dict[str, Any]]] = []
    for item in raw_items:
        hay = (
            f"{item.get('title', '')} {item.get('action_needed', '')} "
            f"{item.get('email_subject', '')} {item.get('source_quote', '')}"
        ).lower()
        hits = sum(1 for w in q_words if w in hay)
        if hits >= min_hits:
            scored.append((hits, item))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [pair[1] for pair in scored[:5]]


def _gemini_function_calling_mcp(
    llm: GeminiLLMProvider,
    mcp_manager: MCPClientManager,
    household_id: str,
    question: str,
    today_iso: str,
    school_timezone: str,
) -> tuple[list[str], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], Optional[str], Optional[str]]:
    """
    Use Gemini function calling to pick and invoke read-only MCP tools (list_items, get_item, search_emails).
    Note: mark_done is intentionally excluded from chat auto-calling so email prompt injections
    can never trick the agent into mutating item status.
    """
    from google.genai import types

    tool_declarations = [
        types.FunctionDeclaration(
            name="list_items",
            description="List school homework, tests, projects, events, and parent actions for the child.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "status": types.Schema(type="STRING", description="open, done, or all"),
                    "grade": types.Schema(type="STRING", description="Optional grade filter"),
                    "due_before": types.Schema(type="STRING", description="Optional YYYY-MM-DD cutoff"),
                },
            ),
        ),
        types.FunctionDeclaration(
            name="get_item",
            description="Fetch full details for a single school item by ID.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "id": types.Schema(type="STRING", description="The item ID"),
                },
                required=["id"],
            ),
        ),
        types.FunctionDeclaration(
            name="search_emails",
            description="Search school policy, instruction, and newsletter emails using RAG retrieval.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "query": types.Schema(type="STRING", description="Search query"),
                },
                required=["query"],
            ),
        ),
    ]

    selector_prompt = (
        f"Today is {today_iso} ({school_timezone}). "
        "Choose the best tool(s) to answer the parent's question. "
        "Use list_items for dates, deadlines, homework, tests, events, or priorities. "
        "Use search_emails for school policies, instructions, dress code, carline, or general info. "
        "Use both when the question asks for both.\n\n"
        f"Question: {question}"
    )

    response = llm.client.models.generate_content(
        model=llm.model,
        contents=selector_prompt,
        config=types.GenerateContentConfig(
            tools=[types.Tool(function_declarations=tool_declarations)],
            temperature=0.0,
        ),
    )

    tools_used: list[str] = []
    matched_items: list[dict[str, Any]] = []
    matched_chunks: list[dict[str, Any]] = []
    history_rows: list[dict[str, Any]] = []
    embed_warning: Optional[str] = None
    direct_answer: Optional[str] = None

    calls = list(getattr(response, "function_calls", None) or [])
    if not calls:
        # Fallback if Gemini chose not to emit a function call
        calls = []

    for fc in calls:
        name = fc.name
        args = dict(fc.args or {})
        if name not in ("list_items", "get_item", "search_emails"):
            continue
        if name not in tools_used:
            tools_used.append(name)
        res = mcp_manager.call_tool(household_id, name, args)
        if name == "list_items":
            matched_items.extend(res.get("items") or [])
        elif name == "get_item" and res.get("item"):
            matched_items.append(res["item"])
        elif name == "search_emails":
            matched_chunks.extend(res.get("chunks") or [])
            history_rows.extend(res.get("history") or [])
            if res.get("embedding_warning"):
                embed_warning = str(res["embedding_warning"])

    return tools_used, matched_items, matched_chunks, history_rows, embed_warning, direct_answer


def run_mcp_chat(
    db: Database,
    llm: LLMProvider,
    mcp_manager: MCPClientManager,
    household_id: str,
    question: str,
    today_override: Optional[date] = None,
) -> ChatResponse:
    """
    Execute chat Q&A strictly through the MCP ClientSession (never direct DB/RAG imports).
    """
    settings = db.get_household_settings(household_id)
    today = today_override or datetime.now(ZoneInfo(settings.school_timezone)).date()
    route = classify_question(question)
    q_words = _keywords(question)

    tools_used: list[str] = []
    matched_items: list[dict[str, Any]] = []
    matched_chunks: list[dict[str, Any]] = []
    raw_history: list[dict[str, Any]] = []
    embed_warning: Optional[str] = None

    if isinstance(llm, GeminiLLMProvider):
        routing_mode = "Gemini function calling"
        (
            tools_used,
            raw_items,
            matched_chunks,
            raw_history,
            embed_warning,
            _,
        ) = _gemini_function_calling_mcp(
            llm=llm,
            mcp_manager=mcp_manager,
            household_id=household_id,
            question=question,
            today_iso=today.isoformat(),
            school_timezone=settings.school_timezone,
        )
        matched_items = _filter_items_for_question(question, raw_items, today) if raw_items else []
        if not tools_used:
            # Ensure MCP tool grounding even if function_calls came back empty
            if route in ("database", "both"):
                tools_used.append("list_items")
                res = mcp_manager.call_tool(household_id, "list_items", {"status": "open"})
                matched_items = _filter_items_for_question(
                    question, res.get("items") or [], today
                )
            if route in ("retrieval", "both"):
                tools_used.append("search_emails")
                res = mcp_manager.call_tool(household_id, "search_emails", {"query": question})
                matched_chunks = res.get("chunks") or []
                raw_history = res.get("history") or []
                embed_warning = res.get("embedding_warning")
    else:
        routing_mode = "Rule-based routing (Mock AI)"
        if route in ("database", "both"):
            tools_used.append("list_items")
            item_res = mcp_manager.call_tool(
                household_id, "list_items", {"status": "open"}
            )
            matched_items = _filter_items_for_question(
                question, item_res.get("items") or [], today
            )
        if route in ("retrieval", "both"):
            tools_used.append("search_emails")
            rag_res = mcp_manager.call_tool(
                household_id, "search_emails", {"query": question}
            )
            matched_chunks = rag_res.get("chunks") or []
            raw_history = rag_res.get("history") or []
            embed_warning = rag_res.get("embedding_warning")

    sources_by_msg: dict[str, ChatSource] = {}
    history_notes: list[ChatHistoryNote] = [
        ChatHistoryNote(
            source_message_id=h["source_message_id"],
            subject=h["subject"],
            email_sent_date=h["email_sent_date"],
            note=h["note"],
        )
        for h in raw_history
    ]

    for item in matched_items:
        mid = item["source_message_id"]
        if mid not in sources_by_msg:
            sources_by_msg[mid] = ChatSource(
                source_message_id=mid,
                subject=item["email_subject"],
                sender=item["sender"],
                email_sent_date=item["email_sent_date"],
                source_quote=strip_prompt_injection_sentences(item.get("source_quote", ""))
                or item["email_subject"],
                due_date=item.get("due_date"),
                due_time=item.get("due_time"),
                link=item.get("link"),
            )
        for h in item.get("history") or []:
            history_notes.append(
                ChatHistoryNote(
                    source_message_id=h["source_message_id"],
                    subject=h["source_subject"],
                    email_sent_date=h["changed_at"][:10],
                    note=h["note"],
                )
            )

    for chunk in matched_chunks:
        mid = chunk["source_message_id"]
        if mid not in sources_by_msg:
            quote = _extract_grounded_sentences(chunk["clean_text"], q_words)[:240]
            sources_by_msg[mid] = ChatSource(
                source_message_id=mid,
                subject=chunk["subject"],
                sender=chunk["sender"],
                email_sent_date=chunk["email_sent_date"],
                source_quote=quote or chunk["subject"],
                chunk_index=chunk.get("chunk_index"),
            )

    sources = list(sources_by_msg.values())

    if not matched_items and not matched_chunks:
        return ChatResponse(
            answer="The school emails do not say. I couldn’t find an answer to that in your school mail.",
            refused=True,
            route=route,
            tools_used=tools_used,
            routing_mode=routing_mode,
            embedding_warning=embed_warning,
            sources=[],
            history=[],
        )

    if isinstance(llm, GeminiLLMProvider):
        user_prompt = build_delimited_qa_prompt(
            question=question,
            today_iso=today.isoformat(),
            school_timezone=settings.school_timezone,
            items=matched_items,
            chunks=matched_chunks,
        )
        raw_answer = llm.generate_answer(QA_SYSTEM_PROMPT, user_prompt).strip()
        if raw_answer.upper().startswith("NOT_FOUND:"):
            return ChatResponse(
                answer=raw_answer[len("NOT_FOUND:") :].strip()
                or "The school emails do not say.",
                refused=True,
                route=route,
                tools_used=tools_used,
                routing_mode=routing_mode,
                embedding_warning=embed_warning,
                sources=[],
                history=[],
            )
        return ChatResponse(
            answer=raw_answer,
            refused=False,
            route=route,
            tools_used=tools_used,
            routing_mode=routing_mode,
            embedding_warning=embed_warning,
            sources=sources,
            history=history_notes,
        )

    lines: list[str] = []
    if matched_items:
        for item in matched_items:
            due = item.get("due_date")
            due_time = item.get("due_time")
            when = (
                f"{due}" + (f" at {due_time}" if due_time else "")
                if due
                else "Date TBD (Needs review)"
            )
            lines.append(
                f"• {item['title']} ({when}): {strip_prompt_injection_sentences(item['action_needed'])} "
                f"[Source: \"{item['email_subject']}\", sent {item['email_sent_date']}]"
            )
    if matched_chunks:
        seen_ids = {i["source_message_id"] for i in matched_items}
        for chunk in matched_chunks:
            if chunk["source_message_id"] in seen_ids and matched_items:
                continue
            excerpt = _extract_grounded_sentences(chunk["clean_text"], q_words)
            lines.append(
                f"{excerpt} [Source: \"{chunk['subject']}\", sent {chunk['email_sent_date']}]"
            )

    return ChatResponse(
        answer="\n".join(lines),
        refused=False,
        route=route,
        tools_used=tools_used,
        routing_mode=routing_mode,
        embedding_warning=embed_warning,
        sources=sources,
        history=history_notes,
    )
