"""Schema for `irminsul.toml`.

The config file lives at the root of a consuming codebase. It declares where
docs and source live and which checks are active.
"""

from __future__ import annotations

import posixpath
import re
import tomllib
from collections.abc import Iterator
from functools import cache
from pathlib import Path, PurePosixPath
from typing import Literal, get_args, get_origin

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)

from irminsul.errors import UserError
from irminsul.languages import LANGUAGE_REGISTRY

CONFIG_FILENAME = "irminsul.toml"


def _default_checks() -> list[str]:
    from irminsul.checks import DEFAULT_CHECKS

    return list(DEFAULT_CHECKS)


def _contains(outer: str, inner: str) -> bool:
    """Whether `inner` names a path inside `outer`, comparing normalized spellings.

    `../code` contains `../code/src`; it does not contain `../codegen`, which a plain
    `startswith` would claim.
    """
    left, right = posixpath.normpath(outer), posixpath.normpath(inner)
    return right.startswith(f"{left}/")


class SourceSpec(BaseModel):
    """One git repository, other than this one, that `source_roots` reaches into.

    Declaring it is what lets the adoption record name a file from it. A record entry says
    which *source* it came from, not which root the walk happened to resolve it through, so
    editing `source_roots` cannot re-point an existing exception at another
    repository's history. The name is the binding; the path is where this checkout keeps it.

    A source is only required to adopt from a repository. A `siblings` layout that records
    no cross-repository debt needs none, and every other check reads those roots as before.
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    """How the adoption record refers to this repository. Stable across path changes, which
    is the point: the record survives somebody moving the checkout, and does not survive
    somebody pointing the name at a different repository."""
    path: str
    """Where this checkout keeps it, relative to the repository root — the repository's own
    root, not a directory inside it, so every configured root under it resolves to this one
    source. Changing it is a configuration change the diff gate reports."""
    ref: str
    """The history a pinned revision has to be part of, resolved in that repository.

    Fully qualified (`refs/heads/main`, `refs/tags/v1`) or remote-qualified
    (`origin/main`). A bare `main` is refused, because a local branch is whatever this
    checkout happens to have and can be moved without anybody seeing it; the boundary has
    to be a statement about the repository's shared history. Exactly one candidate is tried
    — the value itself when it starts with `refs/`, otherwise `refs/remotes/<value>` — so
    there is no precedence order to get wrong and no way for a local branch to stand in for
    the remote one.

    Naming a ref is not a claim that it is protected. Irminsul checks that the pin is in
    that ref's history and nothing else; whether the branch is protected, and whether anyone
    reviewed what reached it, are settings and reviews outside this tool.
    """

    @field_validator("name")
    @classmethod
    def _a_usable_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a source needs a non-empty `name`; the record refers to it by name")
        if value != value.strip() or "/" in value:
            raise ValueError(
                f"source name {value!r} must be a bare name with no slashes or surrounding "
                "space; it is an identifier the adoption record stores, not a path"
            )
        return value

    @field_validator("path")
    @classmethod
    def _a_relative_path(cls, value: str) -> str:
        """Relative, and portable, which a POSIX check alone does not establish.

        `\\server\\share` and `\\outside` are neither absolute to `posixpath` nor
        drive-qualified, yet `Path` on Windows reads them as UNC and rooted paths while POSIX
        reads the backslashes as ordinary characters in a filename. One committed
        configuration would then bind a source outside the repository on one platform and
        name a nonexistent directory on the other. Backslashes are refused outright rather
        than translated: the value is repository-relative and POSIX-spelled wherever it is
        read.
        """
        if "\\" in value:
            raise ValueError(
                f"source path {value!r} contains a backslash. Paths here are POSIX-spelled so "
                "one configuration reads the same on every platform; on Windows a leading "
                "backslash is a rooted or UNC path, which would leave the repository"
            )
        if not value.strip() or posixpath.isabs(value) or (len(value) > 1 and value[1] == ":"):
            raise ValueError(
                f"source path {value!r} must be relative to this repository, so the same "
                "configuration works on every machine that checks both repositories out"
            )
        return value.rstrip("/")

    @field_validator("ref")
    @classmethod
    def _an_unambiguous_ref(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a source needs a `ref` naming the history its pin must be part of")
        if not value.startswith("refs/") and "/" not in value:
            raise ValueError(
                f"source ref {value!r} is a bare branch name, which in a checkout means the "
                "local branch — movable by anyone, and not a statement about the source "
                f"repository's shared history. Name the remote too ('origin/{value}'), or "
                f"write the ref in full ('refs/heads/{value}')"
            )
        return value


class Paths(BaseModel):
    model_config = ConfigDict(extra="forbid")

    docs_root: str = "docs"
    source_roots: list[str] = Field(default_factory=lambda: ["src", "app", "lib"])
    """The inventory boundaries: the folders whose files count as source. One may sit outside
    this repository, such as the code repository of a `siblings` layout."""
    source_includes: list[str] = Field(default_factory=list)
    """A Git-wildmatch allow-list over the display paths `describes:` uses: repository-relative
    for this repository, root-relative under an external root. Empty includes every file
    otherwise eligible. It cannot bring back a file that the built-in cache and dot-path
    exclusions, `.gitignore` or `source_excludes` removed."""
    source_excludes: list[str] = Field(default_factory=list)
    """A veto list over the same display paths. It wins over `source_includes`."""
    honor_gitignore: bool = True
    """Apply the `.gitignore` files of the nearest enclosing repository, with nested negation
    and last-match semantics. Global excludes and `.git/info/exclude` are not read, so the
    inventory is the same on every machine. A rule that would hide a configured root itself
    is dropped, because naming a root is deliberate: generated code is gitignored build
    output and still a source root, since docs have to own it. Rules that select files inside
    the root still apply."""
    test_patterns: list[str] = Field(default_factory=list)
    """Gitignore-style patterns naming test implementation files, replacing the enabled
    languages' own conventions. Set it where no convention describes the project's
    layout; it decides which files `test-ownership` governs, and nothing else can."""
    test_roots: list[str] = Field(default_factory=list)
    """Directories holding tests that live outside `source_roots`, such as a top-level
    `tests/`. Declaring one closes the ownership rule over it — every test file under it
    must have an owner, not only those beside a test already owned — because naming the
    root is the act of agreeing to that. It widens no other check; a tree that should also
    be read by the rest belongs in `source_roots`, where a test file is still exempt from
    `describes:` ownership."""
    baseline: str = ".irminsul-baseline.json"
    adoption: str = ".irminsul-adoption.json"
    """The adoption record: every managed file that had no owner when an existing
    repository adopted Irminsul, by exact path. It excepts those files from the one
    finding that says they are unowned, and it closes both ownership rules over
    everything else — a file the record does not name and no document owns is new. It
    switches nothing on or off; `src/irminsul/adoption.py` says why."""
    extra_docs: list[str] = Field(default_factory=lambda: ["README.md", "AGENTS.md", "CLAUDE.md"])
    """Files outside the doc graph that carry guidance, relative to the repository root;
    a siblings layout may name the code repository's own files through `../`."""
    history_docs: list[str] = Field(default_factory=lambda: ["CHANGELOG.md"])
    """Files outside the doc graph that record past releases, such as a changelog, spelled as
    `extra_docs` spells one. They name removed commands and code on purpose, so they are read
    for their links alone. A doc named here stays a doc, and a guidance file read without a
    setting stays a guidance file."""
    sources: list[SourceSpec] = Field(default_factory=list)
    """Git repositories other than this one that `source_roots` or `test_roots` reach into,
    each named so the adoption record can bind an entry to it. Empty in a single-repository
    project, and empty is also fine in a `siblings` one that records no cross-repository
    debt — the declaration is what adopting from a repository requires, not what reading it
    requires."""

    @field_validator("sources")
    @classmethod
    def _one_source_per_tree(cls, value: list[SourceSpec]) -> list[SourceSpec]:
        """No two sources may name one repository, or nest one inside another.

        Checked on the spellings rather than on the filesystem, and that is enough: if no
        declared path contains another, a configured root can sit under at most one of them,
        so which source produced a file is decided by the configuration alone and never by a
        precedence rule. Ambiguity is refused here instead of being resolved later.
        """
        for index, source in enumerate(value):
            for other in value[index + 1 :]:
                if other.name == source.name:
                    raise ValueError(
                        f"two sources are both named {source.name!r}; the adoption record "
                        "stores that name, so it has to mean one repository"
                    )
                first, second = source.path, other.path
                if first == second or _contains(first, second) or _contains(second, first):
                    raise ValueError(
                        f"sources {source.name!r} and {other.name!r} name overlapping paths "
                        f"({first!r} and {second!r}); a configured root under both would "
                        "have no single source, and guessing one is how an exception gets "
                        "verified against the wrong repository"
                    )
        return value

    @model_validator(mode="after")
    def _guidance_or_history(self, info: ValidationInfo) -> Paths:
        """A config an earlier commit wrote is let through: it may name its changelog as
        guidance from before `history_docs` existed, and refusing it would compare the change
        that repairs it with an older config, or with none."""
        history = {repo_path(name) for name in self.history_docs}
        both = sorted({repo_path(name) for name in self.extra_docs} & history)
        if both and not _is_snapshot(info):
            raise ValueError(
                f"paths.extra_docs and paths.history_docs both name {', '.join(both)}, and a "
                "file is read as guidance or as history, not both. Take it out of "
                "paths.extra_docs to have its links checked and nothing else, or out of "
                "paths.history_docs to keep it as guidance. When paths.history_docs is not "
                "set, it names CHANGELOG.md; set it to [] to name no file."
            )
        return self

    @field_validator("docs_root")
    @classmethod
    def _inside_the_repository(cls, value: str) -> str:
        """The doc tree is part of the repository being checked.

        An absolute path, or one reaching out through `..`, would walk markdown from
        whatever directory it landed in, so it is a configuration error rather than a run
        that fails later with a traceback.
        """
        normalized = value.replace("\\", "/").strip()
        if normalized[1:3] == ":/":
            raise ValueError(f"paths.docs_root must be relative to the repository, got '{value}'")
        # A leading slash is stripped by `docs_root_prefix`, so it still names a folder
        # inside the repository; `..` is the one form that leaves it.
        if any(part == ".." for part in PurePosixPath(normalized.strip("/")).parts):
            raise ValueError(f"paths.docs_root must not hold a `..` segment, got '{value}'")
        return value

    @field_validator("baseline", "adoption")
    @classmethod
    def _a_committable_file(cls, value: str, info: ValidationInfo) -> str:
        """Both seals live in files, and a seal outside git is not one.

        `baseline-grew` and the adoption record's only-shrinks rule are both decided by
        comparing the file with its content at the merge base. A path reaching out through
        `..`, or an absolute one, writes somewhere git does not track: the file cannot be
        committed, the generated workflow cannot watch it, and every diff run therefore
        reads "absent at the base" — which for the adoption record means every run is a
        first adoption, and the ratchet is gone. Nothing else reports it: the file is
        written and the gate stays green.
        """
        name = f"paths.{info.field_name}"
        normalized = value.replace("\\", "/").strip()
        if not normalized:
            raise ValueError(f"{name} must name a file, got an empty value")
        if normalized[1:3] == ":/" or normalized.startswith("/"):
            raise ValueError(f"{name} must be relative to the repository, got '{value}'")
        # What is rejected is *leaving* the repository, not the spelling `..`. A path like
        # `docs/../.irminsul-baseline.json` normalizes back inside and names the same
        # committed file, which `diff-integrity` still counts, so rejecting the characters
        # rather than the destination would break it.
        collapsed = posixpath.normpath(normalized)
        if collapsed == ".." or collapsed.startswith("../"):
            raise ValueError(f"{name} must stay inside the repository, got '{value}'")
        if normalized.endswith("/") or collapsed in {".", "/"}:
            raise ValueError(f"{name} must name a file, not a directory, got '{value}'")
        return value


class SchemaLeakSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    protected_paths: list[str] | None = None
    """Globs of docs to scan; unset means every doc in the components layer."""


class ExternalLinksSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    timeout_seconds: float = 5.0
    cache_path: str = ".irminsul-cache/external-links.json"
    ttl_hours: int = 168


class StaleReaperSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deprecated_threshold_days: int = 180


class RfcFollowThroughSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accepted_threshold_days: int = 90


class GlossaryDisciplineSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    glossary_path: str = "docs/GLOSSARY.md"


class ParentChildSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    length_warning_lines: int = 300


class SurfaceRule(BaseModel):
    """A regex rule that reads one surface kind out of the files its `globs` name.

    The framework packs are built from this same record as a project's own rules.
    `pattern` is matched line by line, and `guard`, when set, is searched across the whole
    file with `^` at every line: a file it does not match is not read at all.
    """

    model_config = ConfigDict(extra="forbid")

    kind: str
    """The surface kind whose identities this rule adds to, such as `cli` or a kind of the
    project's own."""
    globs: tuple[str, ...]
    """Gitignore-style patterns over the display paths of the source files to read. A pack's
    rule takes them from its language's suffixes."""
    pattern: str
    identity: str = "{1}"
    """How a match becomes an identity, filled by `render_identity`: `{1}` inserts the first
    capture group, `{1|upper}` upper-cases it, and `{2?GET}` falls back to `GET` when the group
    is empty. A match with an empty group and no fallback yields nothing."""
    guard: str | None = None
    mention_pattern: str | None = None
    """Finds identity-shaped mentions of this kind in prose, so an explained inventory can
    report one the code does not declare. It adds to the kind's built-in mention patterns."""

    @field_validator("globs")
    @classmethod
    def _globs_name_a_file(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value:
            raise ValueError("globs must list at least one pattern")
        return value

    @field_validator("pattern", "guard")
    @classmethod
    def _compiles(cls, value: str | None) -> str | None:
        if value is None:
            return value
        try:
            re.compile(value, re.MULTILINE)
        except re.error as exc:
            raise ValueError(f"{value!r} is not a valid regular expression ({exc})") from exc
        return value

    @field_validator("mention_pattern")
    @classmethod
    def _mention_compiles(cls, value: str | None) -> str | None:
        # Mentions are matched inside a token boundary, so the pattern must compile there.
        if value is None:
            return value
        try:
            re.compile(rf"(?<![A-Za-z0-9_-])(?:{value})(?![A-Za-z0-9_-])")
        except re.error as exc:
            raise ValueError(
                f"{value!r} is not a usable mention pattern ({exc}); scope inline flags, "
                "as in (?i:...)"
            ) from exc
        return value


class SurfaceSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rules: list[SurfaceRule] = Field(default_factory=list)


class Checks(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: list[str] = Field(default_factory=_default_checks)

    schema_leak: SchemaLeakSettings = Field(default_factory=SchemaLeakSettings)
    external_links: ExternalLinksSettings = Field(default_factory=ExternalLinksSettings)
    stale_reaper: StaleReaperSettings = Field(default_factory=StaleReaperSettings)
    rfc_follow_through: RfcFollowThroughSettings = Field(default_factory=RfcFollowThroughSettings)
    glossary_discipline: GlossaryDisciplineSettings = Field(
        default_factory=GlossaryDisciplineSettings
    )
    parent_child: ParentChildSettings = Field(default_factory=ParentChildSettings)

    @model_validator(mode="before")
    @classmethod
    def _no_inventory_drift_table(cls, data: object) -> object:
        if isinstance(data, dict) and "inventory_drift" in data:
            raise ValueError(
                "checks.inventory_drift no longer exists: declare each rule as a "
                '[[surface.rules]] table, with `globs = [...]` in place of `glob = "..."`'
            )
        return data

    @model_validator(mode="before")
    @classmethod
    def _no_split_lists(cls, data: object) -> object:
        if isinstance(data, dict):
            old = [key for key in ("hard", "soft_deterministic") if key in data]
            if old:
                listed = ", ".join(f"checks.{key}" for key in old)
                raise ValueError(
                    f"{listed} no longer exist: list every check to run in checks.enabled. "
                    "Whether a finding blocks now follows its class, not the list it is in."
                )
        return data

    @field_validator("enabled")
    @classmethod
    def _no_unknown_checks(cls, v: list[str], info: ValidationInfo) -> list[str]:
        from irminsul.checks import REGISTRY
        from irminsul.checks.pipeline import describe_unknown_checks

        unknown = [c for c in v if c not in REGISTRY]
        if not unknown or _is_snapshot(info):
            return v
        raise ValueError(
            f"unknown check name(s) in checks.enabled: {describe_unknown_checks(unknown)}. "
            f"Known checks: {', '.join(sorted(REGISTRY))}."
        )


class Frameworks(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: list[str] | None = None
    """The packs whose surfaces are extracted. Unset enables every pack."""
    command_names: list[str] = Field(default_factory=list)
    """Program names docs use to invoke commands. Set, it is used instead of the names read
    from package manifests."""

    @field_validator("enabled")
    @classmethod
    def _known_packs(cls, v: list[str] | None, info: ValidationInfo) -> list[str] | None:
        if v is None or _is_snapshot(info):
            return v
        from irminsul.inventory.packs import PACKS

        unknown = [name for name in v if name not in PACKS]
        if unknown:
            raise ValueError(
                f"unknown framework pack(s) in frameworks.enabled: {', '.join(unknown)}. "
                f"Known packs: {', '.join(PACKS)}."
            )
        return v


class Languages(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: list[str] = Field(default=["python"])

    @field_validator("enabled")
    @classmethod
    def _registered_languages(cls, v: list[str], info: ValidationInfo) -> list[str]:
        unknown = [name for name in v if name not in LANGUAGE_REGISTRY]
        if unknown and not _is_snapshot(info):
            raise ValueError(
                f"unknown language(s) in languages.enabled: {', '.join(unknown)}. "
                f"Known languages: {', '.join(LANGUAGE_REGISTRY)}."
            )
        return v


LayerName = Literal["foundation", "architecture", "components", "decisions", "rfcs", "guides"]
LAYER_NAMES: tuple[LayerName, ...] = (
    "foundation",
    "architecture",
    "components",
    "decisions",
    "rfcs",
    "guides",
)


class Layer(BaseModel):
    """One documentation layer: its folder under `docs_root` and the rules its docs follow."""

    model_config = ConfigDict(extra="forbid")

    path: str
    require_tests: bool = False
    require_scope_section: bool = False


_DEFAULT_LAYERS: dict[str, dict[str, object]] = {
    "foundation": {"path": "foundation"},
    "architecture": {"path": "architecture"},
    "components": {
        "path": "components",
        "require_tests": True,
        "require_scope_section": True,
    },
    "decisions": {"path": "decisions"},
    "rfcs": {"path": "rfcs"},
    "guides": {"path": "guides"},
}


class Layers(BaseModel):
    """The layers Irminsul gives meaning to. A table in `irminsul.toml` overrides only
    the keys it sets, so renaming a folder keeps that layer's default rules."""

    model_config = ConfigDict(extra="forbid")

    foundation: Layer
    architecture: Layer
    components: Layer
    decisions: Layer
    rfcs: Layer
    guides: Layer

    @model_validator(mode="before")
    @classmethod
    def _merge_defaults(cls, data: object) -> object:
        given = data if isinstance(data, dict) else {}
        merged: dict[str, object] = {}
        for name, default in _DEFAULT_LAYERS.items():
            override = given.get(name, {})
            merged[name] = {**default, **override} if isinstance(override, dict) else override
        unknown = [key for key in given if key not in _DEFAULT_LAYERS]
        for key in unknown:
            merged[key] = given[key]
        return merged

    @model_validator(mode="after")
    def _distinct_paths(self) -> Layers:
        seen: dict[str, str] = {}
        for name in LAYER_NAMES:
            written = getattr(self, name).path
            if written.replace("\\", "/").strip()[1:3] == ":/":
                raise ValueError(
                    f"layers.{name}.path must be relative to docs_root, got '{written}'"
                )
            path = normalize_layer_path(written)
            if ".." in path.split("/"):
                raise ValueError(
                    f"layers.{name}.path must not hold a `..` segment, got '{written}'"
                )
            if not path:
                raise ValueError(
                    f"layers.{name}.path must name a folder under docs_root, got '{written}'"
                )
            if path in seen:
                raise ValueError(f"layers.{name} and layers.{seen[path]} share the path '{path}'")
            seen[path] = name
        return self


def normalize_layer_path(path: str) -> str:
    """The folder a layer's `path` names: `./components/` reads as `components`."""
    parts = path.replace("\\", "/").split("/")
    return "/".join(part for part in parts if part not in ("", "."))


class IrminsulConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_name: str = "untitled"
    paths: Paths = Field(default_factory=Paths)
    checks: Checks = Field(default_factory=Checks)
    languages: Languages = Field(default_factory=Languages)
    frameworks: Frameworks = Field(default_factory=Frameworks)
    surface: SurfaceSettings = Field(default_factory=SurfaceSettings)
    layers: Layers = Field(default_factory=lambda: Layers.model_validate({}))

    @model_validator(mode="before")
    @classmethod
    def _no_overrides_table(cls, data: object) -> object:
        if isinstance(data, dict) and "overrides" in data:
            from irminsul.checks.pipeline import DELETED_CHECKS

            raise ValueError(
                "the [overrides] table no longer exists: its one setting, `mtime_drift_days`, "
                "went with the `mtime-drift` check, so delete the table. "
                f"{DELETED_CHECKS['mtime-drift']}."
            )
        return data


_SNAPSHOT = {"snapshot": True}


def _is_snapshot(info: ValidationInfo) -> bool:
    return bool(info.context and info.context.get("snapshot"))


def parse_snapshot(data: dict[str, object]) -> IrminsulConfig:
    """A config as an earlier commit wrote it, read with this version's schema.

    Keys this version no longer has are dropped, and check, pack and language names it no
    longer registers are kept, so the snapshot from before a check was deleted still says
    the check was enabled. A rule written under `checks.inventory_drift.generic` is read as the
    `surface.rules` entry it became, so a rule dropped in the change that renamed the table is
    still seen. Raises `ValidationError` for a value the schema rejects.
    """
    return IrminsulConfig.model_validate(
        _within(IrminsulConfig, _with_surface_rules(data)), context=_SNAPSHOT
    )


def _with_surface_rules(data: dict[str, object]) -> dict[str, object]:
    checks = data.get("checks")
    table = checks.get("inventory_drift") if isinstance(checks, dict) else None
    generic = table.get("generic") if isinstance(table, dict) else None
    if not isinstance(generic, list) or "surface" in data:
        return data
    rules = [
        {**{key: value for key, value in rule.items() if key != "glob"}, "globs": [rule["glob"]]}
        if isinstance(rule, dict) and "glob" in rule
        else rule
        for rule in generic
    ]
    return {**data, "surface": {"rules": rules}}


def _within(model: type[BaseModel], data: object) -> object:
    if not isinstance(data, dict):
        return data
    return {
        key: _within_annotation(field.annotation, value)
        for key, value in data.items()
        if (field := model.model_fields.get(key)) is not None
    }


def _within_annotation(annotation: object, value: object) -> object:
    table = _table_of(annotation)
    if table is None:
        return value
    if get_origin(annotation) is list:
        return [_within(table, entry) for entry in value] if isinstance(value, list) else value
    return _within(table, value)


def _table_of(annotation: object) -> type[BaseModel] | None:
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation
    if get_origin(annotation) is list:
        return _table_of(next(iter(get_args(annotation)), None))
    return None


def _settings_of(model: type[BaseModel], prefix: str = "") -> Iterator[str]:
    for key, field in model.model_fields.items():
        yield f"{prefix}{key}"
        if (table := _table_of(field.annotation)) is not None:
            yield from _settings_of(table, f"{prefix}{key}.")


@cache
def setting_names() -> tuple[str, ...]:
    """Every dotted name the schema declares: each table, and each setting under it."""
    return tuple(_settings_of(IrminsulConfig))


class ConfigError(UserError):
    """User-facing `irminsul.toml` validation error."""


def _format_validation_error(path: Path, exc: ValidationError) -> str:
    parts: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err["loc"]) or "<root>"
        detail = err.get("ctx", {}).get("error")
        parts.append(f"{loc}: {detail if detail is not None else err['msg']}")
    return f"{path}: " + "; ".join(parts)


def load(path: Path) -> IrminsulConfig:
    """Load an `irminsul.toml` file. Returns defaults if the file is missing.

    Raises `ConfigError` (not the raw Pydantic `ValidationError`) so callers
    get a message worth showing a user rather than a traceback.
    """
    if not path.exists():
        return IrminsulConfig()
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: not valid TOML: {e}") from e
    try:
        return IrminsulConfig.model_validate(data)
    except ValidationError as e:
        raise ConfigError(_format_validation_error(path, e)) from e


def find_config(start: Path) -> Path:
    """Walk up from `start` looking for `irminsul.toml`. Returns the path even
    if not found — caller decides whether to error or use defaults."""
    cur = start.resolve()
    for candidate in (cur, *cur.parents):
        p = candidate / CONFIG_FILENAME
        if p.exists():
            return p
    return start / CONFIG_FILENAME


def repo_path(raw: str) -> str:
    """A path a setting or a command names, spelled so that `./a` and `a` compare equal."""
    return posixpath.normpath(raw.replace("\\", "/"))


def docs_root_prefix(config: IrminsulConfig) -> str:
    """`docs_root` as a POSIX path prefix with no leading or trailing slash.

    A pathological value ("/", "", "\\") would normalize to the empty string and
    make every path look like a doc path, so it falls back to the default.
    """
    normalized = (config.paths.docs_root or "").replace("\\", "/").strip("/")
    return normalized or Paths().docs_root


def layer_prefix(config: IrminsulConfig, name: LayerName) -> str:
    """Repo-relative POSIX folder of a layer, with no trailing slash (e.g. `docs/components`)."""
    layer = normalize_layer_path(getattr(config.layers, name).path)
    root = docs_root_prefix(config)
    root_parts = [part for part in root.split("/") if part not in ("", ".")]
    return "/".join([*root_parts, layer])


def layer_dir(repo_root: Path, config: IrminsulConfig, name: LayerName) -> Path:
    return repo_root / layer_prefix(config, name)


def in_layer(config: IrminsulConfig, path: Path | str, name: LayerName) -> bool:
    posix = path.as_posix() if isinstance(path, Path) else path.replace("\\", "/")
    return posix.startswith(f"{layer_prefix(config, name)}/")


def layer_of(config: IrminsulConfig, path: Path | str) -> LayerName | None:
    """The layer a repo-relative path belongs to; the deepest folder wins when layers nest."""
    matches = [name for name in LAYER_NAMES if in_layer(config, path, name)]
    if not matches:
        return None
    return max(matches, key=lambda name: len(layer_prefix(config, name)))


def doc_folder(config: IrminsulConfig, path: Path | str) -> str | None:
    """The folder a doc is grouped under in reports, relative to `docs_root`.

    A doc in a layer groups under that layer's configured folder, so a nested
    layer such as `evolution/rfcs` is its own group; any other doc groups under
    its top-level folder. A doc directly under `docs_root` has none.
    """
    layer = layer_of(config, path)
    if layer is not None:
        return normalize_layer_path(getattr(config.layers, layer).path)
    posix = path.as_posix() if isinstance(path, Path) else path.replace("\\", "/")
    root_parts = [part for part in docs_root_prefix(config).split("/") if part not in ("", ".")]
    parts = PurePosixPath(posix).parts
    if tuple(parts[: len(root_parts)]) != tuple(root_parts):
        return None
    rest = parts[len(root_parts) :]
    return rest[0] if len(rest) >= 2 else None
