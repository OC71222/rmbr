import asyncio
import json
import logging
import os
import random
import re
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

logger = logging.getLogger("frontend.server")
app = FastAPI(title="rmbr")
_executor = ThreadPoolExecutor(max_workers=4)


# --- WebSocket Manager ---

class ConnectionManager:
    def __init__(self):
        self.connections: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.connections.append(ws)

    def disconnect(self, ws: WebSocket):
        if ws in self.connections:
            self.connections.remove(ws)

    async def broadcast(self, data: dict):
        for ws in self.connections[:]:
            try:
                await ws.send_json(data)
            except Exception:
                self.disconnect(ws)

manager = ConnectionManager()


# --- Rate Limiter ---

RATE_LIMIT = 10
RATE_WINDOW = 60
_rate_buckets: dict[str, list[float]] = {}


def _is_rate_limited(ip: str) -> bool:
    now = time.time()
    bucket = _rate_buckets.setdefault(ip, [])
    _rate_buckets[ip] = [t for t in bucket if now - t < RATE_WINDOW]
    if len(_rate_buckets[ip]) >= RATE_LIMIT:
        return True
    _rate_buckets[ip].append(now)
    return False


# --- DB Event Bridge ---

def _on_db_event(event: dict):
    try:
        loop = asyncio.get_event_loop()
        loop.create_task(manager.broadcast(event))
    except RuntimeError:
        pass


@app.on_event("startup")
async def _startup():
    try:
        from db.db import register_event_callback
        register_event_callback(_on_db_event)
    except ImportError:
        logger.info("MongoDB event bridge not available")

    if os.getenv("CONVEX_URL"):
        asyncio.create_task(_poll_convex_runs_loop())


# --- Convex Poller ---

_CONVEX_POLL_INTERVAL = 0.4
_CONVEX_RECENT_LIMIT = 50
_CONVEX_SEEN_MAX = 5000
_convex_seen: set = set()


async def _poll_convex_runs_loop():
    from dombot.convex_http import query as convex_query

    while True:
        try:
            result = await asyncio.get_event_loop().run_in_executor(
                _executor,
                lambda: convex_query("runs:listRecentRuns", {"limit": _CONVEX_RECENT_LIMIT})
            )

            if result.get("status") == "success":
                runs = result.get("data", {}).get("value", [])
                for run in runs:
                    dedup_key = (run.get("timestampMs"), run.get("traceId"))
                    if dedup_key not in _convex_seen:
                        _convex_seen.add(dedup_key)
                        await manager.broadcast({
                            "type": "trace_arrived",
                            "traceId": run.get("traceId"),
                            "task": run.get("task"),
                            "domain": run.get("domain"),
                            "success": run.get("success"),
                            "stepCount": run.get("stepCount"),
                        })

            if len(_convex_seen) > _CONVEX_SEEN_MAX:
                _convex_seen.clear()

        except Exception as e:
            logger.debug(f"Convex poll error: {e}")

        await asyncio.sleep(_CONVEX_POLL_INTERVAL)


# --- Graph API ---

@app.get("/api/graph")
async def get_graph():
    loop = asyncio.get_event_loop()
    docs = await loop.run_in_executor(_executor, _build_graph)
    return JSONResponse(docs)


def _build_graph() -> dict:
    from dombot.db import get_all_task_nodes
    docs = get_all_task_nodes()
    return _build_graph_from_docs(docs)


def _build_graph_from_docs(docs: list[dict]) -> dict:
    nodes = []
    links = []
    domains: dict[str, dict] = {}

    for doc in docs:
        task = doc.get("task", "")
        domain = doc.get("domain", "")
        confidence = doc.get("confidence", 0.0)
        run_count = doc.get("run_count", 0)

        task_id = f"task::{task.replace(' ', '_')[:60]}"
        nodes.append({
            "id": task_id,
            "type": "task",
            "label": task,
            "domain": domain,
            "confidence": confidence,
            "run_count": run_count,
            "optimal_actions": doc.get("optimal_actions", []),
            "step_traces": doc.get("step_traces", []),
        })

        if domain not in domains:
            domains[domain] = {"task_count": 0, "total_runs": 0, "conf_sum": 0.0}
        domains[domain]["task_count"] += 1
        domains[domain]["total_runs"] += run_count
        domains[domain]["conf_sum"] += confidence

    for domain, stats in domains.items():
        domain_id = f"domain::{domain}"
        avg_conf = stats["conf_sum"] / stats["task_count"] if stats["task_count"] else 0
        nodes.append({
            "id": domain_id,
            "type": "domain",
            "label": domain,
            "task_count": stats["task_count"],
            "total_runs": stats["total_runs"],
            "avg_confidence": round(avg_conf, 3),
        })

    for doc in docs:
        task = doc.get("task", "")
        domain = doc.get("domain", "")
        task_id = f"task::{task.replace(' ', '_')[:60]}"
        domain_id = f"domain::{domain}"
        links.append({
            "source": domain_id,
            "target": task_id,
            "type": "hub",
        })

    return {"nodes": nodes, "links": links}


# --- History API ---

@app.get("/api/graph/history")
async def get_graph_history():
    loop = asyncio.get_event_loop()
    docs = await loop.run_in_executor(_executor, _get_history)
    return JSONResponse({"events": docs})


def _get_history() -> list[dict]:
    from dombot.db import get_all_task_nodes
    docs = get_all_task_nodes()
    events = []
    for doc in docs:
        task = doc.get("task", "")
        domain = doc.get("domain", "")
        for h in doc.get("_history", []):
            events.append({
                "timestamp": str(h.get("timestamp", "")),
                "type": "updated",
                "task": task,
                "domain": domain,
                "confidence": h.get("confidence", 0),
                "run_count": h.get("run_count", 0),
            })
    events.sort(key=lambda e: e["timestamp"])
    return events


# --- Demo Reseed ---

@app.post("/api/admin/demo/reseed")
async def reseed_demo(request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    domain_count = min(10, max(1, body.get("domains", 9)))
    tasks_per_domain = min(200, max(1, body.get("tasksPerDomain", 12)))
    include_history = body.get("includeHistory", True)

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(
        _executor, lambda: _reseed(domain_count, tasks_per_domain, include_history)
    )
    return JSONResponse(result)


def _reseed(domain_count, tasks_per_domain, include_history):
    import certifi
    from frontend.demo_seed import generate_demo_docs
    from db.config import MONGODB_URI, DB_NAME, COLLECTION_TASK_NODES
    from pymongo import MongoClient

    docs, summary = generate_demo_docs(domain_count, tasks_per_domain, include_history)

    client = MongoClient(MONGODB_URI, tlsCAFile=certifi.where())
    collection = client[DB_NAME][COLLECTION_TASK_NODES]

    collection.delete_many({})
    if docs:
        collection.insert_many(docs)

    return {"status": "ok", **summary}


# --- Trace Ingestion ---

@app.post("/api/traces")
async def post_trace(request: Request):
    body = await request.json()
    loop = asyncio.get_event_loop()

    from dombot.trace_ingest import ingest_trace
    result = await loop.run_in_executor(
        _executor,
        lambda: ingest_trace(
            task=body.get("task", ""),
            domain=body.get("domain", ""),
            steps=body.get("steps", []),
            success=body.get("success", False),
            partial=body.get("partial", False),
            trace_id=body.get("traceId"),
            timestamp_ms=body.get("timestampMs"),
        )
    )
    return JSONResponse({"status": "ok", **result})


# --- Simulation ---

SIMULATE_TASKS = [
    ("buy running shoes on walmart", "walmart.com", [
        ("type", "search_input", "running shoes"),
        ("click", "first_result", None),
        ("click", "add_to_cart", None),
    ]),
    ("buy a monitor on amazon", "amazon.com", [
        ("type", "search_input", "monitor"),
        ("click", "first_result", None),
        ("click", "add_to_cart", None),
    ]),
    ("search for restaurants on google", "google.com", [
        ("type", "search_input", "restaurants near me"),
        ("click", "first_result", None),
        ("click", "get_directions", None),
    ]),
    ("fork a repository on github", "github.com", [
        ("type", "search_input", "awesome-project"),
        ("click", "repo_link", None),
        ("click", "fork_button", None),
    ]),
    ("buy a tv on bestbuy", "bestbuy.com", [
        ("type", "search_input", "4k tv"),
        ("click", "first_result", None),
        ("click", "add_to_cart", None),
    ]),
]


@app.post("/api/simulate")
async def simulate():
    task_name, domain, raw_steps = random.choice(SIMULATE_TASKS)
    steps = [
        {"action": a, "target": t, "value": v, "success": random.random() > 0.1}
        for a, t, v in raw_steps
    ]
    success = all(s["success"] for s in steps)

    loop = asyncio.get_event_loop()
    from dombot.trace_ingest import ingest_trace
    result = await loop.run_in_executor(
        _executor,
        lambda: ingest_trace(
            task=task_name, domain=domain, steps=steps,
            success=success, partial=not success,
        )
    )
    return JSONResponse({"status": "ok", **result})


# --- Chat ---

@app.post("/api/chat")
async def chat(request: Request):
    ip = request.client.host if request.client else "unknown"
    if _is_rate_limited(ip):
        return JSONResponse(
            {"reply": "Rate limited. Try again in a minute.", "sourceUsed": "none", "relayUsed": False},
            status_code=429,
        )

    body = await request.json()
    message = body.get("message", "")

    if not message.strip():
        return JSONResponse({"reply": "Please ask a question.", "sourceUsed": "none", "relayUsed": False})

    loop = asyncio.get_event_loop()
    from dombot.db import get_all_task_nodes
    docs = await loop.run_in_executor(_executor, get_all_task_nodes)

    metrics = _build_data_context(docs)
    reply = _build_local_insight_reply(message, metrics)

    return JSONResponse({"reply": reply, "sourceUsed": "live", "relayUsed": False})


def _build_data_context(docs: list[dict]) -> dict:
    tasks = []
    domains = set()
    total_runs = 0
    for doc in docs:
        domain = doc.get("domain", "")
        domains.add(domain)
        run_count = doc.get("run_count", 0)
        total_runs += run_count
        tasks.append({
            "task": doc.get("task", ""),
            "domain": domain,
            "confidence": doc.get("confidence", 0.0),
            "run_count": run_count,
        })
    return {
        "tasks": tasks,
        "domains": list(domains),
        "total_runs": total_runs,
        "task_count": len(tasks),
        "domain_count": len(domains),
    }


_STOPWORDS = {"the", "a", "an", "for", "on", "in", "of", "to", "and", "or",
              "is", "are", "was", "were", "what", "which", "how", "many",
              "much", "with", "about", "have", "has", "been"}


def _build_local_insight_reply(message: str, metrics: dict) -> str:
    tokens = [t for t in re.findall(r"[a-z0-9]+", message.lower())
              if t not in _STOPWORDS and len(t) >= 3]

    tasks = metrics.get("tasks", [])
    if not tasks:
        return "No task data available yet."

    scored = []
    for t in tasks:
        text = f"{t['task']} {t['domain']}".lower()
        score = sum(1 for tok in tokens if tok in text)
        if score > 0:
            scored.append((score, t))

    scored.sort(key=lambda x: (-x[0], -x[1]["run_count"]))

    if not scored:
        return (f"I have data on {metrics['task_count']} tasks across "
                f"{metrics['domain_count']} domains with {metrics['total_runs']} total runs. "
                f"Try asking about a specific domain or task.")

    top = scored[:5]
    lines = [f"Found {len(scored)} matching tasks. Top results:\n"]
    for _, t in top:
        lines.append(f"- **{t['task']}** ({t['domain']}) — "
                     f"confidence: {t['confidence']:.0%}, runs: {t['run_count']}")

    return "\n".join(lines)


# --- WebSocket ---

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(ws)


# --- Static files (MUST be last) ---

_frontend_dir = Path(__file__).parent
app.mount("/", StaticFiles(directory=str(_frontend_dir), html=True), name="frontend")
