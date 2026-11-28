# Repository skills

For web research or extraction with Firecrawl, read [the Firecrawl skill](skills/firecrawl/SKILL.md). The skill comes from the [official Firecrawl catalog at revision 1d4b072](https://github.com/firecrawl/skills/tree/1d4b0728d0f448cafef2eb8370c907fde7cb6f42/skills/core/firecrawl). Its companion skills are linked to that revision.

Use the Firecrawl CLI with an existing authenticated account when available. Ask before sending feedback, submitting web forms, or creating recurring monitors on the user's behalf.


# QuantLab Repository Instructions

## Project purpose
Build a reusable multi-asset systematic quantitative research platform.

## Architecture
Keep the following components logically independent:

- instruments/
- data/
- features/
- signals/
- portfolio/
- risk/
- backtesting/
- execution/
- analytics/

Do not introduce all modules at once. Build incrementally.

## Data conventions
- Store analytical datasets in Parquet.
- Use DuckDB for analytical queries.
- Use Polars for efficient data transformations.
- Preserve source data and data lineage.
- Store timestamps in UTC internally where appropriate.
- Explicitly handle exchange-local calendars and time zones.
- Preserve point-in-time data semantics.

## Financial correctness
- No future information in historical signals.
- No implicit assumptions about missing observations.
- No silent changes to corporate-action treatment.
- Separate gross and net returns.
- Make transaction costs configurable.
- Validate portfolio accounting independently.

## Software quality
- Separate research notebooks from production modules.
- Put reusable functionality inside src/.
- Use pytest.
- Use configuration-driven experiments.
- Record experiment parameters and code versions.
- Document public interfaces.

## Development protocol
Before significant changes:
1. Inspect existing implementation.
2. Propose an implementation plan.
3. Identify affected modules.
4. Implement incrementally.
5. Run relevant tests.
6. Report results and remaining limitations.

Do not overwrite existing research or datasets without permission.
