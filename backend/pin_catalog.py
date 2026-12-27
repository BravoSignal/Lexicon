"""Fill the pins in model_catalog.json from Hugging Face. Run from backend/.

Only entries without a pin are touched. Review the diff before committing it.
"""

import json

from huggingface_hub import HfApi

from model_manager import CATALOG_PATH, load_catalog

api = HfApi()
entries = load_catalog()
for entry in entries:
    if entry["sha256"]:
        continue
    try:
        info = api.model_info(entry["repo_id"], files_metadata=True)
    except Exception as exc:
        print(f"{entry['name']}: {entry['repo_id']} not readable ({type(exc).__name__})")
        continue
    files = [
        f
        for f in info.siblings
        if f.rfilename.lower().endswith(f"{entry['quant'].lower()}.gguf")
        and "mmproj" not in f.rfilename.lower()
        and f.lfs
    ]
    if len(files) != 1:
        print(f"{entry['name']}: expected one file, found {[f.rfilename for f in files]}")
        continue
    entry.update(
        filename=files[0].rfilename,
        revision=info.sha,
        sha256=files[0].lfs.sha256,
        size=files[0].size,
    )
    print(f"{entry['name']}: pinned {entry['filename']}")

with open(CATALOG_PATH, "w", encoding="utf-8") as fh:
    json.dump(entries, fh, indent=2)
    fh.write("\n")
