import os
import logging

logger = logging.getLogger("dombot")

DOMBOT_DB_BACKEND = os.getenv("DOMBOT_DB_BACKEND", "auto")

_backend = None
_real_db = None


def _resolve_backend():
    global _backend, _real_db

    if DOMBOT_DB_BACKEND == "mock":
        _backend = "mock"
        logger.info("DomBot backend: mock (forced)")
        return

    try:
        import db.db as real_db_module
        _real_db = real_db_module
        _backend = "mongo"
        logger.info("DomBot backend: mongo")
    except Exception as e:
        if DOMBOT_DB_BACKEND == "mongo":
            raise RuntimeError(f"MongoDB required but unavailable: {e}")
        _backend = "mock"
        logger.info(f"DomBot backend: mock (MongoDB unavailable: {e})")


_resolve_backend()


# --- Mock backend ---

_mock_store: dict[tuple[str, str], dict] = {}
_mock_step_log: list[dict] = []


def _mock_query_context(task: str, domain: str):
    from db.db import OptimalPath

    key = (task.lower().strip(), domain.lower().strip())
    if key in _mock_store:
        doc = _mock_store[key]
        return OptimalPath(
            task=doc["task"],
            domain=doc["domain"],
            confidence=doc.get("confidence", 0.0),
            run_count=doc.get("run_count", 0),
            optimal_actions=doc.get("optimal_actions", []),
            step_traces=doc.get("step_traces", []),
        )

    task_lower = task.lower()
    domain_lower = domain.lower()
    for (stored_task, stored_domain), doc in _mock_store.items():
        if domain_lower in stored_domain and task_lower in stored_task:
            return OptimalPath(
                task=doc["task"],
                domain=doc["domain"],
                confidence=doc.get("confidence", 0.0),
                run_count=doc.get("run_count", 0),
                optimal_actions=doc.get("optimal_actions", []),
                step_traces=doc.get("step_traces", []),
            )

    return None


def _mock_store_step(task: str, domain: str, step: dict):
    _mock_step_log.append({"task": task, "domain": domain, **step})


def _mock_store_trace(task: str, domain: str, trace: list, success: bool):
    key = (task.lower().strip(), domain.lower().strip())
    if key not in _mock_store:
        _mock_store[key] = {
            "task": task, "domain": domain,
            "run_count": 0, "_success_count": 0,
            "confidence": 0.0, "optimal_actions": [],
            "step_traces": [], "_step_counts": {},
        }
    doc = _mock_store[key]
    doc["run_count"] += 1
    if success:
        doc["_success_count"] += 1


# --- Public API ---

def query_context(task: str, domain: str):
    if _backend == "mongo" and _real_db:
        return _real_db.query_context(task, domain)
    return _mock_query_context(task, domain)


def store_step(task: str, domain: str, step: dict):
    if _backend == "mongo" and _real_db:
        from db.db import StepData
        step_data = StepData(
            action=step.get("action", ""),
            target=step.get("target", ""),
            value=step.get("value"),
            success=step.get("success", True),
        )
        return _real_db.store_step(task, domain, step_data)
    return _mock_store_step(task, domain, step)


def store_trace(task: str, domain: str, trace: list, success: bool):
    if _backend == "mongo" and _real_db:
        from db.db import StepData
        steps = []
        for s in trace:
            if isinstance(s, StepData):
                steps.append(s)
            else:
                steps.append(StepData(
                    action=s.get("action", ""),
                    target=s.get("target", ""),
                    value=s.get("value"),
                    success=s.get("success", True),
                ))
        return _real_db.store_trace(task, domain, steps, success)
    return _mock_store_trace(task, domain, trace, success)


def get_all_task_nodes() -> list[dict]:
    if _backend == "mongo" and _real_db:
        return _real_db.get_all_task_nodes()
    return [doc for doc in _mock_store.values()]
