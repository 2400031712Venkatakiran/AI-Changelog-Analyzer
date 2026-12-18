"""Reusable deterministic retrieval evaluation runner."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Callable, Iterable

from app.evaluation.metrics import (
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from app.models.changelog import ChangedFile, ProcessedCommit
from app.services.context_engineering import ContextEngineeringService


def load_evaluation_dataset(path: str | Path) -> list[dict]:
    with Path(path).open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, list):
        raise ValueError("Evaluation dataset must be a JSON array")
    return data


def build_example_commits(example: dict) -> list[ProcessedCommit]:
    files = [
        ChangedFile(
            filename=filename,
            status="modified",
            additions=1,
            deletions=1,
            patch=f"Update {filename}",
        )
        for filename in example.get("relevant_files", [])
    ]
    return [
        ProcessedCommit(
            sha=f"eval-{example['id']}",
            message=example.get("commit_message", ""),
            author="evaluation",
            date="1970-01-01T00:00:00Z",
            files=files,
        )
    ]


def run_evaluation(
    dataset: Iterable[dict],
    k: int = 5,
    context_service: ContextEngineeringService | None = None,
    generator: Callable[[list[ProcessedCommit]], object] | None = None,
) -> dict:
    context_service = context_service or ContextEngineeringService()
    examples: list[dict] = []
    precision_values: list[float] = []
    recall_values: list[float] = []
    mrr_values: list[float] = []
    ndcg_values: list[float] = []
    invalid_outputs = 0
    unsupported_claims = 0

    for example in dataset:
        commits = build_example_commits(example)
        context = context_service.prepare(
            "evaluation",
            example["id"],
            commits,
        )
        ranked = [
            item["filename"]
            for item in context["important_changed_files"]
        ]
        relevant = set(example.get("relevant_files", []))
        precision = precision_at_k(ranked, relevant, k)
        recall = recall_at_k(ranked, relevant, k)
        mrr = reciprocal_rank(ranked, relevant)
        ndcg = ndcg_at_k(ranked, relevant, k)
        precision_values.append(precision)
        recall_values.append(recall)
        mrr_values.append(mrr)
        ndcg_values.append(ndcg)

        generation: dict | None = None
        if generator is not None:
            try:
                generated = generator(commits)
                if hasattr(generated, "model_dump"):
                    generation = generated.model_dump()
                    required = {"summary", "overall_summary", "features", "bug_fixes", "improvements", "breaking_changes"}
                    if not required.issubset(generation):
                        invalid_outputs += 1
                elif isinstance(generated, dict):
                    generation = generated
                else:
                    invalid_outputs += 1
            except Exception as exc:
                invalid_outputs += 1
                generation = {"error": type(exc).__name__}

        examples.append({
            "id": example["id"],
            "scenario": example["scenario"],
            "ranked_files": ranked,
            "relevant_files": sorted(relevant),
            "precision_at_k": precision,
            "recall_at_k": recall,
            "reciprocal_rank": mrr,
            "ndcg_at_k": ndcg,
            "generation": generation,
        })

    def average(values: list[float]) -> float:
        return sum(values) / len(values) if values else 0.0

    return {
        "aggregate": {
            "examples": len(examples),
            "precision_at_k": average(precision_values),
            "recall_at_k": average(recall_values),
            "mrr": average(mrr_values),
            "ndcg_at_k": average(ndcg_values),
            "invalid_outputs": invalid_outputs,
            "unsupported_claims": unsupported_claims,
        },
        "examples": examples,
    }


def compare_evaluations(baseline: dict, candidate: dict) -> dict:
    baseline_metrics = baseline["aggregate"]
    candidate_metrics = candidate["aggregate"]
    names = ("precision_at_k", "recall_at_k", "mrr", "ndcg_at_k")
    comparisons = {
        name: {
            "baseline": baseline_metrics.get(name, 0.0),
            "candidate": candidate_metrics.get(name, 0.0),
            "delta": candidate_metrics.get(name, 0.0) - baseline_metrics.get(name, 0.0),
        }
        for name in names
    }
    return {
        "metrics": comparisons,
        "invalid_outputs": {
            "baseline": baseline_metrics["invalid_outputs"],
            "candidate": candidate_metrics["invalid_outputs"],
            "delta": candidate_metrics["invalid_outputs"] - baseline_metrics["invalid_outputs"],
        },
        "unsupported_claims": {
            "baseline": baseline_metrics["unsupported_claims"],
            "candidate": candidate_metrics["unsupported_claims"],
            "delta": candidate_metrics["unsupported_claims"] - baseline_metrics["unsupported_claims"],
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run offline Changelog Analyzer evaluation")
    parser.add_argument(
        "--dataset",
        default="evaluation/dataset.json",
        help="Path to evaluation JSON dataset",
    )
    parser.add_argument(
        "--output",
        default="evaluation/results.json",
        help="Where to write machine-readable results",
    )
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()

    dataset = load_evaluation_dataset(args.dataset)
    report = run_evaluation(dataset, k=args.k)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["aggregate"], indent=2))


if __name__ == "__main__":
    main()
