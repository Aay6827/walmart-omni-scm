import pandas as pd
from pipeline.train import build_features


def test_build_features_creates_lags_and_rolling_mean():
    rows = []
    for day in range(1, 15):
        rows.append({
            "date": f"2026-01-{day:02d}",
            "store_id": 1,
            "sku_id": "SKU-1",
            "dow": day % 7,
            "is_weekend": int((day % 7) in (5, 6)),
            "promo": 0,
            "lead_time_days": 3,
            "units_sold": 10 + day,
        })
    df = pd.DataFrame(rows)
    feat = build_features(df)
    assert not feat.empty
    for col in ["lag_1", "lag_7", "roll_mean_7"]:
        assert col in feat.columns