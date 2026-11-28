import json
import os
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests
import yfinance as yf

TOPIC = os.environ["NTFY_TOPIC"]
THRESHOLD = float(os.environ.get("VIX_THRESHOLD", 30))
FORCE = os.environ.get("FORCE", "").lower() == "true"
STATE_FILE = "state/vix_state.json"
NY = ZoneInfo("America/New_York")


def in_market_hours() -> bool:
    now = datetime.now(NY)
    if now.weekday() >= 5:
        return False
    minutes = now.hour * 60 + now.minute
    return 9 * 60 + 30 <= minutes <= 16 * 60 + 15  # sessione VIX


def notify(message: str, title: str, tags: str) -> None:
    r = requests.post(
        f"https://ntfy.sh/{TOPIC}",
        data=message.encode("utf-8"),
        headers={"Title": title, "Priority": "high", "Tags": tags},
        timeout=15,
    )
    r.raise_for_status()


def load_zone():
    try:
        with open(STATE_FILE) as f:
            return json.load(f).get("zone")
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def save_zone(zone: str) -> None:
    os.makedirs("state", exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump({"zone": zone}, f)


def main() -> None:
    if not FORCE and not in_market_hours():
        print("Fuori orario di mercato, esco.")
        return

    hist = yf.Ticker("^VIX").history(period="1d", interval="1m")
    if hist.empty:
        print("Nessun dato da Yahoo Finance.")
        sys.exit(1)

    last_ts = hist.index[-1].to_pydatetime()
    value = float(hist["Close"].iloc[-1])


    # festivi USA / dati fermi: se l'ultima barra è vecchia, non fare nulla
    if not FORCE and datetime.now(timezone.utc) - last_ts > timedelta(minutes=30):
        print(f"Dati non aggiornati (ultima barra {last_ts}), esco.")
        return

    zone = "sopra" if value >= THRESHOLD else "sotto"
    prev = load_zone()

    # prima esecuzione: salva lo stato senza avvisare
    if prev is not None and zone != prev:
        if zone == "sopra":
            notify(f"VIX salito sopra {THRESHOLD:g}: {value:.2f}", "VIX sopra soglia", "rotating_light")
        else:
            notify(f"VIX sceso sotto {THRESHOLD:g}: {value:.2f}", "VIX sotto soglia", "white_check_mark")

    save_zone(zone)
    print(f"VIX {value:.2f} | zona {prev} -> {zone}")


if __name__ == "__main__":
    main()

