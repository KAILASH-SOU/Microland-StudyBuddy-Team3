"""Comprehensive test suite for Member 2 – Study View (Test Cases 1–10)."""

import io
import json
import os
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

MODULE_DIR = Path(__file__).resolve().parent.parent
if str(MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(MODULE_DIR))

import llm_adapter
from flashcard_state import FlashcardDeckState
from models import EmptyNoteError, LLMServiceError, NoteTooLongError, ValidationError
from note_loader import create_pasted_note, load_sample_notes
from storage_adapter import InMemoryStudyMaterialStorage
from study_service import (
    generate_flashcards,
    generate_summary_and_concepts,
    get_cached_study_material,
)
from validator import prepare_note_input


def _note_grounded_mock_llm(prompt: str) -> str:
    """Deterministic mock LLM that reads the prompt and returns note-grounded JSON."""
    is_flashcards = "flashcards" in prompt and "AT LEAST" in prompt

    if "TCP vs UDP" in prompt or "IP addressing" in prompt:
        if is_flashcards:
            return json.dumps({
                "flashcards": [
                    {"id": "fc-1", "front": "How many layers are in the OSI model vs TCP/IP model?", "back": "OSI has 7 layers; TCP/IP has 4 layers.", "topic": "Layered models"},
                    {"id": "fc-2", "front": "What is the data unit at the transport, network, and link layers?", "back": "Segment at transport, packet at network, frame at link.", "topic": "Layered models"},
                    {"id": "fc-3", "front": "How many bits are in an IPv4 address vs an IPv6 address?", "back": "IPv4 is 32 bits; IPv6 is 128 bits.", "topic": "IP addressing"},
                    {"id": "fc-4", "front": "How many usable hosts are in 10.0.0.0/24?", "back": "254 usable hosts out of 256 addresses.", "topic": "IP addressing"},
                    {"id": "fc-5", "front": "How does TCP header size compare to UDP header size?", "back": "TCP header is 20-60 bytes; UDP header is 8 bytes.", "topic": "TCP vs UDP"},
                    {"id": "fc-6", "front": "What three steps open a TCP connection?", "back": "SYN, SYN-ACK, ACK (three-way handshake).", "topic": "Three-way handshake"},
                    {"id": "fc-7", "front": "What is AIMD in congestion control?", "back": "Additive increase, multiplicative decrease on packet loss.", "topic": "Flow and congestion control"},
                    {"id": "fc-8", "front": "Which default ports are used by HTTP, HTTPS, SSH, DNS, and SMTP?", "back": "80 HTTP, 443 HTTPS, 22 SSH, 53 DNS, 25 SMTP.", "topic": "Ports and DNS"},
                ]
            })
        return json.dumps({
            "summary": "Covers OSI and TCP/IP layered models, IPv4/IPv6 addressing with NAT, TCP vs UDP reliability and headers, the three-way handshake, flow/congestion control, and well-known ports and DNS.",
            "keyConcepts": [
                {"term": "Encapsulation", "description": "Each layer adds its own header to the data."},
                {"term": "CIDR and NAT", "description": "CIDR defines network bits; NAT maps private ranges to a public IP."},
                {"term": "TCP vs UDP", "description": "TCP is connection-oriented and reliable; UDP is connectionless with lower overhead."},
                {"term": "Three-way handshake", "description": "TCP opens connections using SYN, SYN-ACK, ACK."},
            ],
        })

    if "Normalization reduces redundancy" in prompt or "ACID" in prompt:
        if is_flashcards:
            return json.dumps({
                "flashcards": [
                    {"id": "fc-1", "front": "What three anomalies does normalization avoid?", "back": "Insertion, update, and deletion anomalies.", "topic": "Why normalize"},
                    {"id": "fc-2", "front": "What is a candidate key?", "back": "A minimal super key that uniquely identifies a row.", "topic": "Keys"},
                    {"id": "fc-3", "front": "What does 1NF require?", "back": "Atomic values with no repeating groups.", "topic": "Normal forms"},
                    {"id": "fc-4", "front": "What does 2NF eliminate?", "back": "Partial dependency on part of a composite key.", "topic": "Normal forms"},
                    {"id": "fc-5", "front": "What does 3NF eliminate?", "back": "Transitive dependency between non-key attributes.", "topic": "Normal forms"},
                    {"id": "fc-6", "front": "What is the rule for BCNF?", "back": "For every dependency X -> Y, X is a super key.", "topic": "Normal forms"},
                    {"id": "fc-7", "front": "How are Atomicity and Durability implemented in ACID?", "back": "Atomicity uses undo logs; Durability uses write-ahead logging.", "topic": "ACID"},
                    {"id": "fc-8", "front": "Which isolation level prevents dirty, non-repeatable, and phantom reads?", "back": "Serializable.", "topic": "Isolation levels"},
                    {"id": "fc-9", "front": "When are B+ tree indexes preferred over hash indexes?", "back": "B+ trees support range queries, whereas hash indexes are for exact matches only.", "topic": "Indexes"},
                ]
            })
        return json.dumps({
            "summary": "Explains database normalization (1NF through BCNF) to eliminate anomalies, functional dependencies and keys, ACID transaction properties, SQL isolation levels, and B+ tree vs hash indexes.",
            "keyConcepts": [
                {"term": "Normal forms (1NF, 2NF, 3NF, BCNF)", "description": "Progressive rules removing repeating groups, partial dependencies, and transitive dependencies."},
                {"term": "ACID", "description": "Atomicity, Consistency, Isolation, and Durability guarantees for transactions."},
                {"term": "Isolation levels", "description": "Read Uncommitted through Serializable trade off concurrency against read anomalies."},
                {"term": "B+ tree vs Hash Index", "description": "B+ trees support range queries; hash indexes handle exact matches."},
            ],
        })

    if "Process Control Block (PCB)" in prompt or "Coffman conditions" in prompt:
        if is_flashcards:
            return json.dumps({
                "flashcards": [
                    {"id": "fc-1", "front": "How do threads differ from processes?", "back": "Threads share process memory while keeping their own stack and registers, making thread switching cheaper.", "topic": "Processes and threads"},
                    {"id": "fc-2", "front": "What are the five process states?", "back": "New, Ready, Running, Waiting, Terminated.", "topic": "States"},
                    {"id": "fc-3", "front": "How is turnaround time calculated?", "back": "Turnaround time = completion - arrival.", "topic": "Criteria"},
                    {"id": "fc-4", "front": "How is waiting time calculated?", "back": "Waiting time = turnaround - burst.", "topic": "Criteria"},
                    {"id": "fc-5", "front": "What is the main drawback of FCFS scheduling?", "back": "It suffers from the convoy effect.", "topic": "Algorithms"},
                    {"id": "fc-6", "front": "How is starvation fixed in Priority scheduling?", "back": "By using aging.", "topic": "Algorithms"},
                    {"id": "fc-7", "front": "What happens if Round Robin time quantum is too small or too large?", "back": "Too large behaves like FCFS; too small causes many context switches.", "topic": "Algorithms"},
                    {"id": "fc-8", "front": "Name the four Coffman deadlock conditions.", "back": "Mutual exclusion, hold and wait, no preemption, circular wait.", "topic": "Deadlocks"},
                ]
            })
        return json.dumps({
            "summary": "Covers processes, threads, process states, scheduling criteria (turnaround, waiting, response time), CPU scheduling algorithms (FCFS, SJF, Priority, Round Robin, MLFQ), and the four Coffman deadlock conditions.",
            "keyConcepts": [
                {"term": "Process Control Block (PCB)", "description": "Per-process execution state structure; context switches are pure overhead."},
                {"term": "SJF and SRTF", "description": "Minimum average waiting time scheduling that requires burst times and can starve long jobs."},
                {"term": "Round Robin", "description": "Uses a fixed time quantum to share CPU time."},
                {"term": "Coffman conditions", "description": "Mutual exclusion, hold and wait, no preemption, and circular wait required for deadlock."},
            ],
        })

    # Custom pasted note fallback grounded in prompt content
    if is_flashcards:
        return json.dumps({
            "flashcards": [
                {"id": f"fc-{i}", "front": f"Custom note concept question {i} about Binary Search Tree?", "back": f"Inorder traversal visits nodes in sorted order (detail {i}).", "topic": "Binary Search Trees"}
                for i in range(1, 9)
            ]
        })
    return json.dumps({
        "summary": "Summarizes Binary Search Tree properties and inorder traversal behavior from the pasted note.",
        "keyConcepts": [
            {"term": "Binary Search Tree", "description": "Left subtree keys are smaller and right subtree keys are larger."},
            {"term": "Inorder Traversal", "description": "Visits left, root, right to yield sorted output."},
        ],
    })


class TestMember2StudyView(unittest.TestCase):
    def setUp(self) -> None:
        self.sample_notes = {n["id"]: n for n in load_sample_notes()}
        self.storage = InMemoryStudyMaterialStorage()

    # TEST CASE 1
    def test_01_computer_networks_sample_note(self) -> None:
        note = self.sample_notes["note-cn"]
        summary_res = generate_summary_and_concepts(
            note, llm_client=_note_grounded_mock_llm, storage=self.storage
        )
        cards_res = generate_flashcards(
            note, llm_client=_note_grounded_mock_llm, storage=self.storage
        )

        self.assertIn("TCP", summary_res["summary"])
        self.assertIn("IPv4", summary_res["summary"])
        terms = " ".join(c["term"] for c in summary_res["keyConcepts"])
        self.assertIn("TCP", terms)
        self.assertGreaterEqual(len(cards_res["flashcards"]), 8)
        all_card_text = " ".join(f"{c['front']} {c['back']}" for c in cards_res["flashcards"])
        self.assertIn("SYN-ACK", all_card_text)

    # TEST CASE 2
    def test_02_dbms_sample_note(self) -> None:
        note = self.sample_notes["note-dbms"]
        summary_res = generate_summary_and_concepts(
            note, llm_client=_note_grounded_mock_llm, storage=self.storage
        )
        cards_res = generate_flashcards(
            note, llm_client=_note_grounded_mock_llm, storage=self.storage
        )

        self.assertIn("ACID", summary_res["summary"])
        self.assertIn("BCNF", summary_res["summary"])
        self.assertTrue(any("ACID" in c["term"] for c in summary_res["keyConcepts"]))
        self.assertGreaterEqual(len(cards_res["flashcards"]), 8)
        all_card_text = " ".join(f"{c['front']} {c['back']}" for c in cards_res["flashcards"])
        self.assertIn("Serializable", all_card_text)

    # TEST CASE 3
    def test_03_operating_systems_sample_note(self) -> None:
        note = self.sample_notes["note-os"]
        summary_res = generate_summary_and_concepts(
            note, llm_client=_note_grounded_mock_llm, storage=self.storage
        )
        cards_res = generate_flashcards(
            note, llm_client=_note_grounded_mock_llm, storage=self.storage
        )

        self.assertIn("Coffman", summary_res["summary"])
        self.assertTrue(any("PCB" in c["term"] for c in summary_res["keyConcepts"]))
        self.assertGreaterEqual(len(cards_res["flashcards"]), 8)
        all_card_text = " ".join(f"{c['front']} {c['back']}" for c in cards_res["flashcards"])
        self.assertIn("convoy effect", all_card_text)

    # TEST CASE 4
    def test_04_pasted_custom_study_text_and_caching(self) -> None:
        pasted = create_pasted_note(
            title="Binary Search Trees",
            subject="Data Structures",
            content="A Binary Search Tree keeps smaller keys in the left subtree and larger keys in the right subtree. Inorder traversal produces sorted keys.",
        )
        calls = {"n": 0}

        def counted_llm(prompt: str) -> str:
            calls["n"] += 1
            return _note_grounded_mock_llm(prompt)

        summary_res = generate_summary_and_concepts(pasted, llm_client=counted_llm, storage=self.storage)
        cards_res = generate_flashcards(pasted, llm_client=counted_llm, storage=self.storage)
        self.assertEqual(calls["n"], 2)
        self.assertIn("Binary Search Tree", summary_res["summary"])
        self.assertGreaterEqual(len(cards_res["flashcards"]), 8)

        # Repeated calls for same note reuse cache without extra LLM calls.
        cached_summary = generate_summary_and_concepts(pasted, llm_client=counted_llm, storage=self.storage)
        cached_cards = generate_flashcards(pasted, llm_client=counted_llm, storage=self.storage)
        self.assertTrue(cached_summary["fromCache"])
        self.assertTrue(cached_cards["fromCache"])
        self.assertEqual(calls["n"], 2)

    # TEST CASE 5
    def test_05_empty_input_raises_clean_error(self) -> None:
        for bad_content in ["", "   \n\t  "]:
            empty_note = create_pasted_note("Empty", "Test", bad_content)
            with self.assertRaises(EmptyNoteError):
                prepare_note_input(empty_note)
            with self.assertRaises(EmptyNoteError):
                generate_summary_and_concepts(empty_note, llm_client=_note_grounded_mock_llm, storage=self.storage)
            with self.assertRaises(EmptyNoteError):
                generate_flashcards(empty_note, llm_client=_note_grounded_mock_llm, storage=self.storage)

    # TEST CASE 6
    def test_06_llm_api_failure_handling(self) -> None:
        note = self.sample_notes["note-cn"]

        # 6a. Missing API key in REST fallback
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
            with patch.object(llm_adapter, "_load_dotenv_if_present", return_value=None):
                with patch.object(llm_adapter, "_discover_shared_llm_callable", return_value=None):
                    with self.assertRaises(LLMServiceError) as ctx:
                        generate_summary_and_concepts(note, storage=self.storage)
                    self.assertIn("GEMINI_API_KEY", str(ctx.exception))

        # 6b. Timeout from LLM
        with self.assertRaises(LLMServiceError) as ctx_timeout:
            generate_summary_and_concepts(
                note,
                llm_client=lambda _: (_ for _ in ()).throw(TimeoutError("timeout")),
                storage=self.storage,
            )
        self.assertIn("timed out", str(ctx_timeout.exception).lower())

        # 6c. HTTP 429 rate-limit from Gemini REST API
        http_429 = urllib.error.HTTPError(
            url="https://example.test",
            code=429,
            msg="Too Many Requests",
            hdrs=None,
            fp=io.BytesIO(b'{"error":"rate limit"}'),
        )
        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake-key"}, clear=False):
            with patch.object(llm_adapter, "_discover_shared_llm_callable", return_value=None):
                with patch("urllib.request.urlopen", side_effect=http_429):
                    with self.assertRaises(LLMServiceError) as ctx_429:
                        generate_flashcards(note, storage=self.storage)
                    self.assertIn("rate limit", str(ctx_429.exception).lower())

    # TEST CASE 7
    def test_07_malformed_json_from_llm(self) -> None:
        note = self.sample_notes["note-dbms"]
        with self.assertRaises(ValidationError) as ctx:
            generate_summary_and_concepts(
                note,
                llm_client=lambda _: "Sure! Here is your summary: {broken: json",
                storage=self.storage,
            )
        self.assertIn("invalid output", str(ctx.exception).lower())

    # TEST CASE 8
    def test_08_missing_summary_concepts_and_flashcard_fields(self) -> None:
        note = self.sample_notes["note-os"]

        # Missing summary
        with self.assertRaises(ValidationError) as ctx_sum:
            generate_summary_and_concepts(
                note,
                llm_client=lambda _: json.dumps({"keyConcepts": [{"term": "PCB", "description": "Process info"}]}),
                storage=self.storage,
            )
        self.assertIn("summary", str(ctx_sum.exception).lower())

        # Missing keyConcepts
        with self.assertRaises(ValidationError) as ctx_con:
            generate_summary_and_concepts(
                note,
                llm_client=lambda _: json.dumps({"summary": "Valid summary."}),
                storage=self.storage,
            )
        self.assertIn("keyconcepts", str(ctx_con.exception).lower())

        # Missing flashcard fields (8 items provided, 2 missing 'back' -> only 6 valid -> rejected)
        cards = [{"id": f"fc-{i}", "front": f"Q{i}", "back": f"A{i}", "topic": "OS"} for i in range(1, 7)]
        cards.append({"id": "fc-7", "front": "Q7", "topic": "OS"})
        cards.append({"id": "fc-8", "back": "A8", "topic": "OS"})
        with self.assertRaises(ValidationError) as ctx_cards:
            generate_flashcards(
                note,
                llm_client=lambda _: json.dumps({"flashcards": cards}),
                storage=self.storage,
            )
        self.assertIn("at least 8", str(ctx_cards.exception).lower())

    # TEST CASE 9
    def test_09_fewer_than_8_flashcards_rejected_and_retried(self) -> None:
        note = self.sample_notes["note-cn"]
        seven_cards = json.dumps({
            "flashcards": [
                {"id": f"fc-{i}", "front": f"Q{i}", "back": f"A{i}", "topic": "CN"}
                for i in range(1, 8)
            ]
        })
        with self.assertRaises(ValidationError) as ctx:
            generate_flashcards(note, llm_client=lambda _: seven_cards, storage=self.storage)
        self.assertIn("received 7", str(ctx.exception).lower())

    # TEST CASE 10
    def test_10_previous_next_and_reveal_answer_interactions(self) -> None:
        cards = json.loads(_note_grounded_mock_llm("AT LEAST flashcards TCP vs UDP"))["flashcards"]
        deck = FlashcardDeckState(cards)

        self.assertEqual(deck.progress_label(), "Card 1 of 8")
        self.assertFalse(deck.revealed)

        # Previous on first card stays at Card 1
        deck.prev_card()
        self.assertEqual(deck.progress_label(), "Card 1 of 8")

        # Reveal Answer -> True, Next -> Card 2 & hides answer again
        deck.reveal()
        self.assertTrue(deck.revealed)
        deck.next_card()
        self.assertEqual(deck.progress_label(), "Card 2 of 8")
        self.assertFalse(deck.revealed)

        # Toggle reveal twice
        self.assertTrue(deck.toggle_reveal())
        self.assertFalse(deck.toggle_reveal())

        # Previous -> back to Card 1
        deck.prev_card()
        self.assertEqual(deck.progress_label(), "Card 1 of 8")

        # Navigate to end and ensure Next clamps at Card 8 of 8
        for _ in range(10):
            deck.next_card()
        self.assertEqual(deck.progress_label(), "Card 8 of 8")

    # FastAPI endpoints verification
    def test_11_fastapi_endpoints_end_to_end(self) -> None:
        try:
            from fastapi.testclient import TestClient
            import api as sv_api
        except ImportError as exc:
            self.skipTest(f"FastAPI not installed in current interpreter: {exc}")

        client = TestClient(sv_api.app)

        health = client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["status"], "ok")

        samples = client.get("/notes/samples")
        self.assertEqual(samples.status_code, 200)
        self.assertEqual(len(samples.json()["notes"]), 3)

        # Verify HTTP 400 on empty note
        empty_resp = client.post("/study/flashcards", json={"note": {"content": "   "}})
        self.assertEqual(empty_resp.status_code, 400)
        self.assertIn("empty", empty_resp.json()["detail"].lower())

        # Verify summary & flashcards routes with patched LLM client
        sample_note = samples.json()["notes"][0]
        with patch.object(llm_adapter, "_discover_shared_llm_callable", return_value=_note_grounded_mock_llm):
            sum_resp = client.post("/study/summary", json={"note": sample_note, "forceRefresh": True})
            self.assertEqual(sum_resp.status_code, 200, sum_resp.text)
            self.assertIn("TCP", sum_resp.json()["material"]["summary"])

            fc_resp = client.post("/study/flashcards", json={"note": sample_note, "forceRefresh": True})
            self.assertEqual(fc_resp.status_code, 200, fc_resp.text)
            self.assertGreaterEqual(len(fc_resp.json()["material"]["flashcards"]), 8)


if __name__ == "__main__":
    unittest.main()
