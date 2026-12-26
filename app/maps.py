"""Convert any Google Maps link to the direct write-review link:
   https://search.google.com/local/writereview?placeid=<PLACE_ID>

Redirects (goo.gl, maps.app.goo.gl, g.page) are followed manually and only Google hosts are allowed
at every hop, so the server cannot be used for SSRF. The Place ID is then extracted from the final URL:
  1) a literal ChIJ... id (placeid= / place_id: / !1s)
  2) a feature id (ftid / !1s0xAAA:0xBBB): the Place ID is the base64 protobuf of the same two numbers
  3) otherwise the page body, accepted only when it contains exactly one candidate
"""
import base64
import re
from urllib.parse import parse_qs, unquote, urljoin, urlparse

import httpx

WRITE_REVIEW = "https://search.google.com/local/writereview?placeid="
# google.com, google.com.eg, google.co.uk, google.de ... but never google.com.evil.com
_GOOGLE_HOST = re.compile(r"(^|\.)(google\.(com?(\.[a-z]{2})?|[a-z]{2,3})|goo\.gl|g\.page|g\.co)$")
_PLACE_ID = re.compile(r"ChIJ[\w-]{23}(?![\w-])")
_FTID = re.compile(r"0x([0-9a-f]{1,16}):0x([0-9a-f]{1,16})", re.I)
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
       "Chrome/124.0 Safari/537.36")
MAX_HOPS = 6
MAX_BODY = 1_500_000


def is_google_url(url: str) -> bool:
    u = urlparse(url)
    return u.scheme in ("http", "https") and bool(u.hostname) and bool(_GOOGLE_HOST.search(u.hostname.lower()))


def normalize_maps(raw: str) -> str:
    """Initial check: a Google link or a Place ID. Any other domain is rejected (prevents open redirect)."""
    raw = (raw or "").strip()
    if _PLACE_ID.fullmatch(raw):
        return WRITE_REVIEW + raw
    if not is_google_url(raw):
        raise ValueError("الرابط لازم يكون رابط جوجل ماب (google.com أو maps.app.goo.gl أو g.page) أو Place ID.")
    return raw if raw.startswith("https://") else "https" + raw[4:]


def ftid_to_place_id(hex_a: str, hex_b: str) -> str:
    """0xAAAA:0xBBBB  ->  ChIJ...  (protobuf: field1 = {fixed64 a, fixed64 b})"""
    raw = b"\x0a\x12\x09" + int(hex_a, 16).to_bytes(8, "little") + b"\x11" + int(hex_b, 16).to_bytes(8, "little")
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _valid_pid(pid: str) -> bool:
    """A valid Place ID has a sound protobuf header and non-zero parts (a bare cid yields a forged id)."""
    try:
        raw = base64.urlsafe_b64decode(pid + "=")
        return (len(raw) == 20 and raw[:3] == b"\x0a\x12\x09" and raw[11:12] == b"\x11"
                and int.from_bytes(raw[3:11], "little") != 0 and int.from_bytes(raw[12:20], "little") != 0)
    except Exception:
        return False


def _candidates(text: str):
    """All possible Place IDs in a text, in order, deduplicated."""
    text = unquote(unquote(text))
    out = []
    for m in _PLACE_ID.finditer(text):
        out.append(m.group(0))
    for m in _FTID.finditer(text):
        try:
            out.append(ftid_to_place_id(m.group(1), m.group(2)))
        except Exception:
            pass
    return [p for p in dict.fromkeys(out) if _valid_pid(p)]


def _fetch(url: str, timeout: float = 6.0):
    """Follow redirects manually. Returns (final_url, page_text_or_empty)."""
    with httpx.Client(timeout=timeout, follow_redirects=False,
                      headers={"User-Agent": _UA, "Accept-Language": "en-US,en;q=0.8,ar;q=0.6",
  # # skips the cookie-consent wall (server is in the EU); sent to Google hosts only
                               "Cookie": "CONSENT=YES+cb; SOCS=CAESHAgBEhJnd3NfMjAyMzA4MTAtMF9SQzIaAmRlIAEaBgiAo_CmBg"}) as cli:
        for _ in range(MAX_HOPS):
            if not is_google_url(url):
                return url, ""
            with cli.stream("GET", url) as r:
                loc = r.headers.get("location")
                if 300 <= r.status_code < 400 and loc:
                    url = urljoin(url, loc)
                    continue
                body = b""
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BODY:
                        break
                return url, body.decode("utf-8", "ignore")
    return url, ""


def resolve(raw: str):
    """Return (final_url, converted). If no Place ID can be found, return the original URL and False."""
    url = normalize_maps(raw)
    if url.startswith(WRITE_REVIEW):
        return url, True
    found = _candidates(url)
    if not found:
        try:
            final, body = _fetch(url)
        except Exception:
            return url, False
        # consent links hide the target in continue=
        q = parse_qs(urlparse(final).query).get("continue", [""])[0]
        found = _candidates(final) or (_candidates(q) if q else [])
        if not found and body:
            cand = _candidates(body)
            found = cand if len(cand) == 1 else []
    if not found:
        return url, False
    return WRITE_REVIEW + found[0], True
