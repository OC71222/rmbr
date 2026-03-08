# rmbr — Project Context

## What is rmbr?
A shared learning layer for browser automation agents. It records optimal action paths from past runs and serves them to future agents via vector search, making them faster and cheaper over time.

## Tech Stack
- **Backend**: FastAPI + WebSocket (frontend/server.py)
- **Database**: MongoDB Atlas with vector search (db/db.py, db/config.py)
- **Embeddings**: OpenAI text-embedding-3-small, 1536 dims (db/embeddings.py)
- **Agent Integration**: browser-use 0.9.5 with custom controller actions (dombot/tools.py)
- **LLM**: GPT-4o via browser-use's ChatOpenAI
- **Frontend**: D3.js n8n-style workflow graph (frontend/app.js, frontend/style.css)
- **Real-time**: Convex for live updates (convex/)
- **Python**: 3.14, venv at ./venv

## Project Structure
```
rmbr/
├── db/
│   ├── config.py          # MongoDB URI, DB_NAME="rmbr", collection/index names
│   ├── db.py              # Core DB ops: query_context, store_step, store_trace, get_all_task_nodes
│   └── embeddings.py      # OpenAI embedding wrapper
├── dombot/
│   ├── config.py          # Env var loader
│   ├── db.py              # Facade routing to mongo or mock backend
│   ├── domain_utils.py    # URL → registrable domain canonicalization
│   ├── tools.py           # browser-use @controller.action: dombot_query, dombot_report
│   ├── prompts.py         # DOMBOT_SYSTEM_PROMPT + format_optimal_path()
│   ├── trace_ingest.py    # ingest_trace() validates/normalizes/stores
│   ├── convex_http.py     # HTTP client for Convex API
│   └── convex_logger.py   # log_run_summary_to_convex()
├── frontend/
│   ├── server.py          # FastAPI: /api/graph, /api/chat, /api/simulate, /api/traces, /ws, /api/admin/demo/reseed
│   ├── index.html         # Dashboard HTML
│   ├── app.js             # n8n-style D3 workflow graph with draggable cards + bezier connectors
│   ├── style.css          # Dark theme, glassmorphic panels, dot grid background
│   ├── chat.js            # Chat modal with warp animation
│   └── demo_seed.py       # Deterministic demo data generator (9 domains × 12 domain-specific tasks)
├── convex/
│   ├── schema.ts          # Convex tables
│   ├── runs.ts            # Run logging functions
│   └── taskStats.ts       # Task stats functions
├── tests/
│   ├── conftest.py        # Mock fixtures
│   ├── test_db.py         # 11 unit tests for DB ops
│   └── test_domain_utils.py # 9 unit tests for domain canonicalization
├── benchmark.py           # Benchmark harness: baseline vs rmbr comparison with token/time/cost tracking
├── demo.py                # Live demo script: baseline → learn → optimized modes
├── benchmark_results.json # Output from benchmark runs
├── .env                   # MONGODB_URI, OPENAI_API_KEY, CONVEX_URL, etc.
├── .env.example           # Template
├── requirements.txt       # Python deps
└── package.json           # Convex dep
```

## Key Data Flow
1. Agent starts task → calls `dombot_query(task_description, domain)`
2. `query_context()` does vector search on task_embedding to find similar past tasks
3. If found with high confidence → returns optimal_actions list
4. Agent follows the optimal path (or explores if no data)
5. After actions, `dombot_report()` calls `store_step()` to record results
6. `store_trace()` finalizes a run → `_recompute_optimal_path()` updates confidence + optimal_actions
7. WebSocket pushes updates to dashboard in real-time

## Environment Variables (.env)
```
MONGODB_URI=mongodb+srv://Recall:Recall123@cluster0.yoz2dsk.mongodb.net/rmbr?appName=Cluster0
OPENAI_API_KEY=sk-proj-t-bvGvmv1IXl... (set in .env)
CONVEX_URL=https://uncommon-labrador-374.convex.cloud
DOMBOT_DB_BACKEND=auto
```

## Running

### Server (Terminal 1)
```bash
cd ~/Desktop/projects/hackathon/rmbr
source venv/bin/activate
python -m uvicorn frontend.server:app --host 0.0.0.0 --port 8000
```
Dashboard at http://localhost:8000

### Benchmark (Terminal 2)
```bash
source venv/bin/activate
python benchmark.py                    # Full: baseline + 3 warmup + rmbr + comparison
python benchmark.py --rmbr-only        # Just rmbr run (needs pre-seeded data)
python benchmark.py --baseline-only    # Just baseline
python benchmark.py --warmup-runs 0    # Skip warmups
```

### Demo
```bash
python demo.py baseline     # Without rmbr
python demo.py learn 3      # 3 learning runs
python demo.py optimized    # With learned path
python demo.py compare      # Full comparison
```

### Reseed Dashboard Data
```bash
curl -X POST http://localhost:8000/api/admin/demo/reseed -H "Content-Type: application/json" -d '{"domains":9,"tasksPerDomain":12}'
```

## Current Demo Task
**Task**: "search for 'Charmin toilet paper roll', click on the first result, and click 'Add to Cart'. Stop immediately after clicking Add to Cart — do not verify or navigate anywhere else."
**Domain**: amazon.com
**Pre-seeded**: 25 runs, 99% confidence, 5-step optimal path

## Known Issues
- Amazon sometimes blocks headless browsers → Browser configured with `headless=False`, `disable_security=True`, `minimum_wait_page_load_time=3`
- browser-use 0.9.5 actions need plain function params (not Pydantic model as first arg)
- Browser.stop() not Browser.close()
- MongoDB vector search index (`task_vector_index`) needs to be created manually on Atlas for live vector search via query_context
- Token counting uses fallback estimates (real token tracking from browser-use history is unreliable)
- SSL warnings on browser extension downloads are harmless noise

## Confidence Formula
```
success_rate = success_count / run_count
volume_factor = min(1.0, run_count / 10)
confidence = min(0.99, success_rate * 0.7 + volume_factor * 0.3)
```

## Pre-seeding Optimal Path
```python
from dotenv import load_dotenv; load_dotenv()
from db.db import _get_collection, StepData, store_trace

task = "your task description"
domain = "amazon.com"
trace = [
    StepData(action='click', target='search bar'),
    StepData(action='type', target='search bar', value='query'),
    # ... more steps
]
for i in range(25):
    store_trace(task, domain, trace, success=True)

# Fix action order:
_get_collection().update_one({'task': task, 'domain': domain}, {'$set': {
    'optimal_actions': ['step1', 'step2', 'step3']
}})
```
