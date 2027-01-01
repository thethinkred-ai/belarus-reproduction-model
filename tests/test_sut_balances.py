#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка тождеств официальных таблиц «затраты — выпуск» Белстата.

Файлы Белстата в репозиторий не входят (правовой статус pending_review).
Путь — переменная окружения SUT_DIR (по умолчанию
/root/hermes-project/outputs/belstat-inventory). Если файлов нет — тест
печатает SKIP и завершается с кодом 0 (в CI они не доступны).
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import sut  # noqa: E402
import sut_aggregate  # noqa: E402

ok, bad = [], []


def check(name, cond, extra=""):
    (ok if cond else bad).append(name)
    print(("  PASS: " if cond else "  FAIL: ") + name + ("" if cond else " | " + str(extra)[:200]))


EXPECTED = {
    # год: (всего ресурсов в ценах покупателя, всего выпуск, всего промежуточное потребление)
    2017: (291718614.0, 207305970.0, 115565161.0),
    2018: (340628937.0, 238770239.0, 133983599.0),
    2019: (365545593.0, 259380354.0, 142219318.0),
    2020: (383133132.0, 277607848.0, 146690924.0),
}


def main():
    files = sut.find_files()
    usable = []
    for f in files:
        try:
            w = sut.read_xlsx(f)
        except Exception as e:  # noqa: BLE001
            print("  SKIP: %s — %s" % (os.path.basename(f), e))
            continue
        if "Ресурсы" in w and "Цены_пок" in w:
            usable.append(f)

    if not usable:
        print("  SKIP: файлы SUT не найдены в %s" % sut.default_dir())
        print("\n==== RESULT: PASS=0 FAIL=0 SKIP=1 ====")
        return 0

    for f in usable:
        base = os.path.basename(f)
        year = int("".join(ch for ch in base if ch.isdigit())[:4])
        r = sut.check_sut(f)
        print("  %s: отраслей %d, продуктов %d, невязки: Supply-Use %.2f, Output-IC-VA %.2f"
              % (base, r["n_industries"], r["n_products"], r["res_supply_use"], r["res_output_ic_va"]))
        check("%d: отраслей 83" % year, r["n_industries"] == 83, r["n_industries"])
        check("%d: продуктов 83" % year, r["n_products"] == 83, r["n_products"])
        check("%d: Supply_i = Use_i по каждому продукту" % year, r["res_supply_use"] <= 1.0, r["res_supply_use"])
        check("%d: Output_j = IC_j + VA_j по каждой отрасли" % year, r["res_output_ic_va"] <= 1.0, r["res_output_ic_va"])
        check("%d: выпуск + импорт = ресурсы в основных ценах" % year, r["res_resources_basic"] <= 1.0, r["res_resources_basic"])
        check("%d: ресурсы осн. + наценки + налоги = ресурсы в ценах покупателя" % year,
              r["res_resources_purchasers"] <= 1.0, r["res_resources_purchasers"])
        check("%d: сумма ресурсов = сумма использования" % year,
              abs(r["total_supply"] - sum(r["data"]["use"])) <= 1.0,
              (r["total_supply"], sum(r["data"]["use"])))
        check("%d: сумма ВДС + ПП = сумма выпуска" % year,
              abs((r["total_va"] + r["total_ic"]) - r["total_output"]) <= 1.0,
              (r["total_va"], r["total_ic"], r["total_output"]))
        if year in EXPECTED:
            exp_sup, exp_out, exp_ic = EXPECTED[year]
            check("%d: итоги совпадают с эталоном" % year,
                  abs(r["total_supply"] - exp_sup) <= 1.0
                  and abs(r["total_output"] - exp_out) <= 1.0
                  and abs(r["total_ic"] - exp_ic) <= 1.0,
                  (r["total_supply"], r["total_output"], r["total_ic"]))
        d = r["data"]
        check("%d: доля ВДС в выпуске в (0,1)" % year,
              all(0 < v / o < 1 for v, o in zip(d["va"], d["output_ind"]) if o),
              "")
        agg = sut_aggregate.aggregate(d)
        chk = sut_aggregate.check_aggregation(d, agg)
        check("%d: агрегация 83 → 27 групп" % year, 25 <= chk["n_groups"] <= 35, chk["n_groups"])
        check("%d: агрегация сохраняет итоги и тождества" % year,
              chk["ok"] and chk["max_total_diff"] <= 1.0, chk)
        co = sut.parse_coefficients(f)
        check("%d: коэффициенты — квадратная матрица %d×%d" % (year, len(co["codes"]), len(co["direct"][0])),
              len(co["codes"]) == len(co["direct"][0]), "")
        flat = [v for row in co["direct"] + co["total"] for v in row]
        check("%d: коэффициенты неотрицательны" % year, min(flat) >= -1e-9, min(flat))

    print("\n==== RESULT: PASS=%d FAIL=%d ====" % (len(ok), len(bad)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
