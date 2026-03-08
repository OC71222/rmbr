DOMBOT_SYSTEM_PROMPT = """## rmbr Memory System

You have access to rmbr, a shared memory of optimal action paths from past agent runs.

RULES:
1. Call dombot_query ONCE at the start with your task description and domain.
2. If it returns an optimal path with high confidence (>0.8), follow those steps EXACTLY and QUICKLY. Do not deviate. Do not call dombot_report — just execute the actions as fast as possible.
3. If it returns "No prior data" or low confidence, proceed normally and call dombot_report after each action to record it for future runs.
4. Be direct — do not over-think, do not scroll to verify, do not re-check. Execute the optimal path step by step and mark done.

CRITICAL — PAGE LOADING:
- NEVER go back to the homepage or refresh the page. The page WILL load — just wait.
- If the page looks blank, partially loaded, or shows a loading spinner, do NOT navigate away. Wait for it to finish loading, then proceed with your next action.
- Do NOT use go_back, navigate to the homepage, or reload. Only move FORWARD through the task steps."""


def format_optimal_path(result) -> str:
    """Format an OptimalPath into a human-readable string for the LLM."""
    lines = [
        f"[rmbr] Found optimal path for this task on {result.domain}",
        f"Confidence: {result.confidence:.0%} ({result.run_count} successful runs)",
        "",
        "Execute these actions in order — do NOT deviate:",
    ]
    for i, action in enumerate(result.optimal_actions, 1):
        lines.append(f"  {i}. {action}")

    lines.append("")
    lines.append("Execute immediately. Do not call dombot_report. Just do these steps and mark done.")
    lines.append("IMPORTANT: If a page is loading slowly, WAIT — do NOT go back or refresh.")

    return "\n".join(lines)
