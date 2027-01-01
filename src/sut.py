#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Чтение таблиц «затраты — выпуск» Белстата (xlsx) и проверка тождеств SUT.

Только стандартная библиотека: xlsx читается как zip с XML.
Файлы Белстата в репозиторий не входят (правовой статус pending_review) —
путь задаётся аргументом или переменной окружения SUT_DIR.

Структура книги (проверено на файлах 2019 и 2020 годов):
  «Ресурсы»   — строки 9..91: продукты 01..83; столбцы D..CH: отрасли 01..83;
                CI — выпуск в основных ценах, CJ — импорт, CK — ресурсы в основных ценах,
                CL — транспортные наценки, CM — торговые наценки, CN — чистые налоги
                на продукты, CO — ресурсы в ценах покупателя;
                строка 92 — итог по столбцам.
  «Цены_пок»  — те же продукты и отрасли; D..CH — промежуточное потребление;
                строка 92 — итого использовано в ценах покупателя,
                93 — оплата труда, 94 — другие налоги на производство, 95 — другие субсидии,
                96 — потребление основного капитала, 97 — чистая прибыль,
                98 — ВДС в основных ценах, 99 — выпуск в основных ценах.
"""
from __future__ import annotations

import os
import re
import zipfile
from xml.etree import ElementTree as ET

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RNS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

N_IND = 83  # отраслей и продуктов в таблицах 2019–2020


def colnum(s: str) -> int:
    n = 0
    for ch in s:
        n = n * 26 + ord(ch) - 64
    return n


def colname(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def read_xlsx(path: str) -> dict:
    """Вернуть {имя листа: {номер строки: {столбец: значение}}}."""
    z = zipfile.ZipFile(path)
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    sst = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(NS + "si"):
            sst.append("".join(t.text or "" for t in si.iter(NS + "t")))
    out = {}
    for s in wb.find(NS + "sheets"):
        name = s.get("name")
        target = rels[s.get(RNS + "id")].lstrip("/")
        if not target.startswith("xl/"):
            target = "xl/" + target
        root = ET.fromstring(z.read(target))
        rows = {}
        for row in root.iter(NS + "row"):
            d = {}
            for c in row.findall(NS + "c"):
                col = re.match(r"[A-Z]+", c.get("r")).group()
                t = c.get("t")
                v = c.find(NS + "v")
                isx = c.find(NS + "is")
                if t == "s" and v is not None:
                    val = sst[int(v.text)]
                elif t == "inlineStr" and isx is not None:
                    val = "".join(x.text or "" for x in isx.iter(NS + "t"))
                elif v is not None:
                    val = v.text
                else:
                    val = None
                d[col] = val
            rows[int(row.get("r"))] = d
        out[name] = rows
    return out


def num(x):
    if x is None:
        return None
    s = str(x).replace("\xa0", "").replace(" ", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _find_row(rows: dict, needle: str) -> int:
    for rn in sorted(rows):
        b = rows[rn].get("B") or ""
        if needle in str(b):
            return rn
    raise KeyError(needle)


def parse_sut(path: str) -> dict:
    """Разобрать книгу «Система таблиц Затраты-Выпуск» в плоскую структуру."""
    w = read_xlsx(path)
    res, use = w["Ресурсы"], w["Цены_пок"]

    ind_cols = [
        c for c, v in res[7].items()
        if v is not None and str(v).strip().isdigit() and 1 <= int(v) <= N_IND
    ]
    ind_cols = sorted((c for c in ind_cols if colnum(c) <= colnum("CH")), key=colnum)
    if len(ind_cols) != N_IND:
        raise ValueError("ожидалось %d отраслей, найдено %d" % (N_IND, len(ind_cols)))

    prod_rows = [rn for rn in sorted(res) if 9 <= rn <= 91]
    if len(prod_rows) != N_IND:
        raise ValueError("ожидалось %d продуктов, найдено %d" % (N_IND, len(prod_rows)))

    tot = _find_row(use, "Итого использовано")
    va = _find_row(use, "Валовая добавленная стоимость")
    out = _find_row(use, "Выпуск товаров")

    data = {
        "industries": [str(res[7][c]).strip() for c in ind_cols],
        "products": [str(res[rn].get("C") or "").strip() for rn in prod_rows],
        "supply": [num(res[rn].get("CO")) for rn in prod_rows],
        "use": [num(use[rn].get("CQ")) for rn in prod_rows],
        "output": [num(res[rn].get("CI")) for rn in prod_rows],
        "import": [num(res[rn].get("CJ")) for rn in prod_rows],
        "res_basic": [num(res[rn].get("CK")) for rn in prod_rows],
        "margin_tr": [num(res[rn].get("CL")) for rn in prod_rows],
        "margin_trd": [num(res[rn].get("CM")) for rn in prod_rows],
        "taxes_net": [num(res[rn].get("CN")) for rn in prod_rows],
        "ic": [num(use[tot].get(c)) for c in ind_cols],
        "va": [num(use[va].get(c)) for c in ind_cols],
        "output_ind": [num(use[out].get(c)) for c in ind_cols],
    }
    # Матрица промежуточного потребления (продукты × отрасли) и конечный спрос.
    data["ic_matrix"] = [
        [num(use[rn].get(c)) or 0.0 for c in ind_cols] for rn in prod_rows
    ]
    # конечный спрос = всего использовано (CQ) − промежуточный спрос (CI)
    fd = []
    for i, rn in enumerate(prod_rows):
        tot_use = num(use[rn].get("CQ")) or 0.0
        ic_row = num(use[rn].get("CI")) or 0.0
        fd.append(tot_use - ic_row)
    data["final_demand"] = fd
    return data


def check_sut(path: str, tol: float = 1.0) -> dict:
    """Проверить тождества и вернуть невязки (абсолютные, в единицах таблицы)."""
    d = parse_sut(path)
    res_su = max(abs(a - b) for a, b in zip(d["supply"], d["use"]))
    res_icva = max(abs(o - (ic + va)) for o, ic, va in zip(d["output_ind"], d["ic"], d["va"]))
    res_basic = max(abs(o + im - rk) for o, im, rk in zip(d["output"], d["import"], d["res_basic"]))
    res_purch = max(
        abs(rk + tr + tg + tx - su)
        for rk, tr, tg, tx, su in zip(d["res_basic"], d["margin_tr"], d["margin_trd"], d["taxes_net"], d["supply"])
    )
    return {
        "n_industries": len(d["industries"]),
        "n_products": len(d["products"]),
        "res_supply_use": res_su,
        "res_output_ic_va": res_icva,
        "res_resources_basic": res_basic,
        "res_resources_purchasers": res_purch,
        "total_supply": sum(d["supply"]),
        "total_output": sum(d["output_ind"]),
        "total_ic": sum(d["ic"]),
        "total_va": sum(d["va"]),
        "ok": max(res_su, res_icva, res_basic, res_purch) <= tol,
        "data": d,
    }


def default_dir() -> str:
    return os.environ.get("SUT_DIR", "/root/hermes-project/outputs/belstat-inventory")


def find_files(directory: str | None = None) -> list[str]:
    directory = directory or default_dir()
    if not os.path.isdir(directory):
        return []
    return sorted(
        os.path.join(directory, f) for f in os.listdir(directory) if f.lower().endswith(".xlsx")
    )

def parse_coefficients(path: str) -> dict:
    """Разобрать лист «Коэффициенты» (прямые и полные затраты).

    Возвращает {"codes": [...], "names": [...], "direct": [[...]], "total": [[...]]}.
    Файл 2021 года: 69 видов деятельности (коды 01..69), столбцы парами
    «прямые»/«полные»; файл 2019 года: 83 вида деятельности.
    """
    w = read_xlsx(path)
    k = w["Коэффициенты"]
    # колонка, где в строке 6 написано «прямые»
    start = None
    for c, v in k.get(6, {}).items():
        if v and "прямые" in str(v).lower():
            start = colnum(c)
            break
    if start is None:
        raise ValueError("не найден столбец «прямые»")
    maxcol = max(colnum(c) for d in k.values() for c, v in d.items() if v not in (None, ""))
    n_pairs = (maxcol - start + 1) // 2
    # колонка кода — из A, B, C та, где больше всего числовых кодов в строках 9+
    code_col, best = None, -1
    data_rows = [rn for rn in sorted(k) if rn >= 9]
    for cc in ("A", "B", "C"):
        n = sum(1 for rn in data_rows if str(k[rn].get(cc) or "").strip().isdigit()
                and len(str(k[rn].get(cc)).strip()) <= 2)
        if n > best:
            code_col, best = cc, n
    codes, names, direct, total = [], [], [], []
    for rn in data_rows:
        code = k[rn].get(code_col)
        if code is None or not str(code).strip().isdigit():
            continue
        nm = str(k[rn].get("A") or k[rn].get("B") or "")
        if "Суммарн" in nm:
            continue
        codes.append(str(code).strip())
        names.append(nm)
        drow, trow = [], []
        for j in range(n_pairs):
            drow.append(num(k[rn].get(colname(start + 2 * j))) or 0.0)
            trow.append(num(k[rn].get(colname(start + 2 * j + 1))) or 0.0)
        direct.append(drow)
        total.append(trow)
    return {"codes": codes, "names": names, "direct": direct, "total": total}
