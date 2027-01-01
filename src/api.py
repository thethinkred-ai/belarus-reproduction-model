#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""API и статика дашборда «Динамическая модель воспроизводства Беларуси».

Только stdlib. Порт 8795 (localhost), перед ним nginx (model.thinkred.ru).
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import model  # noqa: E402

WEB = os.path.join(ROOT, "web")
SERIES = model.load_series()
HIST = model.history(SERIES)
SCEN = model.scenarios(SERIES, HIST)
BT = model.backtest(SERIES, HIST)
LAYERS = {
    "sources": json.load(open(os.path.join(ROOT, "data", "raw", "worldbank", "SOURCES.json"), encoding="utf-8")),
    "assumptions": model.ASSUMPTIONS,
    "series_names": model.SERIES_NAMES,
    "sector_names": model.SECTOR_NAMES,
    "base_year": model.BASE_YEAR,
    "end_year": model.END_YEAR,
}

CACHE = {}


def run_scenario(key):
    if key not in CACHE:
        sc = SCEN[key]
        rows = model.simulate(SERIES, HIST, sc["params"])
        CACHE[key] = {"rows": rows, "summary": model.scenario_summary(rows)}
    return CACHE[key]


def meta_payload():
    return {
        "v": 1,
        "title": "Динамическая модель общественного воспроизводства Республики Беларусь",
        "stage": "прототип 0.1 (этап 2 концепции: национальная модель)",
        "period": [HIST[0]["year"], HIST[-1]["year"]],
        "horizon": [model.BASE_YEAR + 1, model.END_YEAR],
        "assumptions": LAYERS["assumptions"],
        "assumption_notes": {
            "alpha": "эластичность выпуска по капиталу (Кобба–Дугласа)",
            "delta": "норма выбытия капитала, 1/год",
            "ky0": "капитал/ВВП в 2005 — для обратного счёта запаса капитала (PIM)",
            "imp_dep": "доля импортных промежуточных ресурсов в выпуске (допущение)",
            "labor_share": "трудовая доля ВДС = 1 − α",
            "tax_rate": "доходы бюджета, доля ВВП (допущение)",
            "spend_rate": "первичные расходы бюджета, доля ВВП (допущение)",
            "interest": "ставка обслуживания долга",
        },
        "sources": LAYERS["sources"],
        "series_names": LAYERS["series_names"],
        "sector_names": LAYERS["sector_names"],
        "validation": {"backtest": {k: BT[k] for k in ("calibration", "test", "gA", "mape_pct")},
                       "backtest_rows": BT["rows"]},
        "disclaimer": ("Прототип: 3 укрупнённых сектора, национальный уровень, годовой шаг. "
                       "Региональное расширение (7 территорий), 25–35 отраслей, демографические когорты, "
                       "агентный блок и официальные таблицы «затраты — выпуск» — следующие этапы (ROADMAP)."),
    }


class H(BaseHTTPRequestHandler):
    server_version = "BelarusModel/0.1"

    def log_message(self, fmt, *args):
        pass

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 1_000_000:
            return None
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return None

    def _static(self, path):
        if path in ("/", ""):
            path = "/index.html"
        full = os.path.normpath(os.path.join(WEB, path.lstrip("/")))
        if not full.startswith(WEB) or not os.path.isfile(full):
            self.send_error(404)
            return
        ctype = {"html": "text/html; charset=utf-8", "js": "application/javascript; charset=utf-8",
                 "css": "text/css; charset=utf-8", "json": "application/json; charset=utf-8",
                 "svg": "image/svg+xml"}.get(full.rsplit(".", 1)[-1], "application/octet-stream")
        data = open(full, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path == "/api/meta":
                return self._json(200, meta_payload())
            if u.path == "/api/history":
                return self._json(200, {"years": HIST})
            if u.path == "/api/scenarios":
                return self._json(200, {"scenarios": [
                    {"key": k, "name": v["name"], "desc": v["desc"], "color": v["color"],
                     "params": {pk: pv for pk, pv in v["params"].items() if pk != "va_share"}}
                    for k, v in SCEN.items()]})
            if u.path == "/api/run":
                key = (q.get("scenario") or ["S0"])[0]
                if key not in SCEN:
                    return self._json(400, {"error": "unknown scenario"})
                r = run_scenario(key)
                return self._json(200, {"scenario": key, "name": SCEN[key]["name"],
                                        "color": SCEN[key]["color"], "rows": r["rows"],
                                        "summary": r["summary"]})
            if u.path == "/api/run_all":
                return self._json(200, {"scenarios": [dict(scenario=k, name=SCEN[k]["name"],
                                                           color=SCEN[k]["color"],
                                                           rows=run_scenario(k)["rows"],
                                                           summary=run_scenario(k)["summary"])
                                                      for k in SCEN]})
            if u.path == "/healthz":
                return self._json(200, {"status": "ok", "service": "belarus-model", "version": "0.1"})
            return self._static(u.path)
        except Exception as e:  # noqa: BLE001
            return self._json(500, {"error": str(e)[:300]})

    def do_POST(self):
        u = urlparse(self.path)
        if u.path == "/api/run":
            b = self._body()
            if b is None:
                return self._json(400, {"error": "нужен JSON"})
            key = b.get("scenario")
            if key not in SCEN:
                return self._json(400, {"error": "unknown scenario"})
            params = dict(SCEN[key]["params"])
            # ручные поправки параметров с дашборда (в пределах разумного)
            over = b.get("params") or {}
            limits = {"gA": (-0.05, 0.08), "inv_share": (0.10, 0.50), "part": (0.35, 0.85),
                      "pop_g": (-0.03, 0.02), "delta": (0.01, 0.15), "imp_dep": (0.0, 0.6),
                      "tax_rate": (0.10, 0.60), "spend_rate": (0.10, 0.60)}
            for k, v in over.items():
                if k in limits:
                    lo, hi = limits[k]
                    try:
                        params[k] = max(lo, min(hi, float(v)))
                    except (TypeError, ValueError):
                        pass
            rows = model.simulate(SERIES, HIST, params)
            return self._json(200, {"scenario": key, "name": SCEN[key]["name"] + " (ручные параметры)",
                                    "color": SCEN[key]["color"], "params": params, "rows": rows,
                                    "summary": model.scenario_summary(rows)})
        return self._json(404, {"error": "not found"})


def main():
    port = int(os.environ.get("BELARUS_MODEL_PORT", "8795"))
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    print("belarus-model api on 127.0.0.1:%d" % port, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
