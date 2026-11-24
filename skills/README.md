# Firecrawl setup

Open this repository as your coding agent's workspace. The root [AGENTS.md](../AGENTS.md) points agents to the [Firecrawl skill](firecrawl/SKILL.md). If your agent does not read AGENTS.md, ask it to read `skills/firecrawl/SKILL.md` before using Firecrawl.

1. Install Node.js with npm from [nodejs.org](https://nodejs.org/).
2. Install the official CLI with `npm install -g firecrawl-cli@latest`.
3. Run `firecrawl login --browser` to connect your Firecrawl account, then run `firecrawl --status` to check authentication and credits. For keyless usage where available, see the [installation guide](firecrawl/rules/install.md).

From the repository root, verify setup with a public test page:

```sh
mkdir -p .firecrawl
firecrawl scrape "https://example.com" -o .firecrawl/setup-check.md
head -20 .firecrawl/setup-check.md
```

Keep credentials in your local environment or CLI credential store. The repository ignores `.firecrawl/` so generated output stays local.
