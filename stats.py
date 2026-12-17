"""Prints account counts only (no emails or names): python stats.py. Needs SUPABASE_SERVICE_KEY."""
from datetime import datetime, timedelta, timezone
import alerts
p = alerts.supabase("profiles?select=plan,created_at")
week = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
day = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
print(f"accounts: {len(p)} | new in 24h: {sum(x['created_at'] > day for x in p)} | new in 7 days: {sum(x['created_at'] > week for x in p)}")
print("plans:", {k: sum(x['plan'] == k for x in p) for k in ('free', 'pro', 'team')})
print("watchlist rows:", len(alerts.supabase("watchlist?select=name")))
