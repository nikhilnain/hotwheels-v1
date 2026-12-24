import json
import time
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CATALOGUE_FILE = HERE / "catalogue.json"
PREFERENCES_FILE = HERE / "preferences.json"
ARCHIVE_AFTER = 30 * 24 * 60 * 60


def load_json(path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text())


def save_json(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)


def product_key(name):
    return re.sub(r"\s+", " ", name.strip().lower())


def load_catalogue():
    return load_json(CATALOGUE_FILE, {
        "version": 1,
        "last_successful_scan": None,
        "products": {}
    })


def load_preferences():
    return load_json(PREFERENCES_FILE, {
        "version": 1,
        "products": {}
    })


def set_preference(key, status):
    status = status.upper()
    if status not in ("WATCH", "IGNORE", "UNDECIDED"):
        raise ValueError("Invalid preference")

    prefs = load_preferences()
    prefs["products"][key] = {
        "status": status,
        "updated_at": int(time.time())
    }
    save_json(PREFERENCES_FILE, prefs)


def get_preference(key):
    prefs = load_preferences()
    return prefs["products"].get(key, {}).get("status", "UNDECIDED")


def sync_products(products, successful=True, complete=False):
    """
    Sync products from one successful Blinkit scan.

    products: dictionary of scanner product records.
    A failed or empty scan must never archive products.
    """
    if not successful or not products:
        return {"added": [], "restored": [], "archived": []}

    now = int(time.time())
    catalogue = load_catalogue()
    prefs = load_preferences()

    records = catalogue["products"]
    added, restored, archived = [], [], []

    for product in products.values():
        name = product.get("name", "").strip()
        if not name:
            continue

        key = product_key(name)
        existing = records.get(key)

        if existing is None:
            records[key] = {
                "name": name,
                "status": "active",
                "source": "blinkit_discovery",
                "first_seen": now,
                "last_seen": now,
                "missing_since": None,
                "review_pending": True,
                "product_id": product.get("id"),
                "url": product.get("url")
            }

            prefs["products"].setdefault(key, {
                "status": "WATCH",
                "updated_at": now
            })
            added.append(name)

        else:
            if existing.get("status") == "archived":
                restored.append(name)

            existing.update({
                "name": name,
                "status": "active",
                "last_seen": now,
                "missing_since": None,
                "product_id": product.get("id") or existing.get("product_id"),
                "url": product.get("url") or existing.get("url")
            })

    # Only an explicitly complete scan may mark absent products missing.
    # Ordinary Blinkit search scans are not guaranteed to show the full catalogue.
    if complete:
        present = {
            product_key(p.get("name", ""))
            for p in products.values()
            if p.get("name", "").strip()
        }

        for key, record in records.items():
            if key in present:
                continue

            if record.get("status") == "archived":
                continue

            if not record.get("missing_since"):
                record["missing_since"] = now

            if now - record["missing_since"] >= ARCHIVE_AFTER:
                record["status"] = "archived"
                archived.append(record["name"])

    catalogue["last_successful_scan"] = now

    save_json(CATALOGUE_FILE, catalogue)
    save_json(PREFERENCES_FILE, prefs)

    return {
        "added": added,
        "restored": restored,
        "archived": archived
    }


def get_products(status=None):
    catalogue = load_catalogue()
    prefs = load_preferences()
    result = []

    for key, record in catalogue["products"].items():
        preference = prefs["products"].get(key, {}).get(
            "status", "UNDECIDED"
        )

        if status and preference != status.upper():
            continue

        result.append({
            "key": key,
            **record,
            "preference": preference
        })

    return sorted(result, key=lambda p: p["name"].lower())


def pending_review():
    return [
        p for p in get_products()
        if p.get("review_pending")
    ]


def finish_review(keys=None):
    catalogue = load_catalogue()
    records = catalogue["products"]

    selected = set(keys) if keys is not None else None

    for key, record in records.items():
        if selected is None or key in selected:
            record["review_pending"] = False

    save_json(CATALOGUE_FILE, catalogue)
