# Irminsul docs

This tree follows the doc system Irminsul itself enforces. We dogfood — every PR runs `irminsul check` against this directory.

## Navigation Protocol

The documentation is organized into six [layers](architecture/layers.md): `foundation/`, `architecture/`, [components](components/INDEX.md), [decisions](decisions/INDEX.md), [rfcs](rfcs/INDEX.md), and `guides/`. Each layer sets the rules its docs follow.

## For AI Agents and Contributors

- **Code Mapping:** Every component doc in `components/` contains a `describes:` frontmatter field mapping it to source files.
- **Stability:** Refer to the `status:` field (draft | stable | deprecated | removed) to understand the reliability of a document.
- **Editing loop:** Start with `irminsul orient`, then run `irminsul context <path...>` before changing code or docs, which also names the decision records that govern the path and the docs that name the file's code and lists the sign-offs on it (`Irminsul-Reviewed` commit trailers), and `irminsul context --after-edit` afterward to inspect affected knowledge and validation. `irminsul context --topic <query>` finds the docs for a topic.

## Editing rules

The rules every edit follows live in [CONTRIBUTING.md](CONTRIBUTING.md); vocabulary lives in [GLOSSARY.md](GLOSSARY.md).
