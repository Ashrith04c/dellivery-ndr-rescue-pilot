"""Verify the original pack before extracting only known data files."""

import hashlib, io, zipfile, urllib.request
from pathlib import Path

url = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797841775583-dellivery_pack_v1.1.zip"
raw = urllib.request.urlopen(url, timeout=60).read()
if (
    hashlib.sha256(raw).hexdigest()
    != "29a1c5287bb14d4022de9d16c6a749442c14733f60bb28daef99e2c5bc58c1fb"
):
    raise SystemExit("Unexpected pilot pack digest")
with zipfile.ZipFile(io.BytesIO(raw)) as z:
    for f in ["ndr_events.jsonl", "sample_conversations.jsonl"]:
        z.extract(f, "data")
print("Pilot pack verified")
