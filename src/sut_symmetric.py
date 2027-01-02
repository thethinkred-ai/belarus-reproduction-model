#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Симметричная таблица «затраты—выпуск» 27×27 (продукт × продукт) из SUT Белстата.

Основание: таблица ресурсов Белстата диагональна (каждая отрасль выпускает один продукт
той же нумерации), поэтому продуктовая таблица получается агрегированием таблицы
использования без дополнительной трансформации (industry technology assumption).
"""
from __future__ import annotations

import sut
import sut_aggregate as agg_mod

# столбцы конечного использования в листах «Цены_пок»
FD_COLS = {
    "consumption_hh": "CJ",      # потребление домашних хозяйств
    "consumption_gov": "CK",     # государственное управление (индивидуальные услуги)
    "consumption_gov_col": "CL",  # государственное управление (коллективные услуги)
    "consumption_npish": "CM",   # некоммерческие организации, обслуживающие домохозяйства
    "gfcf": "CN",                # валовое накопление основного капитала
    "changes_inventories": "CO",  # изменение запасов материально-оборотных средств
    "exports": "CP",             # экспорт
}
VA_ROWS = {
    "compensation": 93,   # оплата труда работников
    "other_taxes": 94,    # другие налоги на производство
    "other_subsidies": 95,  # другие субсидии на производство
    "consumption_fixed_capital": 96,
    "net_profit": 97,
    "va_total": 98,
}


def _num(x) -> float:
    return sut.num(x) or 0.0


def build_symmetric(path: str) -> dict:
    """Собрать симметричную таблицу 27×27 в покупательских ценах + блоки наценок/налогов/ВДС/КИК."""
    w = sut.read_xlsx(path)
    d = sut.parse_sut(path)
    n = len(agg_mod.GROUPS)
    idx = {g[0]: i for i, g in enumerate(agg_mod.GROUPS)}
    cls = [sut.colname(k) for k in range(4, 87)]

    pk, osn = w["Цены_пок"], w["Цены_осн"]
    dom, imp = w["Отеч_товары"], w["Импорт_товары"]
    mtr, mtg, tax = w["Трансп_наценки"], w["Торг_наценки"], w["Налоги"]

    def agg_matrix(sh):
        out = [[0.0] * n for _ in range(n)]
        for i, pc in enumerate(d["products"]):
            gi = idx[agg_mod.group_of(pc)[0]]
            for j, cj in enumerate(d["industries"]):
                out[gi][idx[agg_mod.group_of(cj)[0]]] += _num(sh[9 + i].get(cls[j]))
        return out

    Z = agg_matrix(pk)
    Z_dom = agg_matrix(dom)
    Z_imp = agg_matrix(imp)
    M_tr = agg_matrix(mtr)
    M_tg = agg_matrix(mtg)
    T = agg_matrix(tax)

    fd = {k: [0.0] * n for k in FD_COLS}
    for i, pc in enumerate(d["products"]):
        gi = idx[agg_mod.group_of(pc)[0]]
        for k, c in FD_COLS.items():
            fd[k][gi] += _num(pk[9 + i].get(c))

    va = {k: [0.0] * n for k in VA_ROWS}
    for k, rn in VA_ROWS.items():
        for j, cj in enumerate(d["industries"]):
            va[k][idx[agg_mod.group_of(cj)[0]]] += _num(pk[rn].get(cls[j]))

    output = [0.0] * n
    for j, cj in enumerate(d["industries"]):
        output[idx[agg_mod.group_of(cj)[0]]] += d["output_ind"][j]
    # всего использовано по продукту (строка CQ) и промежуточное потребление по отрасли (строка 92)
    total_use_g = [0.0] * n
    for i, pc in enumerate(d["products"]):
        total_use_g[idx[agg_mod.group_of(pc)[0]]] += _num(pk[9 + i].get("CQ"))
    ic_by_industry = [0.0] * n
    for j, cj in enumerate(d["industries"]):
        ic_by_industry[idx[agg_mod.group_of(cj)[0]]] += _num(pk[92].get(cls[j]))

    # диагональность таблицы ресурсов (каждая отрасль выпускает один продукт)
    make_offdiag = 0.0
    for i in range(83):
        for j in range(83):
            if i != j:
                v = abs(_num(w["Ресурсы"][9 + i].get(cls[j])))
                if v > make_offdiag:
                    make_offdiag = v

    return {
        "make_offdiag_max": make_offdiag,
        "codes": [g[0] for g in agg_mod.GROUPS],
        "names": [g[1] for g in agg_mod.GROUPS],
        "Z": Z, "Z_dom": Z_dom, "Z_imp": Z_imp,
        "margins_transport": M_tr, "margins_trade": M_tg, "taxes": T,
        "final_demand": fd, "va": va, "output": output, "total_use": total_use_g,
        "ic_by_industry": ic_by_industry,
    }


def checks(t: dict) -> dict:
    """Балансовые проверки симметричной таблицы (все — на уровне 27 групп)."""
    n = len(t["Z"])
    res = {}
    # 1) Z = Z_dom + Z_imp + транспортные + торговые наценки + налоги (по ячейкам)
    res["max_cell_decomp"] = max(
        abs(t["Z"][i][j] - (t["Z_dom"][i][j] + t["Z_imp"][i][j] + t["margins_transport"][i][j]
                            + t["margins_trade"][i][j] + t["taxes"][i][j]))
        for i in range(n) for j in range(n)
    )
    # 2) по столбцу: ПП + ВДС = выпуск
    res["max_col_balance"] = max(
        abs(sum(t["Z"][i][j] for i in range(n)) + t["va"]["va_total"][j] - t["output"][j])
        for j in range(n)
    )
    # 3) по строке: Σ_j Z[i][j] + конечное использование = всего использовано
    res["max_row_balance"] = max(
        abs(sum(t["Z"][i][j] for j in range(n)) + sum(t["final_demand"][k][i] for k in t["final_demand"])
            - t["total_use"][i])
        for i in range(n)
    )
    # 4) суммы
    res["sum_Z"] = sum(sum(r) for r in t["Z"])
    res["sum_row_total_use"] = sum(t["total_use"])
    res["sum_output"] = sum(t["output"])
    res["sum_va"] = sum(t["va"]["va_total"])
    # 5) ВДС = сумма компонент
    res["make_offdiag_max"] = t["make_offdiag_max"]
    res["max_ic_col_total"] = max(
        abs(sum(t["Z"][i][j] for i in range(n)) - t["ic_by_industry"][j]) for j in range(n)
    )
    res["max_va_components"] = max(
        abs(t["va"]["va_total"][j] - sum(t["va"][k][j] for k in
                                        ("compensation", "other_taxes", "other_subsidies",
                                         "consumption_fixed_capital", "net_profit")))
        for j in range(n)
    )
    return res


def write_csv(t: dict, path: str) -> None:
    """Сохранить симметричную таблицу в CSV (разделитель ;, десятичная точка)."""
    import csv
    fd_keys = list(t["final_demand"])
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["industry"] + [f"{c}" for c in t["codes"]] + fd_keys + ["total_use"])
        for i, c in enumerate(t["codes"]):
            w.writerow([c] + [f"{t['Z'][i][j]:.1f}" for j in range(len(t["Z"]))]
                       + [f"{t['final_demand'][k][i]:.1f}" for k in fd_keys]
                       + [f"{t['total_use'][i]:.1f}"])
        for k in ("compensation", "other_taxes", "other_subsidies",
                  "consumption_fixed_capital", "net_profit"):
            w.writerow([k] + [f"{t['va'][k][j]:.1f}" for j in range(len(t["Z"]))] + [""] * (len(fd_keys) + 1))
        w.writerow(["va_total"] + [f"{t['va']['va_total'][j]:.1f}" for j in range(len(t["Z"]))] + [""] * (len(fd_keys) + 1))
        w.writerow(["output"] + [f"{t['output'][j]:.1f}" for j in range(len(t["Z"]))] + [""] * (len(fd_keys) + 1))
