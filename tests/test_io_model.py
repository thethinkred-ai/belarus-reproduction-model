#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка агрегированной матрицы прямых затрат 27×27 и обратной матрицы Леонтьева.

Данные Белстата вне репозитория (SUT_DIR). Без файлов — SKIP.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import sut  # noqa: E402
import io_model  # noqa: E402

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
        m = io_model.build_domestic_model(f)
        r = io_model.check_model(m)
        print("  %s: ρ(A)=%.3f, max столбцовый итог A=%.3f, минимум обратной=%.3g, невязка замыкания: точных %d/83, макс %.1f млн"
              % (os.path.basename(f), r["spectral_radius"], r["max_colsum_A"], r["min_inverse"],
                 r["n_residual_exact_83"], r["max_abs_residual_83"] / 1e6))
        check("%d: матрица 27×27" % year, r["n"] == 27, r["n"])
        check("%d: продуктивность ρ(A) < 1" % year, r["spectral_radius"] < 1.0, r["spectral_radius"])
        check("%d: суммы столбцов A < 1" % year, r["max_colsum_A"] < 1.0, r["max_colsum_A"])
        check("%d: обратная матрица неотрицательна" % year, r["min_inverse"] >= -1e-12, r["min_inverse"])
        check("%d: замыкание x = A·x + y точно по ≥ 75 продуктам из 83" % year,
              r["n_residual_exact_83"] >= 75, r["n_residual_exact_83"])
        # отклонение по агрегатам концентрируется в торговле (G) и транспорте (H) — маржинальные услуги
        dev = r["dev_27"]
        tot = sum(abs(x) for x in dev) or 1.0
        gh = sum(abs(dev[i]) for i, g in enumerate(m["codes"]) if g in ("G", "H"))
        check("%d: расхождение замыкания сосредоточено в G и H (>65 %%)" % year, gh / tot > 0.65,
              round(gh / tot, 3))
        # невязки по продуктам — только торговля/транспорт (коды 38–44)
        bad_codes = sorted(c for c, x in zip(m["products"], r["residual_83"]) if abs(x) > 1000)
        check("%d: невязки только по продуктовым кодам 38–45 (торговля, транспорт)" % year,
              all(38 <= int(c) <= 45 for c in bad_codes), bad_codes)
        check("%d: максимум отклонения < 10 %% всего выпуска" % year,
              r["max_abs_dev_27"] < 0.10 * sum(m["output"]),
              (r["max_abs_dev_27"], sum(m["output"])))
        # коэффициенты Белстата (лист «Коэффициенты», на 1000 руб.) = Цены_осн / выпуск × 1000
        w = sut.read_xlsx(f)
        co = sut.parse_coefficients(f)
        cls = [sut.colname(k) for k in range(4, 87)]
        out83 = [sut.num(w["Цены_пок"][99].get(c)) or 0.0 for c in cls]
        A83 = [[((sut.num(w["Цены_осн"][rn].get(cls[j])) or 0.0) / out83[j]) if out83[j] else 0.0
                for j in range(83)] for rn in range(9, 92)]
        dif = [abs(co["direct"][i][j] / 1000 - A83[i][j]) for i in range(83) for j in range(83)
               if A83[i][j] > 0.001]
        share = sum(1 for x in dif if x <= 0.001) / len(dif)
        check("%d: коэффициенты = Цены_осн/выпуск×1000 (совпадает ≥95 %% ячеек)" % year, share >= 0.95,
              round(share, 3))
        check("%d: максимальное расхождение коэффициентов < 0.1" % year, max(dif) < 0.1, round(max(dif), 3))
        # маржинальный блок: наценки закрывают G, у H остаётся небольшой остаток
        mm = io_model.build_domestic_model(f, with_margins=True)
        rm = io_model.check_model(mm)
        res27 = rm["residual_27"]
        bad27 = [(mm["codes"][i], round(v / 1e6, 2)) for i, v in enumerate(res27) if abs(v) > 1e6]
        print("  %d: с наценками невязка max %.2f млрд, группы: %s" % (year, rm["max_abs_residual_27"] / 1e6, bad27))
        check("%d: с наценками невязка ≤ 2.5 млрд" % year, rm["max_abs_residual_27"] <= 2.5e9,
              rm["max_abs_residual_27"])
        check("%d: с наценками невязка только в H" % year, all(g == "H" for g, _ in bad27), bad27)
        check("%d: наценки сокращают невязку не менее чем в 5 раз" % year,
              rm["max_abs_residual_27"] < r["max_abs_dev_27"] / 5, (rm["max_abs_residual_27"], r["max_abs_dev_27"]))

    print("\n==== RESULT: PASS=%d FAIL=%d ====" % (len(ok), len(bad)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
