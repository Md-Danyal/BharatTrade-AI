if __name__ == "__main__":
    import os
    from pathlib import Path
    from datetime import date, timedelta
    from zoneinfo import ZoneInfo
    from datetime import datetime
    
    from dotenv import load_dotenv
    from fyers_apiv3 import fyersModel
    
    BASE_DIR = Path(__file__).resolve().parents[1]
    load_dotenv(BASE_DIR / ".env", override=True)
    
    APP_ID = os.getenv("FYERS_APP_ID")
    ACCESS_TOKEN = os.getenv("FYERS_ACCESS_TOKEN")
    
    if not APP_ID or not ACCESS_TOKEN:
        raise SystemExit("Missing FYERS_APP_ID or FYERS_ACCESS_TOKEN in .env")
    
    fyers = fyersModel.FyersModel(
        client_id=APP_ID,
        token=ACCESS_TOKEN,
        is_async=False,
        log_path="",
    )
    
    SYMBOL = "NSE:SBIN-EQ"
    
    # Test 1: Latest quote snapshot
    print("\n--- TEST 1: FYERS QUOTE ---")
    
    quote_response = fyers.quotes(data={"symbols": SYMBOL})
    
    if quote_response.get("s") != "ok":
        print("Quote request failed:", quote_response)
    else:
        entries = quote_response.get("d", [])
    
        if not entries:
            print("No quote returned:", quote_response)
        else:
            entry = entries[0]
            values = entry.get("v", {})
    
            print("Symbol:", entry.get("n", SYMBOL))
            print("LTP:", values.get("lp"))
            print("Change:", values.get("ch"))
            print("Change percentage:", values.get("chp"))
            print("Day high:", values.get("high_price"))
            print("Day low:", values.get("low_price"))
            print("Quote timestamp:", values.get("tt"))
    
    # Test 2: Historical 5-minute candles
    print("\n--- TEST 2: HISTORICAL 5-MINUTE CANDLES ---")
    
    today = date.today()
    start_date = today - timedelta(days=7)
    
    history_response = fyers.history(
        data={
            "symbol": SYMBOL,
            "resolution": "5",
            "date_format": "1",
            "range_from": start_date.isoformat(),
            "range_to": today.isoformat(),
            "cont_flag": "0",
        }
    )
    
    if history_response.get("s") != "ok":
        print("History request failed:", history_response)
    else:
        candles = history_response.get("candles", [])
        print("Symbol:", SYMBOL)
        print("Resolution: 5 minutes")
        print("Candles received:", len(candles))
    
        if candles:
            last = candles[-1]
            timestamp = datetime.fromtimestamp(last[0], tz=ZoneInfo("Asia/Kolkata"))
    
            print("Latest candle time:", timestamp.isoformat())
            print("Open:", last[1])
            print("High:", last[2])
            print("Low:", last[3])
            print("Close:", last[4])
            print("Volume:", last[5])
    
    print("\nMarket-data connectivity test completed.")
