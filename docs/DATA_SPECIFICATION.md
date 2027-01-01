# Данные

**Источник:** World Bank Open Data, API v2, страна BLR, 2005–2025, лицензия CC BY 4.0.
Сырьё: `data/raw/worldbank/*.json` (неизменённое) + `SOURCES.json` (коды, названия, годы, дата выгрузки).
Обработанное: `data/processed/series.csv` (year, series, value).

## Ряды (18)
real_gdp_const2015usd (NY.GDP.MKTP.KD), nominal_gdp_usd (NY.GDP.MKTP.CD), population (SP.POP.TOTL),
labor_force (SL.TLF.TOTL.IN), lfp_rate (SL.TLF.CACT.ZS), unemployment (SL.UEM.TOTL.ZS),
gfcf_fixed_pct_gdp (NE.GDI.FTOT.ZS), gfcf_total_pct_gdp (NE.GDI.TOTL.ZS), va_agri_pct (NV.AGR.TOTL.ZS),
va_ind_pct (NV.IND.TOTL.ZS), va_srv_pct (NV.SRV.TOTL.ZS), va_manuf_pct (NV.IND.MANF.ZS),
exports_pct_gdp (NE.EXP.GNFS.ZS), imports_pct_gdp (NE.IMP.GNFS.ZS), inflation_cpi (FP.CPI.TOTL.ZG),
life_expectancy (SP.DYN.LE00.IN), gov_debt_pct_gdp (GC.DOD.TOTL.GD.ZS, только 2005–2019), fdi_inflow_usd.

## Известные ограничения
* ВДС-доли Мирового банка даны в % ВВП (сумма ≈ 88%), для модели нормируются к 1.
* 2025 — предварительные оценки; база модели — 2024.
* Goвдолг после 2019 — допущение (45% ВВП на входе).
* Данные Белстата (таблицы «затраты — выпуск», ВРП по областям, рынок труда) — следующий этап, требуется
  ручная выгрузка; статус каждого значения (official / model_estimate) хранить обязательно.
