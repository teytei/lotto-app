#!/usr/bin/env python3
"""Fetch recent PCSO lotto results from public news listings and merge them into data/results.json.

Sources: GMA News (numbers and jackpot) and Inquirer (numbers, jackpot and jackpot winners).
A draw is written only when its numbers were read from a page and pass the game's rules.
If the two sources disagree on a draw's numbers, that draw is skipped and reported.

Usage: python3 scripts/update.py [days]      days = how many days back to check (default 4)
Env:   INQ_DAYS = how many of those days also check Inquirer (default: all of them)
"""
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "results.json")
MANILA = dt.timezone(dt.timedelta(hours=8))
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
MAJOR = {"Ultra Lotto 6/58": 58, "Grand Lotto 6/55": 55, "Super Lotto 6/49": 49, "Mega Lotto 6/45": 45, "Lotto 6/42": 42}
DIGITS = {"6D Lotto": 6, "4D Lotto": 4, "3D Lotto 2PM": 3, "3D Lotto 5PM": 3, "3D Lotto 9PM": 3}
PAIRS = ["2D Lotto 2PM", "2D Lotto 5PM", "2D Lotto 9PM"]
ORDER = list(MAJOR) + list(DIGITS) + PAIRS
KEEP_MINOR_DAYS = 60  # 6D, 4D, 3D and 2D draws older than this are dropped; jackpot games are kept


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode("utf-8", "replace")


def canon(name):
    n = re.sub(r"\s+", " ", name).strip().lower().rstrip(":")
    hour = re.search(r"\b(2|5|9) ?pm\b", n)
    for tag, game in (("6/58", "Ultra Lotto 6/58"), ("6/55", "Grand Lotto 6/55"), ("6/49", "Super Lotto 6/49"), ("6/45", "Mega Lotto 6/45"), ("6/42", "Lotto 6/42")):
        if tag in n:
            return game
    if "6d" in n or "6-digit" in n:
        return "6D Lotto"
    if "4d" in n or "4-digit" in n:
        return "4D Lotto"
    if hour and ("3d" in n or "swertres" in n):
        return "3D Lotto %sPM" % hour.group(1)
    if hour and ("2d" in n or "ez2" in n):
        return "2D Lotto %sPM" % hour.group(1)
    return None


def numbers(game, text):
    if not re.fullmatch(r"[\d\s,\-]+", text.strip() or "x"):
        return None
    nums = [int(x) for x in re.findall(r"\d+", text)]
    if game in MAJOR:
        ok = len(nums) == 6 and len(set(nums)) == 6 and all(1 <= v <= MAJOR[game] for v in nums)
    elif game in DIGITS:
        ok = len(nums) == DIGITS[game] and all(0 <= v <= 9 for v in nums)
    else:
        ok = len(nums) == 2 and all(1 <= v <= 31 for v in nums)
    return nums if ok else None


def amount(text):
    m = re.search(r"\d[\d,]*(?:\.\d+)?", text)
    return float(m.group(0).replace(",", "")) if m else None


def from_gma(day):
    month, out, error = MONTHS[day.month - 1], {}, None
    wants = {"%s %d, %d" % (month.capitalize(), day.day, day.year), "%s %02d, %d" % (month.capitalize(), day.day, day.year)}
    # The site writes days 1 to 9 without a leading zero in some addresses and with one in others.
    for form in dict.fromkeys(("%02d" % day.day, "%d" % day.day)):
        try:
            html = fetch("https://www.gmanetwork.com/news/lotto/results-%s-%s-%d/" % (month, form, day.year))
        except Exception as e:
            error = e
            continue
        for when, kind, nums, jackpot in re.findall(r'data-date="([^"]+)" data-type="([^"]+)"[^>]*>.*?</a>\s*<p>(.*?)</p>\s*<p class="--jackpot">(.*?)</p>', html, re.S):
            game = canon(kind)
            n = numbers(game, nums) if game and when.strip() in wants else None
            if n:
                out[game] = {"nums": n, "jackpot": amount(jackpot), "winners": None, "source": "gma"}
        if out:
            return out
    if error and not out:
        raise error
    return out


def from_inquirer(day):
    url = "https://www.inquirer.net/lotto-results/%s-%d-%d/" % (MONTHS[day.month - 1], day.day, day.year)
    html = fetch(url)
    want = "%s %d, %d" % (MONTHS[day.month - 1].capitalize(), day.day, day.year)
    head = re.search(r"<h1>\s*Lotto Results Today\s*-\s*([^<]+)</h1>", html)
    if not head or head.group(1).strip() != want:
        return {}
    table = html[head.end():]
    table = table[:table.find("</table>")] if "</table>" in table else table
    out = {}
    for name, nums, jackpot, winners in re.findall(r'<td>\s*<h3>(.*?)<h3>\s*</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*<td id="winners">(.*?)</td>', table, re.S):
        game = canon(name)
        n = numbers(game, nums) if game else None
        if n:
            w = winners.strip()
            out[game] = {"nums": n, "jackpot": amount(jackpot), "winners": int(w) if w.isdigit() else None, "source": "inquirer"}
    return out


def main():
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    inq_days = int(os.environ.get("INQ_DAYS", days))
    today = dt.datetime.now(MANILA).date()
    try:
        with open(OUT, encoding="utf-8") as f:
            draws = {(d["date"], d["game"]): d for d in json.load(f)["draws"]}
    except (OSError, ValueError, KeyError):
        draws = {}
    before = json.dumps(sorted(draws.items()), sort_keys=True)
    failures = 0
    for back in range(days):
        day = today - dt.timedelta(days=back)
        found = {}
        for label, reader in (("gma", from_gma), ("inquirer", from_inquirer)):
            if label == "inquirer" and back >= inq_days:
                continue
            try:
                found[label] = reader(day)
            except Exception as e:  # one source failing must not stop the other
                failures += 1
                print("warn: %s %s: %s" % (label, day, e))
            time.sleep(0.4)
        gma, inq = found.get("gma", {}), found.get("inquirer", {})
        for game in ORDER:
            a, b = inq.get(game), gma.get(game)
            if a and b and a["nums"] != b["nums"]:
                print("skip: %s %s: sources disagree (%s vs %s)" % (day, game, a["nums"], b["nums"]))
                continue
            new = a or b
            if not new:
                continue
            if a and b and a["jackpot"] is None:
                new = dict(a, jackpot=b["jackpot"])
            key = (day.isoformat(), game)
            old = draws.get(key)
            if old and old["nums"] == new["nums"]:  # keep what is known, fill what was missing
                new = dict(new, jackpot=new["jackpot"] if new["jackpot"] is not None else old.get("jackpot"),
                           winners=new["winners"] if new["winners"] is not None else old.get("winners"))
            draws[key] = dict(date=day.isoformat(), game=game, **new)
    cut = (today - dt.timedelta(days=KEEP_MINOR_DAYS)).isoformat()
    kept = {k: v for k, v in draws.items() if v["game"] in MAJOR or v["date"] >= cut}
    after = json.dumps(sorted(kept.items()), sort_keys=True)
    if after == before:
        print("no change (%d draws, %d fetch warnings)" % (len(kept), failures))
        return
    rows = sorted(kept.values(), key=lambda d: (d["date"], -ORDER.index(d["game"])), reverse=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write('{"updated":"%s",\n"draws":[\n' % dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        f.write(",\n".join(json.dumps(r, separators=(",", ":")) for r in rows))
        f.write("\n]}\n")
    print("wrote %d draws (%d fetch warnings)" % (len(rows), failures))


if __name__ == "__main__":
    main()
