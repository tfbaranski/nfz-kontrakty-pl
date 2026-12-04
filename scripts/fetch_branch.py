#!/usr/bin/env python3
"""Pobiera kontrakty na programy lekowe jednego oddziału NFZ i zapisuje je w formacie arkusza „Kontrakty”.

Tryb pełny: wszystkie umowy oddziału zawierające produkty programów lekowych.
Tryb przyrostowy: tylko umowy zaktualizowane od poprzedniego pobrania (filtr updatedAt); reszta wierszy
jest przenoszona z poprzedniego pliku. Nie wykrywa umów usuniętych, dlatego raz w miesiącu robimy tryb pełny.
"""
import argparse, json, os, re, sys, datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
sys.path.insert(0, os.path.dirname(__file__))
import nfz_api as api

BRANCHES = {"01": "Dolnośląskie", "02": "Kujawsko-Pomorskie", "03": "Lubelskie", "04": "Lubuskie", "05": "Łódzkie",
            "06": "Małopolskie", "07": "Mazowieckie", "08": "Opolskie", "09": "Podkarpackie", "10": "Podlaskie",
            "11": "Pomorskie", "12": "Śląskie", "13": "Świętokrzyskie", "14": "Warmińsko-Mazurskie",
            "15": "Wielkopolskie", "16": "Zachodniopomorskie"}
HERE = os.path.dirname(os.path.abspath(__file__))
MAP_PATH = os.path.join(HERE, "..", "data", "mapa_produktow.json")


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def is_pl_product(code, name):
    n = name.upper()
    if code.startswith("03.0000."):
        return n.startswith("PROGRAM LEKOWY")
    if code.startswith("03.0001."):
        return n.startswith("LEKI W PROGRAMIE LEKOWYM") or n.startswith("SUBSTANCJE CZYNNE W PROGRAMIE LEKOWYM")
    return False


def rodzaj(code, name, mapa):
    if code in mapa:
        return mapa[code]["rodzaj"]
    if code.startswith("03.0000."):
        return "procedury"
    if " - TLI - " in name:
        return "substancje_TLI"
    if " - TLK - " in name:
        return "substancje_TLK"
    if name.upper().startswith("SUBSTANCJE CZYNNE"):
        return "substancje_import"
    return "substancje"


def zalacznik(code, mapa):
    if code in mapa:
        return mapa[code]["zal"]
    return "B.%d." % (int(code.split(".")[2]) - 300)  # reguła sprawdzona na 317 kodach z raportu


def load_products(year):
    prods = {}
    for d in api.pages("/contract-products", year=year):
        for e in (d.get("data") or {}).get("entries", []):
            a = e["attributes"]
            if is_pl_product(a["code"], a["name"]):
                prods[a["code"]] = a["name"]
    return prods


def discover(branch, year, codes, since, workers):
    """Zwraca {id umowy: atrybuty} dla umów oddziału zawierających dowolny produkt programów lekowych."""
    found = {}

    def one(code):
        out = []
        extra = {"updatedAt": since} if since else {}
        for d in api.pages("/agreements", year=year, branch=branch, productCode=code, **extra):
            for a in (d.get("data") or {}).get("agreements", []):
                out.append((a["id"], a["attributes"]))
        return out

    with ThreadPoolExecutor(workers) as ex:
        for f in as_completed([ex.submit(one, c) for c in codes]):
            for i, a in f.result():
                found[i] = a
    return found


def provider_info(branch, year, code):
    d = api.get("/providers", year=year, branch=branch, code=code, limit=1)
    e = (d.get("data") or {}).get("entries", [])
    return e[0]["attributes"] if e else {}


def fmt_zip(z):
    z = (z or "").strip()
    return z[:2] + "-" + z[2:] if re.fullmatch(r"\d{5}", z) else z


def build_agreement(branch, year, aid, att, codes, mapa, addr_cache):
    pcode = att["provider-code"]
    if pcode not in addr_cache:
        addr_cache[pcode] = provider_info(branch, year, pcode)
    pi = addr_cache[pcode]
    plans = []
    for d in api.pages(f"/agreements/{aid}"):
        for p in (d.get("data") or {}).get("plans", []):
            if p["attributes"]["product-code"] in codes:
                plans.append(p)
    rows = []
    for p in plans:
        a = p["attributes"]
        months = [0.0] * 12
        page_i = 1
        while True:
            d = api.get(f"/plans/{p['id']}", page=page_i, limit=25)
            for m in (d.get("data") or {}).get("months", []):
                ma = m["attributes"]
                if 1 <= int(ma["month"]) <= 12:
                    months[int(ma["month"]) - 1] = ma["price"] or 0.0
            if not d.get("links", {}).get("next"):
                break
            page_i += 1
        code = a["product-code"]
        row = {
            "Oddział wojewódzki": BRANCHES[branch],
            "Identyfikator świadczeniodawcy": pcode,
            "Nazwa świadczeniodawcy": pi.get("name") or att["provider-name"],
            "Miasto": pi.get("place") or att.get("provider-place", ""),
            "Ulica": pi.get("street", ""),
            "Kod pocztowy": fmt_zip(pi.get("post-code")),
            "Numer załącznika": zalacznik(code, mapa),
            "Program lekowy": a["product-name"],
            "Rodzaj": rodzaj(code, a["product-name"], mapa),
            "Sumaryczna liczba kontraktów": a["unit-count"],
            "Liczba wyróżników": None,
            "Średnia cena produktu": a["avg-price"],
            "Sumaryczna kwota kontraktu": a["price"],
        }
        for i, v in enumerate(months, 1):
            row[str(i)] = v
        row["product_code"] = code
        row["date_updated"] = att["updated-at"]
        row["agreement_id"] = aid
        rows.append(row)
    # kilka linii planu o tym samym kodzie produktu w jednej umowie (różne wyróżniki) → jeden wiersz, sumy
    merged = {}
    for r in rows:
        k = r["product_code"]
        if k not in merged:
            r["Liczba wyróżników"] = 1
            merged[k] = r
            continue
        m = merged[k]
        m["Liczba wyróżników"] += 1
        m["Sumaryczna liczba kontraktów"] = (m["Sumaryczna liczba kontraktów"] or 0) + (r["Sumaryczna liczba kontraktów"] or 0)
        m["Sumaryczna kwota kontraktu"] = round((m["Sumaryczna kwota kontraktu"] or 0) + (r["Sumaryczna kwota kontraktu"] or 0), 2)
        for i in range(1, 13):
            m[str(i)] = round(m[str(i)] + r[str(i)], 2)
        m["Średnia cena produktu"] = (round(m["Sumaryczna kwota kontraktu"] / m["Sumaryczna liczba kontraktów"], 2)
                                      if m["Sumaryczna liczba kontraktów"] else m["Średnia cena produktu"])
    return list(merged.values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--branch", required=True)
    ap.add_argument("--year", type=int, default=datetime.date.today().year)
    ap.add_argument("--prev", default=None, help="plik oddziału z poprzedniego pobrania (data/oddzialy/NN.json)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--max-codes", type=int, default=0, help="tylko do testów")
    a = ap.parse_args()
    branch = a.branch
    mapa = json.load(open(MAP_PATH, encoding="utf-8"))

    prev_rows, prev_meta = [], {}
    if a.prev and os.path.exists(a.prev):
        pj = json.load(open(a.prev, encoding="utf-8"))
        prev_meta = {"generated": pj.get("generated")}
        prev_rows = pj["rows"]
    incremental = (not a.full) and prev_rows and all(r.get("agreement_id") for r in prev_rows) and prev_meta.get("generated")
    since = None
    if incremental:
        since = (datetime.date.fromisoformat(prev_meta["generated"][:10]) - datetime.timedelta(days=3)).isoformat()
    log(f"[{branch}] tryb: {'przyrostowy od ' + since if since else 'pełny'}")

    prods = load_products(a.year)
    codes = sorted(prods)
    if a.max_codes:
        codes = codes[:a.max_codes]
    log(f"[{branch}] produkty programów lekowych: {len(codes)}")
    found = discover(branch, a.year, codes, since, a.workers)
    log(f"[{branch}] umowy do pobrania: {len(found)}")

    addr_cache = {}
    for r in prev_rows:
        addr_cache.setdefault(r["Identyfikator świadczeniodawcy"], {
            "name": r["Nazwa świadczeniodawcy"], "place": r["Miasto"], "street": r["Ulica"],
            "post-code": r["Kod pocztowy"].replace("-", "")})
    new_rows = []
    with ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(build_agreement, branch, a.year, i, att, set(prods), mapa, addr_cache): i for i, att in found.items()}
        for n, f in enumerate(as_completed(futs), 1):
            new_rows.extend(f.result())
            if n % 20 == 0:
                log(f"[{branch}] {n}/{len(found)} umów")
    kept = [r for r in prev_rows if incremental and r.get("agreement_id") not in found]
    rows = kept + new_rows
    json.dump({"branch": branch, "year": a.year, "generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "mode": "incremental" if incremental else "full", "agreements": len(found), "rows": rows}, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    log(f"[{branch}] zapisano {len(rows)} wierszy ({len(new_rows)} nowych/odświeżonych)")


if __name__ == "__main__":
    main()
