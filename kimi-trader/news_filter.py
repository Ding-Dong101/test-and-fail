"""
News Filter Helper for FundedNext Scalper EA
=============================================
Integrates with ForexFactory or Investing.com API to block trading
around high-impact news events.

Usage:
    from news_filter import NewsFilter
    nf = NewsFilter()
    if nf.is_news_time():
        print("High impact news - do not trade")
"""

import requests
from datetime import datetime, timedelta
import pytz
from typing import List, Dict

class NewsFilter:
    """Simple news filter using ForexFactory calendar"""

    HIGH_IMPACT_CURRENCIES = ["USD", "ALL"]  # ALL affects Gold
    HIGH_IMPACT_NAMES = [
        "Non-Farm Employment Change", "NFP",
        "Federal Funds Rate", "FOMC", "Interest Rate Decision",
        "CPI", "Consumer Price Index", "Inflation Rate",
        "GDP", "Gross Domestic Product",
        "Retail Sales", "Unemployment Rate",
        "PMI", "ISM", "ADP Non-Farm Employment Change"
    ]

    def __init__(self, buffer_minutes: int = 30):
        self.buffer = timedelta(minutes=buffer_minutes)
        self.events: List[Dict] = []
        self.last_fetch = None

    def fetch_events(self) -> List[Dict]:
        """
        Fetch today's high-impact events from ForexFactory.
        In production, use their API or scrape responsibly.

        For now, this is a template. Implement with:
        - ForexFactory API (paid)
        - Investing.com API
        - Custom RSS feed parser
        """
        # TODO: Implement actual API call
        # Example structure:
        # self.events = [
        #     {"time": datetime(2026, 9, 4, 13, 30, tzinfo=pytz.UTC), "impact": "high", "name": "NFP"},
        # ]
        return self.events

    def is_news_time(self, now: datetime = None) -> bool:
        """Check if current time is within buffer of any high-impact news"""
        if now is None:
            now = datetime.now(pytz.UTC)

        # Refresh events if needed (once per hour)
        if self.last_fetch is None or (now - self.last_fetch).seconds > 3600:
            self.fetch_events()
            self.last_fetch = now

        for event in self.events:
            event_time = event["time"]
            if event_time - self.buffer <= now <= event_time + self.buffer:
                return True

        return False

    def get_next_event(self, now: datetime = None) -> Dict:
        """Get the next upcoming high-impact event"""
        if now is None:
            now = datetime.now(pytz.UTC)

        future_events = [e for e in self.events if e["time"] > now]
        if future_events:
            return min(future_events, key=lambda x: x["time"])
        return {}


# Manual news events list (fallback)
# You can manually add known news dates here
MANUAL_NEWS_EVENTS = [
    # Format: ("YYYY-MM-DD HH:MM", "Event Name")
    # Example:
    # ("2026-09-06 13:30", "NFP"),
]

def check_manual_news() -> bool:
    """Check against manually entered news events"""
    now = datetime.now(pytz.UTC)
    for event_str, name in MANUAL_NEWS_EVENTS:
        event_time = datetime.strptime(event_str, "%Y-%m-%d %H:%M").replace(tzinfo=pytz.UTC)
        if abs((now - event_time).total_seconds()) < 1800:  # 30 min buffer
            return True
    return False
