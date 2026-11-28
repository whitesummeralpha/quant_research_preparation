# Quant Research Workspace

Dedicated workspace for collaborative quantitative research, learning, literature discovery, and independent project development.

**Current phase: literature discovery and project selection.** No trading strategy implementation has started.

## Start here
- [Research scope and topic IDs](research/SCOPE.md)
- [Codex discovery prompt](prompts/research_discovery.md)
- [Raw search findings / uploads](research/inbox/README.md)
- [Verified catalogue and schema](research/catalog/README.md)
- [Research notes](research/notes/README.md)
- [Project selection and replication](projects/README.md)
- [Status and next steps](STATUS.md)
- [Decisions](DECISIONS.md)

## Workflow
1. Run a search using the discovery prompt; upload its original outputs to research/inbox/YYYY-MM-DD_<source>_<topic>/.
2. Verify bibliographic details, links, author affiliations and code/data access; deduplicate by DOI, arXiv ID or canonical title.
3. Add verified records to the catalogue using stable IDs. Do not discard raw findings.
4. Write technical reading notes and cross-paper synthesis; shortlist reproducible projects.
5. Approve a research specification before implementing a strategy.

Keep original public links and provenance. Do not commit restricted datasets, confidential work, API credentials, or copies of publications without redistribution permission. CSV and Markdown are the canonical reviewable formats; Excel exports may accompany raw search batches.

Work within research_workspace/ only. See AGENTS.md for development conventions.
