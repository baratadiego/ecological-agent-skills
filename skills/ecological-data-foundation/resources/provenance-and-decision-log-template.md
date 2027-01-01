# Templates: data provenance and decision log

Copy each block to a file at the project root. Add entries; never rewrite earlier ones.

## `data_provenance.md`

One row per dataset, filled in on the day it arrives. Write "unknown" instead of leaving a cell empty.

| File | Source (institution, person or URL) | Version or query | Date obtained | Licence | DOI or citation | MD5 |
|------|-------------------------------------|------------------|---------------|---------|-----------------|-----|
| `data/raw/<file>.csv` | | | YYYY-MM-DD | | | |

MD5: `md5sum data/raw/*`. Citation formats of each source: `data-citation-guide.md`.

## `decision_log.md`

One entry per choice that could change a result.

```
## [YYYY-MM-DD] <Skill ID> — <brief description>
- Decision: <what was decided, with the value used>
- Rationale: <why>
- Alternatives considered: <what else was evaluated>
- Output files: <files affected, and how many records>
```
