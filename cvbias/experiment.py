"""Przebieg badania: estymata CV kontra błąd na dużym teście, zapis surowych wyników.

Jednostką powtórzenia jest niezależny zbiór treningowy D_r. Dla każdego D_r
i modelu liczymy:

* e_test — błąd modelu dopasowanego na całym D_r i ocenionego na dużym,
  niezależnym zbiorze testowym T (ocena referencyjna),
* e_cv — średnią błędów foldów k-krotnej walidacji krzyżowej na D_r,
* diff = e_cv - e_test — różnicę, której średnia po r szacuje obciążenie,
  a odchylenie standardowe zmienność estymatora.

Te same podziały na foldy są używane dla obu modeli (jak u Kohaviego), a przy
porównaniu zwykłego i stratyfikowanego CV — ten sam zbiór D_r.

Trzecia część (etap 3) rozdziela wpływ rozmiaru treningu od losowego podziału:
model uczony na n(k-1)/k obiektach z D_r (bez CV) i oceniony na dużym teście T
daje e_sub_test; wtedy diff = (e_cv - e_sub_test) + (e_sub_test - e_test), gdzie
drugi składnik to czysta krzywa uczenia (mniej danych → większy błąd), a pierwszy
— skutek oceny na małych foldach i uśredniania k różnych modeli (oczekiwanie 0).
"""

from __future__ import annotations

import csv
import json
import platform
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
import scipy
import sklearn
from sklearn.model_selection import KFold, StratifiedKFold

from . import protocol as P
from .generator import generate

# Licznik dopasowań — kontrola budżetu obliczeniowego z karty tematu.
FIT_COUNTER = {"fits": 0}

FOLD_COLUMNS = [
    "scenario", "rep", "model", "cv_type", "k", "fold",
    "n_train", "n_test", "n_train_class1", "n_test_class1",
    "missing_class_train", "missing_class_test",
    "n_errors", "error", "recall_1",
]
TRAIN_SIZE_COLUMNS = [
    "scenario", "rep", "model", "k", "n_sub", "n_sub_class1",
    "e_sub_test", "e_test", "e_cv", "learning_gap", "split_gap", "diff",
]
SUMMARY_COLUMNS = [
    "scenario", "rep", "model", "cv_type", "k",
    "n_class1_in_train_set", "e_cv", "e_cv_pooled", "e_test", "diff",
    "recall_1_cv", "recall_1_test", "folds_missing_class_test", "folds_missing_class_train",
]


def fit_and_predict(model_name: str, X_train, y_train, X_eval) -> np.ndarray:
    """Dopasowuje świeży model na (X_train, y_train) i zwraca predykcje dla X_eval."""
    model = P.make_model(model_name)
    model.fit(X_train, y_train)
    FIT_COUNTER["fits"] += 1
    return model.predict(X_eval)


def error_rate(y_true, y_pred) -> float:
    """Odsetek pomyłek (strata 0/1)."""
    return float(np.mean(y_pred != y_true))


def recall_class1(y_true, y_pred) -> float:
    """Czułość klasy 1; NaN, gdy w zbiorze oceny nie ma ani jednego obiektu klasy 1."""
    positives = y_true == 1
    if not positives.any():
        return float("nan")
    return float(np.mean(y_pred[positives] == 1))


def make_splitter(cv_type: str, k: int, seed: int):
    """Podział na k foldów: zwykły (KFold) albo stratyfikowany (StratifiedKFold)."""
    if cv_type == "kfold":
        return KFold(n_splits=k, shuffle=True, random_state=seed)
    if cv_type == "stratified":
        return StratifiedKFold(n_splits=k, shuffle=True, random_state=seed)
    raise ValueError(f"nieznany typ CV: {cv_type!r}")


def cross_validate(model_name: str, X, y, splitter) -> list[dict]:
    """k-krotna walidacja krzyżowa; zwraca wiersz z błędem i składem klas dla każdego foldu."""
    rows = []
    for j, (train_idx, test_idx) in enumerate(splitter.split(X, y), start=1):
        y_pred = fit_and_predict(model_name, X[train_idx], y[train_idx], X[test_idx])
        y_true = y[test_idx]
        rows.append({
            "fold": j,
            "n_train": len(train_idx),
            "n_test": len(test_idx),
            "n_train_class1": int(y[train_idx].sum()),
            "n_test_class1": int(y_true.sum()),
            "missing_class_train": int(len(np.unique(y[train_idx])) < 2),
            "missing_class_test": int(len(np.unique(y_true)) < 2),
            "n_errors": int(np.sum(y_pred != y_true)),
            "error": error_rate(y_true, y_pred),
            "recall_1": recall_class1(y_true, y_pred),
        })
    return rows


def run_series(scenario: str, folds, cv_types, n_reps: int) -> tuple[list[dict], list[dict]]:
    """Seria badania dla jednego scenariusza danych.

    Zwraca (wiersze per fold, wiersze podsumowujące per zbiór × model × wariant CV).
    """
    cfg = P.GENERATORS[scenario]
    seeds = P.SEEDS[scenario]
    X_test, y_test = generate(cfg, P.N_TEST, seeds["test"])   # duży test — tylko do oceny
    fold_rows, summary_rows = [], []

    for r in range(1, n_reps + 1):
        X, y = generate(cfg, P.N_TRAIN, seeds["train"] + r)
        for model_name in P.MODELS:
            # Ocena referencyjna: model na całym D_r, błąd na dużym teście T.
            y_pred_test = fit_and_predict(model_name, X, y, X_test)
            e_test = error_rate(y_test, y_pred_test)
            recall_test = recall_class1(y_test, y_pred_test)

            for k in folds:
                for cv_type in cv_types:
                    # Ten sam seed podziału dla obu modeli i obu wariantów CV → te same próbki.
                    splitter = make_splitter(cv_type, k, seeds["split"] + r)
                    rows = cross_validate(model_name, X, y, splitter)
                    errors = np.array([row["error"] for row in rows])
                    e_cv = float(errors.mean())                                  # średnia błędów foldów
                    e_cv_pooled = sum(row["n_errors"] for row in rows) / len(y)  # pomyłki / n (wzór Kohaviego)
                    recalls = np.array([row["recall_1"] for row in rows])

                    base = {"scenario": scenario, "rep": r, "model": model_name,
                            "cv_type": cv_type, "k": k}
                    fold_rows.extend({**base, **row} for row in rows)
                    summary_rows.append({
                        **base,
                        "n_class1_in_train_set": int(y.sum()),
                        "e_cv": e_cv,
                        "e_cv_pooled": float(e_cv_pooled),
                        "e_test": e_test,
                        "diff": e_cv - e_test,
                        "recall_1_cv": float(np.nanmean(recalls)) if not np.all(np.isnan(recalls)) else float("nan"),
                        "recall_1_test": recall_test,
                        "folds_missing_class_test": int(sum(row["missing_class_test"] for row in rows)),
                        "folds_missing_class_train": int(sum(row["missing_class_train"] for row in rows)),
                    })
    return fold_rows, summary_rows


def run_train_size_reference(n_reps: int, summary_rows: list[dict], scenario: str = "balanced") -> list[dict]:
    """Punkt odniesienia dla rozmiaru treningu (etap 3): model na n(k-1)/k obiektach z D_r, oceniony na T.

    Podzbiór uczący to zbiór uczący foldu 1 z TEGO SAMEGO podziału co w odtworzeniu
    (KFold, ziarno split + r), więc model jest identyczny z modelem foldu 1 w CV, a jedyną
    różnicą jest zbiór oceny: duży test T zamiast foldu testowego. Jedno dopasowanie na
    (zbiór, model, k) — 30 · 2 · 3 = 180 w pełnej serii. e_test i e_cv są brane z wierszy
    podsumowania odtworzenia (``summary_rows``), bez dodatkowych dopasowań.
    """
    cfg = P.GENERATORS[scenario]
    seeds = P.SEEDS[scenario]
    X_test, y_test = generate(cfg, P.N_TEST, seeds["test"])
    by_key = {(row["rep"], row["model"], row["k"]): row for row in summary_rows
              if row["scenario"] == scenario and row["cv_type"] == "kfold"}
    rows = []
    for r in range(1, n_reps + 1):
        X, y = generate(cfg, P.N_TRAIN, seeds["train"] + r)
        for k in P.FOLDS:
            splitter = make_splitter("kfold", k, seeds["split"] + r)
            train_idx, _ = next(iter(splitter.split(X, y)))          # zbiór uczący foldu 1
            for model_name in P.MODELS:
                y_pred = fit_and_predict(model_name, X[train_idx], y[train_idx], X_test)
                e_sub = error_rate(y_test, y_pred)
                ref = by_key[(r, model_name, k)]
                rows.append({
                    "scenario": scenario, "rep": r, "model": model_name, "k": k,
                    "n_sub": int(len(train_idx)), "n_sub_class1": int(y[train_idx].sum()),
                    "e_sub_test": e_sub,
                    "e_test": ref["e_test"],
                    "e_cv": ref["e_cv"],
                    "learning_gap": e_sub - ref["e_test"],   # rozmiar treningu: n(k-1)/k zamiast n
                    "split_gap": ref["e_cv"] - e_sub,        # ocena na małych foldach, k modeli zamiast jednego
                    "diff": ref["diff"],
                })
    return rows


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def run_meta(n_reps: int, parts: list[str], elapsed_s: float, cost: dict | None = None) -> dict:
    """Metadane uruchomienia: wersje, protokół, liczba dopasowań, czas (łącznie i per część)."""
    return {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "elapsed_seconds": round(elapsed_s, 2),
        "fits_performed": FIT_COUNTER["fits"],
        "cost_by_part": cost or {},
        "fits_planned_full_series": P.planned_fits(),
        "n_reps": n_reps,
        "parts": parts,
        "protocol": {
            "n_train": P.N_TRAIN, "n_test": P.N_TEST, "n_reps_full": P.N_REPS,
            "folds": list(P.FOLDS), "folds_own": P.FOLDS_OWN,
            "seeds": P.SEEDS,
            "generators": {name: asdict(cfg) for name, cfg in P.GENERATORS.items()},
            "bayes_error": {name: cfg.bayes_error() for name, cfg in P.GENERATORS.items()},
            "models": {name: repr(P.make_model(name)) for name in P.MODELS},
        },
        "versions": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "scikit-learn": sklearn.__version__,
            "platform": platform.platform(),
        },
    }


def run_all(out_dir: Path, n_reps: int, parts: tuple[str, ...] = ("reproduction", "own", "train_size")) -> dict:
    """Uruchamia wskazane części badania i zapisuje surowe wyniki do ``out_dir``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    FIT_COUNTER["fits"] = 0
    started = time.perf_counter()
    cost: dict[str, dict] = {}

    def timed(part: str, fn):
        """Koszt obliczeniowy części: liczba dopasowań i czas CPU/ścienny."""
        fits0, t0, c0 = FIT_COUNTER["fits"], time.perf_counter(), time.process_time()
        result = fn()
        cost[part] = {"fits": FIT_COUNTER["fits"] - fits0,
                      "wall_seconds": round(time.perf_counter() - t0, 3),
                      "cpu_seconds": round(time.process_time() - c0, 3)}
        return result

    repro_summary: list[dict] | None = None
    if "reproduction" in parts:
        folds, repro_summary = timed("reproduction", lambda: run_series("balanced", P.FOLDS, ("kfold",), n_reps))
        write_csv(out_dir / "reproduction_folds.csv", folds, FOLD_COLUMNS)
        write_csv(out_dir / "reproduction_summary.csv", repro_summary, SUMMARY_COLUMNS)
    if "own" in parts:
        folds, summary = timed("own_experiment", lambda: run_series("imbalanced", (P.FOLDS_OWN,), ("kfold", "stratified"), n_reps))
        write_csv(out_dir / "own_folds.csv", folds, FOLD_COLUMNS)
        write_csv(out_dir / "own_summary.csv", summary, SUMMARY_COLUMNS)
    if "train_size" in parts:
        if repro_summary is None:
            path = out_dir / "reproduction_summary.csv"
            if not path.exists():
                raise FileNotFoundError(f"część train_size wymaga odtworzenia: brak {path} (uruchom --part all)")
            with path.open(encoding="utf-8") as f:
                repro_summary = [{**row, "rep": int(row["rep"]), "k": int(row["k"]), "e_cv": float(row["e_cv"]),
                                  "e_test": float(row["e_test"]), "diff": float(row["diff"])} for row in csv.DictReader(f)]
        rows = timed("train_size_reference", lambda: run_train_size_reference(n_reps, repro_summary))
        write_csv(out_dir / "train_size_reference.csv", rows, TRAIN_SIZE_COLUMNS)

    meta = run_meta(n_reps, list(parts), time.perf_counter() - started, cost)
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta
