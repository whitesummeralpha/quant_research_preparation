# Verified research catalogue

CSV files are canonical; keep them UTF-8 with headers and standard CSV quoting. One resource per record, not one per topic. Separate topic IDs with semicolons. Use stable IDs P0001 (publications/resources), I0001 (implementations), D0001 (datasets), A0001 (authors), and E0001 (evidence). Never reuse IDs. Deduplicate by DOI/arXiv ID or normalized title/authors.

| File | Purpose |
|---|---|
| publications.csv | Bibliography, methods, findings and research coverage |
| implementations.csv | Code, replication packages and complete/partial pipelines |
| datasets.csv | Data access, licensing, availability and substitutes |
| researchers.csv | Public professional affiliations and evidence |
| evidence.csv | Source URLs, sections/pages, verification date and supporting facts |
| project_candidates.csv | Ranked independently implementable project ideas |

Use semicolon-delimited IDs for one-to-many links. Link records by IDs rather than duplicating papers. Unknown values stay blank or unknown. Record verification date as YYYY-MM-DD. Verification status: verified / partial / unverified / rejected; only verified or explicitly partial reviewed records belong here. Raw unresolved candidates remain in inbox or search logs. Code execution status: not_tested / inspected / run_verified / failed. Affiliation timing: before / during / after / unknown; never infer firm deployment. Reproducibility grades follow SCOPE.md.

If importing Excel, preserve the original in inbox and normalize only after review.
