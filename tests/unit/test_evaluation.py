"""Tests for evaluation loading, metrics, and report generation."""

from app.evaluation.metrics import (
    ndcg_at_k,
    precision_at_k,
    precision_recall_f1,
    recall_at_k,
    reciprocal_rank,
)
from app.evaluation.runner import load_evaluation_dataset, run_evaluation


def test_retrieval_metrics():
    ranked = ["b", "a", "c"]
    relevant = {"a", "c"}
    assert precision_at_k(ranked, relevant, 3) == 2 / 3
    assert recall_at_k(ranked, relevant, 3) == 1.0
    assert reciprocal_rank(ranked, relevant) == 0.5
    assert ndcg_at_k(ranked, relevant, 3) > 0


def test_evaluation_dataset_loads():
    dataset = load_evaluation_dataset("evaluation/dataset.json")
    assert len(dataset) >= 8
    assert {item["scenario"] for item in dataset}


def test_evaluation_report_generation():
    dataset = load_evaluation_dataset("evaluation/dataset.json")
    report = run_evaluation(dataset[:3], k=3)
    assert report["aggregate"]["examples"] == 3
    assert 0 <= report["aggregate"]["precision_at_k"] <= 1


def test_precision_recall_f1_empty_categories():
    assert precision_recall_f1(set(), set()) == {
        "precision": 1.0,
        "recall": 1.0,
        "f1": 1.0,
    }
    assert precision_recall_f1({"unexpected"}, set()) == {
        "precision": 0.0,
        "recall": 1.0,
        "f1": 0.0,
    }
    assert precision_recall_f1(set(), {"missing"}) == {
        "precision": 0.0,
        "recall": 0.0,
        "f1": 0.0,
    }


def test_precision_recall_f1_correct_and_partial_predictions():
    assert precision_recall_f1({"login", "session"}, {"login", "session"}) == {
        "precision": 1.0,
        "recall": 1.0,
        "f1": 1.0,
    }
    assert precision_recall_f1({"login", "extra"}, {"login", "session"}) == {
        "precision": 0.5,
        "recall": 0.5,
        "f1": 0.5,
    }
