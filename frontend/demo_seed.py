import random
import math
from datetime import datetime, timezone, timedelta

DEFAULT_DOMAINS = [
    "walmart.com", "amazon.com", "google.com", "github.com",
    "x.com", "linkedin.com", "target.com",
    "bestbuy.com", "ebay.com",
]

EMBEDDING_DIMENSIONS = 1536

RUN_COUNTS = [1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 3]

DOMAIN_INTENTS = {
    "walmart.com": [
        "search for groceries", "find electronics deals", "browse home furniture",
        "order pharmacy refill", "check store pickup availability", "compare TV prices",
        "add items to cart", "apply coupon code", "schedule grocery delivery",
        "browse weekly ad", "find clearance items", "check order status",
    ],
    "amazon.com": [
        "search for headphones", "compare laptop prices", "buy a gift card",
        "track a package", "subscribe to item", "leave a product review",
        "add to wishlist", "check lightning deals", "browse recommendations",
        "manage subscribe and save", "find warehouse deals", "reorder past purchase",
    ],
    "google.com": [
        "search for a recipe", "find local restaurants", "get directions to address",
        "search for news article", "translate a phrase", "check weather forecast",
        "find flight prices", "search academic papers", "look up word definition",
        "find nearby gas stations", "search for images", "calculate currency exchange",
    ],
    "github.com": [
        "search for a repository", "create a new issue", "open a pull request",
        "fork a repository", "review pull request changes", "star a project",
        "browse trending repos", "check CI build status", "edit a file in browser",
        "create a new repository", "search code across repos", "manage repo settings",
    ],
    "x.com": [
        "post a tweet", "search trending topics", "follow a user",
        "like and retweet a post", "send a direct message", "create a thread",
        "search for hashtag", "mute a keyword", "bookmark a tweet",
        "check notifications", "update profile bio", "browse explore page",
    ],
    "linkedin.com": [
        "search for job openings", "send a connection request", "post an article",
        "endorse a skill", "apply to a job", "message a recruiter",
        "update work experience", "browse company page", "share a post",
        "search for people", "follow a company", "check who viewed profile",
    ],
    "target.com": [
        "search for home decor", "check in-store availability", "browse weekly deals",
        "order drive-up pickup", "find baby registry", "apply circle offer",
        "browse clearance section", "add item to cart", "compare product reviews",
        "search for clothing", "check gift card balance", "schedule same-day delivery",
    ],
    "bestbuy.com": [
        "search for laptops", "compare TV specifications", "check store stock",
        "schedule geek squad repair", "browse open-box deals", "apply price match",
        "read customer reviews", "add protection plan", "find gaming accessories",
        "check order status", "browse deal of the day", "search for appliances",
    ],
    "ebay.com": [
        "search for collectibles", "place a bid on auction", "buy it now listing",
        "list an item for sale", "check seller ratings", "watch an item",
        "search for vintage items", "make an offer on listing", "track a shipment",
        "browse daily deals", "filter by condition", "find local pickup items",
    ],
}

DOMAIN_ACTIONS = {
    "walmart.com": [
        ("type", "search_bar", "product query"),
        ("click", "department_filter", None),
        ("click", "product_card", None),
        ("click", "add_to_cart", None),
        ("click", "checkout_button", None),
    ],
    "amazon.com": [
        ("type", "search_input", "item name"),
        ("click", "category_nav", None),
        ("click", "product_listing", None),
        ("click", "buy_now", None),
        ("click", "proceed_to_checkout", None),
    ],
    "google.com": [
        ("type", "search_box", "search query"),
        ("click", "search_button", None),
        ("click", "first_result", None),
        ("click", "related_search", None),
        ("click", "back_to_results", None),
    ],
    "github.com": [
        ("type", "search_input", "repo name"),
        ("click", "repo_result", None),
        ("click", "code_tab", None),
        ("click", "star_button", None),
        ("click", "fork_button", None),
    ],
    "x.com": [
        ("click", "compose_button", None),
        ("type", "tweet_input", "tweet text"),
        ("click", "post_button", None),
        ("click", "notification_tab", None),
        ("click", "profile_link", None),
    ],
    "linkedin.com": [
        ("type", "search_bar", "job title"),
        ("click", "search_result", None),
        ("click", "connect_button", None),
        ("click", "message_button", None),
        ("click", "apply_button", None),
    ],
    "target.com": [
        ("type", "search_input", "product name"),
        ("click", "category_filter", None),
        ("click", "product_card", None),
        ("click", "add_to_cart", None),
        ("click", "checkout_button", None),
    ],
    "bestbuy.com": [
        ("type", "search_bar", "product query"),
        ("click", "filter_panel", None),
        ("click", "product_tile", None),
        ("click", "add_to_cart", None),
        ("click", "compare_button", None),
    ],
    "ebay.com": [
        ("type", "search_box", "item keywords"),
        ("click", "filter_sidebar", None),
        ("click", "listing_card", None),
        ("click", "bid_button", None),
        ("click", "buy_it_now", None),
    ],
}


def _deterministic_embedding(seed_val: int) -> list[float]:
    rng = random.Random(seed_val)
    raw = [rng.gauss(0, 1) for _ in range(EMBEDDING_DIMENSIONS)]
    magnitude = math.sqrt(sum(x * x for x in raw))
    return [x / magnitude for x in raw]


def generate_demo_docs(
    domain_count: int = 9,
    tasks_per_domain: int = 12,
    include_history: bool = True,
) -> tuple[list[dict], dict]:
    rng = random.Random(42)
    docs = []
    base_time = datetime.now(timezone.utc) - timedelta(days=45)
    total_runs = 0

    domains_used = DEFAULT_DOMAINS[:domain_count]

    generic_actions = [
        ("type", "search_input", "query"),
        ("click", "first_result", None),
        ("click", "detail_link", None),
        ("click", "action_button", None),
        ("click", "confirm_button", None),
    ]

    for domain_idx, domain in enumerate(domains_used):
        actions_template = DOMAIN_ACTIONS.get(domain, generic_actions)
        intents = DOMAIN_INTENTS.get(domain, [f"task {i}" for i in range(12)])

        for cluster_idx in range(tasks_per_domain):
            intent = intents[cluster_idx % len(intents)]
            task = f"{intent} on {domain}"

            embedding = _deterministic_embedding(cluster_idx + domain_idx * 1000 + 1000)

            run_count = rng.choice(RUN_COUNTS)
            success_rate_overall = rng.uniform(0.68, 0.98)
            success_count = max(1, int(run_count * success_rate_overall))
            total_runs += run_count

            step_counts = {}
            step_traces = []
            optimal_actions = []

            for step_idx, (action, target, value) in enumerate(actions_template):
                sig = f"{action}:{target}:{value}" if value else f"{action}:{target}"
                safe_key = sig.replace(".", "\uFF0E").replace("$", "\uFF04")

                attempts = max(1, int(run_count * rng.uniform(0.58, 0.96)))
                if step_idx < 2:
                    sr = rng.uniform(0.82, 0.99)
                else:
                    sr = rng.uniform(0.65, 0.98)
                successes = max(1, int(attempts * sr))

                step_counts[safe_key] = {
                    "signature": sig,
                    "attempts": attempts,
                    "successes": successes,
                }

                rate = round(successes / attempts, 3)
                step_traces.append({
                    "action_signature": sig,
                    "attempt_count": attempts,
                    "success_rate": rate,
                })

                freq = attempts / max(success_count, 1)
                if freq >= 0.5 and rate >= 0.7:
                    optimal_actions.append(sig)

            step_traces.sort(key=lambda s: (-s["success_rate"], -s["attempt_count"]))

            sr = success_count / run_count if run_count > 0 else 0
            vf = min(1.0, run_count / 10)
            confidence = round(min(0.995, sr * 0.72 + vf * 0.28), 3)

            created = base_time + timedelta(hours=domain_idx * 24 + cluster_idx * 0.5)

            doc = {
                "task": task,
                "domain": domain,
                "task_embedding": embedding,
                "run_count": run_count,
                "_success_count": success_count,
                "confidence": confidence,
                "optimal_actions": optimal_actions,
                "step_traces": step_traces,
                "_step_counts": step_counts,
                "created_at": created,
                "updated_at": datetime.now(timezone.utc),
            }

            if include_history:
                history = []
                for h_idx in range(6):
                    h_time = created + timedelta(hours=h_idx * 14)
                    h_runs = max(1, int(run_count * (h_idx + 1) / 6))
                    h_conf = round(min(0.99, confidence * (h_idx + 1) / 6), 3)
                    history.append({
                        "timestamp": h_time,
                        "confidence": h_conf,
                        "run_count": h_runs,
                    })
                doc["_history"] = history

            docs.append(doc)

    summary = {
        "inserted_nodes": len(docs),
        "inserted_domains": len(domains_used),
        "total_runs": total_runs,
        "warnings": [],
    }

    return docs, summary
