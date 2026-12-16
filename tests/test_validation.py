import pandas as pd
from app.services.ingestion import validate_frame

def sample(**overrides):
    row = {
        "date": "2025-01-02", "symbol": "RELIANCE", "series": "EQ",
        "open": 100, "high": 110, "low": 95, "close": 105, "volume": 1000
    }
    row.update(overrides)
    return pd.DataFrame([row])

def test_valid_row_passes():
    valid, rejected = validate_frame(sample())
    assert len(valid) == 1
    assert rejected == 0

def test_invalid_ohlc_is_rejected():
    valid, rejected = validate_frame(sample(high=90))
    assert valid.empty
    assert rejected == 1

def test_non_equity_series_is_filtered():
    valid, rejected = validate_frame(sample(series="SM"))
    assert valid.empty
    assert rejected == 1
