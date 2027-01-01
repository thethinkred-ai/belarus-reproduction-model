# Техническая архитектура (прототип)

* **Стек:** Python 3 (stdlib), без внешних зависимостей; SVG-графики на клиенте (без CDN).
* **Сервис:** `src/api.py` (ThreadingHTTPServer, 127.0.0.1:8795), systemd `belarus-model-api`.
* **Сайт:** https://model.thinkred.ru — nginx (статика `web/` + прокси `/api/`).
* **API:** `GET /api/meta` (допущения, источники, backtest), `GET /api/history`, `GET /api/scenarios`,
  `GET /api/run?scenario=S0`, `GET /api/run_all`, `POST /api/run {scenario, params}`, `GET /healthz`.
* **Воспроизводимость:** модель детерминирована (без случайного зерна); входные данные фиксированы
  в `data/raw`; прогон воспроизводится запуском `python3 src/model.py`.
* **Дальше:** PostgreSQL/PostGIS + DuckDB для наблюдений и IO-таблиц, FastAPI, React — по мере роста
  (концепция, §10).
