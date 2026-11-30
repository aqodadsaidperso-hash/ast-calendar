#!/usr/bin/env python3
"""AST Calendar — mise à jour automatique de ast-calendar.json depuis les sources officielles.

Sources : Fed (calendrier FOMC + membres du FOMC), BCE (réunions de politique monétaire),
BoJ (Monetary Policy Meetings), Trésor US (refunding trimestriel).
Règle de sécurité : une source illisible ne supprime jamais rien, l'ancienne valeur est gardée.
"""
import datetime as dt
import html
import json
import re
import sys
import urllib.request

PATH = sys.argv[1] if len(sys.argv) > 1 else "ast-calendar.json"
UA = {"User-Agent": "Mozilla/5.0 (AST Calendar updater; +https://github.com/)"}
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
TODAY = dt.date.today()
log = []


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "ignore")


def text(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " | ", h)))


def mon(s):
    return MONTHS.get(s.strip(". ").lower()[:3])


def iso(y, m, d):
    try:
        return dt.date(y, m, d).isoformat()
    except ValueError:
        return None


# ---------------------------------------------------------------- Fed : calendrier FOMC
def fed_calendar():
    t = text(get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"))
    out = {}
    heads = [(m.start(), int(m.group(1))) for m in re.finditer(r"(\d{4}) FOMC Meetings", t)]
    for k, (pos, year) in enumerate(sorted(heads)):
        end = min([p for p, _ in heads if p > pos] + [len(t)])
        sec = t[pos:end]
        dec, strat = [], []
        entries = list(re.finditer(
            r"\b(January|February|March|April|May|June|July|August|September|October|November|December)"
            r"(?:/(January|February|March|April|May|June|July|August|September|October|November|December))?"
            r" \| +\| +\| +(\d{1,2})(?:-(\d{1,2}))?\*?", sec))
        for i, e in enumerate(entries):
            m1, m2 = mon(e.group(1)), mon(e.group(2)) if e.group(2) else None
            last = int(e.group(4) or e.group(3))
            m = m2 if m2 else m1
            y = year + 1 if (m2 and m2 < m1) else year
            d = iso(y, m, last)
            if not d:
                continue
            nxt = entries[i + 1].start() if i + 1 < len(entries) else len(sec)
            tail = sec[e.end():nxt]
            if re.search(r"(?i)unscheduled|notation vote|conference call", tail[:120]):
                continue
            (strat if re.search(r"(?i)strategy meeting", tail[:200]) else dec).append(d)
        # « Note: A two-day meeting is scheduled for January 25-26, 2028 »
        for n in re.finditer(r"meeting is scheduled for (\w+) (\d{1,2})-(\d{1,2}), (\d{4})", sec):
            d = iso(int(n.group(4)), mon(n.group(1)), int(n.group(3)))
            if d:
                out.setdefault(int(n.group(4)), ([], []))[0].append(d)
        if dec or strat:
            o = out.setdefault(year, ([], []))
            o[0].extend(dec)
            o[1].extend(strat)
    return out


# ---------------------------------------------------------------- Fed : membres du FOMC
def fed_members():
    t = text(get("https://www.federalreserve.gov/monetarypolicy/fomc.htm"))
    m = re.search(r"(\d{4}) Committee Members(.*?)(?:Alternate Members|$)", t)
    if not m:
        return None
    year, block = int(m.group(1)), m.group(2)
    chair, govs, voters = "", [], []
    for e in re.finditer(r"\|\s*([A-Z][\w.' -]+?)\s*\|\s*,\s*([^|]+)", block):
        name, role = e.group(1).strip(), e.group(2).strip()
        last = name.replace(",", " ").split()[-1]
        if last in ("Jr.", "Jr", "II", "III"):
            last = name.split()[-2]
        if "Board of Governors" in role:
            if re.search(r"\bChair(man)?\b", role) and "Vice" not in role:
                chair = last
            else:
                govs.append(last)
        elif not role.startswith("New York"):
            voters.append(last)
    return year, chair, govs, voters


# ---------------------------------------------------------------- BCE
def ecb():
    t = text(get("https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html"))
    res = []
    for e in re.finditer(r"(\d{2})/(\d{2})/(\d{4}) \|[ |]+Governing Council of the ECB: monetary policy meeting[^|]*Day 2", t):
        d = iso(int(e.group(3)), int(e.group(2)), int(e.group(1)))
        if d:
            res.append(d)
    return res


# ---------------------------------------------------------------- BoJ
def boj():
    t = text(get("https://www.boj.or.jp/en/mopo/mpmsche_minu/index.htm"))
    res = []
    heads = [(m.start(), int(m.group(1))) for m in re.finditer(r"Table : (\d{4})", t)]
    for pos, year in heads:
        end = min([p for p, _ in heads if p > pos] + [len(t)])
        sec = t[pos:end]
        for e in re.finditer(r"([A-Z][a-z]{2,4})\.? (\d{1,2}) \([A-Za-z.]+\), (?:([A-Z][a-z]{2,4})\.? )?(\d{1,2}) \(", sec):
            m1 = mon(e.group(1))
            m2 = mon(e.group(3)) if e.group(3) else m1
            if not m1 or not m2:
                continue
            d = iso(year, m2, int(e.group(4)))
            if d:
                res.append(d)
    return res


# ---------------------------------------------------------------- Trésor : refunding
def treasury():
    t = text(get("https://home.treasury.gov/policy-issues/financing-the-government/quarterly-refunding/most-recent-quarterly-refunding-documents"))
    m = re.search(r"next release is scheduled for (\w+) (\d{1,2}), (\d{4})", t)
    if not m:
        return []
    fe = dt.date(int(m.group(3)), mon(m.group(1)), int(m.group(2)))
    wed = fe + dt.timedelta(days=(2 - fe.weekday()) % 7 or 7) if fe.weekday() != 2 else fe
    return [
        {"date": fe.isoformat(), "time": "15:00", "title": "Trésor — besoins de financement trimestriels"},
        {"date": wed.isoformat(), "time": "08:30", "title": "Trésor — refunding trimestriel"},
    ]


# ---------------------------------------------------------------- fusion prudente
def main():
    try:
        cal = json.load(open(PATH, encoding="utf-8"))
    except Exception:
        cal = {"schema": 1}
    before = json.dumps(cal, sort_keys=True, ensure_ascii=False)
    keep_from = (TODAY - dt.timedelta(days=400)).isoformat()

    def merge_years(key, by_year):
        old = [d for d in cal.get(key, []) if d >= keep_from and int(d[:4]) not in by_year]
        new = [d for y, ds in by_year.items() for d in ds if d >= keep_from]
        cal[key] = sorted(set(old + new))

    def step(name, fn):
        try:
            fn()
            log.append(name + " OK")
        except Exception as e:  # une source en panne ne bloque pas les autres
            log.append(f"{name} ÉCHEC ({type(e).__name__}: {e})")

    def do_fed():
        f = fed_calendar()
        cur = f.get(TODAY.year, ([], []))
        if len(cur[0]) + len(cur[1]) < 6:
            raise ValueError("calendrier FOMC incomplet, rien de modifié")
        merge_years("fomc", {y: v[0] for y, v in f.items()})
        merge_years("fomcStrategy", {y: v[1] for y, v in f.items()})

    def do_members():
        r = fed_members()
        if not r or not r[1]:
            raise ValueError("membres introuvables")
        year, chair, govs, voters = r
        cal["fedChair"] = chair
        if govs:
            cal["fedGovernors"] = ";".join(govs)
        if len(voters) >= 3:
            cal.setdefault("fomcVoters", {})[str(year)] = ";".join(voters)

    def do_ecb():
        d = ecb()
        if len(d) < 3:
            raise ValueError("moins de 3 réunions lues")
        yrs = {int(x[:4]) for x in d}
        merge_years("ecb", {y: [x for x in d if int(x[:4]) == y] for y in yrs})

    def do_boj():
        d = boj()
        if len(d) < 4:
            raise ValueError("moins de 4 réunions lues")
        yrs = {int(x[:4]) for x in d}
        merge_years("boj", {y: [x for x in d if int(x[:4]) == y] for y in yrs})

    def do_tre():
        r = treasury()
        if not r:
            raise ValueError("prochain refunding introuvable")
        old = [x for x in cal.get("refunding", []) if x.get("date", "") >= keep_from and x["date"] not in {y["date"] for y in r}]
        cal["refunding"] = sorted(old + r, key=lambda x: x["date"])

    step("FOMC", do_fed)
    step("Membres FOMC", do_members)
    step("BCE", do_ecb)
    step("BoJ", do_boj)
    step("Trésor", do_tre)

    cal["schema"] = 1
    after_body = json.dumps({k: v for k, v in cal.items() if k not in ("updated", "sources")}, sort_keys=True, ensure_ascii=False)
    before_body = json.dumps({k: v for k, v in json.loads(before).items() if k not in ("updated", "sources")}, sort_keys=True, ensure_ascii=False)
    if after_body != before_body or "updated" not in cal:
        cal["updated"] = TODAY.isoformat()
    cal["sources"] = log
    json.dump(cal, open(PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("\n".join(log))
    print("modifié" if after_body != before_body else "inchangé")


if __name__ == "__main__":
    main()
