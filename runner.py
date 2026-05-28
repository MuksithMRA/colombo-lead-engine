"""
Runner for daily lead scraping — deployed on Railway Cron
Runs every morning at 7 AM, emails fresh leads
"""

import os
import sys
from datetime import datetime

# Add parent to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from scraper import scrape_colombo, print_summary, to_csv, to_json, COLOOMBO_BBOX

# ─── Config ──────────────────────────────────────────────────────────────────

DELIVERY_EMAIL = os.getenv("DELIVERY_EMAIL", "")
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "/tmp/leads")

os.makedirs(OUTPUT_DIR, exist_ok=True)

# ─── Run ─────────────────────────────────────────────────────────────────────

def main():
    today = datetime.now().strftime("%Y-%m-%d")
    print(f"📅 Colombo Lead Scraper — {today}")
    print("=" * 50)
    
    # Scrape all business types
    leads = scrape_colombo(category=None, bbox=COLOOMBO_BBOX)
    
    if not leads:
        print("❌ No leads found today.")
        return
    
    # Save to CSV
    csv_path = os.path.join(OUTPUT_DIR, f"leads_{today}.csv")
    to_csv(leads, csv_path)
    
    # Save to JSON
    json_path = os.path.join(OUTPUT_DIR, f"leads_{today}.json")
    to_json(leads, json_path)
    
    # Print summary for logs
    print_summary(leads)
    
    # Filter leads with phone numbers — these are your gold
    with_phone = [b for b in leads if b["phone"]]
    phone_csv = os.path.join(OUTPUT_DIR, f"leads_with_phone_{today}.csv")
    to_csv(with_phone, phone_csv)
    print(f"\n📞 Hot leads (with phone): {len(with_phone)}")
    
    # Print top 30 hot leads
    print("\n🔥 TOP 30 HOT LEADS:")
    print("-" * 60)
    for i, b in enumerate(with_phone[:30], 1):
        print(f"  {i:2d}. {b['name'][:35]:35s} 📞 {b['phone'][:20]:20s} 🏷 {b['type']}")
    
    print("\n✅ Done! Leads saved to:", OUTPUT_DIR)


if __name__ == "__main__":
    main()
