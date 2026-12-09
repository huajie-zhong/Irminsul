"""Tests for ExternalLinksCheck.

Network is mocked via `respx` if available, falling back to monkey-patching the
async helpers. Pre-populates the cache so we don't hit the network.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from irminsul import mcp_server
from irminsul.checks import external_links as external_links_mod
from irminsul.checks.base import Finding, Severity
from irminsul.checks.external_links import ExternalLinksCheck, _save_cache
from irminsul.cli import app
from irminsul.config import load

from .conftest import git, run_check, seed_repo


def _seed_repo(tmp_path: Path, *, enabled: bool, body_link: str) -> Path:
    repo = tmp_path / "r"
    repo.mkdir()
    enabled_str = "true" if enabled else "false"
    (repo / "irminsul.toml").write_text(
        'project_name = "r"\n'
        '[paths]\ndocs_root = "docs"\nsource_roots = []\n'
        '[checks]\nenabled = ["external-links"]\n'
        f"[checks.external_links]\nenabled = {enabled_str}\n",
        encoding="utf-8",
    )
    docs = repo / "docs" / "components"
    docs.mkdir(parents=True)
    (docs / "linker.md").write_text(
        f"---\nid: linker\ntitle: Linker\nstatus: stable\n---\n\nSee [out]({body_link}).\n",
        encoding="utf-8",
    )
    return repo


def test_disabled_returns_no_findings(tmp_path: Path) -> None:
    repo = _seed_repo(tmp_path, enabled=False, body_link="https://example.com/")

    assert run_check(ExternalLinksCheck, repo) == []


def test_cached_failure_emits_finding(tmp_path: Path) -> None:
    repo = _seed_repo(tmp_path, enabled=True, body_link="https://example.com/missing")
    cache_path = repo / ".irminsul-cache" / "external-links.json"
    _save_cache(
        cache_path,
        {
            "https://example.com/missing": {
                "checked_at": datetime.now(UTC).isoformat(),
                "status_code": 404,
                "ok": False,
                "error": None,
            }
        },
    )

    findings = run_check(ExternalLinksCheck, repo)
    assert [f.code for f in findings] == ["external-links/unreachable"]
    assert findings[0].severity == Severity.warning
    assert "404" in findings[0].message
    assert findings[0].doc_id == "linker"


def test_a_cache_folder_of_its_own_ignores_itself_and_a_shared_folder_does_not(
    tmp_path: Path,
) -> None:
    repo = _seed_repo(tmp_path, enabled=True, body_link="https://example.com/")
    seed_repo(repo, when="2026-01-01T12:00:00")
    entries = {"https://example.com/": {"checked_at": datetime.now(UTC).isoformat(), "ok": True}}

    _save_cache(repo / ".irminsul-cache" / "external-links.json", entries)

    marker = repo / ".irminsul-cache" / ".gitignore"
    assert marker.read_text(encoding="utf-8").splitlines()[-1] == "*"
    assert git(repo, "status", "--porcelain", "--untracked-files=all") == ""

    (repo / "shared").mkdir()
    (repo / "shared" / "notes.txt").write_text("keep\n", encoding="utf-8")
    _save_cache(repo / "shared" / "links.json", entries)

    assert not (repo / "shared" / ".gitignore").exists()


def test_cached_success_is_not_reported_unreachable(tmp_path: Path) -> None:
    repo = _seed_repo(tmp_path, enabled=True, body_link="https://example.com/ok")
    cache_path = repo / ".irminsul-cache" / "external-links.json"
    _save_cache(
        cache_path,
        {
            "https://example.com/ok": {
                "checked_at": datetime.now(UTC).isoformat(),
                "status_code": 200,
                "ok": True,
                "error": None,
            }
        },
    )

    assert run_check(ExternalLinksCheck, repo) == []


def test_delta_base_pass_reuses_the_working_tree_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: `--delta` runs the base pass against a scratch `git worktree`
    that is deleted on teardown. Resolving the cache against the walked root
    made the base pass miss every entry, re-fetch every URL over the network,
    and write its results somewhere about to be `rmtree`'d."""
    repo = _seed_repo(tmp_path, enabled=True, body_link="https://example.invalid/ok")
    seed_repo(repo, "seed")
    # `--delta` refuses a tree identical to its base, so give it a real edit to compare.
    # This used to pass only because the untracked cache file counted as a dirty tree.
    doc = repo / "docs" / "components" / "linker.md"
    doc.write_text(doc.read_text(encoding="utf-8") + "\nMore prose.\n", encoding="utf-8")

    fetched: list[list[str]] = []

    async def _fake_check_urls(urls: list[str], timeout: float) -> dict[str, dict[str, Any]]:
        fetched.append(sorted(urls))
        return {
            url: {
                "checked_at": datetime.now(UTC).isoformat(),
                "status_code": 200,
                "ok": True,
                "error": None,
            }
            for url in urls
        }

    monkeypatch.setattr(external_links_mod, "_check_urls", _fake_check_urls)

    result = CliRunner().invoke(app, ["check", "--path", str(repo), "--delta"])
    assert result.exit_code == 0, result.output

    # One fetch for the whole run: the working-tree pass populated the cache in
    # the real repo, and the base pass — walking the scratch checkout, which
    # has no cache of its own — read straight out of it.
    assert fetched == [["https://example.invalid/ok"]]

    cache_path = repo / ".irminsul-cache" / "external-links.json"
    assert cache_path.is_file()
    entries = json.loads(cache_path.read_text(encoding="utf-8"))["entries"]
    assert "https://example.invalid/ok" in entries


def test_cache_round_trip(tmp_path: Path) -> None:
    cache_path = tmp_path / "c.json"
    entries = {
        "https://x/": {
            "checked_at": "2026-05-08T12:00:00+00:00",
            "status_code": 200,
            "ok": True,
            "error": None,
        }
    }
    _save_cache(cache_path, entries)
    raw = json.loads(cache_path.read_text(encoding="utf-8"))
    assert raw["version"] == 1
    assert "https://x/" in raw["entries"]


def _entry(*, ok: bool, status: int | None, age: timedelta) -> dict[str, Any]:
    return {
        "checked_at": (datetime.now(UTC) - age).isoformat(),
        "status_code": status,
        "ok": ok,
        "error": None,
    }


def _requests(monkeypatch: pytest.MonkeyPatch, status: int) -> list[str]:
    """Answer every request with `status`, recording which URLs were requested."""
    requested: list[str] = []

    async def _fake_check_urls(urls: list[str], timeout: float) -> dict[str, dict[str, Any]]:
        requested.extend(urls)
        return {
            url: _entry(ok=200 <= status < 400, status=status, age=timedelta(0)) for url in urls
        }

    monkeypatch.setattr(external_links_mod, "_check_urls", _fake_check_urls)
    return requested


def _run(repo: Path) -> list[Finding]:
    return run_check(ExternalLinksCheck, repo)


def _seed_cache(repo: Path, url: str, entry: dict[str, Any]) -> None:
    _save_cache(repo / ".irminsul-cache" / "external-links.json", {url: entry})


def test_a_result_read_from_the_cache_is_counted_for_the_run_and_is_no_finding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A URL answered 200, was cached, and now answers 404. A run inside the TTL reuses the
    cached 200 without a request, so the run counts that result as an old observation
    rather than stay silent as if the link had just been verified."""
    url = "https://example.com/moved"
    repo = _seed_repo(tmp_path, enabled=True, body_link=url)
    observed = _entry(ok=True, status=200, age=timedelta(hours=5))
    _seed_cache(repo, url, observed)
    requested = _requests(monkeypatch, 404)

    report = json.loads(_check(repo, "--format", "json").stdout)

    assert requested == []
    assert report["findings"] == []
    assert report["summary"]["cached_links"] == {
        "count": 1,
        "oldest_observed_at": observed["checked_at"],
    }


_URLS = ("https://example.com/a", "https://example.com/b", "https://example.com/c")


def _three_links(tmp_path: Path, *, cached: int) -> tuple[Path, str]:
    """A repository whose doc links three URLs, the first `cached` of them answered by
    the cache, and the time of the oldest of those observations."""
    repo = _seed_repo(tmp_path, enabled=True, body_link=_URLS[0])
    doc = repo / "docs" / "components" / "linker.md"
    doc.write_text(
        doc.read_text(encoding="utf-8") + "".join(f"\nAnd [more]({url}).\n" for url in _URLS[1:]),
        encoding="utf-8",
    )
    ages = (timedelta(hours=1), timedelta(hours=5), timedelta(hours=3))
    entries = {
        url: _entry(ok=True, status=200, age=age)
        for url, age in list(zip(_URLS, ages, strict=True))[:cached]
    }
    _save_cache(repo / ".irminsul-cache" / "external-links.json", entries)
    oldest = min((entry["checked_at"] for entry in entries.values()), default="")
    return repo, oldest


def _check(repo: Path, *args: str) -> Any:
    return CliRunner().invoke(app, ["check", *args, "--path", str(repo)])


def _note(count: int, oldest: str) -> str:
    return (
        f"{count} external link result(s) came from the cache, not a request in this run; "
        f"the oldest was observed {oldest}"
    )


@pytest.mark.parametrize("fmt", ["plain", "github"])
def test_the_summary_says_how_many_results_came_from_the_cache_and_the_oldest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fmt: str
) -> None:
    repo, oldest = _three_links(tmp_path, cached=3)
    requested = _requests(monkeypatch, 200)

    result = _check(repo, "--format", fmt)

    assert requested == []
    assert result.exit_code == 0, result.output
    assert result.output.splitlines()[-2:] == [_note(3, oldest), "0 errors, 0 warnings"]


def test_the_json_summary_carries_the_cached_count_and_no_finding_does(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, oldest = _three_links(tmp_path, cached=3)
    requested = _requests(monkeypatch, 200)

    result = _check(repo, "--format", "json")
    report = json.loads(result.stdout)

    assert requested == []
    assert report["findings"] == []
    assert report["summary"] == {
        "errors": 0,
        "warnings": 0,
        "info": 0,
        "cached_links": {"count": 3, "oldest_observed_at": oldest},
    }


def test_only_the_results_the_run_did_not_request_are_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One of three links has no cached result, so it is requested, and the summary
    counts the other two."""
    repo, oldest = _three_links(tmp_path, cached=2)
    requested = _requests(monkeypatch, 200)

    result = _check(repo, "--format", "json")

    assert requested == [_URLS[2]]
    assert json.loads(result.stdout)["summary"]["cached_links"] == {
        "count": 2,
        "oldest_observed_at": oldest,
    }


def test_a_run_that_reads_nothing_from_the_cache_says_nothing_about_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first run requests all three links, and the second reads what it stored."""
    repo, _ = _three_links(tmp_path, cached=0)
    _requests(monkeypatch, 200)

    first = _check(repo, "--format", "json")
    second = _check(repo)

    assert json.loads(first.stdout)["summary"] == {"errors": 0, "warnings": 0, "info": 0}
    assert second.output.splitlines()[0].startswith("3 external link result(s) came from")


def test_an_expired_result_is_requested_again_and_is_not_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, _ = _three_links(tmp_path, cached=3)
    cache = repo / ".irminsul-cache" / "external-links.json"
    entries = json.loads(cache.read_text(encoding="utf-8"))["entries"]
    entries[_URLS[1]] = _entry(ok=True, status=200, age=timedelta(hours=200))
    _save_cache(cache, entries)
    requested = _requests(monkeypatch, 200)

    summary = json.loads(_check(repo, "--format", "json").stdout)["summary"]

    assert requested == [_URLS[1]]
    assert summary["cached_links"] == {
        "count": 2,
        "oldest_observed_at": entries[_URLS[2]]["checked_at"],
    }


@pytest.mark.parametrize(
    "left_out",
    [
        pytest.param(["--only", "frontmatter"], id="another-check-alone"),
        pytest.param([], id="the-check-turned-off"),
    ],
)
def test_a_run_that_does_not_read_the_links_counts_nothing(
    tmp_path: Path, left_out: list[str]
) -> None:
    """The count is of what this run read. A run of another check alone, or one with the
    check's requests turned off, read no link result, whatever the cache holds."""
    repo, _ = _three_links(tmp_path, cached=3)
    if not left_out:
        config = repo / "irminsul.toml"
        on = "[checks.external_links]\nenabled = true\n"
        assert config.read_text(encoding="utf-8").count(on) == 1
        config.write_text(
            config.read_text(encoding="utf-8").replace(on, on.replace("true", "false")),
            encoding="utf-8",
        )

    result = _check(repo, *left_out, "--format", "json")

    assert "cached_links" not in json.loads(result.stdout)["summary"]


def test_the_mcp_check_tool_carries_the_cached_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, oldest = _three_links(tmp_path, cached=3)
    requested = _requests(monkeypatch, 200)

    report = json.loads(mcp_server.check_json(repo, load(repo / "irminsul.toml")))

    assert requested == []
    assert report["summary"]["cached_links"] == {"count": 3, "oldest_observed_at": oldest}


def test_a_cached_failure_is_counted_and_still_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = "https://example.com/missing"
    repo = _seed_repo(tmp_path, enabled=True, body_link=url)
    failed = _entry(ok=False, status=404, age=timedelta(minutes=10))
    _seed_cache(repo, url, failed)
    requested = _requests(monkeypatch, 200)

    report = json.loads(_check(repo, "--format", "json").stdout)

    assert requested == []
    assert [f["code"] for f in report["findings"]] == ["external-links/unreachable"]
    assert report["summary"]["cached_links"] == {
        "count": 1,
        "oldest_observed_at": failed["checked_at"],
    }


def test_a_url_linked_from_two_docs_is_counted_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, _ = _three_links(tmp_path, cached=3)
    (repo / "docs" / "components" / "other.md").write_text(
        f"---\nid: other\ntitle: Other\nstatus: stable\n---\n\nSee [it]({_URLS[0]}) too.\n",
        encoding="utf-8",
    )
    requested = _requests(monkeypatch, 200)

    summary = json.loads(_check(repo, "--format", "json").stdout)["summary"]

    assert requested == []
    assert summary["cached_links"]["count"] == 3


@pytest.mark.parametrize(
    "how",
    [pytest.param("baseline", id="a-baseline-file"), pytest.param("delta", id="delta")],
)
def test_the_count_is_given_by_a_run_that_hides_or_compares_findings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    """A baseline and `--delta` each make the run's result anew, and the count goes with it."""
    repo, oldest = _three_links(tmp_path, cached=3)
    requested = _requests(monkeypatch, 200)
    if how == "baseline":
        (repo / ".irminsul-baseline.json").write_text(
            json.dumps({"version": 1, "findings": []}), encoding="utf-8"
        )
        result = _check(repo, "--format", "json")
    else:
        seed_repo(repo, when="2026-01-01T12:00:00")
        doc = repo / "docs" / "components" / "linker.md"
        doc.write_text(doc.read_text(encoding="utf-8") + "\nMore prose.\n", encoding="utf-8")
        result = _check(repo, "--delta", "--format", "json")

    assert requested == []
    assert json.loads(result.stdout)["summary"]["cached_links"] == {
        "count": 3,
        "oldest_observed_at": oldest,
    }


def test_a_run_given_a_diff_range_still_counts_what_came_from_the_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The count is a fact about the run and blames no change, so a run that leaves time
    findings out still gives it."""
    repo, oldest = _three_links(tmp_path, cached=3)
    seed_repo(repo, when="2026-01-01T12:00:00")
    requested = _requests(monkeypatch, 200)

    result = _check(repo, "--diff", "HEAD", "--format", "json")

    assert requested == []
    assert json.loads(result.stdout)["summary"]["cached_links"] == {
        "count": 3,
        "oldest_observed_at": oldest,
    }


def test_a_cached_failure_says_when_it_was_observed(tmp_path: Path) -> None:
    url = "https://example.com/missing"
    repo = _seed_repo(tmp_path, enabled=True, body_link=url)
    observed = _entry(ok=False, status=404, age=timedelta(minutes=10))
    _seed_cache(repo, url, observed)

    unreachable = [f for f in _run(repo) if f.code == "external-links/unreachable"]

    assert len(unreachable) == 1
    assert unreachable[0].data == {
        "url": url,
        "status_code": "404",
        "observed_at": observed["checked_at"],
        "source": "cache",
    }
    assert f"cached result observed {observed['checked_at']}" in unreachable[0].message


def test_an_expired_entry_is_requested_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = "https://example.com/gone"
    repo = _seed_repo(tmp_path, enabled=True, body_link=url)
    _seed_cache(repo, url, _entry(ok=True, status=200, age=timedelta(hours=169)))
    requested = _requests(monkeypatch, 404)

    findings = _run(repo)

    assert requested == [url]
    assert [f.code for f in findings] == ["external-links/unreachable"]
    assert findings[0].data is not None and findings[0].data["source"] == "request"
    assert "cached" not in findings[0].message
    entries = json.loads((repo / ".irminsul-cache" / "external-links.json").read_text())
    assert entries["entries"][url]["status_code"] == 404


def test_an_expired_failure_is_requested_again_after_an_hour(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = "https://example.com/flaky"
    repo = _seed_repo(tmp_path, enabled=True, body_link=url)
    _seed_cache(repo, url, _entry(ok=False, status=503, age=timedelta(hours=2)))
    requested = _requests(monkeypatch, 200)

    assert _run(repo) == []
    assert requested == [url]


def test_an_entry_dated_in_the_future_is_requested_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A future observation time would otherwise never age past the TTL."""
    url = "https://example.com/skewed"
    repo = _seed_repo(tmp_path, enabled=True, body_link=url)
    _seed_cache(repo, url, _entry(ok=True, status=200, age=timedelta(days=-30)))
    requested = _requests(monkeypatch, 200)

    assert _run(repo) == []
    assert requested == [url]


def test_an_entry_without_a_timezone_is_requested_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = "https://example.com/naive"
    repo = _seed_repo(tmp_path, enabled=True, body_link=url)
    _seed_cache(
        repo,
        url,
        {"checked_at": "2026-09-17T10:00:00", "status_code": 200, "ok": True, "error": None},
    )
    requested = _requests(monkeypatch, 200)

    assert _run(repo) == []
    assert requested == [url]


def test_importing_the_cli_does_not_load_httpx() -> None:
    """The HTTP client is only needed by a run that enables `external-links`, and it is
    most of the cost of starting the CLI, so it is imported where the request is made."""
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "-c", "import sys, irminsul.cli; sys.exit('httpx' in sys.modules)"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_requests_identify_irminsul(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    import httpx

    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["user-agent"])
        return httpx.Response(200)

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    results = asyncio.run(external_links_mod._check_urls(["https://example.com/"], 5.0))

    assert results["https://example.com/"]["ok"] is True
    assert seen == ["irminsul"]


_MOVED = "https://blocks-bots.example/page"


def _linker(repo: Path, body: str) -> None:
    (repo / "docs" / "components" / "linker.md").write_text(
        f"---\nid: linker\ntitle: Linker\nstatus: stable\n---\n\n{body}", encoding="utf-8"
    )


def _check_json(repo: Path) -> list[dict[str, Any]]:
    result = CliRunner().invoke(app, ["check", "--format", "json", "--path", str(repo)])
    findings: list[dict[str, Any]] = json.loads(result.output)["findings"]
    return findings


def test_an_unreachable_finding_points_at_the_first_line_naming_the_url(tmp_path: Path) -> None:
    repo = _seed_repo(tmp_path, enabled=True, body_link=_MOVED)
    _linker(
        repo,
        f"# Linker\n\nPlain prose.\nWrapped prose that\ncontinues [here]({_MOVED}) and ends.\n\n"
        f"Again [there]({_MOVED}).\n",
    )
    _seed_cache(repo, _MOVED, _entry(ok=False, status=403, age=timedelta(minutes=5)))

    unreachable = [f for f in _run(repo) if f.code == "external-links/unreachable"]

    assert [(f.path.as_posix(), f.line) for f in unreachable] == [("docs/components/linker.md", 11)]


@pytest.mark.parametrize(
    "body",
    [
        f'See [out]({_MOVED}). <!-- irminsul:ignore external-links reason="blocks bots" -->\n',
        f'<!-- irminsul:ignore external-links reason="blocks bots" -->\nSee [out]({_MOVED}).\n',
        f'<!-- irminsul:ignore external-links/unreachable reason="blocks bots" -->\n\n'
        f"See [out]({_MOVED}).\n",
    ],
    ids=["same-line", "line-before", "by-code"],
)
def test_an_ignore_comment_answers_an_unreachable_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str
) -> None:
    repo = _seed_repo(tmp_path, enabled=True, body_link=_MOVED)
    _linker(repo, body)
    _requests(monkeypatch, 403)

    assert [f["code"] for f in _check_json(repo)] == []


def test_an_ignore_comment_elsewhere_leaves_the_unreachable_link_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _seed_repo(tmp_path, enabled=True, body_link=_MOVED)
    _linker(
        repo,
        '<!-- irminsul:ignore external-links reason="wrong place" -->\n\nOther prose.\n\n'
        f"See [out]({_MOVED}).\n",
    )
    _requests(monkeypatch, 403)

    assert [f["code"] for f in _check_json(repo)] == ["external-links/unreachable"]
