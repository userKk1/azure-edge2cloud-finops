"""Rejoue les 12 fichiers IoT : 1 jour de données par seconde, dans l'ordre du fichier.

  python replayer/replay.py --dry-run --max-days 3   # sans broker
  python replayer/replay.py --start-month 3
"""
import argparse
import csv
import sys
import time
from datetime import date

import config


def parse_day(text):
    try:
        return date.fromisoformat((text or "").strip()[:10])
    except ValueError:
        return None


def batches(path):
    """Découpe un fichier en jours sans trier : les retardataires restent à leur place."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=config.DELIMITER)
        missing = {config.TIME_COL, config.VM_COL} - set(reader.fieldnames or [])
        if missing:
            sys.exit(f"{path.name} : colonnes absentes {missing}, trouvées {reader.fieldnames}")
        current, rows, late = None, [], 0
        for row in reader:
            day = parse_day(row[config.TIME_COL])
            if day and current is None:
                current = day
            elif day and 0 < (day - current).days <= 7:   # ignore les dates aberrantes
                yield current, rows, late
                current, rows, late = day, [], 0
            elif day and day < current:
                late += 1
            rows.append(row)
        if rows:
            yield current, rows, late


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-month", type=int, default=1, choices=range(1, 13))
    parser.add_argument("--max-days", type=int, help="arrêt après N jours (tests)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    paths = [config.DATA_DIR / config.FILE_PATTERN.format(m)
             for m in range(args.start_month, 13)]
    missing = [p.name for p in paths if not p.is_file()]
    if missing:
        sys.exit(f"Fichiers absents de {config.DATA_DIR} : {missing}")

    publisher = None
    if not args.dry_run:
        from publisher import Publisher
        publisher = Publisher()

    sent_days, next_tick = 0, time.monotonic()
    try:
        for path in paths:
            for day, rows, late in batches(path):
                time.sleep(max(0, next_tick - time.monotonic()))
                start = time.monotonic()
                if publisher:
                    for row in rows:
                        publisher.send(row)
                    publisher.flush()
                duration = time.monotonic() - start
                next_tick = start + 1 / config.DAYS_PER_SECOND
                print(f"{path.name} {day} : {len(rows)} messages, "
                      f"{late} en retard, {duration:.2f} s", flush=True)
                sent_days += 1
                if sent_days == args.max_days:
                    return
    finally:
        if publisher:
            publisher.close()


if __name__ == "__main__":
    main()