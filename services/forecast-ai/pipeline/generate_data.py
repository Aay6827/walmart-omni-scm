import argparse
from pathlib import Path
import numpy as np
import pandas as pd


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stores", type=int, default=5)
    parser.add_argument("--skus", type=int, default=25)
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out-dir", type=str, default="/app/data/raw")
    args = parser.parse_args()

    out_path = Path(args.out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(args.seed)
    dates = pd.date_range("2026-01-01", periods=args.days, freq="D")

    rows = []
    for store_id in range(1, args.stores + 1):
        store_factor = rng.uniform(0.8, 1.3)
        for sku_num in range(1, args.skus + 1):
            sku_id = f"SKU-{sku_num}"
            base_demand = rng.uniform(8.0, 25.0) * store_factor
            lead_time_days = int(rng.integers(2, 8))

            for day_idx, dt in enumerate(dates):
                dow = dt.dayofweek
                weekend_boost = 1.25 if dow in (5, 6) else 1.0
                promo = 1 if rng.random() < 0.12 else 0
                promo_boost = 1.45 if promo else 1.0
                trend = 1.0 + (day_idx / max(args.days, 1)) * 0.15
                noise = rng.normal(0.0, 2.5)

                units_sold = max(0, int(round(base_demand * weekend_boost * promo_boost * trend + noise)))
                rows.append({
                    "date": dt.strftime("%Y-%m-%d"),
                    "store_id": store_id,
                    "sku_id": sku_id,
                    "dow": dow,
                    "is_weekend": int(dow in (5, 6)),
                    "promo": promo,
                    "lead_time_days": lead_time_days,
                    "units_sold": units_sold,
                })

    df = pd.DataFrame(rows)
    csv_file = out_path / "daily_sales.csv"
    df.to_csv(csv_file, index=False)
    print(f"Wrote {len(df)} rows to {csv_file}")


if __name__ == "__main__":
    main()