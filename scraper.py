"""
Colombo Business Lead Scraper
Powered by OpenStreetMap Overpass API (free, no API key needed)
"""

import json
import csv
import os
import subprocess
import time
from datetime import datetime
from typing import Optional

# ─── Configuration ───────────────────────────────────────────────────────────

COLOOMBO_BBOX = "6.82,79.82,6.98,79.94"  # min_lat,min_lon,max_lat,max_lon

BUSINESS_CATEGORIES = {
    "restaurant": {"amenity": "restaurant", "cuisine": None},
    "cafe": {"amenity": "cafe", "cuisine": None},
    "clinic": {"amenity": "clinic", "healthcare": "clinic"},
    "hospital": {"amenity": "hospital", "healthcare": "hospital"},
    "pharmacy": {"amenity": "pharmacy", "healthcare": "pharmacy"},
    "supermarket": {"shop": "supermarket"},
    "school": {"amenity": "school"},
    "hotel": {"tourism": "hotel"},
    "bank": {"amenity": "bank"},
    "gym": {"amenity": "gym", "leisure": "fitness_centre"},
    "real_estate": {"office": "real_estate"},
    "retail": {"shop": "general"},
    "beauty_salon": {"shop": "beauty", "shop": "hairdresser"},
    "car_repair": {"shop": "car_repair"},
}

# ─── Overpass Query Builder ──────────────────────────────────────────────────

def build_overpass_query(category: str, bbox: str = COLOOMBO_BBOX) -> str:
    """Build an Overpass QL query for a given business category."""
    cat = BUSINESS_CATEGORIES.get(category)
    if not cat:
        raise ValueError(f"Unknown category: {category}. Available: {list(BUSINESS_CATEGORIES.keys())}")
    
    filters = []
    for key, val in cat.items():
        if val:
            filters.append(f'["{key}"="{val}"]')
        else:
            filters.append(f'["{key}"]')
    
    filter_str = "".join(filters)
    
    return f"""
    [out:json][timeout:25];
    (
      node{filter_str}({bbox});
      way{filter_str}({bbox});
      relation{filter_str}({bbox});
    );
    out center body;
    """


def build_all_businesses_query(bbox: str = COLOOMBO_BBOX) -> str:
    """Query for all common business types in one go."""
    all_tags = []
    for cat in BUSINESS_CATEGORIES.values():
        for key, val in cat.items():
            if val:
                all_tags.append(f'["{key}"="{val}"]')
            else:
                all_tags.append(f'["{key}"]')
    
    union_parts = []
    for tag_str in all_tags:
        for elem in ["node", "way", "relation"]:
            union_parts.append(f"  {elem}{tag_str}({bbox});")
    
    return f"""
    [out:json][timeout:30];
    (
    {chr(10).join(union_parts)}
    );
    out center body;
    """


# ─── Scraper ─────────────────────────────────────────────────────────────────

def scrape_colombo(category: Optional[str] = None, bbox: str = COLOOMBO_BBOX) -> list[dict]:
    """
    Scrape businesses from Colombo using OpenStreetMap Overpass API.
    
    Args:
        category: Business category or None for all
        bbox: Bounding box string "min_lat,min_lon,max_lat,max_lon"
    
    Returns:
        List of business dicts with name, phone, address, type, coordinates
    """
    OVERPASS_URL = "https://overpass.openstreetmap.fr/api/interpreter"
    
    if category:
        query = build_overpass_query(category, bbox)
    else:
        query = build_all_businesses_query(bbox)
    
    print(f"📡 Querying Overpass API...")
    print(f"   BBOX: {bbox}")
    if category:
        print(f"   Category: {category}")
    
    start = time.time()
    
    try:
        # Write query to temp file to avoid shell escaping issues
        import tempfile
        with tempfile.NamedTemporaryFile(mode='w', suffix='.overpass', delete=False) as f:
            f.write(query)
            query_file = f.name
        
        result = subprocess.run(
            ["curl", "-s", "-d", f"@{query_file}", OVERPASS_URL],
            capture_output=True, text=True, timeout=60
        )
        os.unlink(query_file)
        if result.returncode != 0:
            print(f"❌ curl error (exit {result.returncode})")
            return []
        data = json.loads(result.stdout)
    except Exception as e:
        print(f"❌ API Error: {e}")
        return []
    
    elapsed = time.time() - start
    print(f"✅ Response in {elapsed:.1f}s")
    
    elements = data.get("elements", [])
    print(f"📊 Found {len(elements)} raw elements")
    
    businesses = []
    for elem in elements:
        tags = elem.get("tags", {})
        
        name = tags.get("name", "").strip()
        if not name:
            continue  # Skip unnamed places
        
        phone = tags.get("phone", "") or tags.get("contact:phone", "") or ""
        mobile = tags.get("mobile", "") or ""
        
        # Get coordinates
        lat = elem.get("lat") or (elem.get("center", {}).get("lat"))
        lon = elem.get("lon") or (elem.get("center", {}).get("lon"))
        
        addr_parts = [
            tags.get("addr:housenumber", ""),
            tags.get("addr:street", ""),
            tags.get("addr:city", ""),
        ]
        address = ", ".join(p for p in addr_parts if p)
        if not address:
            address = tags.get("address", "") or ""
        
        # Determine primary business type
        biz_type = category or "unknown"
        for cat_name, cat_tags in BUSINESS_CATEGORIES.items():
            if any(tags.get(k) == v for k, v in cat_tags.items() if v):
                biz_type = cat_name
                break
        
        biz = {
            "name": name,
            "phone": phone or mobile,
            "address": address,
            "type": biz_type,
            "lat": lat,
            "lon": lon,
            "website": tags.get("website", "") or tags.get("contact:website", ""),
            "opening_hours": tags.get("opening_hours", ""),
            "cuisine": tags.get("cuisine", ""),
        }
        businesses.append(biz)
    
    print(f"🎯 {len(businesses)} businesses with names extracted")
    return businesses


# ─── Export Functions ────────────────────────────────────────────────────────

def to_json(businesses: list[dict], filepath: str = None) -> str:
    """Export businesses to JSON. Returns filepath."""
    if not filepath:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = f"colombo_leads_{ts}.json"
    
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(businesses, f, ensure_ascii=False, indent=2)
    
    print(f"💾 Saved {len(businesses)} leads to {filepath}")
    return filepath


def to_csv(businesses: list[dict], filepath: str = None) -> str:
    """Export businesses to CSV. Returns filepath."""
    if not filepath:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = f"colombo_leads_{ts}.csv"
    
    if not businesses:
        print("⚠️ No businesses to export")
        return filepath
    
    fieldnames = ["name", "phone", "address", "type", "website", "opening_hours", "cuisine", "lat", "lon"]
    
    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(businesses)
    
    print(f"💾 Saved {len(businesses)} leads to {filepath}")
    return filepath


def print_summary(businesses: list[dict]):
    """Print a human-readable summary."""
    if not businesses:
        print("❌ No businesses found.")
        return
    
    # Count by type
    type_counts = {}
    phone_count = 0
    for b in businesses:
        t = b["type"]
        type_counts[t] = type_counts.get(t, 0) + 1
        if b["phone"]:
            phone_count += 1
    
    print("\n" + "=" * 50)
    print(f"📋 SUMMARY: {len(businesses)} total leads")
    print(f"📞 {phone_count} have phone numbers ({phone_count/len(businesses)*100:.0f}%)")
    print("─" * 50)
    print("By type:")
    for t, count in sorted(type_counts.items(), key=lambda x: -x[1]):
        print(f"   {t}: {count}")
    print("=" * 50)
    
    # Show first 10 with phone numbers
    print("\n🔥 Top leads with phone numbers:")
    shown = 0
    for b in businesses:
        if b["phone"] and shown < 10:
            print(f"   📍 {b['name']} — 📞 {b['phone']} — {b['type']}")
            shown += 1


# ─── CLI Entry Point ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Scrape Colombo business leads")
    parser.add_argument("--category", help=f"Business category: {list(BUSINESS_CATEGORIES.keys())}")
    parser.add_argument("--bbox", default=COLOOMBO_BBOX, help="Bounding box (min_lat,min_lon,max_lat,max_lon)")
    parser.add_argument("--format", choices=["json", "csv", "both"], default="both")
    parser.add_argument("--output", help="Output file path")
    
    args = parser.parse_args()
    
    leads = scrape_colombo(category=args.category, bbox=args.bbox)
    print_summary(leads)
    
    if leads:
        if args.format in ("json", "both"):
            to_json(leads)
        if args.format in ("csv", "both"):
            to_csv(leads)
