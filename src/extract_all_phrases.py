# extract_all_phrases.py — replaces test_extract.py for the full run
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
load_dotenv()

import json
import logging
import yaml
import re

logging.basicConfig(level=logging.INFO)
logging.getLogger("pypdf").setLevel(logging.ERROR)

from extract_pdf import scan_folder
from extract_themes import extract_phrases

config = yaml.safe_load(open("../config.yaml"))
folder = Path(config["data"]["raw_submissions"])

submissions, missing, unreadable = scan_folder(folder)
print(f"Found {len(submissions)} submissions total")

results = extract_phrases(submissions)

# Save immediately — this is the expensive part, don't risk losing it
output_path = Path("../outputs/phrases.json")
output_path.parent.mkdir(parents=True, exist_ok=True)
output_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

print(f"Saved {len(results)} submissions' phrases to {output_path}")
total_phrases = sum(len(p) for p in results.values())
print(f"Total phrases extracted: {total_phrases}")