import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
APP_NAME = os.getenv("APP_NAME", "BharatTrade AI")
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", "data/db/bharattrade.db"))
DATA_DIR = Path(os.getenv("DATA_DIR", "data"))

def ensure_directories() -> None:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "raw" / "nse").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "processed").mkdir(parents=True, exist_ok=True)
