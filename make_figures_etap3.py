#!/usr/bin/env python3
"""Rysunki do etapu 3 (raport i prezentacja końcowa) z pełnej serii wyników.

    python make_figures_etap3.py --results results/full --out etap3/figures

Rysunki z etapu 2 policzone na 30 zbiorach (te same formy, te same pytania):
  one_dataset.png, delta_per_dataset.png, bias_forest.png, sd_bars.png, own_composition.png, bias_sd_vs_k.png
Nowe (etap 3 — rozdzielenie wpływu rozmiaru treningu od losowego podziału):
  learning_curve.png   błąd na T modelu uczonego na 100 / 160 / 180 / 200 obiektach (krzywa uczenia) + ê_CV dla k = 2/5/10
  decomposition.png    obciążenie Δ = (e_sub − e_test) [rozmiar treningu] + (ê_CV − e_sub) [losowy podział], ± 2 bł. std.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from cvbias import protocol as P  # noqa: E402
from cvbias.analysis import bias_variance_table, load, load_train_size, train_size_table  # noqa: E402
from make_figures import INK, INK2, MUTED, SURFACE, style  # noqa: E402
from make_figures_etap2 import (  # noqa: E402
    MODEL_COLOR, MODEL_NAME, fig_bias_forest, fig_bias_sd_vs_k, fig_delta_per_dataset, fig_one_dataset,
    fig_own_composition, fig_sd_bars, pct_label, pp,
)

SPLIT_COLOR = "#9a9890"   # składnik losowego podziału (szary — oczekiwanie 0)


# ------------------------------------------------------------------------------ krzywa uczenia
def fig_learning_curve(ts: pd.DataFrame, summary: pd.DataFrame, out: Path) -> Path:
    """Błąd na T w funkcji rozmiaru treningu (średnia ± sd po 30 zbiorach) i ê_CV dla odpowiadającego k."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.3), dpi=200, gridspec_kw={"wspace": 0.2})
    fig.patch.set_facecolor(SURFACE)
    bayes = P.GENERATORS["balanced"].bayes_error()
    for ax, model in zip(axes, ("gnb", "cart")):
        style(ax)
        color = MODEL_COLOR[model]
        sub = ts[ts.model == model]
        sizes = sorted(sub.n_sub.unique()) + [P.N_TRAIN]
        means = [sub[sub.n_sub == n].e_sub_test.mean() for n in sizes[:-1]] + [summary[summary.model == model].e_test.mean()]
        sds = [sub[sub.n_sub == n].e_sub_test.std() for n in sizes[:-1]] + [summary[summary.model == model].e_test.std()]
        ax.fill_between(sizes, np.array(means) - sds, np.array(means) + sds, color=color, alpha=0.15, lw=0)
        ax.plot(sizes, means, "o-", color=color, ms=8, lw=2.2, label="błąd na T modelu z m obiektów (średnia ± sd)")
        cv = summary[summary.model == model].groupby("k").e_cv.mean()
        k_of_size = {P.N_TRAIN * (k - 1) // k: k for k in P.FOLDS}
        ax.plot([n for n in sizes[:-1]], [cv[k_of_size[n]] for n in sizes[:-1]], "D", mfc=SURFACE, mec=color, mew=2, ms=9,
                label="ê_CV (k = 2, 5, 10 → trening 100, 160, 180)")
        for n, mval in zip(sizes, means):
            ax.text(n, mval + (0.004 if model == "gnb" else 0.009), pp(mval, sign=False), ha="center", va="bottom", fontsize=10, color=INK)
        ax.axhline(bayes, color=INK2, lw=1.2, ls=(0, (4, 3)))
        ax.text(sizes[0], bayes + 0.002, f"błąd Bayesa {pp(bayes, sign=False)} %", fontsize=9.5, color=INK2, va="bottom", clip_on=True)
        ax.set_xticks(sizes)
        ax.set_xticklabels([f"{n}\n(k = {k_of_size[n]})" if n in k_of_size else f"{n}\n(cały Dᵣ)" for n in sizes], fontsize=10)
        ax.set_xlabel("rozmiar zbioru uczącego m")
        ax.set_title(MODEL_NAME[model], loc="left")
        pct_label(ax)
        ax.legend(frameon=False, fontsize=9.5, loc="upper right", labelcolor=INK2)
    axes[0].set_ylabel("odsetek pomyłek (%)")
    axes[0].set_ylim(0.14, 0.215)
    axes[1].set_ylim(0.22, 0.36)
    fig.text(0.5, -0.03, "Linia = krzywa uczenia zmierzona na dużym teście T (ten sam Dᵣ, podzbiór uczący foldu 1). "
             "Romby = ê_CV: CV szacuje błąd modelu z m = n(k−1)/k obiektów, nie z całego Dᵣ.",
             ha="center", fontsize=10, color=MUTED)
    path = out / "learning_curve.png"
    fig.savefig(path, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return path


# -------------------------------------------------------------------------------- rozdzielenie
def fig_decomposition(tst: pd.DataFrame, out: Path) -> Path:
    """Dla każdego model × k: składnik rozmiaru treningu, składnik losowego podziału i ich suma (obciążenie); wąs = ± 2 bł. std."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.3), dpi=200, gridspec_kw={"wspace": 0.18}, sharey=True)
    fig.patch.set_facecolor(SURFACE)
    width = 0.26
    for ax, model in zip(axes, ("gnb", "cart")):
        style(ax)
        t = tst[tst.model == model].sort_values("k")
        x = np.arange(len(t))
        ax.axhline(0, color=INK, lw=1.2, zorder=1)
        series = [
            ("learning_gap", "se_learning_gap", "rozmiar treningu: e_sub − e_test", MODEL_COLOR[model]),
            ("split_gap", "se_split_gap", "losowy podział: ê_CV − e_sub", SPLIT_COLOR),
            ("bias", "se_diff", "razem: Δ = ê_CV − e_test", SURFACE),
        ]
        for i, (col, se_col, label, color) in enumerate(series):
            vals, se = t[col].to_numpy(), t[se_col].to_numpy()
            bars = ax.bar(x + (i - 1) * (width + 0.02), vals, width=width, color=color, edgecolor=INK if col == "bias" else color,
                          lw=1.4 if col == "bias" else 0, label=label, zorder=2)
            ax.errorbar(x + (i - 1) * (width + 0.02), vals, yerr=2 * se, fmt="none", ecolor=INK, elinewidth=1.3, capsize=4, zorder=3)
            for b, v, s_ in zip(bars, vals, se):
                y = v + 2 * s_ + 0.0015 if v >= 0 else v - 2 * s_ - 0.0015
                ax.text(b.get_x() + b.get_width() / 2, y, pp(v), ha="center", va="bottom" if v >= 0 else "top", fontsize=9.5, color=INK)
        ax.set_xticks(x)
        ax.set_xticklabels([f"k = {k}\n(trening {n})" for k, n in zip(t.k, t.n_sub)], fontsize=10.5)
        ax.set_title(MODEL_NAME[model], loc="left")
        ax.legend(frameon=False, fontsize=9.5, loc="upper right", labelcolor=INK2)
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{100 * v:+.0f}".replace("-", "−")))
    axes[0].set_ylabel("składnik obciążenia  [p.p.]")
    axes[0].set_ylim(-0.03, 0.056)
    fig.text(0.5, -0.03, "Obciążenie Δ rozłożone na dwa składniki (średnie po 30 zbiorach, wąs = ± 2 błędy standardowe). "
             "Składnik rozmiaru treningu maleje z k dla obu modeli; składnik losowego podziału nie różni się od zera.",
             ha="center", fontsize=10, color=MUTED)
    path = out / "decomposition.png"
    fig.savefig(path, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results", type=Path, default=Path("results/full"))
    parser.add_argument("--out", type=Path, default=Path("etap3/figures"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    folds, summary = load(args.results, "reproduction")
    own_folds, own_summary = load(args.results, "own")
    ts = load_train_size(args.results)
    table, own_table, tst = bias_variance_table(summary), bias_variance_table(own_summary), train_size_table(ts)
    for path in (fig_one_dataset(summary, args.out), fig_delta_per_dataset(summary, args.out),
                 fig_bias_forest(summary, table, args.out), fig_sd_bars(table, args.out),
                 fig_own_composition(own_table, own_folds, args.out), fig_bias_sd_vs_k(table, args.out),
                 fig_learning_curve(ts, summary, args.out), fig_decomposition(tst, args.out)):
        print(path)


if __name__ == "__main__":
    main()
