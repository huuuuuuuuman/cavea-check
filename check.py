"""Проверяет страницу фильма на Cavea и пишет в Telegram, когда появляются новые даты."""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

URL = "https://cavea.ge/movie/dune-part-three"
STATE = Path("state.json")
START_DATE = "2026-12-22"  # последняя уже известная дата
WEEKDAYS = ["ორშ", "სამ", "ოთხ", "ხუთ", "პარ", "შაბ", "კვი"]  # пн ... вс
PATTERN = re.compile(r"(?<!\S)(\d{1,2})\s+(" + "|".join(WEEKDAYS) + r")(?!\S)")


def parse_dates(text, today):
    """Превращает пары «число + день недели» в полные даты."""
    found = set()
    for number, weekday in PATTERN.findall(text):
        for offset in range(-1, 90):
            d = today + timedelta(days=offset)
            if d.day == int(number) and d.weekday() == WEEKDAYS.index(weekday):
                found.add(d)
                break
    return sorted(found)


def page_text():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(locale="ka-GE", timezone_id="Asia/Tbilisi")
        page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(10000)  # ждём, пока подгрузится расписание
        text = page.inner_text("body")
        browser.close()
    return text


def send(message):
    data = urllib.parse.urlencode(
        {"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": message}
    ).encode()
    api = f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/sendMessage"
    urllib.request.urlopen(api, data=data, timeout=30).read()


def main():
    state = {"last": START_DATE, "fails": 0}
    if STATE.exists():
        state = json.loads(STATE.read_text())
    today = datetime.now(timezone(timedelta(hours=4))).date()
    test = os.environ.get("TEST") == "true"

    try:
        dates = parse_dates(page_text(), today)
        error = None if dates else "на странице не найдено ни одной даты"
    except Exception as exc:
        dates, error = [], str(exc)[:300]

    if error:
        state["fails"] += 1
        print("Ошибка:", error)
        if test or state["fails"] == 3:
            send(f"⚠️ Проверка Cavea не работает: {error}\n{URL}")
        STATE.write_text(json.dumps(state))
        sys.exit(1 if test else 0)

    state["fails"] = 0
    shown = ", ".join(d.strftime("%d.%m") for d in dates)
    print("Даты на странице:", shown)

    new = [d for d in dates if d > date.fromisoformat(state["last"])]
    if new:
        added = ", ".join(d.strftime("%d.%m") for d in new)
        send(f"🎬 Новые даты на «Дюну 3»: {added}\n{URL}")
        state["last"] = max(new).isoformat()
    if test:
        send(f"✅ Проверка работает. Сейчас на странице: {shown}")

    STATE.write_text(json.dumps(state))


if __name__ == "__main__":
    main()
