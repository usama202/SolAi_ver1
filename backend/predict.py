from __future__ import annotations

import json
import math
from typing import Any
from urllib.error import URLError
from urllib.request import urlopen

MONTH_KEYS: tuple[str, ...] = (
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
    "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
)

DEFAULT_MONTHLY_GHI_KWH_M2: dict[str, float] = {
    "JAN": 115.0, "FEB": 135.0, "MAR": 170.0, "APR": 195.0,
    "MAY": 215.0, "JUN": 210.0, "JUL": 185.0, "AUG": 175.0,
    "SEP": 165.0, "OCT": 150.0, "NOV": 125.0, "DEC": 110.0,
}

PANEL_WATTAGE_MAP: dict[str, float] = {
    "585w": 585.0,
    "n-type 585w": 585.0,
    "topcon 585w": 585.0,
    "720w": 720.0,
    "hjt 720w": 720.0,
}


def _positive_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num) or num <= 0.0:
        return None
    return num


def _panel_wattage(panel_type: str | None) -> float:
    if not panel_type:
        return 585.0
    key = panel_type.strip().lower()
    if key in PANEL_WATTAGE_MAP:
        return PANEL_WATTAGE_MAP[key]
    for token in key.replace("-", " ").split():
        if token.endswith("w"):
            parsed = _positive_float(token[:-1])
            if parsed is not None:
                return parsed
    return 585.0


def fetch_nasa_power_2025_monthly(
    latitude: float,
    longitude: float,
    timeout_s: float = 10.0,
) -> tuple[dict[str, float], str]:
    url = (
        "https://power.larc.nasa.gov/api/temporal/climatology/point"
        f"?parameters=ALLSKY_SFC_SW_DWN&community=RE&longitude={longitude}&latitude={latitude}&format=JSON"
    )
    days_in_month = {
        "JAN": 31, "FEB": 28, "MAR": 31, "APR": 30, "MAY": 31, "JUN": 30,
        "JUL": 31, "AUG": 31, "SEP": 30, "OCT": 31, "NOV": 30, "DEC": 31,
    }
    try:
        with urlopen(url, timeout=timeout_s) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        param = (
            payload.get("properties", {})
            .get("parameter", {})
            .get("ALLSKY_SFC_SW_DWN", {})
        )
        monthly_kwh: dict[str, float] = {}
        for m in MONTH_KEYS:
            val = _positive_float(param.get(m))
            if val is None:
                raise ValueError(f"Missing NASA POWER value for {m}")
            monthly_kwh[m] = round(val * days_in_month[m], 2)
        return monthly_kwh, "nasa_power_api"
    except (URLError, TimeoutError, ValueError, KeyError, json.JSONDecodeError):
        return dict(DEFAULT_MONTHLY_GHI_KWH_M2), "fallback_climatology"


def predict_generation(
    latitude: float,
    longitude: float,
    capacity_kw: float,
    panel_type: str = "N-Type 585W",
    system_type: str = "Hybrid",
    *,
    tariff_import_pkr: float = 58.0,
    tariff_export_pkr: float = 22.0,
    self_consumption_ratio: float = 0.65,
) -> dict[str, Any]:
    """Match teammate's exact predict_generation contract (2025 back-year basis)."""
    kw = max(0.5, _positive_float(capacity_kw) or 5.0)
    mode = (system_type or "Hybrid").strip().lower().replace("_", "-").replace(" ", "-")

    if mode in {"on-grid", "grid-tied"}:
        pr = 0.82
        effective_self_ratio = 0.45
    elif mode in {"off-grid"}:
        pr = 0.75
        effective_self_ratio = 1.0
    else:
        pr = 0.80
        effective_self_ratio = min(1.0, max(0.0, float(self_consumption_ratio)))

    monthly_ghi, source = fetch_nasa_power_2025_monthly(latitude, longitude)

    monthly_generation: dict[str, float] = {}
    annual_generation_kwh = 0.0
    estimated_annual_savings = 0.0

    for m in MONTH_KEYS:
        gen_kwh = monthly_ghi[m] * kw * pr
        used_kwh = gen_kwh * effective_self_ratio
        exported_kwh = gen_kwh - used_kwh
        savings_pkr = (used_kwh * tariff_import_pkr) + (exported_kwh * tariff_export_pkr)

        monthly_generation[m] = round(gen_kwh, 2)
        annual_generation_kwh += gen_kwh
        estimated_annual_savings += savings_pkr

    panel_w = _panel_wattage(panel_type)
    recommended_panel_count = max(1, math.ceil((kw * 1000.0) / panel_w))

    return {
        "annual_generation_kwh": round(annual_generation_kwh, 2),
        "monthly_generation": monthly_generation,
        "estimated_annual_savings": round(estimated_annual_savings, 2),
        "performance_ratio": pr,
        # Extra helpful metadata (safe for dict consumers)
        "panel_type": panel_type,
        "system_type": system_type,
        "recommended_panel_count": recommended_panel_count,
        "reference_year": 2025,
        "source": source,
    }
