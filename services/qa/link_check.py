"""Do the source links of a research really open? — fact URLs a model made up (series S07, job 0023:
`nature.com/causality-3` → 404) must not reach a video.

  check(urls)                 → {url: {"state": ok | dead | unknown, "code": int | None, "note": str}}
  research_issues(research)   → (issues, warnings): a dead link blocks (rewrite the research with a real source),
                                an unknown one is only a warning
  save(job, research) / load(job) → qa/research_links.json of a job (read by services/orchestrator/fixes.py, no network there)

dead    = the page is not there: HTTP 404 / 410, or the host does not exist (DNS "no such name" — a temporary DNS
          failure is unknown). Never a guess. Also a link to this machine / the LAN (127.x, 10.x, 192.168.x,
          169.254.x, ::1…, also after a redirect): not a public source, and never fetched — the URL comes from a model.
unknown = could not tell: 401 / 403 / 429 (many sites refuse scripts — nih.gov answers 403), 5xx, timeout, TLS…
          The studio never pretends to be a browser to get past that; a person checks those links (checklist).
ok      = 2xx / 3xx after redirects.

Results are cached in <data_dir>/_cache/link_check.json (cache_days, config/studio.yaml link_check) so the QA of the
same research does not ask every site again. config link_check.enabled: false → nothing is checked (offline machine).
"""

from __future__ import annotations

import datetime as dt
import ipaddress
import json
import socket
import ssl
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Callable
from urllib.parse import urlsplit

import yaml

from libs.platform import PROJECT_ROOT
from libs.platform.platform import data_dir

USER_AGENT = "AIFilmStudio-linkcheck/1.0 (source check of a research brief)"
DEAD_CODES = {404, 410}
CACHE = "_cache/link_check.json"
REPORT = "qa/research_links.json"
DEFAULTS = {"enabled": True, "timeout_s": 8, "cache_days": 3, "workers": 8}

Fetch = Callable[[str, str, float], int]     # (url, method, timeout) → HTTP status; raises OSError / URLError
PROBE_HOST = "pubmed.ncbi.nlm.nih.gov"       # resolves on any machine that is online


def _online() -> bool:
    """A failed DNS lookup means "no such host" only when the machine can resolve names at all."""
    try:
        socket.getaddrinfo(PROBE_HOST, 443)
        return True
    except OSError:
        return False


def settings() -> dict:
    try:
        cfg = yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        cfg = {}
    return {**DEFAULTS, **(cfg.get("link_check") or {})}


class InternalAddress(ValueError):
    """The link points at this machine / the LAN: not fetched (the URL comes from a model — SSRF)."""


def _internal_ip(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(a, ipaddress.IPv6Address) and a.ipv4_mapped:
        a = a.ipv4_mapped
    return a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_multicast or a.is_unspecified


def literal_internal(url: str) -> bool:
    """Without DNS: an IP literal of this machine / the LAN, or localhost."""
    host = (urlsplit(url).hostname or "").lower().strip("[]")
    return host in ("localhost", "") or host.endswith(".localhost") or _internal_ip(host)


def _guard(url: str) -> None:
    """Every address the host resolves to must be public (checked again on each redirect)."""
    if literal_internal(url):
        raise InternalAddress(url)
    parts = urlsplit(url)
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80),
                                   type=socket.SOCK_STREAM)
    except socket.gaierror:
        return                                                 # urlopen reports it (and _dns_failed tells which)
    if any(_internal_ip(i[4][0]) for i in infos):
        raise InternalAddress(url)


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith(("http://", "https://")):
            raise InternalAddress(newurl)
        _guard(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_CheckedRedirect)


def _fetch(url: str, method: str, timeout: float) -> int:
    _guard(url)
    req = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    try:
        with _OPENER.open(req, timeout=timeout) as r:                 # follows redirects, each one checked
            return int(r.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)


# "no such name" only: EAI_AGAIN / EAI_FAIL (temporary, the DNS server failed) say nothing about the link
NO_SUCH_HOST = {c for c in (getattr(socket, "EAI_NONAME", None), getattr(socket, "EAI_NODATA", None)) if c is not None}


def _dns_failed(exc: BaseException) -> bool:
    reason = getattr(exc, "reason", exc)
    return isinstance(reason, socket.gaierror) and reason.errno in NO_SUCH_HOST


def check_one(url: str, fetch: Fetch | None = None, timeout: float = 8) -> dict:
    fetch = fetch or _fetch
    if not url.lower().startswith(("http://", "https://")):
        return {"state": "dead", "code": None, "note": "không phải link http(s)"}
    internal = {"state": "dead", "code": None, "note": "link tới máy này / mạng nội bộ, không phải nguồn công khai"}
    if literal_internal(url):
        return internal
    try:
        code = fetch(url, "HEAD", timeout)
        if code in (403, 405, 501) or code >= 500:           # some sites refuse HEAD only: ask once with GET
            code = fetch(url, "GET", timeout)
    except InternalAddress:
        return internal
    except (urllib.error.URLError, OSError, ssl.SSLError, ValueError) as exc:
        if isinstance(getattr(exc, "reason", None), InternalAddress):
            return internal
        if _dns_failed(exc):
            return {"state": "dead", "code": None, "note": "tên miền không tồn tại", "dns": True}
        return {"state": "unknown", "code": None, "note": f"không mở được ({type(getattr(exc, 'reason', exc)).__name__})"}
    if code in DEAD_CODES:
        return {"state": "dead", "code": code, "note": f"trang không tồn tại ({code})"}
    if 200 <= code < 400:
        return {"state": "ok", "code": code, "note": ""}
    return {"state": "unknown", "code": code, "note": f"trang trả {code} (có thể chặn truy cập tự động)"}


def _cache_file():
    return data_dir() / CACHE


def _read_cache(days: float) -> dict:
    try:
        raw = json.loads(_cache_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    limit = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    out = {}
    for url, r in raw.items():
        try:
            if dt.datetime.fromisoformat(r["at"]) >= limit:
                out[url] = r
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _write_cache(cache: dict) -> None:
    f = _cache_file()
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        tmp.replace(f)
    except OSError:
        pass                                                   # a cache that cannot be written only costs time


def check(urls: list[str], fetch: Fetch | None = None, budget_s: float | None = None) -> dict[str, dict]:
    """Each distinct URL once (parallel). unknown results are not cached: next time may tell.
    budget_s: a person waits (a web request): links not answered by then are unknown ("chưa kiểm kịp")."""
    cfg = settings()
    urls = list(dict.fromkeys(u.strip() for u in urls if u and u.strip()))
    if not urls or not cfg["enabled"]:
        return {}
    cache = _read_cache(float(cfg["cache_days"]))
    todo = [u for u in urls if u not in cache]
    if todo:
        pool = ThreadPoolExecutor(max_workers=max(1, int(cfg["workers"])))
        futs = [pool.submit(check_one, u, fetch, float(cfg["timeout_s"])) for u in todo]
        wait(futs, timeout=budget_s)
        late = {"state": "unknown", "code": None, "note": "chưa kiểm kịp (hết thời gian chờ)"}
        got = [f.result() if f.done() and not f.exception() else dict(late) for f in futs]
        pool.shutdown(wait=False, cancel_futures=True)                 # the late ones finish on their own
        dns = [r.pop("dns", False) for r in got]
        if any(dns) and not _online():                         # offline machine: a failed lookup says nothing
            got = [{"state": "unknown", "code": None, "note": "máy không có mạng"} if d else r for r, d in zip(got, dns)]
        now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        for u, r in zip(todo, got):
            cache[u] = {**r, "at": now}
        _write_cache({u: r for u, r in cache.items() if r["state"] != "unknown"})
    return {u: {k: cache[u][k] for k in ("state", "code", "note")} for u in urls}


def _fact_urls(fact: dict) -> list[str]:
    src = fact.get("source") or {}
    return [u for u in [src.get("url"), *(src.get("extra_urls") or [])] if u]


def results_of(research: dict | None, fetch: Fetch | None = None, budget_s: float | None = None) -> list[dict]:
    """[{fact, url, state, code, note}] for every source link of the facts."""
    facts = [f for f in ((research or {}).get("facts") or []) if isinstance(f, dict)]
    found = check([u for f in facts for u in _fact_urls(f)], fetch, budget_s)
    return [{"fact": f.get("id"), "url": u, **found[u]} for f in facts for u in _fact_urls(f) if u in found]


def generic(url: str) -> str | None:
    """'home' = the site's front page (https://www.jneurosci.org/), 'section' = one path part (…/pmc/, …/jmammal) —
    neither says WHERE the fact is: a source must be the page of the article / entry itself. None = a real page."""
    from urllib.parse import urlparse
    u = urlparse(url)
    parts = [x for x in u.path.split("/") if x]
    if not parts and not u.query:
        return "home"
    if len(parts) == 1 and not u.query and not any(c.isdigit() for c in parts[0]) and "." not in parts[0]:
        return "section"
    return None


def issues_from(results: list[dict]) -> tuple[list[str], list[str]]:
    issues = [f"research: fact {r['fact']} có link nguồn không mở được — {r['note']}: {r['url']} → tìm lại nguồn gốc có thật "
              "(URL lấy từ kết quả tìm kiếm / trang đã mở), không tự dựng URL; không tìm được nguồn thì bỏ fact đó"
              for r in results if r["state"] == "dead"]
    issues += [f"research: fact {r['fact']} chỉ dẫn trang chủ {r['url']} — ghi link của đúng bài / mục chứa fact đó, "
               "không tìm được thì bỏ fact" for r in results if r["state"] != "dead" and generic(r["url"]) == "home"]
    warns = [f"fact {r['fact']}: chưa xác nhận được link ({r['note']}): {r['url']} — người kiểm tay trước khi đăng"
             for r in results if r["state"] == "unknown"]
    warns += [f"fact {r['fact']}: link {r['url']} là trang mục chung, không phải bài cụ thể — kiểm lại nguồn"
              for r in results if r["state"] != "dead" and generic(r["url"]) == "section"]
    return issues, warns


def research_issues(research: dict | None, fetch: Fetch | None = None,
                    budget_s: float | None = None) -> tuple[list[str], list[str]]:
    return issues_from(results_of(research, fetch, budget_s))


def save(job: str, research: dict | None, fetch: Fetch | None = None) -> list[dict]:
    """Check a job's research and keep the result in qa/research_links.json → the results."""
    results = results_of(research, fetch)
    f = data_dir() / job / REPORT
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                             "results": results}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return results


def load(job: str) -> list[dict]:
    try:
        return json.loads((data_dir() / job / REPORT).read_text(encoding="utf-8")).get("results") or []
    except (OSError, ValueError, AttributeError):
        return []


def dead(job: str) -> list[dict]:
    return [r for r in load(job) if r.get("state") == "dead"]


def main(argv: list[str] | None = None) -> int:
    """uv run python -m services.qa.link_check <job> — check the links of projects/<job>/research_brief.json."""
    import argparse
    ap = argparse.ArgumentParser(description="Kiểm link nguồn của research_brief.json")
    ap.add_argument("job")
    a = ap.parse_args(argv)
    f = data_dir() / a.job / "research_brief.json"
    if not f.is_file():
        print(f"✘ Không có {f}")
        return 1
    results = save(a.job, json.loads(f.read_text(encoding="utf-8")))
    if not results:
        print("○ Không có link nào để kiểm (hoặc link_check.enabled: false)")
        return 0
    mark = {"ok": "✔", "dead": "✘", "unknown": "?"}
    for r in results:
        print(f"  {mark[r['state']]} {r['fact']}: {r['url']}" + (f" — {r['note']}" if r["note"] else ""))
    bad = [r for r in results if r["state"] == "dead"]
    print(f"{'✘' if bad else '✔'} {len(bad)} link chết / {len(results)} link")
    return 2 if bad else 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("link_check", main))
