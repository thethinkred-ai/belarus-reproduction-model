#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Агрегированная матрица прямых затрат 27×27 и обратная матрица Леонтьева.

Только стандартная библиотека. Основа — SUT Белстата (см. src/sut.py).
with_margins=True добавляет маржинальный блок: выпуск торговли и транспорта
реализуется через наценки (листы «Торг_наценки», «Трансп_наценки»).
"""
from __future__ import annotations

import sut
import sut_aggregate as agg_mod


def invert(M: list[list[float]]) -> list[list[float]]:
    """Обратная матрица методом Гаусса — Жордана с выбором ведущего элемента."""
    n = len(M)
    aug = [M[i][:] + [1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(aug[r][c]))
        if abs(aug[p][c]) < 1e-12:
            raise ValueError("матрица вырождена: столбец %d" % c)
        aug[c], aug[p] = aug[p], aug[c]
        pv = aug[c][c]
        aug[c] = [x / pv for x in aug[c]]
        for r in range(n):
            if r != c and abs(aug[r][c]) > 1e-15:
                f = aug[r][c]
                aug[r] = [a - f * b for a, b in zip(aug[r], aug[c])]
    return [row[n:] for row in aug]


def matvec(M, v):
    return [sum(a * b for a, b in zip(r, v)) for r in M]


def spectral_radius(M, iters: int = 200) -> float:
    """Оценка спектрального радиуса степенным методом."""
    n = len(M)
    v = [1.0] * n
    lam = 0.0
    for _ in range(iters):
        w = matvec(M, v)
        s = max(abs(x) for x in w) or 1.0
        v = [x / s for x in w]
        lam = s
    return lam


def build_domestic_model(path: str, with_margins: bool = False) -> dict:
    """Модель «выпуск = A·выпуск + конечный спрос» по отечественным товарам (основные цены).

    with_margins=True — добавляет наценки к строкам групп G (торговля) и H (транспорт)
    и к их конечному спросу.
    """
    w = sut.read_xlsx(path)
    d = sut.parse_sut(path)
    n = len(agg_mod.GROUPS)
    idx = {g[0]: i for i, g in enumerate(agg_mod.GROUPS)}
    ic = [[sut.num(w["Отеч_товары"][rn].get(sut.colname(k))) or 0.0 for k in range(4, 87)]
          for rn in range(9, 92)]
    y_raw = [
        (sut.num(w["Отеч_товары"][rn].get("CQ")) or 0.0)
        - (sut.num(w["Отеч_товары"][rn].get("CI")) or 0.0)
        for rn in range(9, 92)
    ]
    out = d["output_ind"]

    # невязка по продуктам (базовый режим, 83 продукта): x − A·x − y
    res = []
    for i in range(83):
        ax = sum((ic[i][j] / out[j] if out[j] else 0.0) * out[j] for j in range(83))
        res.append(out[i] - ax - y_raw[i])

    # агрегирование
    Amat = [[0.0] * n for _ in range(n)]
    y = [0.0] * n
    x = [0.0] * n
    for i, pc in enumerate(d["products"]):
        gi = idx[agg_mod.group_of(pc)[0]]
        y[gi] += y_raw[i]
        for j, cj in enumerate(d["industries"]):
            gj = idx[agg_mod.group_of(cj)[0]]
            Amat[gi][gj] += ic[i][j]
    for g, (gc, gname, codes) in enumerate(agg_mod.GROUPS):
        x[g] = sum(out[i] for i, code in enumerate(d["industries"]) if code in codes)

    # маржинальный блок: наценки по столбцам-отраслям + конечный спрос
    if with_margins:
        for sheet, grp in (("Торг_наценки", "G"), ("Трансп_наценки", "H")):
            s = w[sheet]
            gi = idx[grp]
            for j, cj in enumerate(d["industries"]):
                gj = idx[agg_mod.group_of(cj)[0]]
                m = sum(sut.num(s[rn].get(sut.colname(4 + j))) or 0.0 for rn in range(9, 92))
                Amat[gi][gj] += m
            y[gi] += sum(
                (sut.num(s[rn].get("CQ")) or 0.0) - (sut.num(s[rn].get("CI")) or 0.0)
                for rn in range(9, 92)
            )

    for j in range(n):
        if x[j]:
            for i in range(n):
                Amat[i][j] /= x[j]

    res27 = [x[i] - sum(Amat[i][j] * x[j] for j in range(n)) - y[i] for i in range(n)]
    return {"A": Amat, "output": x, "y": y, "residual_83": res, "residual_27": res27,
            "codes": [g[0] for g in agg_mod.GROUPS], "products": d["products"]}


def check_model(m: dict) -> dict:
    """Свойства матрицы: продуктивность, обратная, невязка замыкания."""
    n = len(m["A"])
    I_minus_A = [[(1.0 if i == j else 0.0) - m["A"][i][j] for j in range(n)] for i in range(n)]
    inv = invert(I_minus_A)
    xs = matvec(inv, m["y"])
    dev = [xs[i] - m["output"][i] for i in range(n)]
    return {
        "n": n,
        "min_inverse": min(min(r) for r in inv),
        "max_colsum_A": max(sum(m["A"][i][j] for i in range(n)) for j in range(n)),
        "spectral_radius": spectral_radius(m["A"]),
        "n_residual_exact_83": sum(1 for r in m["residual_83"] if abs(r) <= 1000),
        "max_abs_residual_83": max(abs(r) for r in m["residual_83"]),
        "max_abs_residual_27": max(abs(r) for r in m["residual_27"]),
        "residual_27": m["residual_27"],
        "max_abs_dev_27": max(abs(x) for x in dev),
        "dev_27": dev,
        "residual_83": m["residual_83"],
        "products": m["products"],
    }
