from pathlib import Path
from huggingface_hub import hf_hub_download

DATASET_ID = "tejhq/indian-markets"

def download_nse_year(year: int, local_dir: Path) -> Path:
    if year < 2010:
        raise ValueError("NSE dataset coverage starts in 2010.")
    filename = f"nse/year={year}/nse_{year}.parquet"
    local_dir.mkdir(parents=True, exist_ok=True)
    downloaded = hf_hub_download(
        repo_id=DATASET_ID, filename=filename, repo_type="dataset",
        local_dir=str(local_dir),
    )
    return Path(downloaded)
