"""Print a five-post example for next Monday through Friday at 14:00 UTC. No network calls."""

import json
from datetime import datetime, timedelta, timezone

posts = [
    {
        "text": "My home office takes up two square metres. At six, it folds back into the wall.",
        "replies": [
            "The part that took three attempts? Leaving enough space for the charger when the desk closes."
        ],
    },
    {
        "text": "Before buying a desk, tape its outline to the floor. Try opening the nearest door while someone sits there."
    },
    {
        "text": "Our best storage upgrade was a shelf above the doorway. It holds every suitcase we own."
    },
    {
        "text": "The only thing I miss about our old kitchen is a drawer just wide enough for a baking tray."
    },
    {"text": "What is the smallest change that made your home feel bigger?"},
]
today = datetime.now(timezone.utc)
monday = today.replace(hour=14, minute=0, second=0, microsecond=0) + timedelta(
    days=7 - today.weekday()
)
print(
    json.dumps([dict(p, at=(monday + timedelta(days=i)).isoformat()) for i, p in enumerate(posts)])
)
