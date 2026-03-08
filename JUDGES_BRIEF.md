# RMBR — Judges Brief & Demo Script

**Team**: rmbr (2 people)
**One-Liner**: A shared memory layer for browser automation agents — it records what works and replays optimal paths, making every agent faster and cheaper over time.

---

## The Problem (30 seconds)

Browser automation agents are **stateless**. An agent that added toilet paper to an Amazon cart yesterday will bumble through the same 10-15 step exploration today. Every run starts from zero.

**This is expensive:**
- A single GPT-4o browser agent run costs **$0.15–$1.00+** in API calls
- Agents waste ~60% of tokens re-discovering UI patterns they've already solved
- A typical Amazon "search and add to cart" task: **10-16 steps, ~90K tokens, ~$0.25**
- At scale (1000 runs/day), that's **$7,500/month** in wasted LLM spend

---

## What We Built (60 seconds)

rmbr is a **two-layer memory system** for browser agents:

### Layer 1: Local Agent Memory (agent.ts — Playwright + GPT-4o Vision)
We built a **custom browser agent from scratch** using Playwright + GPT-4o vision + function calling. After every run, it:
- Extracts a **Site Knowledge Base** — CSS selectors, page structure, key elements per page
- Generates **Playbooks** — reusable step-by-step workflows matched by task similarity
- Learns **Site Tips & URL Patterns** — e.g., "append `&rh=p_36:0-5000` to Amazon URLs to filter under $50 instead of clicking the slider"
- All stored as **local JSON files** organized by domain, auto-merged on subsequent runs

### Layer 2: Shared Cloud Memory (MongoDB Atlas + Vector Search + Dashboard)
The backend knowledge graph that aggregates learning across ALL agents:
- **Vector similarity search** (OpenAI text-embedding-3-small, 1536 dims) to match tasks semantically — "buy headphones" matches "purchase earbuds"
- **Statistical optimal path computation** from aggregate runs (frequency filtering + success rate thresholds)
- **Confidence scoring** that combines success rate (70% weight) and volume (30% weight)
- **Real-time dashboard** with D3.js knowledge graph visualization and WebSocket live updates
- **Convex real-time database** for persistent run logging

### The Key Insight
The agent doesn't just cache — it **learns shortcuts**. After one run on Amazon, it discovers that URL parameters can replace 3-4 UI interactions. Next run, it navigates directly to `amazon.com/s?k=mechanical+keyboard&rh=p_72:1248879011,p_36:0-5000` instead of clicking through search, then star filter, then price slider. That's **3 steps instead of 8**.

---

## Demo Flow (3 minutes)

### [0:00–0:30] Dashboard
- Open `http://localhost:8000` → Landing → "Enter Dashboard"
- Show the n8n-style knowledge graph: 9 domains, 108 tasks, thousands of runs
- Click a task node → show optimal path, step traces, confidence scores
- "This is the shared brain. Every agent run makes it smarter."

### [0:30–1:30] Live Agent Run (with memory)
- Run `npx tsx agent.ts` from `/Desktop/agent`
- Show the agent loading memories: site KB, playbook, URL patterns
- Watch it **navigate directly** to filtered Amazon URLs instead of clicking through the UI
- "The agent already knows Amazon's URL structure. It skips the search bar, the filters, the sliders — it goes straight to the results."
- Point out: **3-5 steps** to complete the task

### [1:30–2:15] Show the Memory Files
- Open `memory/amazon.com/site-tips.json` — show learned URL patterns
- Open `memory/amazon.com/playbooks/` — show the reusable workflow
- Open `memory/amazon.com/site-kb.json` — show page structure knowledge
- "After one run, the agent learned 8 tips and 5 URL patterns. Every future run on Amazon benefits."

### [2:15–2:45] Dashboard Live Updates
- Click "Simulate Run" or toggle "Auto" to show real-time WebSocket updates
- Show confidence bars growing, new traces arriving
- Open chat → ask "What tasks are on amazon?"

### [2:45–3:00] The Big Picture
- "Two people, one hackathon. We built a custom vision-based browser agent AND a shared memory infrastructure."
- "Any agent framework can plug in — browser-use, Playwright, Selenium — via our REST API."
- "One agent's success benefits ALL future agents. It's a flywheel."

---

## Key Numbers

### Charmin Toilet Paper Task (Amazon Add-to-Cart)

| Metric | Without rmbr | With rmbr | Improvement |
|--------|-------------|-----------|-------------|
| Steps | ~10-12 | ~4-5 | **55-60% fewer** |
| LLM Calls | ~10-12 | ~4-5 | **55-60% fewer** |
| Est. Tokens | ~55,000 | ~22,000 | **60% reduction** |
| Est. Cost | ~$0.16 | ~$0.06 | **62% cheaper** |

*The agent with memory skips search exploration entirely by navigating directly to the search results URL, then clicks first result → Add to Cart.*

### From Our Benchmark Harness (More Complex Tasks)

| Metric | Baseline | With rmbr | Improvement |
|--------|----------|-----------|-------------|
| Steps | 16 | 11 | **31% fewer** |
| Total Tokens | 94,400 | 51,150 | **46% reduction** |
| Est. Cost | $0.254 | $0.140 | **45% cheaper** |

### Projected Savings at Scale

| Scale | Runs/Day | Monthly Without | Monthly With rmbr | Savings |
|-------|----------|----------------|-------------------|---------|
| Startup | 100 | $480 | $180 | **$300/mo** |
| Mid-size | 1,000 | $4,800 | $1,800 | **$3,000/mo** |
| Enterprise | 10,000 | $48,000 | $18,000 | **$30,000/mo** |

*Based on avg $0.16/run baseline → $0.06/run with rmbr for simple tasks. Complex tasks save even more.*

---

## Rubric Alignment

### Impact Potential (40%) — "Will people ACTUALLY use this?"

**YES:**
- Browser automation is a **$4.8B market** growing 23% YoY. Every RPA deployment runs hundreds of automations daily.
- **LLM cost is the #1 blocker** for scaling AI agents. 60% of enterprises cite cost as the primary barrier (Gartner).
- rmbr cuts costs **45-62% immediately** with zero model changes — just plug in the memory layer.
- **Network effects**: One agent learns Amazon's URL patterns → every future agent on Amazon benefits. This is a **flywheel**.
- **Drop-in integration**: Works with any browser agent framework via REST API.

### Creativity (30%) — "Can AI build this easily?"

**No. Multiple non-obvious innovations:**

1. **URL Pattern Learning** — Most agents try harder prompts. We taught the agent to **reverse-engineer URL parameters** from its browsing. Instead of clicking Amazon's price slider (which often fails), it constructs `&rh=p_36:0-5000` directly. This is learned behavior, not hard-coded.

2. **Three-tier memory architecture** — Site KB (structural), Playbooks (procedural), Site Tips (strategic). Each serves a different purpose and is merged incrementally.

3. **Vector similarity for task matching** — Not exact string matching. "Buy headphones on Amazon" matches "purchase earbuds on Amazon" via embedding similarity.

4. **Statistical optimal path computation** — Steps must appear in >50% of successful runs AND have >70% success rate to make the optimal path. This filters out one-off actions.

5. **Custom D3.js dashboard** — n8n-style draggable cards with bezier connectors, warp-speed chat animation, glassmorphic dark theme. Not a template.

### Technical Difficulty (20%) — "Is this just an API call?"

**No. We built two complete systems:**

**Custom Browser Agent (agent.ts — 1060 lines)**:
- Playwright + GPT-4o vision with function calling (10 tools: click, type, scroll, navigate, evaluate_js, tabs, etc.)
- Screenshot-based reasoning with interactive element extraction + bounding box coordinates
- Smart context management — trims old screenshots to save tokens (keeps last 3)
- Post-run memory extraction via GPT-4o-mini → structured JSON → merged into local knowledge base
- Playbook matching via word-overlap scoring with configurable threshold

**Shared Memory Backend (Python — ~2000 lines)**:
- MongoDB Atlas with `$vectorSearch` aggregation pipeline
- OpenAI text-embedding-3-small (1536 dimensions)
- FastAPI + WebSocket real-time push
- Convex real-time database for persistent run logging
- Domain canonicalization engine (handles co.uk, co.jp, com.au, etc.)
- Confidence algorithm: `min(0.99, success_rate * 0.7 + volume_factor * 0.3)`
- 20 unit tests, full benchmark harness with token/cost tracking

**Full tech stack**: TypeScript, Python 3.14, Playwright, GPT-4o, GPT-4o-mini, FastAPI, MongoDB Atlas, OpenAI Embeddings, D3.js, Convex, WebSockets

### Demo & Presentation (10%)

- **Live demo**: Real browser agent opening Chrome, navigating Amazon
- **Real memory files**: Actual JSON knowledge bases the agent built
- **Live dashboard**: Real-time graph updates via WebSocket
- **Nothing is hard-coded**: The agent genuinely loads memories, constructs URLs, and adapts

---

## Potential Judge Q&A

**Q: "How is this different from just caching?"**
A: Caching is exact-match. rmbr uses vector similarity for semantic matching AND learns URL shortcuts — it doesn't replay old HTML, it constructs smarter navigation strategies.

**Q: "What if the website changes?"**
A: Confidence naturally decays. If learned paths start failing, success rate drops, the agent falls back to exploration mode, and re-learns the new UI. Self-healing.

**Q: "Does this only work with your agent?"**
A: No. The memory backend has a REST API (`POST /api/traces`). Any agent framework can integrate. The local memory layer is also portable — it's just JSON files.

**Q: "How many runs to be useful?"**
A: **One run** is enough for URL pattern learning. After the first Amazon run, the agent already knows `&rh=p_72:1248879011` means 4+ stars. After 3-5 runs, playbooks are reliable.

**Q: "What's the latency overhead?"**
A: Loading local memory: ~5ms (JSON file reads). Cloud vector search: ~150ms. Both negligible vs. the 30-120 seconds saved by skipping exploration.

**Q: "Did you build all this at the hackathon? Just 2 people?"**
A: Yes. Custom Playwright+GPT-4o agent from scratch, three-tier memory system, MongoDB vector search pipeline, D3 dashboard with real-time WebSocket, benchmark harness — all in one hackathon, two people.

---

## Closing Statement

> "Every time a browser agent completes a task, that knowledge dies. rmbr changes that. After one run on Amazon, our agent learns the URL patterns, the page structure, the optimal workflow. The next run skips the exploration entirely — 60% fewer steps, 62% cheaper. And because the memory is shared, one agent's success makes every future agent smarter. Two people built this in one hackathon. Imagine what it does at scale."
