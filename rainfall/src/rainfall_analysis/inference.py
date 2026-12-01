"""Inference helper for a saved holdout-trained rainfall model."""
from pathlib import Path
import pandas as pd
from .pipeline import inference

def predict(model_path: str | Path, feature_rows: pd.DataFrame):
    """Predict monthly rainfall from engineered rows; returns source-unit values."""
    return inference(model_path, feature_rows)
