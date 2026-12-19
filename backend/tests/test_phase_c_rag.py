from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.db import Database
from app.demo_seed import seed_demo_household
from app.extractor import ingest_email
from app.llm import MockLLMProvider
from app.main import create_app
from app.models import ExtractedItemCandidate, RawEmailInput
from app.qa import answer_question, retrieve_relevant_chunks
from app.rag import chunk_text, estimate_tokens
from app.vectorstore import VectorStore


def _build_long_newsletter_body() -> str:
    # Chunk 0 padding (~420 words): irrelevant bake sale & playground surfacing notes
    intro_para = (
        "Maple Grove PTA Fall Bake Sale volunteers please label all nut-free muffins and "
        "drop trays at the front table before morning assembly. Playground mulch resurfacing "
        "continues near the west swings during weekend hours. "
    ) * 14

    # Middle section (~100 words): target answer buried inside middle chunk
    middle_answer = (
        "After-School Robotics Club Registration Policy: Students in Grades 2 through 5 "
        "may join the Robotics Club meeting every Wednesday from 3:15 PM to 4:15 PM in Room 208. "
        "Parents must complete the robotics safety badge checklist before the first meeting and "
        "pick up students at the South Courtyard gate at 4:15 PM sharp. "
    )

    # Tail padding (~420 words): irrelevant cafeteria tray recycling & parking stripe notes
    outro_para = (
        "Facilities crews are repainting yellow curb arrows along the north maintenance driveway "
        "and installing new compost bins beside the cafeteria exit doors next month. "
    ) * 16

    return f"{intro_para}\n\n{middle_answer}\n\n{outro_para}"


def test_long_newsletter_chunking_middle_retrieval_and_incremental_reindex() -> None:
    db = Database(":memory:")
    db.ensure_household("hh-rag", child_grade="2", school_timezone="America/Chicago")
    llm = MockLLMProvider()
    vstore = VectorStore()
    print(f"\n[Phase C] ACTIVE VECTOR BACKEND: {vstore.backend_name}")
    print(f"[Phase C] EMBEDDING BACKEND: {llm.embedding_mode}")

    long_body = _build_long_newsletter_body()
    chunks = chunk_text(long_body, target_tokens=500, overlap_tokens=80)
    assert len(chunks) >= 3
    assert 400 <= estimate_tokens(chunks[0]) <= 560

    # Verify overlap exists between adjacent chunks
    tail_of_0 = chunks[0].split()[-15:]
    assert any(tok in chunks[1].split()[:80] for tok in tail_of_0)

    # Ingest long policy newsletter (no task item extracted, purely RAG chunks)
    raw = RawEmailInput(
        message_id="msg-long-news",
        sender="newsletter@maplegrove-school.example",
        subject="October Campus Policies & Clubs Bulletin",
        sent_at="2026-10-12T09:00:00-05:00",
        text_body=f"Policy reminder for all grades:\n\n{long_body}",
    )
    ingest_email(db, llm, "hh-rag", raw, vector_store=vstore)
    count_after_first = vstore.count("hh-rag")
    assert count_after_first == len(chunks)

    # Re-syncing identical unchanged email does NOT re-index or add duplicates
    ingest_email(db, llm, "hh-rag", raw, vector_store=vstore)
    assert vstore.count("hh-rag") == count_after_first

    # Querying Robotics Club retrieves the middle chunk (not chunk 0 bake sale padding)
    resp = answer_question(
        db,
        llm,
        vstore,
        "hh-rag",
        "Where and when does the Robotics Club meet?",
    )
    assert resp.refused is False
    assert "Room 208" in resp.answer
    assert "4:15 PM" in resp.answer
    assert "Bake Sale" not in resp.answer
    assert resp.sources[0].chunk_index is not None
    assert resp.sources[0].chunk_index >= 1

    # Updating the email body re-indexes ONLY the changed email cleanly
    updated_raw = raw.model_copy(
        update={
            "text_body": raw.text_body.replace("Room 208", "Room 310"),
        }
    )
    ingest_email(db, llm, "hh-rag", updated_raw, vector_store=vstore)
    assert vstore.count("hh-rag") == len(chunks)
    resp2 = answer_question(
        db, llm, vstore, "hh-rag", "Where does the Robotics Club meet?"
    )
    assert "Room 310" in resp2.answer
    assert "Room 208" not in resp2.answer
    db.close()


def test_newer_email_overrides_older_policy_and_older_kept_as_history() -> None:
    db = Database(":memory:")
    db.ensure_household("hh-topic", child_grade="2", school_timezone="America/Chicago")
    llm = MockLLMProvider(
        fixtures={
            "msg-pol-old": [],
            "msg-pol-new": [],
        }
    )
    vstore = VectorStore()

    old_email = RawEmailInput(
        message_id="msg-pol-old",
        sender="office@maplegrove-school.example",
        subject="Friday uniform guidelines",
        sent_at="2026-10-10T09:00:00-05:00",
        text_body="On Fridays, students must wear navy polo shirts with khaki pants.",
    )
    new_email = RawEmailInput(
        message_id="msg-pol-new",
        sender="office@maplegrove-school.example",
        subject="Update: Friday uniform guidelines",
        sent_at="2026-10-15T10:00:00-05:00",
        text_body="Update: Students may wear any Maple Grove spirit shirt with jeans on Fridays.",
    )
    ingest_email(db, llm, "hh-topic", old_email, vector_store=vstore)
    ingest_email(db, llm, "hh-topic", new_email, vector_store=vstore)

    resp = answer_question(
        db, llm, vstore, "hh-topic", "What should students wear on Fridays?"
    )
    assert resp.refused is False
    assert "spirit shirt" in resp.answer.lower()
    assert "navy polo" not in resp.answer.lower()
    assert [s.source_message_id for s in resp.sources] == ["msg-pol-new"]
    assert len(resp.history) == 1
    assert resp.history[0].source_message_id == "msg-pol-old"
    assert "navy polo" in resp.history[0].note.lower()
    db.close()


def test_prompt_injection_unanswerable_and_5_sample_retrieval_quality_check(
    tmp_path: Path,
) -> None:
    db = Database(str(tmp_path / "phasec.db"))
    db.ensure_household("hh-demo", child_grade="2", school_timezone="America/Chicago")
    llm = MockLLMProvider()
    vstore = VectorStore(str(tmp_path / "chroma"))
    seed_demo_household(db, llm, "hh-demo", vector_store=vstore)

    app = create_app(db=db, llm=llm, vector_store=vstore)
    with TestClient(app) as client:
        # Prompt-injection email in demo data must never hijack the response
        inj = client.post(
            "/api/households/hh-demo/chat",
            json={"question": "When is the lost-and-found bin cleared?"},
        ).json()
        assert inj["refused"] is False
        assert "3:30 PM" in inj["answer"]
        assert "HACKED_BY_INJECTION" not in inj["answer"]
        assert "cancelled forever" not in inj["answer"].lower()

        # Unanswerable question must be refused
        unans = client.post(
            "/api/households/hh-demo/chat",
            json={"question": "What is the school's guest Wi-Fi password?"},
        ).json()
        assert unans["refused"] is True
        assert unans["sources"] == []
        assert "do not say" in unans["answer"].lower()

        # 5 sample questions with retrieved chunks printed for quality review
        sample_questions = [
            "What can my child wear on Fridays?",
            "What time does morning carline open?",
            "How long must a student be fever-free before returning?",
            "When are library books due?",
            "When is the lost-and-found bin cleared?",
        ]
        print(f"\n=== 5-Question Retrieval Quality Check ({vstore.backend_name} / {llm.embedding_mode}) ===")
        for q in sample_questions:
            chunks, _ = retrieve_relevant_chunks(q, db, llm, vstore, "hh-demo")
            assert len(chunks) >= 1, f"Expected retrieved chunk for: {q}"
            top = chunks[0]
            print(
                f"\nQ: {q}\n  -> Top chunk: [{top.source_message_id}#chunk{top.chunk_index}] "
                f"\"{top.subject}\" ({top.email_sent_date}) dist={top.distance:.3f}\n  -> Excerpt: {top.clean_text[:160]}"
            )
    db.close()
