"""Capture daily ingestion changes, render a digest, and optionally send it via SMTP."""
import argparse
from contextlib import closing
from datetime import UTC, datetime
from email.message import EmailMessage
from html import escape
import json
import os
from pathlib import Path
import smtplib
import sqlite3
import ssl
from zoneinfo import ZoneInfo

import polars as pl

from .loader import load_bars


def _has_table(db, name: str) -> bool:
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                           (name,)).fetchone())


def snapshot(root: Path) -> dict:
    bars = load_bars(root)
    manifest = root / "metadata.db"
    inventory, events = {}, []
    started, status = "", "unavailable"
    if manifest.exists():
        with closing(sqlite3.connect(manifest)) as db:
            if _has_table(db, "listing_inventory"):
                inventory = {f"{region}/{symbol}": state for region, symbol, state in db.execute(
                    "SELECT region,symbol,status FROM listing_inventory"
                )}
            if _has_table(db, "runs"):
                latest = db.execute("SELECT id,started_at,status FROM runs "
                                    "ORDER BY started_at DESC, rowid DESC LIMIT 1").fetchone()
                if latest:
                    _, started, status = latest
                    events = [dict(run_id=rid, timestamp=ts, symbol=symbol, status=state, detail=detail)
                              for rid, ts, symbol, state, detail in db.execute(
                                  "SELECT r.id,r.started_at,e.symbol,e.status,e.detail "
                                  "FROM events e JOIN runs r ON r.id=e.run_id "
                                  "WHERE e.status IN ('failed','repair','coverage_warning') ORDER BY r.started_at"
                              )]
    provider = (pl.coalesce("provider_source", "source") if "provider_source" in bars.columns
                else pl.col("source"))
    symbols = {f"{row['region']}/{row['symbol']}": row for row in
               bars.sort("timestamp").group_by("region", "symbol").agg(
                   pl.len().alias("rows"), pl.col("session").max().cast(pl.String).alias("last"),
                   pl.col("observed_at").max().cast(pl.String).alias("observed_at"),
                   provider.last().alias("provider"),
               ).to_dicts()}
    return dict(captured_at=datetime.now(UTC).isoformat(), latest_run=started, status=status,
                rows=bars.height, zero_duplicates=bool(bars.height)
                and not bars.select("symbol", "timestamp").is_duplicated().any(),
                symbols=symbols, inventory=inventory, events=events)


def aggregate(before: dict, after: dict, outcome: str) -> dict:
    old, new = before.get("symbols", {}), after["symbols"]
    inventory_before, inventory_after = before.get("inventory", {}), after["inventory"]
    regions = sorted({key.split("/", 1)[0] for key in (*old, *new, *inventory_after)})
    breakdown = []
    for region in regions:
        keys = [key for key in new if key.startswith(region + "/")]
        inventory = [key for key in inventory_after if key.startswith(region + "/")]
        rows = sum(new[key]["rows"] for key in keys)
        old_rows = sum(value["rows"] for key, value in old.items() if key.startswith(region + "/"))
        breakdown.append(dict(
            region=region, active=len([key for key in keys if inventory_after.get(key) != "inactive"]),
            updated=sum(new[key] != old.get(key) for key in keys),
            discovered=sum(key not in inventory_before for key in inventory),
            admitted=sum(inventory_after[key] == "admitted" and inventory_before.get(key) != "admitted"
                         for key in inventory),
            inactive=sum(inventory_after[key] == "inactive" and inventory_before.get(key) != "inactive"
                         for key in inventory),
            rows=rows, rows_added=rows - old_rows,
            watermark=max((new[key]["last"] for key in keys), default=""),
            providers=", ".join(sorted({new[key]["provider"] for key in keys if new[key]["provider"]})),
        ))
    since = before.get("captured_at", "")
    warnings = [f"{event['symbol']}: {event['status']} ? {event['detail']}"
                for event in after["events"] if event["timestamp"] >= since]
    if outcome != "success":
        warnings.insert(0, f"Update job status: {outcome}. Uncommitted changes may be present in this digest.")
    return dict(outcome=outcome, utc=after["captured_at"],
                ist=datetime.fromisoformat(after["captured_at"]).astimezone(ZoneInfo("Asia/Kolkata")).isoformat(),
                rows=after["rows"], rows_added=after["rows"] - before.get("rows", 0),
                zero_duplicates=after["zero_duplicates"], regions=breakdown, warnings=warnings)


def format_digest(digest: dict) -> tuple[str, str]:
    label = "PASS" if digest["zero_duplicates"] else "FAIL"
    headline = (f"UTC {digest['utc']} | IST {digest['ist']} | Job {digest['outcome']} | "
                f"Net rows added {digest['rows_added']:,} | Total rows {digest['rows']:,} | "
                f"Duplicate check {label}")
    headers = ["region", "active", "updated", "discovered", "admitted", "inactive",
               "rows", "rows_added", "watermark", "providers"]
    head = "".join(f"<th>{escape(key.title().replace('_', ' '))}</th>" for key in headers)
    rendered_rows = []
    text_rows = [" | ".join(headers)]
    for region in digest["regions"]:
        cells = [str(region[key]) for key in headers]
        rendered_rows.append("<tr>" + "".join(f"<td>{escape(value)}</td>" for value in cells) + "</tr>")
        text_rows.append(" | ".join(cells))
    warnings = digest["warnings"] or ["No warnings."]
    plain = "\n".join([headline, "", *text_rows, "", *warnings])
    html = ('<!doctype html><meta charset="utf-8"><h1>Daily equity ingestion</h1>'
            f'<p>{escape(headline)}</p><table border="1" cellpadding="5"><thead><tr>{head}'
            f'</tr></thead><tbody>{"".join(rendered_rows)}</tbody></table>'
            '<h2>Warnings and repairs</h2><ul>' +
            "".join(f"<li>{escape(warning)}</li>" for warning in warnings) + "</ul>")
    return plain, html


def send(plain: str, html: str, recipient: str, outcome: str) -> None:
    username = os.environ.get("SMTP_USERNAME")
    password = os.environ.get("SMTP_PASSWORD")
    if not username or not password:
        print("Gmail SMTP delivery skipped: configure both SMTP_USERNAME and SMTP_PASSWORD.")
        return
    message = EmailMessage()
    message["From"] = username
    message["To"] = recipient
    message["Subject"] = f"Global equities daily ingestion: {outcome}"
    message.set_content(plain)
    message.add_alternative(html, subtype="html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=30) as smtp:
        smtp.login(username, password)
        smtp.send_message(message)
    print("Daily ingestion digest delivered via Gmail SMTP.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["snapshot", "render", "send"])
    parser.add_argument("--data-root", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--outcome", default="success")
    parser.add_argument("--recipient", default="whitesummeralpha@gmail.com")
    args = parser.parse_args()
    if args.action == "snapshot":
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(snapshot(args.data_root)), encoding="utf-8")
        return
    after = (json.loads(args.snapshot.read_text()) if args.snapshot and args.snapshot.exists()
             else snapshot(args.data_root))
    has_baseline = args.baseline is not None and args.baseline.exists()
    before = json.loads(args.baseline.read_text()) if has_baseline else after
    digest = aggregate(before, after, args.outcome)
    if not has_baseline:
        digest["warnings"].insert(0, "No pre-run snapshot was available; change counts are unavailable.")
    plain, html = format_digest(digest)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "digest.txt").write_text(plain, encoding="utf-8")
    (args.output / "digest.html").write_text(html, encoding="utf-8")
    if args.action == "send":
        send(plain, html, args.recipient, args.outcome)


if __name__ == "__main__":
    main()
