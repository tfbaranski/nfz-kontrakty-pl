"""Minimalny klient API „Umowy NFZ” v1.2 (tylko biblioteka standardowa).

Serwer jest za zabezpieczeniem antybotowym, które od czasu do czasu zwraca stronę HTML
zamiast JSON-a, dlatego każde zapytanie jest ponawiane z rosnącą przerwą.
"""
import json, time, random, urllib.parse, urllib.request, urllib.error

BASE = "https://api.nfz.gov.pl/app-umw-api"
UA = "nfz-kontrakty-pl/1.0 (tygodniowa aktualizacja danych publicznych)"


class ApiError(Exception):
    pass


def get(path, retries=10, **params):
    params.update({"format": "json", "api-version": "1.2"})
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=45) as r:
                body = r.read().decode("utf-8", "replace")
            if body.startswith("{"):
                data = json.loads(body)
                if "errors" in data and "data" not in data:
                    raise ApiError(f"{path} {params}: {data['errors']}")
                return data
            last = "odpowiedź nie jest JSON-em (blokada antybotowa)"
        except ApiError:
            raise
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code in (400, 404):
                raise ApiError(f"{url}: {last}")
        except Exception as e:  # sieć, timeout, ucięty JSON
            last = repr(e)
        time.sleep(min(60, 1.5 * (attempt + 1)) + random.random())
    raise ApiError(f"{url}: {last}")


def pages(path, **params):
    """Iteruje po stronach wyniku (limit 25) i zwraca kolejne odpowiedzi."""
    page = 1
    while True:
        d = get(path, page=page, limit=25, **params)
        yield d
        if not d.get("links", {}).get("next"):
            return
        page += 1
