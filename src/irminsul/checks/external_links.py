"""ExternalLinksCheck — http/https reachability for external links.

Disabled by default (see `[checks.external_links] enabled = false` in the
scaffolded config). When enabled:

- Walks every doc body and collects http/https hrefs.
- Loads a JSON cache from `cache_path` (default `.irminsul-cache/external-links.json`),
  resolved against the graph's `state_root` so a `--delta` run's two passes share
  one cache in the real repository rather than one per scratch checkout.
- For each URL not cached or whose cache entry is older than `ttl_hours`,
  issues a HEAD request via `httpx.AsyncClient`. Falls back to a Range:0-0 GET
  when HEAD returns 405/403. Bounded concurrency via a semaphore (=10).
- Stores results back to the cache; failure entries get a shorter (1 hour) TTL
  so transient errors don't poison the cache.
- A result read from the cache is an observation from its `checked_at` time, not a
  check of the link now, and the run says so: an unreachable finding built from a
  cached entry carries its observation time, and `cache_reads` gives the run's
  summary how many results came from the cache and the oldest observation. That
  count is no finding, since nothing answers it, and it is read from the cache
  after the run: a stored result older than the run's start was not requested by it.

`asyncio.run` is called once inside the check so the Typer CLI stays sync. `httpx` is
imported only where a request is made, so starting the CLI never loads it, and every
request carries `User-Agent: irminsul`, which names the tool without a version that could
go stale.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from irminsul.checks.base import Answer, CheckFlag, Finding, FindingClass, Severity
from irminsul.docgraph import DocGraph
from irminsul.docgraph_index import is_external

if TYPE_CHECKING:
    import httpx

_CACHE_VERSION = 1
_CONCURRENCY = 10
_FAILURE_TTL_HOURS = 1


def _now_utc() -> _dt.datetime:
    return _dt.datetime.now(_dt.UTC)


def _load_cache(cache_path: Path) -> dict[str, dict[str, Any]]:
    if not cache_path.is_file():
        return {}
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    if data.get("version") != _CACHE_VERSION:
        return {}
    entries = data.get("entries", {})
    if not isinstance(entries, dict):
        return {}
    return entries


def _ignore_own_folder(folder: Path, cache_name: str) -> None:
    """Give a folder that holds nothing but the cache a `.gitignore` that ignores it whole,
    itself included, so the cache never joins a change whatever the repository ignores."""
    marker = folder / ".gitignore"
    if marker.exists() or any(entry.name != cache_name for entry in folder.iterdir()):
        return
    marker.write_text("# Created by irminsul automatically.\n*\n", encoding="utf-8", newline="\n")


def _save_cache(cache_path: Path, entries: dict[str, dict[str, Any]]) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    _ignore_own_folder(cache_path.parent, cache_path.name)
    payload = {"version": _CACHE_VERSION, "entries": entries}
    cache_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8", newline="\n"
    )


def _observed_at(entry: dict[str, Any]) -> _dt.datetime | None:
    checked_at = entry.get("checked_at")
    if not isinstance(checked_at, str):
        return None
    try:
        when = _dt.datetime.fromisoformat(checked_at.replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo is not None else None


def _is_stale(entry: dict[str, Any], ttl_hours: int) -> bool:
    when = _observed_at(entry)
    if when is None:
        return True
    age = _now_utc() - when
    # An observation dated after now cannot age past the TTL, so its lifetime has no bound.
    if age < _dt.timedelta(0):
        return True
    effective_ttl = ttl_hours if entry.get("ok") else _FAILURE_TTL_HOURS
    return age > _dt.timedelta(hours=effective_ttl)


async def _check_url(client: httpx.AsyncClient, url: str) -> dict[str, Any]:
    import httpx

    try:
        resp = await client.head(url)
        if resp.status_code in (403, 405):
            resp = await client.get(url, headers={"Range": "bytes=0-0"})
        ok = 200 <= resp.status_code < 400
        return {
            "checked_at": _now_utc().isoformat(),
            "status_code": resp.status_code,
            "ok": ok,
            "error": None,
        }
    except httpx.HTTPError as exc:
        return {
            "checked_at": _now_utc().isoformat(),
            "status_code": None,
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
        }


async def _check_urls(
    urls: list[str],
    timeout: float,
) -> dict[str, dict[str, Any]]:
    import httpx

    sem = asyncio.Semaphore(_CONCURRENCY)
    results: dict[str, dict[str, Any]] = {}

    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=True,
        headers={"User-Agent": "irminsul"},
    ) as client:

        async def _bounded(url: str) -> None:
            async with sem:
                results[url] = await _check_url(client, url)

        await asyncio.gather(*(_bounded(u) for u in urls))

    return results


CODE_UNREACHABLE = "external-links/unreachable"


@dataclass(frozen=True)
class CacheReads:
    """The link results a run answers from the cache, not by a request, and when the
    oldest of them was observed."""

    count: int
    oldest: _dt.datetime

    @property
    def note(self) -> str:
        return (
            f"{self.count} external link result(s) came from the cache, not a request in "
            f"this run; the oldest was observed {self.oldest.isoformat()}"
        )

    def as_json(self) -> dict[str, object]:
        return {"count": self.count, "oldest_observed_at": self.oldest.isoformat()}


def _cache_file(graph: DocGraph, cache_path: str) -> Path:
    # Resolved against `state_root`, not `repo_root`: under `--delta` the
    # base pass walks a scratch worktree that is deleted on teardown, so a
    # cache anchored there would miss every entry and then be thrown away.
    assert graph.repo_root is not None
    return (graph.state_root or graph.repo_root) / cache_path


def _linked(graph: DocGraph) -> dict[str, list[tuple[str, Path, int]]]:
    """Each http or https URL the docs link, with the doc and line of each doc's first
    link to it: a URL is requested once and reported per doc, where an ignore comment
    on that line answers it."""
    out: dict[str, list[tuple[str, Path, int]]] = {}
    for node in graph.nodes.values():
        reported: set[str] = set()
        for link in node.links:
            href = link.href
            if not is_external(href) or href in reported:
                continue
            if not href.lower().startswith(("http://", "https://")):
                continue
            reported.add(href)
            out.setdefault(href, []).append((node.id, node.path, node.file_line(link.line)))
    return out


def cache_reads(graph: DocGraph, started: _dt.datetime) -> CacheReads | None:
    """What a run of `external-links` over `graph` that began at `started` answered from
    its cache: every linked URL whose stored result was observed before then, since the
    run stores each result it requests under the time of the request. None where the
    check is off or no stored result is that old.
    """
    if graph.config is None or graph.repo_root is None:
        return None
    settings = graph.config.checks.external_links
    if not settings.enabled:
        return None
    cache = _load_cache(_cache_file(graph, settings.cache_path))
    observed = [
        when
        for url in _linked(graph)
        if (entry := cache.get(url)) is not None
        and (when := _observed_at(entry)) is not None
        and when < started
    ]
    return CacheReads(len(observed), min(observed)) if observed else None


class ExternalLinksCheck:
    name: ClassVar[str] = "external-links"
    default_severity: ClassVar[Severity] = Severity.warning
    flags: ClassVar[frozenset[CheckFlag]] = frozenset({CheckFlag.uses_network})
    explanations: ClassVar[dict[str, str]] = {
        CODE_UNREACHABLE: (
            "An external http/https link failed or returned a non-2xx/3xx status when "
            "checked. When the result came from the cache, the message and `data` say when "
            "it was observed. Fix the URL, or remove the link if the resource is gone."
        ),
    }
    classes: ClassVar[dict[str, FindingClass]] = {
        CODE_UNREACHABLE: FindingClass.time,
    }
    answers: ClassVar[dict[str, Answer]] = {
        CODE_UNREACHABLE: Answer.line(
            "a link that is right but refuses automated requests keeps a reasoned ignore comment "
            "on its line"
        ),
    }

    def run(self, graph: DocGraph) -> list[Finding]:
        if graph.config is None or graph.repo_root is None:
            return []

        settings = graph.config.checks.external_links
        if not settings.enabled:
            return []

        cache_path = _cache_file(graph, settings.cache_path)
        cache = _load_cache(cache_path)
        url_to_locations = _linked(graph)

        urls_needing_check = [
            url
            for url, _ in url_to_locations.items()
            if url not in cache or _is_stale(cache[url], settings.ttl_hours)
        ]

        fresh: dict[str, dict[str, Any]] = {}
        if urls_needing_check:
            fresh = asyncio.run(_check_urls(urls_needing_check, settings.timeout_seconds))
            cache.update(fresh)
            _save_cache(cache_path, cache)

        out: list[Finding] = []
        for url, locations in url_to_locations.items():
            entry = cache.get(url)
            if entry is None or entry.get("ok"):
                continue
            from_cache = url not in fresh
            observed_at = str(entry.get("checked_at"))
            data = {
                "url": url,
                "status_code": str(entry.get("status_code") or ""),
                "observed_at": observed_at,
                "source": "cache" if from_cache else "request",
            }
            for doc_id, doc_path, line in locations:
                if entry.get("error"):
                    msg = f"external link failed: {url} ({entry['error']})"
                else:
                    msg = f"external link returned {entry.get('status_code')}: {url}"
                if from_cache:
                    msg += f" (cached result observed {observed_at})"
                out.append(
                    Finding(
                        check=self.name,
                        code=CODE_UNREACHABLE,
                        severity=Severity.warning,
                        message=msg,
                        path=doc_path,
                        line=line,
                        doc_id=doc_id,
                        data=data,
                    )
                )

        return out
