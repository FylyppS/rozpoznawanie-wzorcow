#!/usr/bin/env bash
# Pokaz na żywo (etap 2): uruchamia badanie na pierwszych 10 zbiorach do osobnego katalogu,
# pokazuje, co program wypisuje, i sprawdza, że wynik jest identyczny z oddanym results/etap2.
#
#     ./demo_etap2.sh            # ok. 1 s obliczeń; wymaga .venv (zob. README)
#
# Kroki (każdy zatrzymuje się na Enter, żeby dało się omówić ekran):
#   1. python run_experiment.py --reps 10 --out results/demo   → tabela obciążenia/zmienności + rachunek dla D_1
#   2. diff z results/etap2                                     → te same ziarna = te same liczby (odtwarzalność)
#   3. surowe wyniki: wiersze per fold i podsumowanie dla D_1   → skąd biorą się liczby ze slajdów
#   4. meta.json                                                → wersje, ziarna, liczba dopasowań, czas
set -euo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python
[ -x "$PY" ] || PY=python3

pause() { printf '\n--- [Enter] ---'; read -r _; echo; }

echo "### 1/4  Badanie na pierwszych 10 z 30 zbiorów (k = 2, 5, 10; GaussianNB i CART; eksperyment własny)"
echo "\$ python run_experiment.py --reps 10 --out results/demo"
"$PY" run_experiment.py --reps 10 --out results/demo
pause

echo "### 2/4  Czy to te same liczby, które oddaliśmy w results/etap2?  (ziarna 1000 + r, 2000 + r, 90001)"
for f in reproduction_summary.csv reproduction_folds.csv own_summary.csv own_folds.csv; do
  if diff -q "results/demo/$f" "results/etap2/$f" >/dev/null; then echo "  $f: identyczny"; else echo "  $f: RÓŻNI SIĘ"; fi
done
pause

echo "### 3/4  Surowe wyniki dla D_1, GaussianNB, k = 5: błąd i skład klas każdego foldu, potem podsumowanie"
echo "\$ grep '^balanced,1,gnb,kfold,5,' results/demo/reproduction_folds.csv"
head -1 results/demo/reproduction_folds.csv
grep '^balanced,1,gnb,kfold,5,' results/demo/reproduction_folds.csv
echo
head -1 results/demo/reproduction_summary.csv
grep '^balanced,1,gnb,kfold,5,' results/demo/reproduction_summary.csv
pause

echo "### 4/4  meta.json: wersje bibliotek, ziarna, liczba dopasowań, czas"
"$PY" - <<'EOF'
import json
m = json.load(open("results/demo/meta.json"))
print("wersje:", m["versions"])
print("ziarna:", m["protocol"]["seeds"])
print("dopasowań:", m["fits_performed"], " czas [s]:", m["elapsed_seconds"], " zaplanowane w pełnej serii:", m["fits_planned_full_series"]["total"])
EOF
echo
echo "Rysunki ze slajdów powstają z tych plików:  python make_figures_etap2.py --results results/demo --out build/demo-figures"
