# About this build

This documentation was built on **2026-12-29 12:05 UTC** from commit 20986ac on branch main, for **ductus 0.0.29** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.29) is behind the latest release on PyPI (0.0.30): `pip install ductus` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 20986ac08d20a648c31ee1c46ef9c7b67098d2be |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/ductus         |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/ductus                                                                 |
| Run          | 52516514482                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 20986ac08d20a648c31ee1c46ef9c7b67098d2be (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.36  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                                         |
|---------------|-----------------------------------------|
| theme         | auto (Sphinx theme sphinxawesome_theme) |
| accent        | #5e4698                                 |
| api_generator | autosummary                             |
| ignore        | tests/, scrap/, examples/               |
| agent_outputs | true                                    |
| aggregates    | md                                      |
| ai_artifacts  | true                                    |

## Package on PyPI

Latest release: 0.0.30, newer than the documented version (0.0.29).

## Reproduce

```bash
git clone https://github.com/addaix/ductus && cd ductus
git checkout 20986ac08d20a648c31ee1c46ef9c7b67098d2be
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
