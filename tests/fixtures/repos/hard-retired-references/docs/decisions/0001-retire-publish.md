---
id: 0001-retire-publish
title: "ADR-0001: Retire the publish command"
status: stable
summary: "ADR-0001: Retire the publish command."
describes: []
retires:
  - id: publish-command
    kind: cli-command
    surface_identity: publish
    matches:
      - demo publish
    guidance: Use the release workflow instead.
governs: [docs/decisions/0001-retire-publish.md]
---

# ADR-0001: Retire the publish command

## Status

Accepted.

## Context

The local publish command bypassed the release workflow.

## Decision

Remove `demo publish` and route releases through CI.

## Alternatives Considered

- Keep both paths. Rejected because they can publish different artifacts.

## Consequences

Release publication has one governed path.
