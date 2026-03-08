from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import certifi
from pymongo import MongoClient

from db.config import MONGODB_URI, DB_NAME, COLLECTION_TASK_NODES
from db.embeddings import embed_task


@dataclass
class StepData:
    action: str
    target: str
    value: str | None = None
    success: bool = True


@dataclass
class OptimalPath:
    task: str
    domain: str
    confidence: float
    run_count: int
    optimal_actions: list[str]
    step_traces: list[dict[str, Any]] = field(default_factory=list)


# --- Connection ---

_collection = None


def _get_collection():
    global _collection
    if _collection is None:
        client = MongoClient(MONGODB_URI, tlsCAFile=certifi.where())
        _collection = client[DB_NAME][COLLECTION_TASK_NODES]
    return _collection


# --- Event system ---

_event_callbacks: list = []


def register_event_callback(fn):
    _event_callbacks.append(fn)


def _fire_event(event: dict):
    for cb in _event_callbacks:
        try:
            cb(event)
        except Exception:
            pass


# --- Key escaping ---

def _mongo_safe_key(sig: str) -> str:
    return sig.replace(".", "\uFF0E").replace("$", "\uFF04")


def _mongo_unsafe_key(key: str) -> str:
    return key.replace("\uFF0E", ".").replace("\uFF04", "$")


def _action_signature(step: StepData) -> str:
    if step.value:
        return f"{step.action}:{step.target}:{step.value}"
    return f"{step.action}:{step.target}"


# --- Query ---

def query_context(task: str, domain: str) -> OptimalPath | None:
    if not task or not domain:
        return None
    collection = _get_collection()
    query_embedding = embed_task(task)
    pipeline = [
        {
            "$vectorSearch": {
                "index": "task_vector_index",
                "path": "task_embedding",
                "queryVector": query_embedding,
                "numCandidates": 50,
                "limit": 5,
                "filter": {"domain": domain},
            }
        },
        {"$limit": 1},
        {
            "$project": {
                "task": 1,
                "domain": 1,
                "confidence": 1,
                "run_count": 1,
                "optimal_actions": 1,
                "step_traces": 1,
                "score": {"$meta": "vectorSearchScore"},
            }
        },
    ]
    results = list(collection.aggregate(pipeline))
    if not results:
        return None
    doc = results[0]
    return OptimalPath(
        task=doc["task"],
        domain=doc["domain"],
        confidence=doc.get("confidence", 0.0),
        run_count=doc.get("run_count", 0),
        optimal_actions=doc.get("optimal_actions", []),
        step_traces=doc.get("step_traces", []),
    )


# --- Store step ---

def store_step(task: str, domain: str, step: StepData) -> None:
    if not task or not domain:
        return
    collection = _get_collection()
    sig = _action_signature(step)
    safe_key = _mongo_safe_key(sig)
    now = datetime.now(timezone.utc)

    # Ensure document exists first
    collection.update_one(
        {"task": task, "domain": domain},
        {
            "$setOnInsert": {
                "task": task,
                "domain": domain,
                "task_embedding": embed_task(task),
                "run_count": 0,
                "confidence": 0.0,
                "optimal_actions": [],
                "_step_counts": {},
                "_success_count": 0,
                "created_at": now,
            },
            "$set": {"updated_at": now},
        },
        upsert=True,
    )

    # Then update step counts (no conflict with $setOnInsert)
    collection.update_one(
        {"task": task, "domain": domain},
        {
            "$set": {f"_step_counts.{safe_key}.signature": sig},
            "$inc": {
                f"_step_counts.{safe_key}.attempts": 1,
                f"_step_counts.{safe_key}.successes": 1 if step.success else 0,
            },
        },
    )

    _fire_event({
        "type": "step_recorded",
        "task": task,
        "domain": domain,
        "action": step.action,
        "target": step.target,
        "success": step.success,
    })


# --- Recompute optimal path ---

def _recompute_optimal_path(collection, task: str, domain: str) -> None:
    doc = collection.find_one({"task": task, "domain": domain})
    if not doc or doc.get("run_count", 0) == 0:
        return

    run_count = doc.get("run_count", 0)
    success_count = doc.get("_success_count", 0)
    step_counts = doc.get("_step_counts", {})

    step_traces = []
    for key, counts in step_counts.items():
        sig = counts.get("signature") or _mongo_unsafe_key(key)
        attempts = counts.get("attempts", 0)
        successes = counts.get("successes", 0)
        rate = successes / attempts if attempts > 0 else 0.0
        step_traces.append({
            "action_signature": sig,
            "attempt_count": attempts,
            "success_rate": round(rate, 3),
        })

    step_traces.sort(key=lambda s: (-s["success_rate"], -s["attempt_count"]))

    min_frequency = 0.5
    min_success_rate = 0.7

    optimal_actions = [
        s["action_signature"]
        for s in step_traces
        if s["attempt_count"] / max(success_count, 1) >= min_frequency
        and s["success_rate"] >= min_success_rate
    ]

    success_rate = success_count / run_count if run_count > 0 else 0.0
    volume_factor = min(1.0, run_count / 10)
    confidence = round(min(0.99, success_rate * 0.7 + volume_factor * 0.3), 3)

    collection.update_one(
        {"task": task, "domain": domain},
        {
            "$set": {
                "confidence": confidence,
                "optimal_actions": optimal_actions,
                "step_traces": step_traces,
            }
        },
    )


# --- Store trace ---

def store_trace(task: str, domain: str, trace: list[StepData], success: bool) -> None:
    if not task or not domain or not trace:
        return
    collection = _get_collection()
    now = datetime.now(timezone.utc)

    collection.update_one(
        {"task": task, "domain": domain},
        {
            "$setOnInsert": {
                "task": task,
                "domain": domain,
                "task_embedding": embed_task(task),
                "run_count": 0,
                "confidence": 0.0,
                "optimal_actions": [],
                "_step_counts": {},
                "_success_count": 0,
                "created_at": now,
            },
            "$set": {"updated_at": now},
        },
        upsert=True,
    )

    inc_ops: dict[str, Any] = {"run_count": 1}
    set_ops: dict[str, Any] = {}

    if success:
        inc_ops["_success_count"] = 1
        for step in trace:
            sig = _action_signature(step)
            key = _mongo_safe_key(sig)
            inc_ops[f"_step_counts.{key}.attempts"] = 1
            inc_ops[f"_step_counts.{key}.successes"] = 1 if step.success else 0
            set_ops[f"_step_counts.{key}.signature"] = sig

    update: dict[str, Any] = {"$inc": inc_ops}
    if set_ops:
        update["$set"] = set_ops

    collection.update_one({"task": task, "domain": domain}, update)

    _recompute_optimal_path(collection, task, domain)

    updated = collection.find_one({"task": task, "domain": domain})
    collection.update_one(
        {"task": task, "domain": domain},
        {
            "$push": {
                "_history": {
                    "timestamp": now,
                    "confidence": updated.get("confidence", 0.0),
                    "run_count": updated.get("run_count", 0),
                }
            }
        },
    )

    _fire_event({
        "type": "node_updated",
        "task": task,
        "domain": domain,
        "confidence": updated.get("confidence", 0.0),
        "run_count": updated.get("run_count", 0),
    })


# --- Read all ---

def get_all_task_nodes() -> list[dict]:
    collection = _get_collection()
    docs = list(collection.find(
        {},
        {
            "task": 1, "domain": 1, "confidence": 1,
            "run_count": 1, "optimal_actions": 1,
            "step_traces": 1, "_history": 1,
            "created_at": 1, "updated_at": 1,
        }
    ))
    for doc in docs:
        doc["_id"] = str(doc["_id"])
    return docs
