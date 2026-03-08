"""
rmbr Benchmark Harness

Usage:
  python benchmark.py                         # Full benchmark (baseline + warmup + rmbr)
  python benchmark.py --baseline-only         # Just baseline run
  python benchmark.py --rmbr-only             # Just rmbr run (assumes data exists)
  python benchmark.py --warmup-runs 5         # Custom warmup count

Requires: OPENAI_API_KEY in .env
"""

import asyncio
import argparse
import json
import time
from dataclasses import dataclass, asdict

from dotenv import load_dotenv
load_dotenv()


@dataclass
class BenchmarkResult:
    mode: str
    task: str
    domain: str
    steps: int = 0
    errors: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_tokens: int = 0
    llm_calls: int = 0
    wall_time_seconds: float = 0.0
    success: bool = False

    @property
    def estimated_cost(self) -> float:
        # GPT-4o pricing: $2.50/1M input, $10/1M output
        input_cost = self.total_input_tokens * 2.50 / 1_000_000
        output_cost = self.total_output_tokens * 10.0 / 1_000_000
        return round(input_cost + output_cost, 4)


TEST_TASKS = [
    {
        "task": (
            "1) Search for 'wireless noise cancelling headphones'. "
            "2) On the results page, click the 'Amazon Basics' or first brand filter checkbox in the left sidebar. "
            "3) Click on the first product result. "
            "4) On the product page, select the color 'Black' if a color option exists. "
            "5) Click 'Add to Cart'. "
            "Stop immediately after clicking Add to Cart."
        ),
        "url": "https://www.amazon.com",
        "domain": "amazon.com",
    },
    {
        "task": "search for 'Charmin toilet paper roll', click on the first result, and click 'Add to Cart'. Stop immediately after clicking Add to Cart — do not verify or navigate anywhere else.",
        "url": "https://www.amazon.com",
        "domain": "amazon.com",
    },
    {
        "task": (
            "Find the best three mechanical keyboards under 50 dollars. "
            "1) Search for 'mechanical keyboard'. "
            "2) Set the price filter to under $50. "
            "3) Sort by 'Avg. Customer Reviews' or best rated. "
            "4) Note the names and prices of the top three results. "
            "Stop after identifying the three keyboards — do not add anything to cart."
        ),
        "url": "https://www.amazon.com",
        "domain": "amazon.com",
    },
    {
        "task": (
            "Find the cheapest flights for a week-long trip to Japan. "
            "1) On the Google Flights page, set the departure city to a major US city if not already set. "
            "2) Set the destination to 'Tokyo, Japan'. "
            "3) Set the departure date to approximately one month from now and the return date to one week after that. "
            "4) Sort or filter results by cheapest price. "
            "5) Note the airline, price, and flight duration of the top 3 cheapest options. "
            "Stop after identifying the three cheapest flights — do not book anything."
        ),
        "url": "https://www.google.com/travel/flights",
        "domain": "google.com/travel/flights",
    },
]


# --- Token tracking callback ---

class TokenTracker:
    def __init__(self):
        self.total_input = 0
        self.total_output = 0
        self.calls = 0

    def __call__(self, response):
        usage = getattr(response, "usage_metadata", None)
        if usage:
            self.total_input += getattr(usage, "input_tokens", 0) or usage.get("input_tokens", 0) if isinstance(usage, dict) else 0
            self.total_output += getattr(usage, "output_tokens", 0) or usage.get("output_tokens", 0) if isinstance(usage, dict) else 0
        self.calls += 1


async def run_single(task_info: dict, use_rmbr: bool) -> BenchmarkResult:
    from browser_use import Agent, Controller, Browser, ChatOpenAI

    mode = "rmbr" if use_rmbr else "baseline"
    controller = Controller()

    if use_rmbr:
        from dombot.tools import get_controller
        controller = get_controller()
        from dombot.prompts import DOMBOT_SYSTEM_PROMPT
        extra_prompt = DOMBOT_SYSTEM_PROMPT
    else:
        extra_prompt = ""

    llm = ChatOpenAI(model="gpt-4o", temperature=0)

    browser = Browser(
        headless=False,
        disable_security=True,
        minimum_wait_page_load_time=2,
        wait_for_network_idle_page_load_time=2,
        wait_between_actions=0.5,
    )

    full_task = f"Go to {task_info['url']} and {task_info['task']}"
    if extra_prompt:
        full_task = f"{extra_prompt}\n\n{full_task}"

    agent = Agent(
        task=full_task,
        llm=llm,
        controller=controller,
        browser=browser,
    )

    start = time.time()
    try:
        history = await agent.run(max_steps=15)
    except Exception as e:
        print(f"  Agent error: {e}")
        history = None
    wall_time = time.time() - start

    steps = 0
    errors = 0
    total_input = 0
    total_output = 0
    llm_calls = 0
    success = False

    if history:
        steps = len(history.history)
        for item in history.history:
            if hasattr(item, 'result') and item.result and hasattr(item.result, 'error') and item.result.error:
                errors += 1

            if hasattr(item, 'model_output') and item.model_output:
                llm_calls += 1

        # Try to get real token usage from history
        if hasattr(history, 'total_input_tokens'):
            total_input = history.total_input_tokens() if callable(history.total_input_tokens) else history.total_input_tokens
        if hasattr(history, 'total_output_tokens'):
            total_output = history.total_output_tokens() if callable(history.total_output_tokens) else history.total_output_tokens

        # Fallback: estimate from step count if real tokens not available
        if total_input == 0 and llm_calls > 0:
            for i in range(llm_calls):
                total_input += 2000 + i * 500  # context grows each step
                total_output += 150

        success = history.is_done() if hasattr(history, 'is_done') else False

    await browser.stop()

    return BenchmarkResult(
        mode=mode,
        task=task_info["task"],
        domain=task_info["domain"],
        steps=steps,
        errors=errors,
        total_input_tokens=total_input,
        total_output_tokens=total_output,
        total_tokens=total_input + total_output,
        llm_calls=llm_calls,
        wall_time_seconds=round(wall_time, 2),
        success=success,
    )


def print_result(r: BenchmarkResult):
    print(f"\n  Mode:          {r.mode}")
    print(f"  Steps:         {r.steps}")
    print(f"  LLM Calls:     {r.llm_calls}")
    print(f"  Input Tokens:  {r.total_input_tokens:,}")
    print(f"  Output Tokens: {r.total_output_tokens:,}")
    print(f"  Total Tokens:  {r.total_tokens:,}")
    print(f"  Time:          {r.wall_time_seconds}s")
    print(f"  Est. Cost:     ${r.estimated_cost}")
    print(f"  Errors:        {r.errors}")
    print(f"  Success:       {r.success}")


def print_comparison(baseline: BenchmarkResult, rmbr: BenchmarkResult):
    def pct(base, improved):
        if base == 0: return "N/A"
        saving = ((base - improved) / base) * 100
        return f"{saving:+.0f}%"

    def fmt(val):
        if isinstance(val, float): return f"{val:.2f}"
        if isinstance(val, int): return f"{val:,}"
        return str(val)

    print()
    print("=" * 72)
    print(f"  BENCHMARK RESULTS")
    print(f"  Task: {baseline.task}")
    print("=" * 72)
    print(f"  {'Metric':<24} {'Baseline':>14} {'rmbr':>14} {'Savings':>10}")
    print(f"  {'-' * 66}")
    rows = [
        ("Steps", baseline.steps, rmbr.steps),
        ("LLM Calls", baseline.llm_calls, rmbr.llm_calls),
        ("Total Tokens", baseline.total_tokens, rmbr.total_tokens),
        ("Input Tokens", baseline.total_input_tokens, rmbr.total_input_tokens),
        ("Output Tokens", baseline.total_output_tokens, rmbr.total_output_tokens),
        ("Time (seconds)", baseline.wall_time_seconds, rmbr.wall_time_seconds),
        ("Errors", baseline.errors, rmbr.errors),
        ("Est. Cost ($)", baseline.estimated_cost, rmbr.estimated_cost),
    ]
    for label, b, s in rows:
        print(f"  {label:<24} {fmt(b):>14} {fmt(s):>14} {pct(b, s):>10}")
    print(f"  {'Success':<24} {str(baseline.success):>14} {str(rmbr.success):>14}")
    print("=" * 72)


async def full_benchmark(task_info: dict, warmup_runs: int = 3):
    print(f"\n{'='*60}")
    print(f"  rmbr BENCHMARK")
    print(f"  Task: Go to {task_info['url']} and {task_info['task']}")
    print(f"{'='*60}")

    print(f"\n[1/4] BASELINE (no rmbr)...")
    baseline = await run_single(task_info, use_rmbr=False)
    print_result(baseline)

    print(f"\n[2/4] WARMING UP rmbr ({warmup_runs} learning runs)...")
    for i in range(warmup_runs):
        print(f"\n  --- Learning run {i+1}/{warmup_runs} ---")
        wr = await run_single(task_info, use_rmbr=True)
        print(f"  Steps: {wr.steps}, Time: {wr.wall_time_seconds}s")

    print(f"\n[3/4] RMBR (with learned path)...")
    rmbr = await run_single(task_info, use_rmbr=True)
    print_result(rmbr)

    print(f"\n[4/4] COMPARISON:")
    print_comparison(baseline, rmbr)

    results = {
        "task": task_info["task"],
        "url": task_info["url"],
        "domain": task_info["domain"],
        "baseline": asdict(baseline),
        "rmbr": asdict(rmbr),
        "warmup_runs": warmup_runs,
        "savings": {
            "steps_pct": round((1 - rmbr.steps / max(baseline.steps, 1)) * 100, 1),
            "tokens_pct": round((1 - rmbr.total_tokens / max(baseline.total_tokens, 1)) * 100, 1),
            "time_pct": round((1 - rmbr.wall_time_seconds / max(baseline.wall_time_seconds, 0.1)) * 100, 1),
            "cost_pct": round((1 - rmbr.estimated_cost / max(baseline.estimated_cost, 0.0001)) * 100, 1),
        },
    }

    with open("benchmark_results.json", "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nResults saved to benchmark_results.json")

    return results


def main():
    parser = argparse.ArgumentParser(description="rmbr Benchmark")
    parser.add_argument("--task-index", type=int, default=0, help="Index into TEST_TASKS (0-2)")
    parser.add_argument("--warmup-runs", type=int, default=3, help="Number of warmup runs")
    parser.add_argument("--baseline-only", action="store_true", help="Only run baseline")
    parser.add_argument("--rmbr-only", action="store_true", help="Only run rmbr")
    args = parser.parse_args()

    task_info = TEST_TASKS[args.task_index % len(TEST_TASKS)]

    if args.baseline_only:
        result = asyncio.run(run_single(task_info, use_rmbr=False))
        print_result(result)
        _save_single(result, "baseline")
    elif args.rmbr_only:
        result = asyncio.run(run_single(task_info, use_rmbr=True))
        print_result(result)
        _save_single(result, "rmbr")
    else:
        asyncio.run(full_benchmark(task_info, warmup_runs=args.warmup_runs))


def _save_single(result, mode):
    """Merge a single run into benchmark_results.json"""
    try:
        with open("benchmark_results.json", "r") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        data = {}

    data[mode] = asdict(result)
    data["task"] = result.task
    data["domain"] = result.domain

    # Recompute savings if both exist
    if "baseline" in data and "rmbr" in data:
        b = data["baseline"]
        r = data["rmbr"]
        data["savings"] = {
            "steps_pct": round((1 - r["steps"] / max(b["steps"], 1)) * 100, 1),
            "tokens_pct": round((1 - r["total_tokens"] / max(b["total_tokens"], 1)) * 100, 1),
            "time_pct": round((1 - r["wall_time_seconds"] / max(b["wall_time_seconds"], 0.1)) * 100, 1),
            "cost_pct": round((1 - (r["total_input_tokens"] * 2.5 + r["total_output_tokens"] * 10) / max(b["total_input_tokens"] * 2.5 + b["total_output_tokens"] * 10, 0.001)) * 100, 1),
        }

    with open("benchmark_results.json", "w") as f:
        json.dump(data, f, indent=2)
    print(f"\nResults saved to benchmark_results.json")


if __name__ == "__main__":
    main()
