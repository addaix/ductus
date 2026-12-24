# About this build

This documentation was built on **2026-12-24 01:53 UTC** from commit 6ff35c5 on branch main, for **ductus 0.0.27** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 6ff35c506a53e1b5feb1c2e09e195b487df64f7d |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/ductus         |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/ductus                                                                 |
| Run          | 51486223371                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 6ff35c506a53e1b5feb1c2e09e195b487df64f7d (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.32  |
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

Latest release: 0.0.27, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/addaix/ductus && cd ductus
git checkout 6ff35c506a53e1b5feb1c2e09e195b487df64f7d
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
