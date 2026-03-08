import logging
from dombot.convex_http import mutation

logger = logging.getLogger("dombot.convex_logger")


def log_run_summary_to_convex(
    *,
    trace_id: str,
    task: str,
    domain: str,
    success: bool,
    partial: bool,
    step_count: int,
    successful_steps: int,
    failed_steps: int,
    timestamp_ms: int,
) -> None:
    try:
        mutation("runs:insertRun", {
            "traceId": trace_id,
            "task": task,
            "domain": domain,
            "success": success,
            "partial": partial,
            "stepCount": step_count,
            "successfulSteps": successful_steps,
            "failedSteps": failed_steps,
            "timestampMs": timestamp_ms,
        })

        mutation("taskStats:upsertTaskStats", {
            "task": task,
            "domain": domain,
            "success": success,
            "nowMs": timestamp_ms,
        })

    except Exception as e:
        logger.debug(f"Convex logging failed (non-fatal): {e}")
