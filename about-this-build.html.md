# About this build

This documentation was built on **2026-12-24 02:28 UTC** from commit 7fce087 on branch main, for **ductus 0.0.28** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 7fce087e1b7fcc0512168661c2590a2cea6ff9b3 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/ductus         |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/ductus                                                                 |
| Run          | 51491479396                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 7fce087e1b7fcc0512168661c2590a2cea6ff9b3 (in the history of the built commit) |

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

Latest release: 0.0.28, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/addaix/ductus && cd ductus
git checkout 7fce087e1b7fcc0512168661c2590a2cea6ff9b3
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
