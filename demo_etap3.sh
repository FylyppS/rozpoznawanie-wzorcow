#!/usr/bin/env bash
# Pokaz na żywo (etap 3): uruchamia pełną serię (30 zbiorów, 1920 dopasowań) do osobnego katalogu,
# sprawdza, że wynik jest identyczny z oddanym results/full, i pokazuje rozkład obciążenia oraz koszt.
#
#     ./demo_etap3.sh            # ok. 2 s obliczeń; wymaga .venv (zob. README)
#
# Kroki (każdy zatrzymuje się na Enter):
#   1. python run_experiment.py --out results/demo   → tabele obciążenia/zmienności, rachunek dla D_1,
#                                                      rozkład obciążenia (rozmiar treningu vs losowy podział), koszt per część
#   2. diff z results/full                            → te same ziarna = te same liczby (odtwarzalność)
#   3. train_size_reference.csv dla D_1              → skąd biorą się składniki e_sub − e_test i ê_CV − e_sub
#   4. meta.json                                     → wersje, ziarna, liczba dopasowań, czas per część
set -euo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python
[ -x "$PY" ] || PY=python3

pause() { printf '\n--- [Enter] ---'; read -r _; echo; }

echo "### 1/4  Pełna seria: 30 zbiorów, k = 2, 5, 10, GaussianNB i CART; eksperyment własny; punkt odniesienia dla rozmiaru treningu"
echo "\$ python run_experiment.py --out results/demo"
"$PY" run_experiment.py --out results/demo
pause

echo "### 2/4  Czy to te same liczby, które oddaliśmy w results/full?  (ziarna zależą tylko od numeru zbioru r)"
for f in reproduction_summary.csv reproduction_folds.csv own_summary.csv own_folds.csv train_size_reference.csv; do
  if diff -q "results/demo/$f" "results/full/$f" >/dev/null; then echo "  $f: identyczny"; else echo "  $f: RÓŻNI SIĘ"; fi
done
pause

echo "### 3/4  Rozkład obciążenia dla D_1: e_sub (model na n(k−1)/k obiektach foldu 1, ocena na T), e_test, ê_CV"
echo "\$ grep '^balanced,1,' results/demo/train_size_reference.csv"
head -1 results/demo/train_size_reference.csv
grep '^balanced,1,' results/demo/train_size_reference.csv
pause

echo "### 4/4  meta.json: wersje bibliotek, ziarna, dopasowania i czas per część"
"$PY" - <<'PYEOF'
import json
m = json.load(open("results/demo/meta.json"))
print("wersje:", m["versions"])
print("ziarna:", m["protocol"]["seeds"])
print("dopasowań:", m["fits_performed"], "z budżetu", m["fits_planned_full_series"]["budget"], " czas [s]:", m["elapsed_seconds"])
for part, c in m["cost_by_part"].items():
    print(f"  {part:22s} {c['fits']:5d} dopasowań  {c['wall_seconds']:.3f} s")
PYEOF
echo
echo "Rysunki do raportu i slajdów powstają z tych plików:  python make_figures_etap3.py --results results/demo --out build/demo-figures"
