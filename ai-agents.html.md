# For AI agents

`ductus` ships artifacts for coding agents alongside its code. This page lists
them, says where each lives in the repository, and points at the
machine-readable copies of this documentation.

## Skills

Skills are folders holding a `SKILL.md` (the [Agent Skills](https://agentskills.io) format): a description that tells an agent when to use it and a body with the procedure. Install one into your agent with `gh skill` (any host: `--agent claude-code`, `copilot`, `cursor`, `codex`, `gemini`), or use the copy bundled in the wheel.

### `ductus`

Gauge which parts of a text read as machine-written, and say why, with the evidence anchored to exact characters. Use whenever someone asks whether text was AI-generated, wants to know which passages “sound like AI”, asks you to check a draft before sending it, or says “is this AI”, “did a model write this”, “which parts sound generated”, “AI detection”, “AI-written”, “run a detector on this”, “how AI does this read”. Also use before the deslop skill, to find what needs rewriting, and after it, to check the rewrite. Read this skill before reaching for any AI-detector service; it owns what can and cannot honestly be claimed from a text.

```bash
gh skill install addaix/ductus ductus --agent claude-code
```

Source: [`ductus/data/skills/ductus`](https://github.com/addaix/ductus/tree/HEAD/ductus/data/skills/ductus) (bundled with the pip package).

### `ductus-gauge`

Do a full reading of a text for machine-written prose — run the deterministic detectors, add your own judgment pass for the shapes a regular expression cannot see, and produce a markdown or HTML report with evidence anchored to exact characters. Use when asked which parts of a text read as AI-generated, to analyse or diagnose a document’s authorship signals, to check a draft before sending, or to verify a rewrite. Triggers on “which parts sound like AI”, “analyse this text”, “gauge this”, “is this AI-written”, “run the detectors”, “AI reading of this document”, “check this draft”. Read the `ductus` skill first for what may and may not be claimed.

```bash
gh skill install addaix/ductus ductus-gauge --agent claude-code
```

Source: [`ductus/data/skills/ductus-gauge`](https://github.com/addaix/ductus/tree/HEAD/ductus/data/skills/ductus-gauge) (bundled with the pip package).

The bundled skills are also on disk after `pip install ductus`, under the package’s `data/skills/` directory; link them into an agent without network access with `skill link-skills <that directory>`.

## Subagents

Subagents are Markdown files with a frontmatter (`name`, `description`, `tools`) and a system prompt as the body. Copy one into your project’s `.claude/agents/` (or your agent host’s equivalent) to delegate the task it describes.

### `ductus-reader`

Reads a text for machine-written prose in its own context and returns a finished diagnosis — the deterministic scan plus its own judgment pass, written up with the evidence and the limits. Use when asked which parts of a document read as AI-generated, or to check a draft, and you want the reading done without the document’s full text landing in the main thread. Read-only with respect to the source; it writes its report beside the source file.

Source: [`ductus/data/agents/ductus-reader.md`](https://github.com/addaix/ductus/tree/HEAD/ductus/data/agents/ductus-reader.md); tools: `Bash, Read, Write, Glob, Grep`.

## Instruction files

Files agents read before working in this repository.

- [`CLAUDE.md`](https://github.com/addaix/ductus/tree/HEAD/CLAUDE.md): read by Claude Code

## Machine-readable documentation

This site publishes the same documentation in forms that fit an agent’s context window:

- [`llms.txt`](https://addaix.github.io/ductus/llms.txt): an index of every page with a one-line description ([llms.txt](https://llmstxt.org) format)
- [`ductus.md`](https://addaix.github.io/ductus/ductus.md): the whole documentation as one Markdown file
- `<page>.html.md`: a rendered Markdown twin of every page, advertised from each page’s `<head>` with `<link rel="alternate" type="text/markdown">`
- [`objects.inv`](https://addaix.github.io/ductus/objects.inv): the Sphinx inventory: a symbol-to-URL index (`sphobjinv convert plain objects.inv -`)
