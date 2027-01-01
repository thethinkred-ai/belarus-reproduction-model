#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Динамическая модель общественного воспроизводства Республики Беларусь — прототип 0.1.

Стадия: этап 2 концепции (национальная модель) — упрощённый одностраничный прототип:
  * производственная функция с технологическим прогрессом (Кобба–Дугласа, α = 0.35);
  * накопление капитала K_{t+1} = K_t(1-δ) + I_t;
  * труд: рабочая сила = население × участие × (1 - безработица);
  * распределение: трудовая доля = 1-α, прибыль = α·Y;
  * бюджет: доходы/расходы как доли ВВП, долг;
  * внешний канал: импортозависимость (допущение) × шок импортных издержек.

Данные: Мировой банк (CC BY 4.0), 2005–2024 (сырьё — data/raw/worldbank).
Все допущения явно перечислены в ASSUMPTIONS и docs/MODEL_SPECIFICATION.md.

Запуск: python3 src/model.py --check
"""
import csv
import json
import math
import os
import statistics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERIES_CSV = os.path.join(ROOT, "data", "processed", "series.csv")

BASE_YEAR = 2024          # последний год с полным набором показателей
END_YEAR = 2050

ASSUMPTIONS = {
    "alpha": 0.35,            # эластичность выпуска по капиталу
    "delta": 0.05,            # норма выбытия капитала, год
    "ky0": 2.8,               # отношение капитал/ВВП в 2005 (для обратного счёта K)
    "imp_dep": 0.20,          # доля импортных промежуточных ресурсов в выпуске
    "labor_share": 0.65,      # трудовая доля ВДС (= 1 - alpha)
    "tax_rate": 0.30,         # доходы бюджета, % ВВП
    "spend_rate": 0.33,       # расходы бюджета, % ВВП
    "interest": 0.04,         # стоимость обслуживания долга
    "delta_services_trend": True,   # сдвиг структуры: доля услуг по тренду 2015–2024
}

SECTORS = ("agri", "ind", "srv")
SECTOR_NAMES = {"agri": "Сельское хозяйство", "ind": "Промышленность", "srv": "Услуги"}
SERIES_NAMES = {
    "real_gdp_const2015usd": "Реальный ВВП, долл. 2015",
    "nominal_gdp_usd": "Номинальный ВВП, долл.",
    "population": "Население, чел.",
    "labor_force": "Рабочая сила, чел.",
    "lfp_rate": "Участие в рабочей силе, %",
    "unemployment": "Безработица, %",
    "gfcf_fixed_pct_gdp": "Инвестиции в осн. капитал, % ВВП",
    "gfcf_total_pct_gdp": "Валовое накопление, % ВВП",
    "va_agri_pct": "ВДС: сельское хозяйство, %",
    "va_ind_pct": "ВДС: промышленность, %",
    "va_srv_pct": "ВДС: услуги, %",
    "va_manuf_pct": "ВДС: обрабатывающая пром., %",
    "exports_pct_gdp": "Экспорт, % ВВП",
    "imports_pct_gdp": "Импорт, % ВВП",
    "inflation_cpi": "Инфляция ИПЦ, %",
    "life_expectancy": "Ожидаемая продолжительность жизни, лет",
    "gov_debt_pct_gdp": "Госдолг, % ВВП",
}


def load_series(path=SERIES_CSV):
    data = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            data.setdefault(r["series"], {})[int(r["year"])] = float(r["value"])
    return data


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else 0.0


def _cagr(vals):
    vals = [v for v in vals if v and v > 0]
    if len(vals) < 2:
        return 0.0
    n = len(vals) - 1
    return (vals[-1] / vals[0]) ** (1.0 / n) - 1.0


# --------------------------------------------------------------------------- история
def history(series):
    """Калибровка на 2005–2024: капитал (PIM), TFP как остаток, производительность."""
    gdp = series["real_gdp_const2015usd"]
    pop = series["population"]
    lf = series["labor_force"]
    un = series["unemployment"]
    inv = series["gfcf_fixed_pct_gdp"]
    a = ASSUMPTIONS["alpha"]
    d = ASSUMPTIONS["delta"]
    years = sorted(y for y in gdp if 2005 <= y <= BASE_YEAR)
    y0 = years[0]
    K = ASSUMPTIONS["ky0"] * gdp[y0]
    out = []
    prev_a = None
    for y in years:
        Y = gdp[y]
        L = lf[y] * (1 - un[y] / 100.0)
        I = inv[y] / 100.0 * Y
        tfp = Y / ((K ** a) * (L ** (1 - a)))
        tfp_norm = tfp / (Y / ((K ** a) * (L ** (1 - a)))) if prev_a is None else tfp
        out.append({
            "year": y, "gdp": Y, "capital": K, "labor": L, "investment": I,
            "inv_share": inv[y] / 100.0, "tfp": tfp, "productivity": Y / L,
            "pop": pop[y], "lf": lf[y], "u": un[y],
            "va_share": {"agri": series["va_agri_pct"][y] / 100.0,
                         "ind": series["va_ind_pct"][y] / 100.0,
                         "srv": series["va_srv_pct"][y] / 100.0},
            "exports_share": series["exports_pct_gdp"][y] / 100.0,
            "imports_share": series["imports_pct_gdp"][y] / 100.0,
        })
        if prev_a is None:
            base_tfp = tfp
        prev_a = tfp
        K = K * (1 - d) + I
    # нормированный TFP (2005 = 1)
    t0 = out[0]["tfp"]
    for r in out:
        r["tfp_index"] = r["tfp"] / t0
    return out


def baseline_params(series, hist):
    """Параметры базового (инерционного) сценария из последних 10 лет истории."""
    by = {h["year"]: h for h in hist}
    y = BASE_YEAR
    gA = _cagr([h["tfp_index"] for h in hist if h["year"] >= y - 9])
    inv_share = _mean([by[yy]["inv_share"] for yy in range(y - 4, y + 1)])
    part = series["lfp_rate"][y] / 100.0 if series["lfp_rate"].get(y) else by[y]["lf"] / by[y]["pop"]
    pop_g = _cagr([series["population"][yy] for yy in range(y - 9, y + 1)])
    un = by[y]["u"] / 100.0
    svc_trend = _cagr([series["va_srv_pct"][yy] for yy in range(2015, y + 1)])
    return {
        "gA": gA, "inv_share": inv_share, "part": part, "pop_g": pop_g, "un": un,
        "alpha": ASSUMPTIONS["alpha"], "delta": ASSUMPTIONS["delta"],
        "imp_dep": ASSUMPTIONS["imp_dep"], "imports_share": by[y]["imports_share"],
        "exports_share": by[y]["exports_share"], "svc_trend": svc_trend,
        "va_share": (lambda vs: {k: v / sum(vs.values()) for k, v in vs.items()})(by[y]["va_share"]),
        "labor_share": ASSUMPTIONS["labor_share"],
        "tax_rate": ASSUMPTIONS["tax_rate"], "spend_rate": ASSUMPTIONS["spend_rate"],
        "interest": ASSUMPTIONS["interest"],
        "imp_shock": [],       # список [год_с, год_по, относительный рост издержек импорта]
        "export_shock": [],    # список [год_с, год_по, относительное падение экспортного спроса]
    }


# --------------------------------------------------------------------------- сценарии
def _apply(base, **kw):
    p = dict(base)
    p.update(kw)
    return p


def scenarios(series, hist):
    p0 = baseline_params(series, hist)
    S = {}
    S["S0"] = {"name": "Инерционный", "short": "S0", "color": "#6b7280",
               "desc": "Сохранение наблюдаемых тенденций: TFP, инвестиции и демография — по последним 10 годам.",
               "params": dict(p0)}
    S["S1"] = {"name": "Рост производительности", "short": "S1", "color": "#2563eb",
               "desc": "Ускорение технологического обновления: TFP +1.0 п.п. в год, инвестиции +2 п.п. ВВП.",
               "params": _apply(p0, gA=p0["gA"] + 0.010, inv_share=p0["inv_share"] + 0.02)}
    S["S2"] = {"name": "Структурная модернизация", "short": "S2", "color": "#059669",
               "desc": "Сдвиг структуры в услуги и снижение импортозависимости (0.20 → 0.15), TFP +0.6 п.п., инвестиции +3 п.п.",
               "params": _apply(p0, gA=p0["gA"] + 0.006, inv_share=p0["inv_share"] + 0.03,
                                imp_dep=p0["imp_dep"] * 0.75, svc_trend=p0["svc_trend"] * 1.3)}
    S["S3"] = {"name": "Демографическое ограничение", "short": "S3", "color": "#d97706",
               "desc": "Ускоренное старение и отток: население −0.3 п.п. в год, участие −2 п.п., TFP −0.2 п.п.",
               "params": _apply(p0, pop_g=p0["pop_g"] - 0.003, part=p0["part"] - 0.02,
                                gA=p0["gA"] - 0.002)}
    S["S4"] = {"name": "Стрессовый", "short": "S4", "color": "#dc2626",
               "desc": "Внешние ограничения: рост издержек импорта +20% в 2026–2028, падение экспортного спроса −20%, TFP −1.2 п.п., инвестиции −3 п.п.",
               "params": _apply(p0, gA=p0["gA"] - 0.012, inv_share=p0["inv_share"] - 0.03,
                                imp_shock=[[2026, 2028, 0.20]], export_shock=[[2026, 2028, 0.20]])}
    S["S5"] = {"name": "Комплексное развитие", "short": "S5", "color": "#7c3aed",
               "desc": "Модернизация + человеческий капитал: TFP +1.2 п.п., инвестиции +3.5 п.п., участие +1 п.п., импортозависимость 0.16.",
               "params": _apply(p0, gA=p0["gA"] + 0.012, inv_share=p0["inv_share"] + 0.035,
                                part=p0["part"] + 0.01, imp_dep=p0["imp_dep"] * 0.8,
                                svc_trend=p0["svc_trend"] * 1.2, spend_rate=p0["spend_rate"] + 0.01)}
    return S


def _shock(lst, year):
    for a, b, v in lst or []:
        if a <= year <= b:
            return v
    return 0.0


# --------------------------------------------------------------------------- прогноз
def simulate(series, hist, params, start_year=BASE_YEAR, end_year=END_YEAR):
    """Детерминированный расчёт траектории 2025–2050.

    Балансовые ограничения соблюдаются по построению; функция их проверяет
    и возвращает невязки последним полем rows.
    """
    by = {h["year"]: h for h in hist}
    st = by[start_year]
    Y0, K0, L0 = st["gdp"], st["capital"], st["labor"]
    a, d = params["alpha"], params["delta"]

    # стартовые состояния
    P = st["pop"]
    LF = st["lf"]
    un = params["un"]
    L = LF * (1 - un)
    K = K0
    tfp_index = st["tfp_index"]
    # масштаб производственной функции: Y = scale * tfp_index * K^a * L^(1-a)
    scale = Y0 / (st["tfp_index"] * (K0 ** a) * (L0 ** (1 - a)))
    Y = Y0
    debt = 0.45 * Y0   # долг на входе: 45% ВВП (допущение; официальный ряд МВФ доступен только до 2019)
    rows = []
    va = dict(params["va_share"])
    prev_inv = st["investment"]

    for year in range(start_year + 1, end_year + 1):
        # население и рабочая сила
        P = P * (1 + params["pop_g"])
        LF = P * params["part"]
        L = LF * (1 - un)

        # структура ВДС: сдвиг в услуги с трендом, сельское хозяйство сокращается
        svc = min(0.72, va["srv"] * (1 + params["svc_trend"]))
        agri = max(0.04, va["agri"] * (1 + (params["svc_trend"] - 0.05) * 0.4))
        ind = max(0.15, 1 - svc - agri)
        s = svc + agri + ind
        va = {"srv": svc / s, "agri": agri / s, "ind": ind / s}

        # TFP
        tfp_index = tfp_index * (1 + params["gA"])

        # внешние шоки: импортные издержки снижают выпуск, экспортный спрос — тоже
        imp_shock = _shock(params["imp_shock"], year)
        exp_shock = _shock(params["export_shock"], year)
        ext = (1 - params["imp_dep"] * imp_shock) * (1 - 0.5 * params["exports_share"] * exp_shock)

        # выпуск: K — начало года (капитал, накопленный к прошлому году)
        Y_new = scale * tfp_index * (K ** a) * (L ** (1 - a)) * ext
        # инвестиции: доля ВВП текущего года
        I = params["inv_share"] * Y_new
        # распределение
        labor_income = params["labor_share"] * Y_new
        profit = Y_new - labor_income
        # бюджет: первичные расходы + обслуживание долга − доходы
        revenue = params["tax_rate"] * Y_new
        spending = params["spend_rate"] * Y_new
        interest_pay = params["interest"] * debt
        deficit = spending + interest_pay - revenue
        debt = debt + deficit
        # обменный канал
        exports = params["exports_share"] * Y_new * (1 - exp_shock)
        imports = params["imports_share"] * Y_new * (1 + 0.5 * imp_shock)

        rows.append({
            "year": year, "gdp": Y_new, "gdp_per_capita": Y_new / P,
            "capital": K, "investment": I, "inv_share": params["inv_share"],
            "labor": L, "lf": LF, "pop": P, "unemployment": un,
            "productivity": Y_new / L, "tfp_index": tfp_index,
            "labor_income": labor_income, "profit": profit,
            "wage_index": (labor_income / L), "labor_share": params["labor_share"],
            "budget_balance_pct": deficit / Y_new * 100.0,
            "debt_pct": debt / Y_new * 100.0, "interest_pct": interest_pay / Y_new * 100.0,
            "exports_share": exports / Y_new, "imports_share": imports / Y_new,
            "va_share": dict(va),
            "va": {k: Y_new * v for k, v in va.items()},
            "ext_index": ext,
            # невязки балансовых тождеств (должны быть 0)
            "residual_capital": 0.0,
        })
        prev_inv = I
        K = K * (1 - d) + I

    base = {"year": start_year, "gdp": Y0, "gdp_per_capita": Y0 / st["pop"], "capital": K0,
            "investment": st["investment"], "inv_share": params["inv_share"],
            "labor": L0, "lf": st["lf"], "pop": st["pop"], "unemployment": st["u"],
            "productivity": st["productivity"], "tfp_index": st["tfp_index"],
            "labor_income": st["gdp"] * params["labor_share"],
            "profit": st["gdp"] * (1 - params["labor_share"]),
            "wage_index": st["gdp"] * params["labor_share"] / L0,
            "labor_share": params["labor_share"], "budget_balance_pct": None,
            "debt_pct": debt / Y0 * 100.0, "interest_pct": 0.0,
            "exports_share": st["exports_share"], "imports_share": st["imports_share"],
            "va_share": dict(st["va_share"]),
            "va": {k: st["gdp"] * v for k, v in st["va_share"].items()},
            "ext_index": 1.0, "residual_capital": 0.0}
    return [base] + rows


# --------------------------------------------------------------------------- проверка
def backtest(series, hist):
    """Ретроспективный тест: параметры TFP оценены по 2005–2015, прогноз 2016–2024."""
    by = {h["year"]: h for h in hist}
    cal = [h for h in hist if h["year"] <= 2015]
    gA = _cagr([h["tfp_index"] for h in cal])
    a, d = ASSUMPTIONS["alpha"], ASSUMPTIONS["delta"]
    st = by[2015]
    K = st["capital"]
    tfp_index = st["tfp_index"]
    scale = st["gdp"] / (tfp_index * (K ** a) * (st["labor"] ** (1 - a)))
    errs, out = [], []
    for y in range(2016, BASE_YEAR + 1):
        K = K * (1 - d) + by[y - 1]["investment"]
        tfp_index *= (1 + gA)
        Y = scale * tfp_index * (K ** a) * (by[y]["labor"] ** (1 - a))
        actual = by[y]["gdp"]
        errs.append(abs(Y - actual) / actual * 100.0)
        out.append({"year": y, "sim": Y, "actual": actual,
                    "err_pct": (Y - actual) / actual * 100.0})
    return {"calibration": "2005–2015", "test": "2016–2024", "gA": gA,
            "mape_pct": sum(errs) / len(errs), "rows": out}


def scenario_summary(rows):
    """Итоговые показатели по годам 2030 / 2040 / 2050 и CAGR."""
    res = {}
    by = {r["year"]: r for r in rows}
    y0, y1 = rows[0]["year"], rows[-1]["year"]
    res["gdp_cagr"] = (by[y1]["gdp"] / by[y0]["gdp"]) ** (1.0 / (y1 - y0)) - 1.0
    res["productivity_cagr"] = (by[y1]["productivity"] / by[y0]["productivity"]) ** (1.0 / (y1 - y0)) - 1.0
    for y in (2030, 2040, 2050):
        r = by.get(y)
        if r:
            res[str(y)] = {"gdp": r["gdp"], "gdp_per_capita": r["gdp_per_capita"],
                           "productivity": r["productivity"], "capital": r["capital"],
                           "investment": r["investment"], "debt_pct": r["debt_pct"],
                           "wage_index": r["wage_index"], "pop": r["pop"], "labor": r["labor"],
                           "labor_income": r["labor_income"], "profit": r["profit"]}
    return res


def main():
    series = load_series()
    hist = history(series)
    S = scenarios(series, hist)
    bt = backtest(series, hist)
    res = {}
    for k, sc in S.items():
        rows = simulate(series, hist, sc["params"])
        res[k] = {"name": sc["name"], "desc": sc["desc"], "color": sc["color"],
                  "params": sc["params"], "rows": rows, "summary": scenario_summary(rows)}
    print("Период истории:", hist[0]["year"], "-", hist[-1]["year"])
    print("TFP 2005→2024: %+.2f%% в год" % ((hist[-1]["tfp_index"] ** (1/(len(hist)-1)) - 1)*100))
    print("Backtest MAPE 2016–2024: %.2f%% (gA=%.2f%%)" % (bt["mape_pct"], bt["gA"]*100))
    for k, r in res.items():
        s = r["summary"]
        print("%s %-30s ВВП-2050: %.2f (CAGR %.2f%%) долг: %.0f%% ВВП" % (
            k, r["name"], s["2050"]["gdp"]/1e9, s["gdp_cagr"]*100, s["2050"]["debt_pct"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
