#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Симметричная таблица 27×27: балансы, полнота, диагональность таблицы ресурсов.

Данные Белстата вне репозитория (SUT_DIR). Без файлов — SKIP.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import sut  # noqa: E402
import sut_symmetric  # noqa: E402

ok, bad = [], []


def check(name, cond, extra=""):
    (ok if cond else bad).append(name)
    print(("  PASS: " if cond else "  FAIL: ") + name + ("" if cond else " | " + str(extra)[:200]))


def main():
    files = []
    for f in sut.find_files():
        try:
            w = sut.read_xlsx(f)
        except Exception:  # noqa: BLE001
            continue
        if "Отеч_товары" in w and "Цены_пок" in w:
            files.append(f)
    if not files:
        print("  SKIP: файлы SUT не найдены в %s" % sut.default_dir())
        print("\n==== RESULT: PASS=0 FAIL=0 SKIP=1 ====")
        return 0
    for f in files:
        year = int("".join(ch for ch in os.path.basename(f) if ch.isdigit())[:4])
        t = sut_symmetric.build_symmetric(f)
        c = sut_symmetric.checks(t)
        print("  %s: Z=%.1f млн, выпуск=%.1f, ВДС=%.1f, всего использовано=%.1f"
              % (os.path.basename(f), c["sum_Z"] / 1e6, c["sum_output"] / 1e6,
                 c["sum_va"] / 1e6, c["sum_row_total_use"] / 1e6))
        check("%d: таблица 27×27" % year, len(t["Z"]) == 27 and all(len(r) == 27 for r in t["Z"]))
        check("%d: Z = отеч + импорт + трансп. наценки + торг. наценки + налоги (по ячейкам)" % year,
              c["max_cell_decomp"] < 1e-6, c["max_cell_decomp"])
        check("%d: по столбцу ПП + ВДС = выпуск" % year, c["max_col_balance"] < 1e-6, c["max_col_balance"])
        check("%d: по строке ΣZ + конечное использование = всего использовано" % year,
              c["max_row_balance"] < 1e-6, c["max_row_balance"])
        check("%d: ΣZ = сумма промежуточного потребления по отраслям" % year, c["max_ic_col_total"] < 1e-6,
              c["max_ic_col_total"])
        check("%d: ВДС = сумма компонент" % year, c["max_va_components"] < 1e-6, c["max_va_components"])
        check("%d: таблица ресурсов диагональна (внедиагональные < 1000)" % year,
              c["make_offdiag_max"] < 1000, c["make_offdiag_max"])
        check("%d: ΣZ = Σ(всего использовано) − Σ(конечное использование)" % year,
              abs(c["sum_row_total_use"] - c["sum_Z"] - sum(sum(v) for v in t["final_demand"].values())) < 1e-6)
        tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_sym_tmp.csv")
        sut_symmetric.write_csv(t, tmp)
        with open(tmp, encoding="utf-8") as fh:
            lines = sum(1 for _ in fh)
        os.remove(tmp)
        check("%d: CSV выгрузка — 35 строк (шапка, 27 продуктов, 5 компонент ВДС, ВДС, выпуск)" % year,
              lines == 35, lines)
    print("\n==== RESULT: PASS=%d FAIL=%d ====" % (len(ok), len(bad)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
