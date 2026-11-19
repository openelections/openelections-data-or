#!/usr/bin/env python3
"""Compare Oregon precinct-level CSVs against county-level CSVs for 2006-2014.

Level 1: contest totals (county, office, district, party) precinct vs county file.
Level 2: within matching contests, candidate-level comparison (naming diffs vs vote diffs).
"""
import csv, os, re, sys
from collections import defaultdict

REPO = "/Users/dwillis/code/openelections-data-or"

PSEUDO = {"write-ins", "write ins", "writeins", "misc", "misc.", "scatter", "scattering",
          "under votes", "under vote", "over votes", "over vote", "total", "total votes",
          "total votes cast", "total votes cast for contest", "registered voters", "registered",
          "ballots cast", "ballots counted", "undervotes", "overvotes", "others", "all others"}

PARTY_MAP = {
    "d": "DEM", "dem": "DEM", "democratic": "DEM", "democrat": "DEM",
    "r": "REP", "rep": "REP", "republican": "REP",
    "l": "LIB", "lib": "LIB", "libertarian": "LIB", "lbt": "LIB", "libt": "LIB",
    "c": "CON", "con": "CON", "constitution": "CON", "constitutional": "CON",
    "cns": "CON", "cst": "CON",
    "i": "IND", "ind": "IND", "independent": "IND", "independant": "IND",
    "g": "GRN", "grn": "GRN", "green": "GRN", "pacific green": "GRN",
    "pg": "GRN", "pgp": "GRN", "pgn": "GRN", "pgr": "GRN", "pcg": "GRN",
    "pac": "PRO", "p": "PRO", "progressive": "PRO", "progressive party": "PRO",
    "pro": "PRO", "prog": "PRO", "prg": "PRO",
    "nw": "NW", "nin": "NIN", "nlp": "NLP",
    "pf": "PF", "non": "NON", "npa": "NPA", "nonpartisan": "NON", "n": "NON",
    "wtp": "WTP", "wartaxpayer": "WTP", "swo": "SWO",
    "w": "WFP", "wf": "WFP", "wfm": "WFP", "wfp": "WFP", "wor": "WFP",
    "wrk": "WFP", "working families": "WFP", "workingfamilies": "WFP",
    "pea": "PEA", "peace": "PEA", "peace and freedom": "PEA", "p&f": "PEA",
    "jus": "JUS", "justice": "JUS",
    "pce": "PCE", "nav": "NAV", "np": "NP",
}

def norm_party(p):
    p = (p or "").strip().lower().replace("'", "")
    if not p:
        return ""
    return PARTY_MAP.get(p, p.upper())

def norm_cand(c):
    c = (c or "").strip().lower()
    c = re.sub(r"[.,'\"\-]", " ", c)
    c = re.sub(r"\s+", " ", c).strip()
    return c

def norm_text(t):
    return re.sub(r"\s+", " ", (t or "").strip())

def norm_county(c):
    return (c or "").strip().lower().replace(".", "").replace(" ", "_")

SUMMARY_PRECINCTS = {"total", "totals", "all precincts", "all precinct", "cumulative",
                     "count", "grand total", "election day", "election day total",
                     "absentee", "absentee total", "vote by mail", "mail", "early",
                     "early voting", "provisional", "precinct total", "total precincts",
                     "sum", "all", "county total", "county totals", "county wide", "countywide"}

def norm_precinct(p):
    return re.sub(r"\s+", " ", (p or "").strip().lower())

def is_pseudo(nc):
    if not nc: return True
    if nc in PSEUDO: return True
    return nc.startswith(("total", "registered", "ballot", "over", "under", "write", "scatter",
                          "misc", "other", "cast for"))

# rows whose "votes" are stats, not contest votes: excluded from totals AND diffs
def is_stat(nc):
    return (not nc) or nc in ("total", "total votes", "total votes cast",
                              "total votes cast for contest", "registered voters", "registered",
                              "ballots cast", "ballots counted") \
           or nc.startswith(("registered", "ballots counted", "total votes")) \
           or nc in ("over votes", "over vote", "overvotes", "overvote",
                     "under votes", "under vote", "undervotes", "undervote")

def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        raw = f.read()
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    lines = raw.split("\n")
    r = csv.reader(lines)
    try:
        header = next(r)
    except StopIteration:
        return []
    ncols = len(header)
    out = []
    for row in r:
        if not row or all(not c.strip() for c in row):
            continue
        # malformed files: entire file on one logical line -> chunk by column count
        if ncols >= 5 and len(row) >= ncols * 2 and len(row) % ncols == 0:
            for i in range(0, len(row), ncols):
                chunk = row[i:i+ncols]
                if any(c.strip() for c in chunk) and chunk[0].strip() not in ("", header[0]):
                    out.append(dict(zip(header, chunk)))
        elif len(row) >= ncols:
            out.append(dict(zip(header, row[:ncols])))
        else:
            out.append(dict(zip(header, (row + [""] * ncols)[:ncols])))
    return out

def parse(rows):
    """county -> contest(office,dist,party) -> cand_norm -> votes"""
    counties = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    bad = defaultdict(int)
    for r in rows:
        county = norm_county(r.get("county", ""))
        if not county:
            bad["no-county"] += 1; continue
        office = norm_text(r.get("office", "")).lower()
        dist = norm_text(r.get("district", "")).strip()
        party = norm_party(r.get("party", ""))
        cand = norm_cand(r.get("candidate", ""))
        try:
            v = int(round(float(str(r.get("votes", "")).replace(",", "") or 0)))
        except ValueError:
            bad[f"bad-votes:{r.get('votes')!r}"] += 1; continue
        if is_stat(cand):
            continue  # stat rows excluded from totals comparison
        prec = norm_precinct(r.get("precinct", ""))
        if prec and prec in SUMMARY_PRECINCTS:
            continue  # precinct-level summary row duplicating county totals
        counties[county][(office, dist, party)][cand] += v
    return counties, bad

ELECTIONS = [
    ("20060516", "primary", "2006/20060516__or__primary.csv", "2006/counties"),
    ("20061107", "general", "2006/20061107__or__general.csv", "2006/counties"),
    ("20080520", "primary", "2008/20080520__or__primary.csv", "2008/counties"),
    ("20081104", "general", "2008/20081104__or__general.csv", ["2008/20081104__or__general__precinct.csv", "2008/counties"]),
    ("20100518", "primary", "2010/20100518__or__primary.csv", ["2010/20100518__or__primary__precinct.csv", "2010/counties"]),
    ("20101102", "general", "2010/20101102__or__general.csv", ["2010/20101102__or__general__precinct.csv", "2010/counties"]),
    ("20120515", "primary", "2012/20120515__or__primary.csv", ["2012/20120515__or__primary__precinct.csv", "2012/counties"]),
    ("20121106", "general", "2012/20121106__or__general.csv", ["2012/20121106__or__general__precinct.csv", "2012/counties"]),
    ("20140520", "primary", "2014/20140520__or__primary__county.csv", ["2014/20140520__or__primary__precinct.csv", "2014/counties"]),
    ("20141104", "general", "2014/20141104__or__general__county.csv", ["2014/20141104__or__general__precinct.csv", "2014/counties"]),
    ("20120131", "special general", "2012/20120131__or__special__general__house__1.csv",
     ["2012/20120131__or__special__general__clatsop__house__1__precinct.csv",
      "2012/20120131__or__special__general__washington__house__1__precinct.csv"]),
]

CAP = 6
OUT = []          # row-level discrepancy rows
CTX = {"date": "", "etype": "", "source": ""}
MISSING_OUT = []

def fmt_c(c):
    office, dist, party = c
    return f"{office}{('/'+dist) if dist else ''}{('['+party+']') if party else ''}"

def name_similar(a, b):
    """Two candidate spellings likely reference the same person."""
    if is_pseudo(a) or is_pseudo(b):
        return False
    import difflib
    if len(a) >= 8 and len(b) >= 8 and (a in b or b in a):
        return True
    if len(a) < 6 or len(b) < 6:
        return a == b
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.82

def out_row(county, contest, cand, cv, sv, category):
    OUT.append([CTX["date"], CTX["etype"], CTX["source"], county,
                contest[0], contest[1], contest[2], cand, cv, sv, sv - cv, category])

def compare(name, ccounties, scounties, bad):
    conly = sorted(set(ccounties) - set(scounties) - {""})
    if conly: MISSING_OUT.append([CTX["date"], CTX["etype"], CTX["source"], ";".join(conly)])
    sonly = sorted(set(scounties) - set(ccounties) - {""})
    print(f"    {name}: counties precinct-side={len(set(scounties)-{''})}/{len(set(ccounties)-{''})}")
    if conly: print(f"      counties missing from precinct side: {conly}")
    if sonly: print(f"      counties only in precinct side: {sonly}")
    if bad: print(f"      skipped rows: {dict(bad)}")

    real = defaultdict(lambda: [0, 0])      # county -> [n_diffs, absdiff]  (vote value diffs)
    name_var = defaultdict(lambda: [0, 0])  # county -> [n, absdiff] (spelling variants, votes equal)
    party_var = defaultdict(lambda: [0, 0]) # county -> [n, absdiff] (party-code variants)
    unmatched = []                          # (county, contest, cand, cv, sv)
    cross = {}
    examples = {"real": [], "name": [], "party": []}
    votes_equal_ok = 0
    for county in sorted(set(ccounties) & set(scounties)):
        for contest in sorted(set(ccounties[county]) | set(scounties[county])):
            cc = dict(ccounties[county].get(contest, {}))
            sc = dict(scounties[county].get(contest, {}))
            # 1) exact (party, candidate) matches
            for k in sorted(set(cc) & set(sc)):
                if cc[k] == sc[k]:
                    votes_equal_ok += 1
                else:
                    d = abs(sc[k]-cc[k]); real[county][0] += 1; real[county][1] += d
                    out_row(county, contest, k, cc[k], sc[k], "vote_diff")
                    if len(examples["real"]) < 300:
                        examples["real"].append((county, contest, k, cc[k], sc[k]))
                cc.pop(k); sc.pop(k)
            # 2) write-in/misc pseudo buckets: compare combined bucket totals
            def pop(d, pred):
                ks=[k for k in list(d) if pred(k)]
                v=sum(d[k] for k in ks)
                for k in ks: d.pop(k)
                return v
            misc_re = lambda nc: nc.startswith(("misc", "scatter", "other"))
            wr_re   = lambda nc: nc.startswith("write")
            cm = pop(cc, misc_re) + pop(cc, wr_re)
            sm = pop(sc, misc_re) + pop(sc, wr_re)
            if cm != sm:
                real[county][0] += 1; real[county][1] += abs(cm-sm)
                out_row(county, contest, "<write-ins/misc bucket>", cm, sm, "vote_diff_writeins_bucket")
                if len(examples["real"]) < 300:
                    examples["real"].append((county, contest, "<writeins/misc bucket>", cm, sm))
            # 3) same candidate string, different party codes (party variants)
            for a in sorted(list(cc)):
                if a in sc:
                    if cc[a] == sc[a]:
                        party_var[county][0] += 1
                        if len(examples["party"]) < 60:
                            examples["party"].append((county, contest, a))
                    else:
                        d = abs(sc[a]-cc[a]); real[county][0] += 1; real[county][1] += d
                        out_row(county, contest, a, cc[a], sc[a], "vote_diff")
                        if len(examples["real"]) < 300:
                            examples["real"].append((county, contest, a, cc[a], sc[a]))
                    cc.pop(a); sc.pop(a)
            # 4) fuzzy name match with equal votes -> spelling variants
            left_c = sorted(cc); left_s = sorted(sc)
            claimed = {}
            for a in left_c:
                for b in left_s:
                    if b in claimed: continue
                    if name_similar(a, b) and cc[a] == sc[b]:
                        claimed[b] = a
                        if a != b:
                            name_var[county][0] += 1
                            out_row(county, contest, f"{b} ~ {a}", cc[b] if False else cc[a], sc[b], "name_spelling_variant")
                            if len(examples["name"]) < 150:
                                examples["name"].append((county, contest, b, a, cc[a]))
                        break
            for a in left_c:
                cross.setdefault(county, {}).setdefault((contest[0], contest[1]), []).append((contest[2], a, cc[a], 1))
            for b in left_s:
                if b not in claimed:
                    cross.setdefault(county, {}).setdefault((contest[0], contest[1]), []).append((contest[2], b, sc[b], 2))

    # cross-contest pass: party-code variants (same candidate string, equal votes, different party)
    for county, offs in cross.items():
        for (office, dist), items in offs.items():
            c_items = [(p, c, v) for p, c, v, side in items if side == 1]
            s_items = [(p, c, v) for p, c, v, side in items if side == 2]
            used_c, used_s = set(), set()
            for p1, c1, v1 in c_items:
                for p2, c2, v2 in s_items:
                    if c2 in used_s: continue
                    if c1 == c2 and v1 == v2 and p1 != p2:
                        used_c.add(c1); used_s.add(c2); party_var[county][0] += 1
                        out_row(county, (office, dist, f"{p1}/{p2}"), c1, v1, v2, "party_code_variant")
                        break
            for p1, c1, v1 in c_items:
                if c1 not in used_c:
                    unmatched.append((county, (office, dist, ""), c1, v1, 0))
                    out_row(county, (office, dist, p1), c1, v1, 0, "county_only")
            for p2, c2, v2 in s_items:
                if c2 not in used_s:
                    unmatched.append((county, (office, dist, ""), c2, 0, v2))
                    out_row(county, (office, dist, p2), c2, 0, v2, "precinct_only")

    n_real = sum(v[0] for v in real.values()); tot_real = sum(v[1] for v in real.values())
    n_name = sum(v[0] for v in name_var.values()); n_party = sum(v[0] for v in party_var.values())
    print(f"    result: {votes_equal_ok} exact rows match; {n_real} vote-value diffs (abs sum={tot_real}); {n_name} name-spelling variants; {n_party} party-code variants; {len(unmatched)} unmatched candidate rows")
    for county, (nn, dd) in sorted(real.items(), key=lambda kv: -kv[1][1]):
        if dd: print(f"      REAL-VOTE-DIFF county={county}: {nn} rows, absdiff={dd}")
    if n_name:
        xs = examples["name"][:CAP]
        print("      name-spelling variants (votes equal):", ", ".join(f"{c}:{b!r}~{a!r}" for c, _, b, a, _ in xs[:CAP]))
    if n_party:
        labels = sorted({e[2] for e in examples["party"]})
        print(f"      party-code variants ({n_party} rows): sample candidates: {labels[:CAP]}")
    pseudo_un = [u for u in unmatched if is_pseudo(u[2])]
    real_un = [u for u in unmatched if not is_pseudo(u[2])]
    if pseudo_un:
        s = sorted(set(u[2] for u in pseudo_un))
        print(f"      unmatched pseudo rows: {len(pseudo_un)}; labels: {s[:10]}")
    # top real vote diffs inline
    xr = sorted(examples["real"], key=lambda e: -abs(e[4]-e[3]))[:CAP]
    if xr:
        print("      biggest vote-value diffs:")
        for county, contest, cand, cv, sv in xr:
            print(f"        {county} {fmt_c(contest)} {cand!r}: county={cv} precinct={sv}")
    if real_un:
        real_un = sorted(real_un, key=lambda x: -max(x[3], x[4]))[:CAP]
        print("      unmatched real candidate rows (county, contest, cand, county_votes, precinct_votes):")
        for county, contest, cand, cv, sv in real_un:
            print(f"        {county} {fmt_c(contest)} {cand!r}: county={cv} precinct={sv}")

def main():
    for date, etype, cfile, psrcs in ELECTIONS:
        if isinstance(psrcs, str):
            psrcs = [psrcs]
        cpath = os.path.join(REPO, cfile)
        ccounties, cbad = parse(read_csv(cpath)) if os.path.exists(cpath) else ({}, {"MISSING": 1})
        print(f"\n{'='*100}\n### {date} {etype}  (county file: {cfile})")
        if cbad: print(f"  county-file parse issues: {dict(cbad)}")

        for psrc in psrcs:
            CTX["date"], CTX["etype"] = date, etype
            full = os.path.join(REPO, psrc)
            if os.path.isdir(full):
                files = [(fn, os.path.join(full, fn)) for fn in sorted(os.listdir(full))
                         if fn.endswith(".csv") and fn.startswith(date + "__")]
                combined = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
                nfiles = 0
                for fn, path in files:
                    sub, _ = parse(read_csv(path))
                    for county, contests in sub.items():
                        for contest, cands in contests.items():
                            for cand, v in cands.items():
                                combined[county][contest][cand] += v
                    nfiles += 1
                CTX["source"] = psrc + "/ (" + str(nfiles) + " county files)"
                print(f"\n  -- precinct source: {psrc}/ ({nfiles} county files)")
                compare(f"counties/ ({nfiles} files)", ccounties, combined, {})
            elif os.path.exists(full):
                sub, bad = parse(read_csv(full))
                CTX["source"] = psrc
                print(f"\n  -- precinct source: {psrc}")
                compare(os.path.basename(psrc), ccounties, sub, bad)
            else:
                print(f"\n  -- MISSING: {psrc}")
                continue

if __name__ == "__main__":
    main()
    import csv as _csv
    with open("audit_precinct_vs_county_row_diffs.csv", "w", newline="") as f:
        w = _csv.writer(f)
        w.writerow(["election_date","election_type","precinct_source","county","office","district",
                    "party","candidate","county_votes","precinct_votes","diff","category"])
        w.writerows(OUT)
    with open("audit_precinct_vs_county_missing_counties.csv", "w", newline="") as f:
        w = _csv.writer(f)
        w.writerow(["election_date","election_type","precinct_source","counties_missing"])
        w.writerows(MISSING_OUT)
    print(f"\nrow-diff rows written: {len(OUT)}; missing-county entries: {len(MISSING_OUT)}", file=sys.stderr)
