---
id: a-change-may-not-lower-its-own-gates
title: A change may not lower its own gates
status: stable
describes: []
summary: Under --diff every config setting and every gate file is compared with the merge base, a weakening is certain or a hint by what it does, a change to the foundation's prose is a hint, and only a commit trailer naming what was weakened or changed clears such a finding.
governs:
  - src/irminsul/checks/diff_integrity.py#DiffIntegrityPass
  - src/irminsul/checks/diff_integrity.py#_base_config_and_baseline
  - src/irminsul/checks/diff_integrity.py#run_diff_integrity
  - src/irminsul/checks/adoption_seal.py#run_adoption_seal
  - src/irminsul/checks/judged_change.py#JudgedChange
  - src/irminsul/checks/judged_change.py#read_change
  - src/irminsul/checks/diff_integrity.py#_SEALS
  - src/irminsul/checks/diff_integrity.py#_Seal
  - src/irminsul/checks/diff_integrity.py#_Change
  - src/irminsul/checks/diff_integrity.py#_config_weakening
  - src/irminsul/checks/diff_integrity.py#_changes
  - src/irminsul/checks/diff_integrity.py#_weakenings
  - src/irminsul/checks/diff_integrity.py#_by_identity
  - src/irminsul/checks/judged_change.py#parsed_config
  - src/irminsul/checks/diff_integrity.py#_adopting
  - src/irminsul/checks/diff_integrity.py#_changed_gate_files
  - src/irminsul/checks/diff_integrity.py#_foundation_changes
  - src/irminsul/checks/diff_integrity.py#_is_gate_path
retires:
  - id: gate-strength-scoring
    kind: concept
    matches:
      - gate-weakened
      - filter-unreadable
      - filter-not-compared
    guidance: A changed gate file is reported as `diff-integrity/gate-file-changed`; a commit trailer naming the file's path accepts it.
  - id: adoption-base-unreadable-code
    kind: concept
    matches:
      - diff-integrity/adoption-base-unreadable
    guidance: A base `irminsul.toml` that does not load is read as the newest earlier version that loads; where none loads, `diff-integrity/base-config-unreadable` says so at info.
---

# A change may not lower its own gates

## Status

Accepted, 2026-10-28. Resolves [A gate file is sealed, not scored](../rfcs/a-gate-file-is-sealed-not-scored.md).

## Context

A change is judged by the config and workflows at its head. An agent stuck on a failing check
can remove it from `checks.enabled`, set its `enabled` key to `false`, widen
`mtime_drift_days` from 30 to 3650, or rewrite the CI step as
`irminsul check --diff origin/main || echo docs drift`, and the run that should stop it
passes. A person may ask for exactly that, so a weakening cannot simply be blocked, but it must
be visible to the reviewer. Code owners do not help: an agent with its user's credentials can
approve its own pull request. Scoring workflow steps does not either: the ways to discard an
exit status cannot be listed.

## Decision

- **Under `--diff`, `diff-integrity` compares every field of `irminsul.toml` with the merge
  base.** The judged rules are one map, `_SEALS` in `checks/diff_integrity.py`, keyed by
  dotted name and giving the change that makes a check ask less, such as raised, narrowed or
  removed by identity. A test holds the map to the schema: every key names a field, and every
  field it does not call inert is reported when it changes.
- **Turning a gate off is certain.** `diff-integrity/check-disabled`: a check removed from
  `checks.enabled`, or `paths.docs_root` moved. `diff-integrity/layer-rule-disabled`: a
  layer's `require_tests` or `require_scope_section` turned off, or its folder moved.
  `diff-integrity/setting-weakened`: a check's own `enabled` turned off, a threshold widened,
  the glossary repointed, or a declared source removed or given another path or ref.
- **Narrowing what checks read is a hint**, because it is routine and its effect depends on the
  files. `diff-integrity/source-excluded`: an added include or exclude, a removed source root,
  test root or language, emptied test patterns, or gitignore honoured.
  `diff-integrity/extra-doc-removed`: a file dropped from `paths.extra_docs` or
  `paths.history_docs`, which the message names.
  `diff-integrity/rules-narrowed`: a `surface.rules` entry gone by its `(kind, globs)`, or a
  framework pack dropped.
- **The seal follows a rule's identity:** under `--diff`, `surface.rules` is compared by
  `(kind, globs)`, and a base with the old table has its rules read from it, so the move reports
  nothing.
- **Any other change is a hint,** `diff-integrity/unreviewed-setting-change`, so a setting
  added to the schema later is never a free bypass. Only `project_name` is inert; moving
  `paths.baseline` or `paths.adoption` is such a hint, because it can move a gate.
- **A change to the foundation is the owner's to sign off.** A doc in the foundation layer
  whose body prose differs from the merge base is `diff-integrity/foundation-changed`, a hint,
  so is one added, deleted or moved into or out of the layer, and the trailer naming the doc
  answers it. Frontmatter and comments, where a marker and its pin are written, are not body
  prose, and a reflow, a backtick or an inline link's target is no change. A doc added to the
  layer, or moved into it, by the change that adopts Irminsul, whose base is adopting as below,
  is not reported. A hint, since an agent cannot honestly answer a certain finding here, and the
  owner's answer is the trailer.
- **A gate file is sealed whole.** A file under `.github/workflows/`, or an `action.yml` or
  `action.yaml` anywhere, whose text mentions irminsul at the merge base or the head is a gate
  file. Adding, deleting, renaming or editing one is `diff-integrity/gate-file-changed`,
  certain. The text is searched, not parsed, and nothing scores a step.
- **The base decides what is sealed.** The decisions and [RFC](../GLOSSARY.md#rfc) folders and the baseline path come
  from the merge base's config. A base with neither an `irminsul.toml` nor a baseline is
  adopting and has nothing to weaken. A base config that does not load is
  `diff-integrity/base-config-unreadable`, a hint: the config is not compared, and the sealed
  folders come from the head's config.
- **The excuse is a commit trailer.** A weakened setting, a removed check or a changed gate file
  is answered by an `Irminsul-Reviewed` trailer naming its subject: a setting by its dotted name
  with `irminsul.toml` as the path, a removed check by its name, a gate file by its path, and a
  deleted one by the path it had. An added decision record answers nothing. A finding a trailer
  accepts prints at info with its reason.
- **Three more settings have a direction:**
  `checks.external_links.ttl_hours` and `checks.external_links.timeout_seconds` weaken when
  raised, and `checks.external_links.cache_path` on any change, each `setting-weakened` that
  way and nothing the other. `checks.schema_leak.protected_paths` has none: unset reads the
  components layer alone, so a list can read more than the default as well as less, and a
  change to it is `unreviewed-setting-change`, answered by a trailer. A narrowing that drops
  files still on disk is `diff-integrity/files-dropped`, certain.
- **A base config that does not load is compared through the newest earlier one that loads**,
  read back through the commits that changed `irminsul.toml`;
  only when none loads is `base-config-unreadable` reported, at info, and
  `adoption-base-unreadable` merges into it.

## Alternatives Considered

- **Code owners on the config.** Rejected: the approval can come from the agent itself.
- **Always block a weakening.** Rejected: a person dropping a check needs a path that does not
  bypass the gate.
- **Compare the config as text.** Rejected: a reformat would report and an equivalent rewrite
  would not be recognised.
- **Annotate every field with a direction.** Rejected: it forces a direction onto fields nobody
  has classified.
- **Accept bare setting names beside the dotted ones.** Rejected: two names for one setting, and
  a bare `require_tests` cannot say which layer.
- **Let the rename report `rules-narrowed`, answered by a record.** Rejected: nothing was
  removed, and the record would also excuse a rule dropped beside the rename.
- **Score workflow steps, adding each new spelling.** Rejected: the spellings cannot be listed.
- **A hint that a gating workflow changed.** Rejected: a hint does not stop the change that
  removes the gate.
- **Seal every workflow.** Rejected: a lint-only edit would need a record about a gate it does
  not hold.

## Consequences

- **The trailer proves a reason was written, not that anyone agreed.** The same author can
  weaken a setting and write the trailer in one commit; what the seal removes is silence. A second
  pair of eyes is branch protection on the forge, which no check here can read
  ([enforcement](../foundation/enforcement.md)).
- A harmless edit to a gate file, such as an `actions/checkout` bump, needs a one-line trailer.
- **Known limit:** the excuse is per setting, not per entry, so a trailer naming
  `paths.sources.ref` accepts a ref change on every declared source.
- A gate run through a script or a reusable workflow elsewhere is sealed only if the calling
  workflow mentions irminsul. A plain `irminsul check` compares nothing.

## Changes

- 2026-10-29: Accepted [Each finding code has one answer](../rfcs/every-warning-hint-has-an-answer.md):
  a trailer replaces the record excuse, four settings gain a direction, and a base config
  that does not load is compared through an earlier one.
- 2026-10-29: Accepted [A history file is checked for its links](../rfcs/a-history-file-is-checked-for-its-links.md):
  dropping a history file is sealed as dropping a guidance file is.
- 2026-10-29: Accepted [A change to the foundation asks for the owner's sign-off](../rfcs/a-change-to-the-foundation-asks-for-the-owners-sign-off.md):
  a change to a foundation doc's body is a hint under `--diff`, answered by a trailer.
- 2026-10-30: A decision record no longer excuses a weakened setting, a removed check or a
  changed gate file: the commit trailer naming its subject does, as the trailer step implements.
- 2026-12-10: The owner's decision while finalizing [Each finding code has one answer](../rfcs/every-warning-hint-has-an-answer.md):
  `checks.schema_leak.protected_paths` has no direction, since unset reads the components
  layer alone and a list can read more as well as less, so three settings have one and a
  change to it is `unreviewed-setting-change`.
- 2026-12-29: The rule of [A change to the foundation asks for the owner's sign-off](../rfcs/a-change-to-the-foundation-asks-for-the-owners-sign-off.md)
  joins the Decision with its implementation, as the owner answered that day: a foundation doc
  deleted or moved out of the layer is reported, and a doc added to the layer, or moved into it,
  by the change that adopts Irminsul is not. Body prose leaves out comments, where a marker is
  written, so a new or retargeted anchor is no change.
- 2026-12-29: Carried out [A history file is checked for its links](../rfcs/a-history-file-is-checked-for-its-links.md):
  as the owner answered that day, a file taken out of `paths.history_docs` while it is still on
  disk is `files-dropped`, as one taken out of `paths.extra_docs` is, and once it is gone it is
  `extra-doc-removed`. One still read as a doc or a guidance file keeps the check of its links,
  so it is `extra-doc-removed` too.
