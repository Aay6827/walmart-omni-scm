import argparse
import json
import pickle
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["store_id", "sku_id", "date"]).copy()
    grp = df.groupby(["store_id", "sku_id"])
    df["lag_1"] = grp["units_sold"].shift(1)
    df["lag_7"] = grp["units_sold"].shift(7)
    df["roll_mean_7"] = grp["units_sold"].transform(lambda s: s.shift(1).rolling(7, min_periods=1).mean())
    df["store_num"] = df["store_id"].astype(int)
    df["sku_num"] = df["sku_id"].str.replace("SKU-", "", regex=False).astype(int)
    return df.dropna().reset_index(drop=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=str, default="/app/data/raw")
    parser.add_argument("--output-dir", type=str, default="/app/data/processed")
    parser.add_argument("--artifacts-dir", type=str, default="/app/services/forecast-ai/artifacts")
    parser.add_argument("--model-type", type=str, default="random_forest")
    args = parser.parse_args()

    raw_file = Path(args.input_dir) / "daily_sales.csv"
    if not raw_file.exists():
        raise FileNotFoundError(f"Missing raw sales file: {raw_file}")

    df = pd.read_csv(raw_file)
    feat_df = build_features(df)

    features = ["store_num", "sku_num", "dow", "is_weekend", "promo", "lead_time_days", "lag_1", "lag_7", "roll_mean_7"]
    split_idx = int(len(feat_df) * 0.8)
    train_df, val_df = feat_df.iloc[:split_idx], feat_df.iloc[split_idx:]

    model = RandomForestRegressor(n_estimators=80, random_state=42, n_jobs=-1)
    model.fit(train_df[features], train_df["units_sold"])

    preds = np.clip(model.predict(val_df[features]), 0, None)
    mae = float(mean_absolute_error(val_df["units_sold"], preds))

    out_dir = Path(args.output_dir)
    art_dir = Path(args.artifacts_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    art_dir.mkdir(parents=True, exist_ok=True)

    feat_df.to_csv(out_dir / "features.csv", index=False)
    with open(art_dir / "model.pkl", "wb") as f:
        pickle.dump({"model": model, "features": features}, f)

    metrics = {"model_type": args.model_type, "val_mae": round(mae, 3), "rows_trained": len(train_df)}
    with open(art_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    print(f"Trained model ({args.model_type}) | Val MAE: {metrics['val_mae']}")


if __name__ == "__main__":
    main()