#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import feedparser
import requests
import yaml
from bs4 import BeautifulSoup
from docx import Document
from docx.shared import Inches

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}


def load_config(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def load_state(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"last_published": None, "processed_ids": []}
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def save_state(path: Path, state: Dict[str, Any]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False, indent=2)


def sanitize_filename(value: str) -> str:
    value = re.sub(r"[\\/:*?\"<>|]", "_", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value[:120] if value else "untitled"


def parse_published(entry: Any) -> Optional[datetime]:
    if getattr(entry, "published_parsed", None):
        return datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
    if getattr(entry, "updated_parsed", None):
        return datetime(*entry.updated_parsed[:6], tzinfo=timezone.utc)
    return None


def extract_html(entry: Any) -> str:
    if entry.get("content"):
        return entry.content[0].value
    if entry.get("summary"):
        return entry.summary
    return ""


def download_image(url: str, dest_dir: Path) -> Optional[Path]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    ext = os.path.splitext(url.split("?")[0])[1].lower()
    if ext not in IMAGE_EXTENSIONS:
        ext = ".jpg"
    name = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16] + ext
    path = dest_dir / name
    if path.exists():
        return path
    try:
        response = requests.get(url, timeout=20)
        response.raise_for_status()
        path.write_bytes(response.content)
        return path
    except requests.RequestException:
        return None


def build_docx(title: str, html: str, output_path: Path, image_dir: Path) -> None:
    doc = Document()
    doc.add_heading(title, level=1)
    soup = BeautifulSoup(html, "html.parser")

    for element in soup.find_all(["p", "h2", "h3", "blockquote", "img"]):
        if element.name == "img":
            url = element.get("data-src") or element.get("src") or ""
            if not url:
                continue
            img_path = download_image(url, image_dir)
            if img_path:
                try:
                    doc.add_picture(str(img_path), width=Inches(5.5))
                except Exception:
                    continue
            continue

        text = element.get_text(strip=True)
        if text:
            doc.add_paragraph(text)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(output_path)


def cleanup_old_exports(output_dir: Path, keep_days: int) -> None:
    if keep_days <= 0:
        return
    threshold = datetime.now(timezone.utc) - timedelta(days=keep_days)
    for file in output_dir.glob("**/*.docx"):
        mtime = datetime.fromtimestamp(file.stat().st_mtime, tz=timezone.utc)
        if mtime < threshold:
            file.unlink()


def iter_entries(entries: Iterable[Any], state: Dict[str, Any]) -> List[Any]:
    processed_ids = set(state.get("processed_ids", []))
    last_published = state.get("last_published")
    last_dt = datetime.fromisoformat(last_published) if last_published else None

    results = []
    for entry in entries:
        entry_id = entry.get("id") or entry.get("link")
        if entry_id and entry_id in processed_ids:
            continue
        published = parse_published(entry)
        if last_dt and published and published <= last_dt:
            continue
        results.append(entry)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Export we-mp-rss articles to docx")
    parser.add_argument("--config", required=True, help="Path to config.yaml")
    args = parser.parse_args()

    config = load_config(Path(args.config))
    output_dir = Path(config["output_dir"])
    state_path = Path(config.get("state_file", "state.json"))

    state = load_state(state_path)
    feed = feedparser.parse(config["rss_url"])
    entries = iter_entries(feed.entries, state)

    if not entries:
        print("No new entries.")
        return 0

    processed_ids = set(state.get("processed_ids", []))
    latest_published = None

    for entry in entries:
        title = entry.get("title", "Untitled")
        html = extract_html(entry)
        if not html:
            continue
        published = parse_published(entry)
        if published and (latest_published is None or published > latest_published):
            latest_published = published

        safe_title = sanitize_filename(title)
        date_prefix = published.strftime("%Y%m%d") if published else datetime.now().strftime("%Y%m%d")
        filename = f"{date_prefix}-{safe_title}.docx"
        output_path = output_dir / filename
        image_dir = output_dir / "_images"

        build_docx(title, html, output_path, image_dir)

        entry_id = entry.get("id") or entry.get("link") or filename
        processed_ids.add(entry_id)

        print(f"Saved: {output_path}")

    if latest_published:
        state["last_published"] = latest_published.isoformat()
    state["processed_ids"] = list(processed_ids)[-500:]
    save_state(state_path, state)

    keep_days = int(config.get("keep_days", 0))
    cleanup_old_exports(output_dir, keep_days)
    return 0


if __name__ == "__main__":
    sys.exit(main())
