#!/usr/bin/env python3
"""Scala pliki oddziałów w data/kontrakty.json w formacie arkusza „Kontrakty”.

Wiersze tej samej umowy są już scalone po kodzie produktu; tu scalamy jeszcze umowy tego samego
świadczeniodawcy (ten sam program) – tak jak w raporcie. „Liczba wyróżników” = największa liczba linii planu
w jednej umowie. Do pliku trafia też krótki opis (meta) używany przez dashboard.
"""
import argparse, json, glob, os, datetime, collections

MONTHS = [str(i) for i in range(1, 13)]


def combine(rows):
    g = collections.OrderedDict()
    for r in rows:
        k = (r["Identyfikator świadczeniodawcy"], r["Program lekowy"], r["Rodzaj"])
        if k not in g:
            g[k] = dict(r)
            continue
        m = g[k]
        m["Liczba wyróżników"] = max(m["Liczba wyróżników"] or 0, r["Liczba wyróżników"] or 0)
        m["Sumaryczna liczba kontraktów"] = (m["Sumaryczna liczba kontraktów"] or 0) + (r["Sumaryczna liczba kontraktów"] or 0)
        m["Sumaryczna kwota kontraktu"] = round((m["Sumaryczna kwota kontraktu"] or 0) + (r["Sumaryczna kwota kontraktu"] or 0), 2)
        for i in MONTHS:
            m[i] = round(m[i] + r[i], 2)
        if m["Sumaryczna liczba kontraktów"]:
            m["Średnia cena produktu"] = round(m["Sumaryczna kwota kontraktu"] / m["Sumaryczna liczba kontraktów"], 2)
        m["date_updated"] = max(m["date_updated"], r["date_updated"])
    return list(g.values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--year", type=int, default=datetime.date.today().year)
    a = ap.parse_args()
    raw, modes = [], {}
    for f in sorted(glob.glob(os.path.join(a.in_dir, "*.json"))):
        d = json.load(open(f, encoding="utf-8"))
        raw.extend(d["rows"])
        modes[d["branch"]] = d["mode"]
    rows = combine(raw)
    rows.sort(key=lambda r: (r["Oddział wojewódzki"], r["Nazwa świadczeniodawcy"], r["Program lekowy"]))
    meta = {"generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "year": a.year, "branches": len(modes), "rows": len(rows),
            "source": "NFZ – API Umowy NFZ (api.nfz.gov.pl/app-umw-api)"}
    tmp = a.out + ".tmp"
    json.dump({"meta": meta, "rows": rows}, open(tmp, "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, a.out)
    print(f"{len(rows)} wierszy z {len(modes)} oddziałów", modes)


if __name__ == "__main__":
    main()
