"""Ambiguity handling: asking about one document without stalling the batch.

The requirement is to pause a file, ask a specific question, and continue once
answered - never to guess a required value. Applied naively across a 53-document
batch that would mean a run blocking on question 1 while 52 documents wait, and
an operator answering questions with no idea how many are coming.

So questions are *collected* rather than blocking, and answers are *durable*:

1. An uncertain field raises a :class:`ClarificationRequest` keyed to the
   document's content hash, the field and the question text.
2. The document is left in ``Incomplete`` and reported as needing clarification.
   Every other document in the batch continues to process.
3. The question is written to ``clarification_answers.json`` with a ``null``
   answer, alongside the context needed to answer it.
4. The operator fills in the answers - in that file, or interactively with
   ``--interactive`` - and re-runs.
5. The stored answer is found by key, the field resolves, and the document
   completes. Nothing is asked twice.

Because the key includes the content hash, an answer is reused only for the
document it was given for, and is correctly invalidated if that document
changes or the question is reworded.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Sequence

from core.models import ClarificationRequest
from utils.helpers import utc_now_iso
from utils.logger import get_logger
from utils.paths import atomic_replace, ensure_dir, long_path, path_exists

logger = get_logger(__name__)

__all__ = [
    "ClarificationStore",
    "ClarificationProvider",
    "DeferredProvider",
    "InteractiveConsoleProvider",
    "ClarificationService",
]


class ClarificationStore:
    """Durable question-and-answer store, backed by one JSON file.

    The file is designed to be edited by hand. Each entry carries the question,
    the context and an ``answer`` field that starts as ``null``; filling it in
    and re-running is the whole workflow.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._entries: dict[str, dict[str, object]] = {}
        self._load()

    @property
    def path(self) -> Path:
        return self._path

    def _load(self) -> None:
        if not path_exists(self._path):
            return
        try:
            with open(long_path(self._path), "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                self._entries = {
                    key: value for key, value in loaded.items() if isinstance(value, dict)
                }
        except (OSError, json.JSONDecodeError) as exc:
            # A corrupt answers file must not stop a run; it just means no
            # answers are available yet.
            logger.warning("Could not read %s: %s", self._path.name, exc)

    def answers(self) -> dict[str, str]:
        """Every answered question, as ``key -> answer``."""
        return {
            key: str(entry["answer"])
            for key, entry in self._entries.items()
            if entry.get("answer") is not None
        }

    def answer_for(self, request: ClarificationRequest) -> str | None:
        entry = self._entries.get(request.key)
        answer = entry.get("answer") if entry else None
        return None if answer is None else str(answer)

    def record_pending(self, request: ClarificationRequest) -> None:
        """Add an unanswered question, preserving any answer already present."""
        existing = self._entries.get(request.key, {})
        if existing.get("answer") is not None:
            return

        self._entries[request.key] = {
            "answer": None,
            "question": request.question,
            "field": request.field_name,
            "record_type": request.record_type,
            "record_index": request.record_index,
            "options": list(request.options),
            "context": request.context,
            "source_file": request.source_file,
            "source_sha256": request.source_sha256,
            "first_asked_at": existing.get("first_asked_at", utc_now_iso()),
        }

    def set_answer(self, request: ClarificationRequest, answer: str) -> None:
        """Store an answer supplied interactively."""
        self.record_pending(request)
        self._entries[request.key]["answer"] = answer
        self._entries[request.key]["answered_at"] = utc_now_iso()

    def pending_count(self) -> int:
        return sum(1 for e in self._entries.values() if e.get("answer") is None)

    def pending_last_asked(self) -> str:
        """The most recent day an unanswered question was first asked.

        The store keeps a question until it is answered, whether or not the
        problem behind it still exists - so the pending count is a running
        total over the life of the archive, not a report on the last run. On
        2026-09-02 it stood at 598 while the run that had just finished raised
        none of them: every one dated from August, and the bracket fixes made
        since had already resolved them. Reading that number as "the last
        extraction left 598 problems" cost an afternoon, so the date is now
        printed beside it.
        """
        days = [str(e.get("first_asked_at") or "")[:10]
                for e in self._entries.values() if e.get("answer") is None]
        return max((d for d in days if d), default="")

    def save(self) -> None:
        """Persist the store atomically."""
        try:
            ensure_dir(self._path.parent)
            with atomic_replace(self._path) as tmp:
                with open(long_path(tmp), "w", encoding="utf-8") as handle:
                    json.dump(self._entries, handle, indent=2, ensure_ascii=False)
        except OSError as exc:
            logger.error("Could not save %s: %s", self._path.name, exc)


class ClarificationProvider(Protocol):
    """Supplies an answer to a question, or declines to."""

    def ask(self, request: ClarificationRequest) -> str | None:
        """Return an answer, or ``None`` to defer the question."""


@dataclass(slots=True)
class DeferredProvider:
    """Never asks. Used for batch runs - the default.

    Questions accumulate in the store for the operator to answer between runs,
    so a 53-document batch surfaces all its questions at once instead of
    stopping at the first.
    """

    def ask(self, request: ClarificationRequest) -> str | None:
        return None


@dataclass(slots=True)
class InteractiveConsoleProvider:
    """Asks on the console and waits. Enabled with ``--interactive``.

    An empty answer defers the question rather than storing a blank, so pressing
    Enter to skip can never fabricate a value for a required field.
    """

    def ask(self, request: ClarificationRequest) -> str | None:
        print("\n" + "=" * 72)
        print(f"Clarification needed: {request.source_file}")
        print("-" * 72)
        print(request.prompt())
        print("-" * 72)
        # Only offer to pick a number when there is something numbered to pick.
        if request.options:
            print(
                f"Enter a number (1-{len(request.options)}), type a value, "
                "or leave blank to skip this file."
            )
        else:
            print("Type the correct value, or leave blank to skip this file.")

        try:
            reply = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()  # Leave the console tidy.
            logger.info("Interactive clarification cancelled by the operator")
            return None

        if not reply:
            return None

        if request.options and reply.isdigit():
            choice = int(reply)
            if 1 <= choice <= len(request.options):
                return request.options[choice - 1]

        return reply


class ClarificationService:
    """Resolves outstanding questions using the store, then the provider."""

    def __init__(self, store: ClarificationStore, provider: ClarificationProvider) -> None:
        self._store = store
        self._provider = provider

    @property
    def store(self) -> ClarificationStore:
        return self._store

    def known_answers(self) -> dict[str, str]:
        """Answers available before extraction starts."""
        return self._store.answers()

    def resolve(self, requests: Sequence[ClarificationRequest]) -> dict[str, str]:
        """Attempt to answer *requests*, returning the answers obtained.

        Unanswered questions are recorded as pending so they appear in the
        answers file. The store is saved before returning, so questions survive
        even if the run is interrupted immediately afterwards.
        """
        resolved: dict[str, str] = {}

        for request in requests:
            if (existing := self._store.answer_for(request)) is not None:
                resolved[request.key] = existing
                continue

            answer = self._provider.ask(request)
            if answer is None:
                self._store.record_pending(request)
                logger.info(
                    "Clarification pending for %s: %s",
                    request.source_file,
                    request.question,
                    extra={
                        "event": "clarification.pending",
                        "field": request.field_name,
                        "key": request.key,
                    },
                )
                continue

            self._store.set_answer(request, answer)
            resolved[request.key] = answer
            logger.info(
                "Clarification answered for %s: %s = %r",
                request.source_file,
                request.field_name,
                answer,
                extra={"event": "clarification.answered", "key": request.key},
            )

        self._store.save()
        return resolved
