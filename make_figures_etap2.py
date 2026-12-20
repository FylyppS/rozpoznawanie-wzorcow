#!/usr/bin/env python3
"""Rysunki do etapu 2 (wstępne wyniki) z surowych wyników badania.

    python make_figures_etap2.py --results results/etap2 --out etap2/figures

Każdy rysunek odpowiada na jedno pytanie i ma inną formę, żeby nie mylić ich ze sobą:
  one_dataset.png        CO PORÓWNUJEMY — słupki dla jednego zbioru D_1: e_test (punkt odniesienia) obok ê_CV (metoda)
  delta_per_dataset.png  CZY JEDEN ZBIÓR WYSTARCZY — dla każdego D_r odcinek od e_test do ê_CV (k = 5); Δ zmienia znak
  bias_forest.png        OBCIĄŻENIE — wykres różnic z karty: wszystkie Δ_r w wierszach (model × k), średnia ± 2 błędy std.
  sd_bars.png            ZMIENNOŚĆ — słupki sd Δ w funkcji k, z przewidywaniem Propozycji 1 Kohaviego dla modelu stabilnego
  own_composition.png    STRATYFIKACJA — skład klas w foldach (histogram) i zmienność KFold vs Stratified (słupki)
  bias_sd_vs_k.png       odpowiednik Rys. 1 i 3 Kohaviego (linie) — do raportu, nie na slajdy etapu 2
Styl (kolory, osie) jak w make_figures.py.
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
from cvbias.analysis import bias_variance_table, load  # noqa: E402
from make_figures import AXIS, GRID, INK, INK2, MUTED, SURFACE, style  # noqa: E402

MODEL_COLOR = {"gnb": "#2a78d6", "cart": "#eb6834"}
MODEL_NAME = {"gnb": "GaussianNB (stabilny)", "cart": "CART (niestabilny)"}
PESSIMISM, OPTIMISM = "#e34948", "#1baf7a"   # znak Δ: czerwony = CV zawyża błąd, zielony = zaniża
STRAT_COLOR = "#6250d6"


def pp(v: float, sign: bool = True, nd: int = 1) -> str:
    """Liczba w punktach procentowych z przecinkiem dziesiętnym."""
    s = f"{100 * v:+.{nd}f}" if sign else f"{100 * v:.{nd}f}"
    return s.replace(".", ",").replace("-", "−")


def pct_label(ax, fmt_sign: bool = False) -> None:
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(
        lambda v, _: (f"{100 * v:+.0f}" if fmt_sign else f"{100 * v:.0f}").replace("-", "−")))


# ---------------------------------------------------------------------------- 1. co porównujemy
def fig_one_dataset(summary: pd.DataFrame, out: Path, rep: int = 1) -> Path:
    """Słupki dla jednego zbioru: punkt odniesienia e_test obok estymat CV dla k = 2, 5, 10."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.4), dpi=200, gridspec_kw={"wspace": 0.15})
    fig.patch.set_facecolor(SURFACE)
    for ax, model in zip(axes, ("gnb", "cart")):
        style(ax)
        sub = summary[(summary.model == model) & (summary.rep == rep)].sort_values("k")
        e_test = float(sub.e_test.iloc[0])
        values = [e_test] + sub.e_cv.tolist()
        labels = ["e_test\n(cały D, test 10 000)"] + [f"ê_CV\nk = {k}" for k in sub.k]
        colors = [INK] + [MODEL_COLOR[model]] * len(sub)
        bars = ax.bar(range(len(values)), values, color=colors, width=0.62)
        ax.axhline(e_test, color=INK, lw=1, ls=(0, (3, 3)))
        for i, (b, v) in enumerate(zip(bars, values)):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.006, pp(v, sign=False), ha="center", va="bottom",
                    fontsize=10.5, color=INK)
            if i > 0:
                d = v - e_test
                ax.text(b.get_x() + b.get_width() / 2, 0.012, f"Δ = {pp(d)}", ha="center", va="bottom",
                        fontsize=10, color=SURFACE, weight="bold")
        ax.set_xticks(range(len(values)))
        ax.set_xticklabels(labels, fontsize=10)
        ax.set_ylim(0, max(values) * 1.25)
        ax.set_title(f"{MODEL_NAME[model]} — zbiór D{rep}", loc="left")
        ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(0.05))
        pct_label(ax)
    axes[0].set_ylabel("odsetek pomyłek (%)")
    fig.text(0.5, -0.03, "Czarny słupek = punkt odniesienia (model na całym Dᵣ oceniony na 10 000 obiektów). "
             "Kolorowe = metoda (k-krotna CV na tych samych 200 obiektach). Δ w p.p.; Δ > 0 = CV zawyża błąd.",
             ha="center", fontsize=10, color=MUTED)
    path = out / "one_dataset.png"
    fig.savefig(path, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return path


# ------------------------------------------------------------------- 2. czy jeden zbiór wystarczy
def fig_delta_per_dataset(summary: pd.DataFrame, out: Path, k: int = 5) -> Path:
    """Dla każdego D_r: odcinek od e_test do ê_CV (dla jednego k); kolor = znak Δ."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.4), dpi=200, gridspec_kw={"wspace": 0.15})
    fig.patch.set_facecolor(SURFACE)
    reps = sorted(summary.rep.unique())
    for ax, model in zip(axes, ("gnb", "cart")):
        style(ax)
        sub = summary[(summary.model == model) & (summary.k == k)].set_index("rep").loc[reps]
        many = len(reps) > 12
        ms, lw = (5, 2.2) if many else (7, 3)
        for r, (e_cv, e_test) in zip(reps, zip(sub.e_cv, sub.e_test)):
            d = e_cv - e_test
            col = PESSIMISM if d > 0 else OPTIMISM
            ax.plot([r, r], [e_test, e_cv], color=col, lw=lw, solid_capstyle="round", zorder=2)
            if not many:
                ax.text(r, max(e_cv, e_test) + 0.008, pp(d), ha="center", va="bottom", fontsize=8.5, color=col)
        ax.plot(reps, sub.e_test, "s", color=INK, ms=ms, zorder=3, label="e_test (punkt odniesienia)")
        ax.plot(reps, sub.e_cv, "o", color=MODEL_COLOR[model], ms=ms, zorder=3, label=f"ê_CV, k = {k} (metoda)")
        mean_d = float((sub.e_cv - sub.e_test).mean())
        ax.set_xticks(reps)
        ax.set_xticklabels([f"D{r}" if (not many or r == 1 or r % 5 == 0) else "" for r in reps], fontsize=9.5 if not many else 8.5)
        ax.set_title(f"{MODEL_NAME[model]}:  średnia Δ = {pp(mean_d)} p.p.", loc="left")
        ax.legend(frameon=False, fontsize=9.5, loc="upper left", labelcolor=INK2)
        pct_label(ax)
    axes[0].set_ylabel("odsetek pomyłek (%)")
    for ax, model in zip(axes, ("gnb", "cart")):
        sub = summary[(summary.model == model) & (summary.k == k)]
        lo, hi = float(min(sub.e_cv.min(), sub.e_test.min())), float(max(sub.e_cv.max(), sub.e_test.max()))
        ax.set_ylim(lo - 0.03, hi + 0.045)
    fig.text(0.5, -0.03, "Odcinek = Δᵣ = ê_CV − e_test dla jednego zbioru: czerwony = CV zawyżyła błąd (pesymizm), "
             "zielony = zaniżyła. Jeden zbiór daje jeden znak; obciążenie to średnia po zbiorach.",
             ha="center", fontsize=10, color=MUTED)
    path = out / "delta_per_dataset.png"
    fig.savefig(path, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return path


# ------------------------------------------------------------------------------- 3. obciążenie
def fig_bias_forest(summary: pd.DataFrame, table: pd.DataFrame, out: Path) -> Path:
    """Wykres różnic z karty: wszystkie Δ_r w wierszach (model × k); romb = średnia, wąs = ± 2 błędy standardowe."""
    rng = np.random.default_rng(0)
    fig, ax = plt.subplots(figsize=(12, 4.6), dpi=200)
    fig.patch.set_facecolor(SURFACE)
    style(ax)
    rows = [(m, k) for m in ("gnb", "cart") for k in P.FOLDS]
    ypos = {row: (len(rows) - 1 - i) + (0.6 if row[0] == "gnb" else 0) for i, row in enumerate(rows)}
    ax.axvline(0, color=INK, lw=1.4, zorder=2)
    for (model, k), y in ypos.items():
        d = summary[(summary.model == model) & (summary.k == k)]["diff"].to_numpy()
        t = table[(table.model == model) & (table.k == k) & (table.cv_type == "kfold")].iloc[0]
        color = MODEL_COLOR[model]
        ax.scatter(d, y + rng.uniform(-0.16, 0.16, size=len(d)), s=26, color=color, alpha=0.5, zorder=3,
                   edgecolors=SURFACE, linewidths=0.6)
        ax.errorbar(t.bias, y, xerr=2 * t.se_bias, fmt="D", color=INK, ms=8, capsize=5, lw=1.8, zorder=4)
        ax.text(0.135, y, f"{pp(t.bias)} ± {pp(t.se_bias, sign=False)}   sd {pp(t.sd_diff, sign=False)}",
                va="center", ha="left", fontsize=10.5, color=INK2)
    ax.set_yticks(list(ypos.values()))
    ax.set_yticklabels([f"{'GaussianNB' if m == 'gnb' else 'CART'}  k = {k}" for m, k in rows], fontsize=11)
    ax.set_xlim(-0.075, 0.2)
    ax.set_xticks(np.arange(-0.06, 0.121, 0.02))
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{100 * v:+.0f}".replace("-", "−")))
    ax.set_xlabel("Δᵣ = ê_CV − e_test  [p.p.]      ← CV zaniża błąd   |   CV zawyża błąd (pesymizm) →")
    ax.text(0.135, max(ypos.values()) + 0.75, "obciążenie ± bł. std.    sd (zmienność)", fontsize=10.5, color=INK, weight="bold", va="center")
    n_reps = summary.rep.nunique()
    ax.text(-0.072, max(ypos.values()) + 0.75, f"kropki = {n_reps} zbiorów Dᵣ;  czarny romb = średnia Δ (obciążenie);  wąs = ± 2 błędy standardowe",
            fontsize=10, color=MUTED, va="center")
    ax.set_ylim(-0.7, max(ypos.values()) + 1.2)
    ax.grid(axis="y", visible=False)
    path = out / "bias_forest.png"
    fig.savefig(path, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return path


# -------------------------------------------------------------------------------- 4. zmienność
def fig_sd_bars(table: pd.DataFrame, out: Path) -> Path:
    """Słupki zmienności (sd Δ) w funkcji k dla obu modeli; linia = przewidywanie Propozycji 1 dla modelu stabilnego."""
    fig, ax = plt.subplots(figsize=(12, 4.2), dpi=200)
    fig.patch.set_facecolor(SURFACE)
    style(ax)
    x = np.arange(len(P.FOLDS))
    width = 0.34
    for i, model in enumerate(("gnb", "cart")):
        t = table[(table.model == model) & (table.cv_type == "kfold")].sort_values("k")
        bars = ax.bar(x + (i - 0.5) * (width + 0.03), t.sd_diff, width=width, color=MODEL_COLOR[model],
                      label=MODEL_NAME[model])
        for b, v in zip(bars, t.sd_diff):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.001, pp(v, sign=False), ha="center", va="bottom",
                    fontsize=11, color=INK)
    e = float(table[(table.model == "gnb")].mean_e_test.iloc[0])
    prop1 = float(np.sqrt(e * (1 - e) / P.N_TRAIN))
    ax.axhline(prop1, color=INK2, lw=1.4, ls=(0, (4, 3)),
               label=f"Propozycja 1 Kohaviego dla modelu stabilnego: √(e(1−e)/n) = √({100 * e:.0f} %·{100 * (1 - e):.0f} %/200) ≈ {pp(prop1, sign=False)} p.p., niezależnie od k")
    ax.set_xticks(x)
    ax.set_xticklabels([f"k = {k}" for k in P.FOLDS], fontsize=12)
    ax.set_ylabel("zmienność = sd Δᵣ  [p.p.]")
    pct_label(ax)
    ax.set_ylim(0, float(table.sd_diff.max()) * 1.5)
    ax.legend(frameon=False, fontsize=10.5, loc="upper left", labelcolor=INK2)
    path = out / "sd_bars.png"
    fig.savefig(path, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return path


# ----------------------------------------------------------------------------- 5. stratyfikacja
def fig_own_composition(own_table: pd.DataFrame, folds: pd.DataFrame, out: Path) -> Path:
    """Lewy panel: ile obiektów klasy rzadkiej trafia do foldu testowego; prawy: zmienność KFold vs Stratified."""
    fig, (ax_c, ax_s) = plt.subplots(1, 2, figsize=(12, 4.2), dpi=200, gridspec_kw={"wspace": 0.22, "width_ratios": [1.3, 1]})
    fig.patch.set_facecolor(SURFACE)
    style(ax_c)
    one = folds[folds.model == "gnb"]  # skład foldów nie zależy od modelu (te same podziały)
    max_n = int(one.n_test_class1.max())
    for i, (cv_type, color, name) in enumerate((("kfold", MODEL_COLOR["gnb"], "KFold (zwykły)"),
                                                ("stratified", STRAT_COLOR, "StratifiedKFold"))):
        c = one[one.cv_type == cv_type]["n_test_class1"].to_numpy()
        counts = np.bincount(c, minlength=max_n + 1)
        ax_c.bar(np.arange(max_n + 1) + (i - 0.5) * 0.4, counts, width=0.38, color=color, label=name)
    zero = int((one[one.cv_type == "kfold"].n_test_class1 == 0).sum())
    word = "fold" if zero == 1 else ("foldy" if zero < 5 else "foldów")
    ax_c.annotate(f"{zero} {word} bez klasy rzadkiej\n(czułość nieokreślona)", xy=(-0.2, zero), xytext=(-0.4, 0.78 * ax_c.get_ylim()[1]),
                  fontsize=10, color=PESSIMISM, arrowprops={"arrowstyle": "-", "color": PESSIMISM, "lw": 0.9})
    ax_c.set_xticks(range(max_n + 1))
    ax_c.set_xlabel("obiektów klasy rzadkiej w foldzie testowym (fold = 40 obiektów)")
    ax_c.set_ylabel(f"liczba foldów ({one.rep.nunique()} zbiorów × {int(one.k.iloc[0])} foldów)")
    ax_c.set_title("Skład foldów testowych (klasa rzadka ≈ 10 %)", loc="left", fontsize=12)
    ax_c.legend(frameon=False, fontsize=10.5, loc="upper right", labelcolor=INK2)

    style(ax_s)
    x = np.arange(2)
    for i, (cv_type, color, name) in enumerate((("kfold", MODEL_COLOR["gnb"], "KFold"), ("stratified", STRAT_COLOR, "Stratified"))):
        vals = [float(own_table[(own_table.model == m) & (own_table.cv_type == cv_type)].sd_diff.iloc[0]) for m in ("gnb", "cart")]
        bars = ax_s.bar(x + (i - 0.5) * 0.37, vals, width=0.34, color=color, label=name)
        for b, v in zip(bars, vals):
            ax_s.text(b.get_x() + b.get_width() / 2, v + 0.0008, pp(v, sign=False), ha="center", va="bottom", fontsize=11, color=INK)
    ax_s.set_xticks(x)
    ax_s.set_xticklabels(["GaussianNB", "CART"], fontsize=12)
    ax_s.set_ylabel("zmienność = sd Δᵣ  [p.p.]")
    pct_label(ax_s)
    ax_s.set_ylim(0, float(own_table.sd_diff.max()) * 1.35)
    ax_s.set_title("Zmienność estymaty CV (5 foldów)", loc="left", fontsize=12)
    ax_s.legend(frameon=False, fontsize=10.5, loc="upper left", labelcolor=INK2)
    path = out / "own_composition.png"
    fig.savefig(path, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return path


# ------------------------------------------------------------------- 6. odpowiednik Rys. 1 i 3 Kohaviego
def fig_bias_sd_vs_k(table: pd.DataFrame, out: Path) -> Path:
    """Obciążenie ± błąd standardowy oraz zmienność w funkcji k (linie, jak Rys. 1 i Rys. 3 Kohaviego)."""
    fig, (ax_b, ax_s) = plt.subplots(1, 2, figsize=(12, 4.3), dpi=200, gridspec_kw={"wspace": 0.22})
    fig.patch.set_facecolor(SURFACE)
    style(ax_b)
    style(ax_s)
    ax_b.axhline(0, color=INK2, lw=1.2)
    for model in ("gnb", "cart"):
        t = table[(table.model == model) & (table.cv_type == "kfold")].sort_values("k")
        color = MODEL_COLOR[model]
        off = -0.15 if model == "gnb" else 0.15
        ax_b.errorbar(t.k + off, t.bias, yerr=t.se_bias, fmt="o-", color=color, ms=7, lw=1.8, capsize=4, label=MODEL_NAME[model])
        ax_s.plot(t.k, t.sd_diff, "o-", color=color, ms=7, lw=1.8, label=MODEL_NAME[model])
    for ax, ylabel, title in ((ax_b, "obciążenie = średnia Δᵣ  (± błąd standardowy)", "Obciążenie estymaty CV w funkcji k"),
                              (ax_s, "zmienność = sd Δᵣ", "Zmienność estymaty CV w funkcji k")):
        ax.set_xticks(list(P.FOLDS))
        ax.set_xlabel("liczba foldów k")
        ax.set_ylabel(ylabel)
        ax.set_title(title, loc="left")
        ax.legend(frameon=False, fontsize=10, labelcolor=INK2)
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{100 * v:.1f}".replace(".", ",").replace("-", "−") + " p.p."))
    ax_s.set_ylim(0, None)
    ax_b.set_ylim(-0.02, 0.05)
    path = out / "bias_sd_vs_k.png"
    fig.savefig(path, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results", type=Path, default=Path("results/etap2"))
    parser.add_argument("--out", type=Path, default=Path("etap2/figures"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    folds, summary = load(args.results, "reproduction")
    own_folds, own_summary = load(args.results, "own")
    table, own_table = bias_variance_table(summary), bias_variance_table(own_summary)
    for path in (fig_one_dataset(summary, args.out), fig_delta_per_dataset(summary, args.out),
                 fig_bias_forest(summary, table, args.out), fig_sd_bars(table, args.out),
                 fig_own_composition(own_table, own_folds, args.out), fig_bias_sd_vs_k(table, args.out)):
        print(path)


if __name__ == "__main__":
    main()
