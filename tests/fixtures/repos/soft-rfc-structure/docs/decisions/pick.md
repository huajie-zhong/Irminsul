---
id: pick
title: Pick the header row
status: stable
summary: The decision the accepted RFCs of this fixture resolve to.
describes: []
governs: [docs/decisions/pick.md]
---

# Pick the header row

## Status

Accepted.

## Context

An export without a header leaves its columns unnamed.

## Decision

The export writes a header row.

## Alternatives Considered

No header.

## Consequences

One extra line per file.
