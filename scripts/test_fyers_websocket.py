if __name__ == "__main__":
    import json
    import os
    from datetime import datetime
    from pathlib import Path
    from zoneinfo import ZoneInfo
    
    from dotenv import load_dotenv
    from fyers_apiv3.FyersWebsocket import data_ws
    
    BASE_DIR = Path(__file__).resolve().parents[1]
    load_dotenv(BASE_DIR / ".env", override=True)
    
    APP_ID = os.getenv("FYERS_APP_ID")
    ACCESS_TOKEN = os.getenv("FYERS_ACCESS_TOKEN")
    
    if not APP_ID or not ACCESS_TOKEN:
        raise SystemExit("Missing FYERS credentials in .env")
    
    IST = ZoneInfo("Asia/Kolkata")
    
    SYMBOLS = [
        "NSE:SBIN-EQ",
        "NSE:RELIANCE-EQ",
        "NSE:HDFCBANK-EQ",
        "NSE:ICICIBANK-EQ",
        "NSE:INFY-EQ",
    ]
    
    OUTPUT_DIR = BASE_DIR / "data" / "raw" / "fyers"
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    
    today = datetime.now(IST).strftime("%Y%m%d")
    OUTPUT_FILE = OUTPUT_DIR / f"websocket_ticks_{today}.jsonl"
    
    EVENT_FILE = OUTPUT_DIR / f"websocket_events_{today}.jsonl"
    
    
    def log_event(event, details=None):
        record = {
            "timestamp_ist": datetime.now(IST).isoformat(),
            "event": event,
            "details": str(details) if details is not None else None,
        }
    
        with EVENT_FILE.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record) + "\n")
    
        print(f"[{record['timestamp_ist']}] {event}: {record['details']}")
    
    
    def on_message(message):
        if not isinstance(message, dict):
            print("Received non-dictionary message.")
            return
    
        message_type = message.get("type")
    
        if message_type != "sf":
            print("WebSocket event:", message_type)
            return
    
        tick = {
            "received_at_ist": datetime.now(IST).isoformat(),
            "symbol": message.get("symbol"),
            "type": message_type,
            "ltp": message.get("ltp"),
            "last_traded_time": message.get("last_traded_time"),
            "exchange_feed_time": message.get("exch_feed_time"),
            "last_traded_qty": message.get("last_traded_qty"),
            "volume_traded_today": message.get("vol_traded_today"),
            "open_price": message.get("open_price"),
            "high_price": message.get("high_price"),
            "low_price": message.get("low_price"),
            "prev_close_price": message.get("prev_close_price"),
        }
    
        with OUTPUT_FILE.open("a", encoding="utf-8") as file:
            file.write(json.dumps(tick) + "\n")
    
        print(
            f"{tick['received_at_ist']} | "
            f"{tick['symbol']} | "
            f"LTP: {tick['ltp']} | "
            f"Volume: {tick['volume_traded_today']}"
        )
    
    
    def on_error(message):
        log_event("WEBSOCKET_ERROR", message)
    
    
    def on_close(message):
        log_event("WEBSOCKET_CLOSED", message)
    
    
    def on_connect():
        log_event("WEBSOCKET_CONNECTED", "Connection established")
    
        print("Subscribing to:", ", ".join(SYMBOLS))
    
        try:
            socket.subscribe(
                symbols=SYMBOLS,
                data_type="SymbolUpdate",
            )
    
            log_event("SUBSCRIPTION_REQUESTED", SYMBOLS)
    
            socket.keep_running()
    
        except Exception as error:
            log_event("SUBSCRIPTION_ERROR", error)
            raise
    
    
    socket = data_ws.FyersDataSocket(
        access_token=f"{APP_ID}:{ACCESS_TOKEN}",
        log_path="",
        litemode=False,
        write_to_file=False,
        reconnect=True,
        reconnect_retry=10,
        on_connect=on_connect,
        on_close=on_close,
        on_error=on_error,
        on_message=on_message,
    )
    
    print("Starting FYERS WebSocket...")
    print("Output file:", OUTPUT_FILE)
    print("Press Ctrl+C to stop.")
    
    try:
        socket.connect()
    except KeyboardInterrupt:
        print("\nStopping WebSocket test.")
