from db.db import (
    StepData, OptimalPath, _action_signature, _mongo_safe_key,
    _recompute_optimal_path, store_step, store_trace, query_context,
)


def test_action_signature_with_value():
    step = StepData("type", "search", "macbook")
    assert _action_signature(step) == "type:search:macbook"


def test_action_signature_without_value():
    step = StepData("click", "button")
    assert _action_signature(step) == "click:button"


def test_mongo_safe_key_escapes_dots():
    assert _mongo_safe_key("a.b.c") == "a\uFF0Eb\uFF0Ec"


def test_mongo_safe_key_escapes_dollars():
    assert _mongo_safe_key("$push") == "\uFF04push"


def test_confidence_formula_low_volume(mock_collection, mock_embed):
    mock_collection.find_one.return_value = {
        "run_count": 1,
        "_success_count": 1,
        "_step_counts": {},
    }
    _recompute_optimal_path(mock_collection, "test", "test.com")
    call_args = mock_collection.update_one.call_args
    confidence = call_args[0][1]["$set"]["confidence"]
    assert abs(confidence - 0.73) < 0.01


def test_confidence_formula_high_volume(mock_collection, mock_embed):
    mock_collection.find_one.return_value = {
        "run_count": 100,
        "_success_count": 95,
        "_step_counts": {},
    }
    _recompute_optimal_path(mock_collection, "test", "test.com")
    call_args = mock_collection.update_one.call_args
    confidence = call_args[0][1]["$set"]["confidence"]
    assert confidence == 0.965


def test_confidence_formula_capped(mock_collection, mock_embed):
    mock_collection.find_one.return_value = {
        "run_count": 1000,
        "_success_count": 1000,
        "_step_counts": {},
    }
    _recompute_optimal_path(mock_collection, "test", "test.com")
    call_args = mock_collection.update_one.call_args
    confidence = call_args[0][1]["$set"]["confidence"]
    assert confidence <= 0.99


def test_store_step_upserts(mock_collection, mock_embed):
    step = StepData("click", "buy_btn")
    store_step("buy laptop", "amazon.com", step)
    mock_collection.update_one.assert_called_once()
    call_args = mock_collection.update_one.call_args[0]
    assert call_args[0] == {"task": "buy laptop", "domain": "amazon.com"}
    assert "$inc" in call_args[1]


def test_store_trace_increments_run_count(mock_collection, mock_embed):
    mock_collection.find_one.return_value = {
        "run_count": 1, "_success_count": 1, "_step_counts": {},
        "confidence": 0.73,
    }
    trace = [StepData("click", "btn1"), StepData("type", "input", "test")]
    store_trace("buy laptop", "amazon.com", trace, success=True)
    # Should have multiple update_one calls (upsert, increment, recompute, history)
    assert mock_collection.update_one.call_count >= 3


def test_query_context_returns_optimal_path(mock_collection, mock_embed):
    mock_collection.aggregate.return_value = iter([{
        "task": "buy laptop",
        "domain": "amazon.com",
        "confidence": 0.93,
        "run_count": 50,
        "optimal_actions": ["type:search:laptop", "click:buy"],
        "step_traces": [],
    }])
    result = query_context("buy laptop", "amazon.com")
    assert isinstance(result, OptimalPath)
    assert result.confidence == 0.93
    assert result.run_count == 50


def test_query_context_returns_none(mock_collection, mock_embed):
    mock_collection.aggregate.return_value = iter([])
    result = query_context("unknown task", "unknown.com")
    assert result is None
