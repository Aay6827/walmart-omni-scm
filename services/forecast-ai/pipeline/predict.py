import argparse
import json
import pickle
from pathlib import Path
import numpy as np
import pandas as pd


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=str, default="/app/services/forecast-ai/artifacts")
    parser.add_argument("--features-path", type=str, default="/app/data/processed/features.csv")
    parser.add_argument("--output-path", type=str, default="/app/data/processed/reorder_recommendations.json")
    args = parser.parse_args()

    model_file = Path(args.artifacts_dir) / "model.pkl"
    feat_file = Path(args.features_path)
    if not model_file.exists() or not feat_file.exists():
        raise FileNotFoundError("Model artifact or features.csv missing. Run train.py first.")

    with open(model_file, "rb") as f:
        bundle = pickle.load(f)

    model = bundle["model"]
    features = bundle["features"]

    df = pd.read_csv(feat_file)
    latest = df.sort_values("date").groupby(["store_id", "sku_id"], as_index=False).last()
    latest["pred_daily_demand"] = np.clip(model.predict(latest[features]), 1.0, None)
    # Reorder point = lead-time demand + safety buffer (1.3x)
    latest["recommended_reorder_point"] = np.ceil(
        latest["pred_daily_demand"] * latest["lead_time_days"] * 1.3
    ).astype(int)

    records = [
        {
            "store_id": int(r["store_id"]),
            "sku_id": str(r["sku_id"]),
            "pred_daily_demand": round(float(r["pred_daily_demand"]), 2),
            "lead_time_days": int(r["lead_time_days"]),
            "recommended_reorder_point": int(r["recommended_reorder_point"]),
        }
        for _, r in latest.iterrows()
    ]

    out_file = Path(args.output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump({"recommendations": records}, f, indent=2)

    print(f"Wrote {len(records)} SKU reorder recommendations to {out_file}")


if __name__ == "__main__":
    main()