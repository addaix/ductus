# ductus.render

Turning a report into something a person reads: JSON, Markdown, or HTML.

Three renderers, all pure functions of a [`Report`](ductus.base.html.md#ductus.base.Report):

[`to_json()`](#ductus.render.to_json)
: The full structure, for a frontend or another program.

[`to_markdown()`](#ductus.render.to_markdown)
: A synopsis, then one section per flagged segment with its stats and the
  reason each signal fired.

[`to_html()`](#ductus.render.to_html)
: A single self-contained file – no build step, no CDN – showing the text
  with the flagged spans shaded, the reason on hover, light and dark themes.

The HTML follows the two-channel rule for annotated text: **hue encodes score
only** (a perceptually-uniform ramp, lightness re-clamped per theme), while
overlap is shown structurally in a separate lane under each paragraph. Loading
both meanings into one colour is what makes overlapping highlights unreadable.

```pycon
>>> from ductus.core import gauge
>>> r = gauge("Let's delve into this robust tapestry.")
>>> "delve" in to_markdown(r)
True
>>> to_html(r).startswith("<!doctype html>")
True
>>> import json; json.loads(to_json(r))["schema_version"]
'1'
```

### Functions

| [`compare_to_markdown`](#ductus.render.compare_to_markdown)(result)                  | The side-by-side view of [`ductus.tools.compare()`](ductus.tools.html.md#ductus.tools.compare), as markdown.   |
|-----------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------|
| [`outside_facts`](#ductus.render.outside_facts)(meta)                          | What left the machine, one paragraph per outside service, or an empty list.                                                           |
| [`to_html`](#ductus.render.to_html)(report, \*[, text, title, subtitle]) | A single self-contained HTML file.                                                                                                    |
| [`to_json`](#ductus.render.to_json)(report, \*[, indent])                | The whole report, serialized.                                                                                                         |
| [`to_markdown`](#ductus.render.to_markdown)(report, \*[, text, title])       | A readable diagnosis: synopsis first, then the flagged segments.                                                                      |

### ductus.render.compare_to_markdown(result)

The side-by-side view of [`ductus.tools.compare()`](ductus.tools.html.md#ductus.tools.compare), as markdown.

ductus’s verdict and each service’s word for the whole text sit in separate columns
on purpose: the first is a reading this package stands behind, the second an
opinion it only reports.

```pycon
>>> result = {"segments": 1, "segmenter": "paragraph", "outside": [], "readers": [
...     {"reader": "ductus", "where": "here", "verdict": "uncertain", "whole_text": "",
...      "machine": 0, "human": 0, "note": ""}]}
>>> compare_to_markdown(result).splitlines()[0]
'# Side by side'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### ductus.render.outside_facts(meta)

What left the machine, one paragraph per outside service, or an empty list.

Shared by the markdown and HTML renderers, like `_readers_facts()`, and said
whether or not the service answered: the text may have left either way.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### ductus.render.to_html(report, `*`, text=None, title='Where this reads as machine-written', subtitle='')

A single self-contained HTML file. `text` defaults to the spans’ own quotes.

```pycon
>>> from ductus.core import gauge
>>> h = to_html(gauge("Let's delve in."))
>>> "<mark" in h and "prefers-color-scheme" in h
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### ductus.render.to_json(report, `*`, indent=2)

The whole report, serialized.

```pycon
>>> from ductus.core import gauge
>>> d = __import__("json").loads(to_json(gauge("delve")))
>>> d["segments"][0]["signals"][0]["detector"]
'tells'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### ductus.render.to_markdown(report, `*`, text=None, title='Reading')

A readable diagnosis: synopsis first, then the flagged segments.

```pycon
>>> from ductus.core import gauge
>>> md = to_markdown(gauge("In conclusion, this is a robust tapestry."))
>>> md.splitlines()[0].startswith("# ")
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
