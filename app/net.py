"""HTTP katmanı: sertifika doğrulamalı, tekrar denemeli, kaynak başına sağlık kaydı tutar."""
import gzip
import json
import ssl
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import certifi

CTX = ssl.create_default_context(cafile=certifi.where())
UA = "Mozilla/5.0 (compatible; FeedReader/1.0)"
MAX_BYTES = 12_000_000
HEALTH = {}  # kaynak -> {"ok": bool, "err": str, "ms": int}


def get(url, source=None, timeout=15, tries=2, ua=UA):
    err = ""
    start = time.time()
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "*/*", "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
                body = r.read(MAX_BYTES)
                if r.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
            if source:
                HEALTH[source] = {"ok": True, "err": "", "ms": int((time.time() - start) * 1000)}
            return body
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}"
            if e.code in (401, 403, 404):
                break
        except Exception as e:  # ağ hataları çeşitli; hepsi kaynak sağlığına yazılır
            err = type(e).__name__ + ": " + str(e)[:80]
        if attempt + 1 < tries:
            time.sleep(1.5 * (attempt + 1))
    if source:
        HEALTH[source] = {"ok": False, "err": err, "ms": int((time.time() - start) * 1000)}
    return None


def get_json(url, source=None, **kw):
    body = get(url, source, **kw)
    if body is None:
        return None
    try:
        return json.loads(body)
    except ValueError:
        if source:
            HEALTH[source] = {"ok": False, "err": "geçersiz JSON", "ms": 0}
        return None


def fail(source, why):
    HEALTH[source] = {"ok": False, "err": why, "ms": 0}


def pmap(fn, items, workers=12):
    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(fn, items))
