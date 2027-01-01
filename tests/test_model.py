#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверки прототипа модели: данные, тождества, backtest, порядок сценариев."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import model  # noqa: E402

ok, bad = [], []


def check(name, cond, extra=""):
    (ok if cond else bad).append(name)
    print(("  PASS: " if cond else "  FAIL: ") + name + ("" if cond else " | " + str(extra)[:200]))


def main():
    s = model.load_series()
    h = model.history(s)
    check("18 рядов загружены", len(s) >= 18, len(s))
    check("история 2005–2024", h[0]["year"] == 2005 and h[-1]["year"] == 2024, (h[0]["year"], h[-1]["year"]))
    check("ВВП 2024 = 72.9 млрд (МБ)", 60e9 < h[-1]["gdp"] < 90e9, h[-1]["gdp"])

    # тождества
    max_res = 0.0
    for i in range(1, len(h)):
        exp = h[i - 1]["capital"] * (1 - model.ASSUMPTIONS["delta"]) + h[i - 1]["investment"]
        max_res = max(max_res, abs(exp - h[i]["capital"]) / h[i]["capital"])
    check("K_{t+1}=K_t(1-δ)+I_t", max_res < 1e-9, max_res)

    sc = model.scenarios(s, h)
    for k, p in sc.items():
        vs = p["params"]["va_share"]
        check(k + ": доли ВДС = 1", abs(sum(vs.values()) - 1) < 1e-6, vs)
        rows = model.simulate(s, h, p["params"])
        check(k + ": 2025–2050, 27 точек", len(rows) == 27 and rows[0]["year"] == 2024 and rows[-1]["year"] == 2050, len(rows))
        # тождества симуляции
        r52 = [r for r in rows if r["year"] == 2050][0]
        check(k + ": доход = труд + прибыль", abs(r52["labor_income"] + r52["profit"] - r52["gdp"]) / r52["gdp"] < 1e-9)
        check(k + ": +tax<1, долг > 0", 0 < r52["debt_pct"] < 1000, r52["debt_pct"])
        check(k + ": ВДС секторов = ВВП", abs(sum(r52["va"].values()) - r52["gdp"]) / r52["gdp"] < 1e-9)

    # backtest
    bt = model.backtest(s, h)
    check("backtest MAPE < 10%", bt["mape_pct"] < 10, round(bt["mape_pct"], 2))
    check("backtest 9 лет", len(bt["rows"]) == 9, len(bt["rows"]))

    # порядок сценариев
    g = {k: model.simulate(s, h, p["params"])[-1]["gdp"] for k, p in sc.items()}
    check("S5 > S1 > S0", g["S5"] > g["S1"] > g["S0"], {k: round(v / 1e9, 1) for k, v in g.items()})
    check("S0 > S3 > S4", g["S0"] > g["S3"] > g["S4"], {k: round(v / 1e9, 1) for k, v in g.items()})
    check("S2 > S0", g["S2"] > g["S0"], {k: round(v / 1e9, 1) for k, v in g.items()})

    # стресс бьёт по выпуску сильнее, чем инерционный (ext<1 в 2027)
    rows4 = model.simulate(s, h, sc["S4"]["params"])
    r27 = [r for r in rows4 if r["year"] == 2027][0]
    check("S4: внешний шок 2027 (ext<1)", r27["ext_index"] < 1.0, r27["ext_index"])

    print("\n==== RESULT: PASS=%d FAIL=%d ====" % (len(ok), len(bad)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
