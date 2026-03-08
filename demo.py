"""
rmbr Live Demo Script

Usage:
  python demo.py baseline     # Run agent WITHOUT rmbr (show the problem)
  python demo.py learn 5      # Run agent WITH rmbr 5 times (build knowledge)
  python demo.py optimized    # Run agent WITH rmbr (show the payoff)
  python demo.py compare      # Full: baseline → learn → optimized → print comparison

Have the dashboard open at http://localhost:8000 while running!
"""

import asyncio
import sys
import time
from dotenv import load_dotenv

load_dotenv()


DEMO_TASK = "search for 'Charmin toilet paper roll', click on the first result, and click 'Add to Cart'. Stop immediately after clicking Add to Cart — do not verify or navigate anywhere else."
DEMO_URL = "https://www.amazon.com"
DEMO_DOMAIN = "amazon.com"


async def run_agent(use_rmbr: bool, label: str = ""):
    from browser_use import Agent, Controller, Browser, ChatOpenAI

    print(f"\n{'='*60}")
    print(f"  {label or ('WITH rmbr' if use_rmbr else 'WITHOUT rmbr')}")
    print(f"  Task: {DEMO_TASK}")
    print(f"{'='*60}\n")

    if use_rmbr:
        from dombot.tools import get_controller
        from dombot.prompts import DOMBOT_SYSTEM_PROMPT
        controller = get_controller()
        full_task = f"{DOMBOT_SYSTEM_PROMPT}\n\nGo to {DEMO_URL} and {DEMO_TASK}"
    else:
        controller = Controller()
        full_task = f"Go to {DEMO_URL} and {DEMO_TASK}"

    llm = ChatOpenAI(model="gpt-4o", temperature=0)
    browser = Browser(
        headless=False,
        disable_security=True,
        minimum_wait_page_load_time=5,
        wait_for_network_idle_page_load_time=5,
        wait_between_actions=2,
    )

    agent = Agent(
        task=full_task,
        llm=llm,
        controller=controller,
        browser=browser,
    )

    start = time.time()
    try:
        history = await agent.run(max_steps=15)
        steps = len(history.history) if history else 0
        success = history.is_done() if history and hasattr(history, 'is_done') else False
    except Exception as e:
        print(f"  Error: {e}")
        steps = 0
        success = False
    elapsed = time.time() - start

    await browser.stop()

    print(f"\n  Result: {steps} steps, {elapsed:.1f}s, success={success}")
    return {"steps": steps, "time": round(elapsed, 1), "success": success}


async def demo_baseline():
    print("\n[BASELINE] Running agent WITHOUT rmbr...")
    return await run_agent(use_rmbr=False, label="BASELINE (no rmbr)")


async def demo_learn(runs: int = 5):
    print(f"\n[LEARNING] Running agent WITH rmbr {runs} times...")
    print("  Watch the dashboard — you'll see nodes appear and confidence grow!\n")
    results = []
    for i in range(runs):
        r = await run_agent(use_rmbr=True, label=f"LEARNING RUN {i+1}/{runs}")
        results.append(r)
    return results


async def demo_optimized():
    print("\n[OPTIMIZED] Running agent WITH rmbr (should be faster now)...")
    return await run_agent(use_rmbr=True, label="OPTIMIZED (with learned path)")


async def demo_compare():
    # Step 1: Baseline
    baseline = await demo_baseline()

    # Step 2: Learn
    input("\nPress Enter to start learning runs (open dashboard to watch)...")
    await demo_learn(3)

    # Step 3: Optimized
    input("\nPress Enter to run the optimized version...")
    optimized = await demo_optimized()

    # Step 4: Compare
    print(f"\n{'='*60}")
    print(f"  COMPARISON")
    print(f"{'='*60}")
    print(f"  {'Metric':<20} {'Baseline':>12} {'Optimized':>12} {'Savings':>10}")
    print(f"  {'-'*54}")

    b_steps = baseline["steps"]
    o_steps = optimized["steps"]
    step_save = f"{((b_steps - o_steps) / max(b_steps, 1)) * 100:.0f}%" if b_steps else "N/A"

    b_time = baseline["time"]
    o_time = optimized["time"]
    time_save = f"{((b_time - o_time) / max(b_time, 0.1)) * 100:.0f}%" if b_time else "N/A"

    print(f"  {'Steps':<20} {b_steps:>12} {o_steps:>12} {step_save:>10}")
    print(f"  {'Time (s)':<20} {b_time:>12.1f} {o_time:>12.1f} {time_save:>10}")
    print(f"  {'Success':<20} {str(baseline['success']):>12} {str(optimized['success']):>12}")
    print(f"{'='*60}")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return

    cmd = sys.argv[1].lower()

    if cmd == "baseline":
        asyncio.run(demo_baseline())
    elif cmd == "learn":
        runs = int(sys.argv[2]) if len(sys.argv) > 2 else 3
        asyncio.run(demo_learn(runs))
    elif cmd == "optimized":
        asyncio.run(demo_optimized())
    elif cmd == "compare":
        asyncio.run(demo_compare())
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
