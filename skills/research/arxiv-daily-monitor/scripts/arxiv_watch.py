#!/usr/bin/env python3
"""Fetch and filter arXiv papers for daily monitoring and on-demand search.

Examples:
  python3 arxiv_watch.py --category cs.AI,cs.LG --days 1 --max 20 --sort date
  python3 arxiv_watch.py --keyword "multimodal reasoning" --author "Yann LeCun" --max 10 --json
  python3 arxiv_watch.py --category cs.CL --from-date 2026-04-01 --to-date 2026-04-23 --state-file .seen.json --mark-seen --json
"""

import argparse
import datetime as dt
import json
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

NS = {"a": "http://www.w3.org/2005/Atom"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="arXiv daily monitor and conditional search")
    parser.add_argument("--category", default="", help="Comma-separated categories, e.g. cs.AI,cs.LG")
    parser.add_argument("--keyword", default="", help="Free-text keyword query")
    parser.add_argument("--author", default="", help="Author filter")
    parser.add_argument("--max", type=int, default=20, dest="max_results", help="Max results to return")
    parser.add_argument("--sort", choices=["relevance", "date", "updated"], default="date")
    parser.add_argument("--days", type=int, default=0, help="Keep papers in the last N days (UTC)")
    parser.add_argument("--from-date", default="", help="Start date YYYY-MM-DD")
    parser.add_argument("--to-date", default="", help="End date YYYY-MM-DD")
    parser.add_argument("--state-file", default="", help="JSON file storing seen arXiv IDs")
    parser.add_argument("--mark-seen", action="store_true", help="Persist current result IDs to state file")
    parser.add_argument("--json", action="store_true", help="Output JSON instead of text")
    return parser.parse_args()


def build_query(keyword: str, author: str, categories: list[str]) -> str:
    parts: list[str] = []
    if keyword:
        parts.append(f"all:{urllib.parse.quote(keyword)}")
    if author:
        parts.append(f"au:{urllib.parse.quote(author)}")
    for cat in categories:
        if cat:
            parts.append(f"cat:{cat}")

    if not parts:
        raise ValueError("Provide at least one filter: --category, --keyword, or --author")

    return "+AND+".join(parts)


def fetch_feed(search_query: str, max_results: int, sort: str) -> ET.Element:
    sort_map = {
        "relevance": "relevance",
        "date": "submittedDate",
        "updated": "lastUpdatedDate",
    }
    params = {
        "search_query": search_query,
        "max_results": str(max_results),
        "sortBy": sort_map[sort],
        "sortOrder": "descending",
    }
    url = "https://export.arxiv.org/api/query?" + "&".join(f"{k}={v}" for k, v in params.items())
    req = urllib.request.Request(url, headers={"User-Agent": "HermesAgent/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = resp.read()
    return ET.fromstring(payload)


def parse_date_ymd(value: str) -> dt.date:
    return dt.datetime.strptime(value, "%Y-%m-%d").date()


def resolve_date_window(args: argparse.Namespace) -> tuple[dt.date | None, dt.date | None]:
    if args.from_date or args.to_date:
        start = parse_date_ymd(args.from_date) if args.from_date else dt.date.min
        end = parse_date_ymd(args.to_date) if args.to_date else dt.date.max
        return start, end

    if args.days and args.days > 0:
        today = dt.datetime.now(dt.timezone.utc).date()
        start = today - dt.timedelta(days=args.days - 1)
        return start, today

    return None, None


def extract_entries(root: ET.Element) -> list[dict]:
    entries: list[dict] = []
    for entry in root.findall("a:entry", NS):
        title = (entry.find("a:title", NS).text or "").strip().replace("\n", " ")
        summary = (entry.find("a:summary", NS).text or "").strip().replace("\n", " ")
        raw_id = (entry.find("a:id", NS).text or "").strip()
        full_id = raw_id.split("/abs/")[-1] if "/abs/" in raw_id else raw_id
        arxiv_id = full_id.split("v")[0]
        published = (entry.find("a:published", NS).text or "")[:10]
        updated = (entry.find("a:updated", NS).text or "")[:10]
        authors = [a.find("a:name", NS).text for a in entry.findall("a:author", NS)]
        categories = [c.get("term") for c in entry.findall("a:category", NS) if c.get("term")]

        entries.append(
            {
                "id": arxiv_id,
                "versioned_id": full_id,
                "title": title,
                "authors": authors,
                "published": published,
                "updated": updated,
                "categories": categories,
                "summary": summary,
                "abs_url": f"https://arxiv.org/abs/{arxiv_id}",
                "pdf_url": f"https://arxiv.org/pdf/{arxiv_id}",
            }
        )
    return entries


def filter_by_date(entries: list[dict], start: dt.date | None, end: dt.date | None) -> list[dict]:
    if start is None and end is None:
        return entries

    filtered: list[dict] = []
    for item in entries:
        try:
            pub_date = parse_date_ymd(item["published"])
        except Exception:
            continue
        if start is not None and pub_date < start:
            continue
        if end is not None and pub_date > end:
            continue
        filtered.append(item)
    return filtered


def load_seen_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return {str(v) for v in data}
    except Exception:
        pass
    return set()


def save_seen_ids(path: Path, ids: set[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sorted(ids), ensure_ascii=False, indent=2), encoding="utf-8")


def format_text(entries: list[dict], total_before_filters: int, only_new: bool) -> str:
    lines: list[str] = []
    lines.append(f"Found {total_before_filters} raw results")
    lines.append(f"Returning {len(entries)} paper(s){' (new only)' if only_new else ''}")
    lines.append("")
    for idx, item in enumerate(entries, start=1):
        lines.append(f"{idx}. {item['title']}")
        lines.append(f"   ID: {item['versioned_id']} | Published: {item['published']} | Updated: {item['updated']}")
        lines.append(f"   Authors: {', '.join(item['authors'])}")
        lines.append(f"   Categories: {', '.join(item['categories'])}")
        snippet = item["summary"][:320]
        suffix = "..." if len(item["summary"]) > 320 else ""
        lines.append(f"   Abstract: {snippet}{suffix}")
        lines.append(f"   Links: {item['abs_url']} | {item['pdf_url']}")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    args = parse_args()

    if args.max_results < 1:
        print("--max must be >= 1", file=sys.stderr)
        return 2

    categories = [c.strip() for c in args.category.split(",") if c.strip()]
    import pdb; pdb.set_trace()
    try:
        query = build_query(args.keyword.strip(), args.author.strip(), categories)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    try:
        root = fetch_feed(query, args.max_results, args.sort)
    except Exception as exc:
        print(f"Failed to fetch arXiv feed: {exc}", file=sys.stderr)
        return 1

    entries = extract_entries(root)
    total_raw = len(entries)

    try:
        start_date, end_date = resolve_date_window(args)
    except ValueError as exc:
        print(f"Invalid date input: {exc}", file=sys.stderr)
        return 2

    entries = filter_by_date(entries, start_date, end_date)

    only_new = False
    seen_path: Path | None = None
    seen_ids: set[str] = set()
    if args.state_file:
        seen_path = Path(args.state_file)
        seen_ids = load_seen_ids(seen_path)
        before = len(entries)
        entries = [item for item in entries if item["id"] not in seen_ids]
        only_new = len(seen_ids) > 0 and before >= len(entries)

    if args.mark_seen and seen_path is not None:
        updated_seen = set(seen_ids)
        updated_seen.update(item["id"] for item in entries)
        save_seen_ids(seen_path, updated_seen)

    if args.json:
        output = {
            "query": {
                "category": categories,
                "keyword": args.keyword,
                "author": args.author,
                "max": args.max_results,
                "sort": args.sort,
                "days": args.days,
                "from_date": args.from_date,
                "to_date": args.to_date,
            },
            "stats": {
                "raw_results": total_raw,
                "returned": len(entries),
                "new_only": only_new,
            },
            "papers": entries,
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        import pdb; pdb.set_trace()
        print(format_text(entries, total_raw, only_new))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
