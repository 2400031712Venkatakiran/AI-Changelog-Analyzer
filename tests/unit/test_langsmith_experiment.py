"""Mocked tests for LangSmith dataset and experiment integration."""

from unittest.mock import MagicMock

import pytest

from app.core.exceptions import LangSmithEvaluationError
from app.evaluation.langsmith_experiment import (
    breaking_change_detection,
    bug_fix_identification,
    create_investigation_target,
    feature_identification,
    load_existing_dataset,
    output_schema_validity,
    relevance_and_completeness,
    run_langsmith_experiment,
    select_dataset_example,
)
from app.models.changelog import ChangelogResult
from app.models.investigation import InvestigationReport


class _DatasetExample:
    def __init__(self, inputs, id=None):
        self.inputs = inputs
        self.id = id


def test_load_existing_dataset_uses_existing_dataset(monkeypatch, settings):
    client = MagicMock()
    client.list_examples.return_value = [
        _DatasetExample({"owner": "octocat", "repo": "hello-world"})
    ]

    examples = load_existing_dataset(
        "changelog-analyzer-evaluation",
        client=client,
    )

    client.read_dataset.assert_called_once_with(
        dataset_name="changelog-analyzer-evaluation"
    )
    client.list_examples.assert_called_once_with(
        dataset_name="changelog-analyzer-evaluation"
    )
    assert len(examples) == 1


def test_load_existing_dataset_requires_api_key(monkeypatch):
    from app.config import Settings
    import app.evaluation.langsmith_experiment as module

    monkeypatch.setattr(
        module,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            langsmith_api_key=None,
        ),
    )
    with pytest.raises(LangSmithEvaluationError, match="API key"):
        load_existing_dataset("changelog-analyzer-evaluation")


def test_missing_dataset_is_reported_clearly(settings):
    client = MagicMock()
    client.read_dataset.side_effect = Exception("not found")

    with pytest.raises(LangSmithEvaluationError, match="Unable to access"):
        load_existing_dataset(
            "changelog-analyzer-evaluation",
            client=client,
        )


def test_investigation_target_reuses_graph(settings):
    changelog = ChangelogResult(
        summary="Login work",
        overall_summary="Authentication was updated",
        features=["Added login"],
        bug_fixes=["Fixed session expiry"],
        improvements=[],
        breaking_changes=[],
    )
    report = InvestigationReport(
        owner="octocat",
        repo="hello-world",
        thread_id="test",
        status="completed",
        commit_count=1,
        changelog=changelog,
        affected_files=["src/auth.py"],
    )
    graph = MagicMock()
    graph.invoke.return_value = {
        "current_status": "completed",
        "report": report,
    }

    target = create_investigation_target(graph)
    output = target({
        "owner": "octocat",
        "repo": "hello-world",
        "limit": 5,
    })

    assert output["features"] == ["Added login"]
    assert output["affected_files"] == ["src/auth.py"]
    graph.invoke.assert_called_once()


def test_output_and_category_evaluators():
    outputs = {
        "summary": "Login work",
        "overall_summary": "Authentication changes",
        "features": ["Added login"],
        "bug_fixes": ["Fixed session expiry"],
        "improvements": [],
        "breaking_changes": [],
    }
    reference = {
        "summary": "Login work",
        "overall_summary": "Authentication changes",
        "features": ["Added login"],
        "bug_fixes": ["Fixed session expiry"],
        "improvements": [],
        "breaking_changes": [],
    }

    assert output_schema_validity(outputs)["score"] == 1.0
    assert feature_identification(outputs, reference) == [
        {"key": "feature_precision", "score": 1.0},
        {"key": "feature_recall", "score": 1.0},
        {"key": "feature_f1", "score": 1.0},
    ]
    assert bug_fix_identification(outputs, reference) == [
        {"key": "bug_fix_precision", "score": 1.0},
        {"key": "bug_fix_recall", "score": 1.0},
        {"key": "bug_fix_f1", "score": 1.0},
    ]
    assert breaking_change_detection(outputs, reference) == [
        {"key": "breaking_change_precision", "score": 1.0},
        {"key": "breaking_change_recall", "score": 1.0},
        {"key": "breaking_change_f1", "score": 1.0},
    ]
    assert relevance_and_completeness(outputs, reference)["score"] > 0


def test_empty_category_and_relevance_evaluators():
    empty_output = {
        "summary": "A non-empty summary must not make categories relevant",
        "overall_summary": "Still no category entries",
        "features": [],
        "bug_fixes": [],
        "improvements": [],
        "breaking_changes": [],
    }
    empty_reference = {
        "features": [],
        "bug_fixes": [],
        "improvements": [],
        "breaking_changes": [],
    }

    assert feature_identification(empty_output, empty_reference) == [
        {"key": "feature_precision", "score": 1.0},
        {"key": "feature_recall", "score": 1.0},
        {"key": "feature_f1", "score": 1.0},
    ]
    assert bug_fix_identification(
        {**empty_output, "bug_fixes": ["unexpected"]},
        empty_reference,
    )[0]["score"] == 0.0
    assert breaking_change_detection(
        empty_output,
        {**empty_reference, "breaking_changes": ["missing"]},
    )[0]["score"] == 0.0
    assert relevance_and_completeness(empty_output, empty_reference)["score"] == 1.0


def test_feature_evaluator_returns_partial_precision_recall_f1():
    outputs = {
        "features": ["login", "unexpected"],
        "bug_fixes": [],
        "improvements": [],
        "breaking_changes": [],
    }
    reference = {
        "features": ["login", "session"],
        "bug_fixes": [],
        "improvements": [],
        "breaking_changes": [],
    }

    assert feature_identification(outputs, reference) == [
        {"key": "feature_precision", "score": 0.5},
        {"key": "feature_recall", "score": 0.5},
        {"key": "feature_f1", "score": 0.5},
    ]


def test_select_dataset_example_returns_only_matching_example():
    examples = [
        _DatasetExample({"owner": "octocat", "repo": "one"}, id="example-1"),
        _DatasetExample({"owner": "octocat", "repo": "two"}, id="example-2"),
    ]

    selected = select_dataset_example(examples, "example-2")

    assert selected is examples[1]


def test_select_dataset_example_missing_id(monkeypatch):
    with pytest.raises(LangSmithEvaluationError, match="not found"):
        select_dataset_example(
            [_DatasetExample({"owner": "octocat", "repo": "one"}, id="example-1")],
            "missing-example",
        )


def test_full_dataset_evaluation_preserves_dataset_name(monkeypatch, settings):
    import app.evaluation.langsmith_experiment as module

    target = MagicMock()
    monkeypatch.setattr(module, "create_investigation_target", lambda graph=None: target)
    monkeypatch.setattr(
        module,
        "load_existing_dataset",
        lambda dataset_name, client=None: [
            _DatasetExample({"owner": "octocat", "repo": "one"}, id="example-1")
        ],
    )
    evaluate = MagicMock(return_value={"experiment": "full"})

    result = run_langsmith_experiment(
        dataset_name="changelog-analyzer-evaluation",
        experiment_name="test-full",
        graph=MagicMock(),
        settings=settings,
        evaluate_func=evaluate,
    )

    assert result == {"experiment": "full"}
    evaluate.assert_called_once()
    assert evaluate.call_args.args[0] is target
    assert evaluate.call_args.kwargs["data"] == "changelog-analyzer-evaluation"


def test_selected_example_evaluation_passes_one_example(monkeypatch, settings):
    import app.evaluation.langsmith_experiment as module

    first = _DatasetExample({"owner": "octocat", "repo": "one"}, id="example-1")
    second = _DatasetExample({"owner": "octocat", "repo": "two"}, id="example-2")
    monkeypatch.setattr(
        module,
        "load_existing_dataset",
        lambda dataset_name, client=None: [first, second],
    )
    evaluate = MagicMock(return_value={"experiment": "selected"})

    result = run_langsmith_experiment(
        dataset_name="changelog-analyzer-evaluation",
        experiment_name="test-selected",
        graph=MagicMock(),
        settings=settings,
        example_id="example-2",
        evaluate_func=evaluate,
    )

    assert result == {"experiment": "selected"}
    evaluate.assert_called_once()
    assert evaluate.call_args.kwargs["data"] == [second]
