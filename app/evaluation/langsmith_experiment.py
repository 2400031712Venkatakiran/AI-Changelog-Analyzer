"""LangSmith dataset integration and first-experiment runner."""

from __future__ import annotations

import argparse
import logging
from typing import Any, Callable, Iterable
from uuid import uuid4

from app.core.exceptions import LangSmithEvaluationError
from app.config import Settings, get_settings
from app.core.guardrails import redact_secrets
from app.evaluation.metrics import precision_recall_f1
from app.models.changelog import ChangelogResult

logger = logging.getLogger(__name__)

DATASET_NAME = "changelog-analyzer-evaluation"
EXPERIMENT_NAME = "changelog-analyzer-first-evaluation"


def _get_langsmith_client(client: Any | None = None) -> Any:
    if client is not None:
        return client
    try:
        from langsmith import Client
    except ImportError as exc:
        raise LangSmithEvaluationError(
            "LangSmith SDK is not installed; install the project dependencies"
        ) from exc
    return Client()


def load_existing_dataset(
    dataset_name: str = DATASET_NAME,
    client: Any | None = None,
) -> list[Any]:
    """Verify access to an existing LangSmith dataset and return its examples."""

    settings = get_settings()
    api_key = settings.langsmith_api_key
    if not api_key:
        raise LangSmithEvaluationError(
            "LangSmith API key is not configured"
        )

    langsmith_client = _get_langsmith_client(client)
    try:
        langsmith_client.read_dataset(dataset_name=dataset_name)
    except Exception as exc:
        raise LangSmithEvaluationError(
            f"Unable to access LangSmith dataset '{dataset_name}'"
        ) from exc

    try:
        examples = list(
            langsmith_client.list_examples(dataset_name=dataset_name)
        )
    except Exception as exc:
        raise LangSmithEvaluationError(
            f"Unable to list examples in LangSmith dataset '{dataset_name}'"
        ) from exc
    if not examples:
        raise LangSmithEvaluationError(
            f"LangSmith dataset '{dataset_name}' has no examples"
        )
    logger.info(
        "Verified LangSmith dataset %s with %d examples",
        dataset_name,
        len(examples),
    )
    return examples


def _dataset_input(example: dict[str, Any] | Any) -> dict[str, Any]:
    inputs = getattr(example, "inputs", None)
    if isinstance(inputs, dict):
        return inputs
    if isinstance(example, dict):
        return example
    return {}


def _example_id(example: Any) -> str | None:
    """Return a stable public ID from an SDK Example or a mapped example."""

    for attribute in ("id", "example_id"):
        value = getattr(example, attribute, None)
        if value is not None:
            return str(value)

    inputs = getattr(example, "inputs", None)
    if isinstance(inputs, dict):
        for key in ("id", "example_id"):
            value = inputs.get(key)
            if value is not None:
                return str(value)

    if isinstance(example, dict):
        for key in ("id", "example_id"):
            value = example.get(key)
            if value is not None:
                return str(value)
        inputs = example.get("inputs")
        if isinstance(inputs, dict):
            for key in ("id", "example_id"):
                value = inputs.get(key)
                if value is not None:
                    return str(value)
    return None


def select_dataset_example(
    examples: Iterable[Any],
    example_id: str,
) -> Any:
    """Select exactly one SDK example by ID."""

    cleaned_id = str(example_id).strip()
    if not cleaned_id:
        raise LangSmithEvaluationError("Example ID must not be empty")

    matches = [
        example
        for example in examples
        if _example_id(example) == cleaned_id
    ]
    if not matches:
        raise LangSmithEvaluationError(
            f"Example ID '{cleaned_id}' was not found in the dataset"
        )
    if len(matches) > 1:
        raise LangSmithEvaluationError(
            f"Example ID '{cleaned_id}' matched multiple dataset examples"
        )
    return matches[0]


def create_investigation_target(
    graph: Any | None = None,
) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """Create a LangSmith target backed by the existing LangGraph investigation graph."""

    if graph is None:
        from app.agents.graph import get_investigation_graph

        graph = get_investigation_graph()

    def target(inputs: dict[str, Any]) -> dict[str, Any]:
        owner = inputs.get("owner") or inputs.get("repository_owner")
        repo = inputs.get("repo") or inputs.get("repository") or inputs.get("repository_name")
        limit = inputs.get("limit", 10)
        if not isinstance(owner, str) or not isinstance(repo, str):
            raise LangSmithEvaluationError(
                "Dataset input must include owner and repo fields"
            )
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise LangSmithEvaluationError(
                "Dataset input limit must be an integer"
            )

        thread_id = f"langsmith-evaluation:{uuid4()}"
        state = graph.invoke(
            {
                "owner": owner,
                "repo": repo,
                "limit": limit,
                "thread_id": thread_id,
                "current_status": "pending",
            },
            config={
                "configurable": {"thread_id": thread_id},
                "run_name": "langsmith-evaluation-investigation",
                "tags": ["changelog-analyzer", "langsmith-evaluation"],
                "metadata": {
                    "owner": owner,
                    "repo": repo,
                    "limit": limit,
                    "evaluation": True,
                },
            },
        )
        if state.get("current_status") == "failed":
            raise LangSmithEvaluationError(
                state.get("error_message", "Repository investigation failed")
            )
        report = state.get("report")
        if report is None:
            raise LangSmithEvaluationError(
                "Investigation workflow returned no report"
            )
        if report.changelog is None:
            return {
                "summary": "",
                "overall_summary": "",
                "features": [],
                "bug_fixes": [],
                "improvements": [],
                "breaking_changes": [],
                "status": report.status,
                "affected_files": report.affected_files,
                "potential_breaking_changes": [],
            }
        output = report.changelog.model_dump()
        output.update({
            "status": report.status,
            "affected_files": report.affected_files,
            "potential_breaking_changes": [
                finding.model_dump()
                for finding in report.potential_breaking_changes
            ],
        })
        return output

    return target


def _get_output(outputs: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(outputs, dict):
        return {}
    nested = outputs.get("changelog")
    if isinstance(nested, dict):
        combined = dict(nested)
        combined.update({
            key: outputs[key]
            for key in ("status", "affected_files", "potential_breaking_changes")
            if key in outputs
        })
        return combined
    return outputs


def _get_reference(reference_outputs: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(reference_outputs, dict):
        return {}
    nested = reference_outputs.get("changelog")
    if isinstance(nested, dict):
        return nested
    return reference_outputs


def _string_set(values: Any) -> set[str]:
    if not isinstance(values, list):
        return set()
    return {
        str(value).strip().lower()
        for value in values
        if isinstance(value, str) and value.strip()
    }


def _category_evaluator(
    key: str,
    metric_prefix: str,
) -> Callable[..., list[dict[str, float]]]:
    def evaluator(outputs: dict[str, Any], reference_outputs: dict[str, Any]) -> list[dict[str, float]]:
        actual = _get_output(outputs)
        expected = _get_reference(reference_outputs)
        score = precision_recall_f1(
            _string_set(actual.get(key)),
            _string_set(expected.get(key)),
        )
        return [
            {"key": f"{metric_prefix}_precision", "score": score["precision"]},
            {"key": f"{metric_prefix}_recall", "score": score["recall"]},
            {"key": f"{metric_prefix}_f1", "score": score["f1"]},
        ]

    return evaluator


def output_schema_validity(
    outputs: dict[str, Any],
    reference_outputs: dict[str, Any] | None = None,
) -> dict[str, float]:
    del reference_outputs
    actual = _get_output(outputs)
    try:
        ChangelogResult.model_validate(actual)
        score = 1.0
    except Exception:
        score = 0.0
    return {"key": "output_schema_validity", "score": score}


feature_identification = _category_evaluator("features", "feature")
bug_fix_identification = _category_evaluator("bug_fixes", "bug_fix")
breaking_change_detection = _category_evaluator("breaking_changes", "breaking_change")


def relevance_and_completeness(
    outputs: dict[str, Any],
    reference_outputs: dict[str, Any],
) -> dict[str, float]:
    actual = _get_output(outputs)
    expected = _get_reference(reference_outputs)
    category_keys = ("features", "bug_fixes", "improvements", "breaking_changes")
    actual_categories = {
        key: _string_set(actual.get(key))
        for key in category_keys
    }

    actual_text = " ".join(
        item
        for category in actual_categories.values()
        for item in category
    )
    for key in ("features", "bug_fixes", "improvements", "breaking_changes"):
        actual_text += " " + " ".join(sorted(actual_categories[key])).lower()
    actual_text = actual_text.lower()

    expected_terms: set[str] = set()
    for key in category_keys:
        expected_terms.update(
            _string_set(expected.get(key))
        )
    if not expected_terms:
        score = 1.0 if all(not category for category in actual_categories.values()) else 0.0
    else:
        matched = sum(
            1
            for term in expected_terms
            if any(word in actual_text for word in term.split() if len(word) >= 4)
        )
        score = matched / len(expected_terms)
    return {"key": "relevance_and_completeness", "score": score}


def run_langsmith_experiment(
    dataset_name: str = DATASET_NAME,
    experiment_name: str = EXPERIMENT_NAME,
    graph: Any | None = None,
    settings: Settings | None = None,
    example_id: str | None = None,
    client: Any | None = None,
    evaluate_func: Callable[..., Any] | None = None,
) -> Any:
    """Verify the existing dataset and run the supported LangSmith evaluate API."""

    active_settings = settings or get_settings()
    if not active_settings.langsmith_api_key:
        raise LangSmithEvaluationError(
            "LangSmith API key is not configured"
        )

    dataset_name = dataset_name or active_settings.langsmith_dataset_name
    experiment_name = experiment_name or active_settings.langsmith_experiment_name
    examples = load_existing_dataset(dataset_name, client=client)

    evaluate = evaluate_func
    if evaluate is None:
        try:
            from langsmith.evaluation import evaluate as evaluate_sdk
        except ImportError as exc:
            raise LangSmithEvaluationError(
                "LangSmith evaluation API is not available; install project dependencies"
            ) from exc
        evaluate = evaluate_sdk

    target = create_investigation_target(graph)
    evaluators = [
        output_schema_validity,
        feature_identification,
        bug_fix_identification,
        breaking_change_detection,
        relevance_and_completeness,
    ]
    evaluation_data: str | list[Any] = dataset_name
    if example_id:
        selected_example = select_dataset_example(examples, example_id)
        evaluation_data = [selected_example]

    try:
        evaluate_kwargs: dict[str, Any] = {
            "data": evaluation_data,
            "evaluators": evaluators,
            "experiment_prefix": experiment_name,
        }
        if client is not None:
            evaluate_kwargs["client"] = client
        return evaluate(target, **evaluate_kwargs)
    except Exception as exc:
        logger.error(
            "LangSmith experiment failed before completion: %s: %s",
            type(exc).__name__,
            redact_secrets(str(exc)),
        )
        raise LangSmithEvaluationError(
            f"LangSmith experiment '{experiment_name}' failed"
        ) from exc


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the Changelog Analyzer LangSmith experiment"
    )
    parser.add_argument(
        "--dataset",
        default=DATASET_NAME,
        help="Existing LangSmith dataset name",
    )
    parser.add_argument(
        "--experiment",
        default=EXPERIMENT_NAME,
        help="LangSmith experiment prefix",
    )
    parser.add_argument(
        "--example-id",
        default=None,
        help="Optional LangSmith dataset example ID; evaluate only this example",
    )
    args = parser.parse_args()

    result = run_langsmith_experiment(
        dataset_name=args.dataset,
        experiment_name=args.experiment,
        example_id=args.example_id,
    )
    print("LangSmith experiment completed")


if __name__ == "__main__":
    main()
