from pathlib import Path

PROJ_DIR = Path(__file__).resolve().parents[2] # sec_gov

DATA_DIR = PROJ_DIR / "data"

MANIFEST_PATH = DATA_DIR / "documents.json"

SEC_IDENTITY = "testmail@gmail.com" # necessary so as not to accidentally get banned


DATA_DIR.mkdir(parents=True, exist_ok=True)
