# test_extract.py — throwaway, not part of the real pipeline
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from dotenv import load_dotenv
load_dotenv()

# quiet pypdf warnings
import logging
logging.getLogger("pypdf").setLevel(logging.ERROR)

import yaml

from extract_pdf import scan_folder
from extract_themes import extract_phrases

logging.basicConfig(level=logging.INFO)

# Load your real folder path from config.yaml
config = yaml.safe_load(open("config.yaml"))
folder = Path(config["data"]["raw_submissions"])

submissions, missing, unreadable = scan_folder(folder)
print(f"Found {len(submissions)} submissions total")

# Only test on the first 5 — no need to burn API calls on all 400 yet
sample = submissions[:5]
results = extract_phrases(sample)

for sub_number, phrases in results.items():
    print(f"\nSubmission {sub_number}:")
    for p in phrases:
        print(f"  - {p}")