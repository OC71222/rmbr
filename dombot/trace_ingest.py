import time
import uuid
import logging

from dombot.domain_utils import canonicalize_domain
from dombot.db import store_trace

logger = logging.getLogger("dombot")


def ingest_trace(*, task, domain, steps, success, partial=False,
                 trace_id=None, timestamp_ms=None) -> dict:
    if not task or not isinstance(task, str) or not task.strip():
        raise ValueError("task must be a non-empty string")
    if not domain or not isinstance(domain, str) or not domain.strip():
        raise ValueError("domain must be a non-empty string")
    if not steps or not isinstance(steps, list) or len(steps) == 0:
        raise ValueError("steps must be a non-empty list")

    normalized_domain = canonicalize_domain(domain) or domain.strip().lower()
    resolved_trace_id = trace_id or str(uuid.uuid4())
    resolved_timestamp = timestamp_ms or int(time.time() * 1000)

    normalized_steps = []
    for s in steps:
        if hasattr(s, "action"):
            action = s.action
            target = s.target
            value = getattr(s, "value", None)
            step_success = getattr(s, "success", True)
        else:
            action = s.get("action", "")
            target = s.get("target", "")
            value = s.get("value")
            step_success = s.get("success", True)

        if not action or not isinstance(action, str) or not action.strip():
            continue
        if not target or not isinstance(target, str) or not target.strip():
            continue

        normalized_steps.append({
            "action": action.strip(),
            "target": target.strip(),
            "value": str(value).strip() if value else None,
            "success": bool(step_success),
        })

    if not normalized_steps:
        raise ValueError("No valid steps after normalization")

    store_trace(
        task=task.strip(),
        domain=normalized_domain,
        trace=normalized_steps,
        success=bool(success),
    )

    try:
        from dombot.convex_logger import log_run_summary_to_convex
        successful_steps = sum(1 for s in normalized_steps if s["success"])
        failed_steps = len(normalized_steps) - successful_steps
        log_run_summary_to_convex(
            trace_id=resolved_trace_id,
            task=task.strip(),
            domain=normalized_domain,
            success=bool(success),
            partial=bool(partial),
            step_count=len(normalized_steps),
            successful_steps=successful_steps,
            failed_steps=failed_steps,
            timestamp_ms=resolved_timestamp,
        )
    except Exception as e:
        logger.debug(f"Convex logging skipped: {e}")

    return {
        "trace_id": resolved_trace_id,
        "task": task.strip(),
        "domain": normalized_domain,
        "success": bool(success),
        "partial": bool(partial),
        "step_count": len(normalized_steps),
        "timestamp_ms": resolved_timestamp,
    }
