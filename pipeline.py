"""CS2 patch notes pipeline: fetch (Steam news API) -> filter -> clean -> ingest (your API).

Run (dry run first, nothing is sent):
    docker compose run --rm app python pipeline.py --dry-run
Real run:
    docker compose run --rm app python pipeline.py --count 30

The pipeline talks to the API only through POST /patches/ingest, so it reuses your
validation and your idempotent ids. Re-running it is safe.
"""

import argparse
import os
import re
from datetime import datetime, timezone

import requests

STEAM_URL = "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/"
CS2_APP_ID = 730
GAME = "cs2"
API_URL = os.environ.get("API_URL", "http://app:8000")

# ---- things you may need to adapt -------------------------------------------------
# 1) Which news items are patch notes (matched against the title).
TITLE_RE = re.compile(r"counter-strike 2 update|release notes", re.IGNORECASE)

# 2) Section heading in the notes -> your Category value. Must match your Category enum.
#    Headings not listed here are skipped (and printed in the dry run, so you can add them).
CATEGORY_MAP = {
    "MAPS": "maps",
    "WEAPONS": "weapons",
    "GAMEPLAY": "mechanics",
    "MISC": "mechanics",
    "PREMIER": "mechanics",
    "RUSH": "mechanics",
    "CROSSHAIR": "mechanics",
    "SETTINGS": "mechanics",
    "UI": "mechanics",
    "ANIMATION": "mechanics",
    # skipped on purpose: MAP SCRIPTING, WORKSHOP, SCRIPTING, ENGINE, ARMORY, event headings
}


def make_version(release_date: str) -> str:
    """CS2 notes have no x.y.z version, so use the date. Must match your patch_version pattern."""
    return release_date.replace("-", ".")


# ---- fetch -------------------------------------------------------------------------
def fetch_items(count: int) -> list[dict]:
    params = {"appid": CS2_APP_ID, "count": count, "maxlength": 0,
              "feeds": "steam_community_announcements"}
    r = requests.get(STEAM_URL, params=params, timeout=30)
    r.raise_for_status()
    return r.json()["appnews"]["newsitems"]


# ---- filter ------------------------------------------------------------------------
def is_patch_note(item: dict) -> bool:
    return bool(TITLE_RE.search(item.get("title", "")))


# ---- clean -------------------------------------------------------------------------
# Only known Steam BBCode tags are removed, so headings like "[ MAPS ]" (capitals, with
# spaces) are left alone.
_BB_TAG = re.compile(
    r"\[/?(?:b|i|u|s|p|h[1-6]|list|olist|quote|code|strike|spoiler|noparse|hr|table|tr|th|td"
    r"|img|url|previewyoutube|carousel)(?:=[^\]]*)?\]",
    re.IGNORECASE,
)
_HEADING = re.compile(r"^\[\s*([A-Za-z][A-Za-z0-9 &/_-]*?)\s*\]$")


def clean_text(raw: str) -> str:
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    # Valve escapes literal brackets: "\[ GAMEPLAY ]" is a heading, not a tag.
    text = text.replace("\\[", "[")
    text = re.sub(r"\[\*\]", "\n- ", text)  # BBCode list item -> bullet
    text = text.replace("[/*]", "")
    text = re.sub(r"\[/(?:p|h[1-6]|list|olist|quote)\]|\[br\]", "\n", text, flags=re.IGNORECASE)
    text = _BB_TAG.sub("", text)
    text = re.sub(r"\{STEAM_CLAN_IMAGE\}\S*", "", text)
    text = re.sub(r"https?://\S+", "", text)
    lines = [ln.strip() for ln in text.split("\n")]
    out = []
    for ln in lines:
        if ln.startswith("•"):  # "•" bullets
            ln = "- " + ln[1:].strip()
        if ln:
            out.append(ln)
    return "\n".join(out)


def split_sections(clean: str) -> dict[str, list[str]]:
    """'[ MAPS ]' style headings -> {"MAPS": [lines...]}. Lines before any heading are dropped."""
    sections: dict[str, list[str]] = {}
    current = None
    for ln in clean.split("\n"):
        m = _HEADING.match(ln)
        if m:
            current = m.group(1).upper()
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(ln)
    return {k: v for k, v in sections.items() if v}


def to_payloads(item: dict) -> tuple[list[dict], set[str]]:
    """One ingest payload per mapped category. Also returns the headings we had to skip."""
    release_date = datetime.fromtimestamp(item["date"], tz=timezone.utc).date().isoformat()
    version = make_version(release_date)
    sections = split_sections(clean_text(item["contents"]))

    # Keep each section's heading inside the content: the chunker prefixes every line with its
    # heading ("Rush: ..."), which is what lets a question about Rush find those lines.
    by_category: dict[str, list[str]] = {}
    skipped: set[str] = set()
    for heading, lines in sections.items():
        category = CATEGORY_MAP.get(heading)
        if category is None:
            skipped.add(heading)
            continue
        nice = heading.title() if len(heading) > 3 else heading  # "RUSH" -> "Rush", "UI" stays
        block = [f"## {nice}"] + [f"- {ln.lstrip('- ').strip()}" for ln in lines]
        by_category.setdefault(category, []).extend(block)

    payloads = [
        {
            "game": GAME,
            "patch_version": version,
            "release_date": release_date,
            "category": category,
            "content": "\n".join(block),
        }
        for category, block in by_category.items()
    ]
    return payloads, skipped


# ---- ingest ------------------------------------------------------------------------
def ingest(payload: dict) -> str:
    headers = {"X-API-Key": os.environ.get("INGEST_API_KEY", "")}
    r = requests.post(f"{API_URL}/patches/ingest", json=payload, headers=headers, timeout=120)
    if r.status_code == 201:
        return f"ok ({r.json()['chunks_ingested']} chunks)"
    if r.status_code == 422:
        return f"rejected 422: {r.text[:150]}"
    if r.status_code in (401, 503):
        raise SystemExit(f"API refused ingest ({r.status_code}): {r.json().get('detail')}")
    r.raise_for_status()
    return "?"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=30, help="how many recent news items to look at")
    ap.add_argument("--dry-run", action="store_true", help="print what would be ingested, send nothing")
    args = ap.parse_args()

    items = fetch_items(args.count)
    print(f"fetched {len(items)} news items")

    patches = [i for i in items if is_patch_note(i)]
    print(f"kept {len(patches)} as patch notes; skipped titles:")
    for i in items:
        if not is_patch_note(i):
            print("   -", i["title"])

    for item in sorted(patches, key=lambda i: i["date"]):
        payloads, skipped = to_payloads(item)
        print(f"\n{item['title']}  ->  {len(payloads)} categories")
        if skipped:
            print(f"   unmapped headings (skipped): {sorted(skipped)}")
        for p in payloads:
            n = sum(1 for ln in p["content"].split("\n") if ln.startswith("- "))
            if args.dry_run:
                print(f"   [dry] {p['patch_version']} {p['category']}: {n} lines")
            else:
                print(f"   {p['patch_version']} {p['category']}: {ingest(p)}")


if __name__ == "__main__":
    main()