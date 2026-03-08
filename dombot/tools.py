import logging

from browser_use import ActionResult, Controller

from dombot.domain_utils import canonicalize_domain
from dombot.db import query_context
from dombot.prompts import format_optimal_path

logger = logging.getLogger("dombot")
controller = Controller()


@controller.action("Query rmbr for optimal path before starting a task on a website")
async def dombot_query(task_description: str, domain: str) -> ActionResult:
    domain = canonicalize_domain(domain) or domain

    logger.info(f">>> dombot_query called | task={task_description} domain={domain}")

    result = query_context(task_description, domain)

    if result and result.optimal_actions:
        content = format_optimal_path(result)
    else:
        content = (
            "[rmbr] No prior data for this task on this domain.\n"
            "Proceed normally — your actions will be recorded for future runs."
        )

    return ActionResult(extracted_content=content)


@controller.action("Report action result to rmbr after each significant action")
async def dombot_report(
    task_description: str,
    action_taken: str,
    target_element: str,
    success: bool,
    current_url: str,
    notes: str = "",
) -> ActionResult:
    domain = ""
    if current_url:
        domain = canonicalize_domain(current_url)
        if not domain:
            try:
                from urllib.parse import urlsplit
                host = urlsplit(current_url).hostname or ""
                domain = canonicalize_domain(host)
            except Exception:
                pass

    logger.info(
        f">>> dombot_report | task={task_description} action={action_taken} "
        f"target={target_element} success={success} domain={domain}"
    )

    from dombot.db import store_step
    store_step(task_description, domain, {
        "action": action_taken,
        "target": target_element,
        "success": success,
        "url": current_url,
        "notes": notes,
    })

    return ActionResult(extracted_content="[rmbr] Step recorded.")


def get_controller() -> Controller:
    """Return the controller with rmbr tools registered."""
    return controller
