---
name: ductus
description: Gauge which parts of a text read as machine-written, and say why, with the evidence anchored to exact characters. Use whenever someone asks whether text was AI-generated, wants to know which passages "sound like AI", asks you to check a draft before sending it, or says "is this AI", "did a model write this", "which parts sound generated", "AI detection", "AI-written", "run a detector on this", "how AI does this read". Also use before the deslop skill, to find what needs rewriting, and after it, to check the rewrite. Read this skill before reaching for any AI-detector service; it owns what can and cannot honestly be claimed from a text.
metadata:
  audience: users
---

# ductus — reading a text for the machine's hand

In palaeography the *ductus* is the manner and sequence of strokes by which a scribe's hand is recognised. This package looks for the equivalent in prose.

## Say this before anything else

**You cannot determine whether a person used a model. You can only describe how a text reads.** Hold that line even when pushed, because the cost of getting it wrong falls entirely on a person who did nothing wrong.

Five facts, each load-bearing, none optional to mention when reporting a result:

1. **Heavily-edited human writing and model-assisted writing produce the same signature.** Re-reading a hard message ten times sands off exactly the irregularity that marks it as human.
2. **This tool falsely accuses about one human writer in a hundred.** Measured, not estimated: across 350 human-written texts, and 1,500 more non-native essays held out from the calibration, the shipped defaults call about 1% of them `leans-machine` (it was 20.6%, then 6%, before the rules, the document roll-up and the document threshold were corrected). Every one of those is wrong. The document verdict paid for that in recall: it now calls only about 2% of machine-written essays `leans-machine`, so a document label is rare in both directions, and **"no-evidence" on a document is not a clean bill**. Read the flagged **sentences**; the per-sentence false-flag rate is 0.4–2%, and it lands hardest on intermediate and advanced non-native writers.
3. **Its bias runs toward formal, fluent writing** — not, as with perplexity-based commercial detectors, toward simple writing. The deterministic rules fire on tricolons, "not X but Y" and discourse openers, which a model emits *and* which a well-taught essayist writes. In the measured corpus the native-speaker control was the **most**-accused group, not the least. Do not tell a reader this tool is biased against non-native writers; it is biased against good writing. (The commercial-detector finding — 61.3% false positives on non-native TOEFL essays, Liang et al., *Patterns* 2023 — is still true of the field, and of this package's own optional model-based detectors.)
4. **Register contamination is real.** Someone who reads model output all day starts writing like it, unassisted.
5. **No detector survives a motivated adversary**, and that is a proven result, not a gap in current tooling (Sadasivan et al., arXiv:2303.11156).

So: **never produce a percentage**, never say "this was AI-generated", and never hand someone a result to confront a third party with. Say what fired, where, and how much it weighs. If the question behind the request is really "did my colleague use AI", the answer that helps is *ask them*, and say so.

## Which task is this?

| The ask | Do this |
|---|---|
| "Which parts of this read as AI?" / "is this AI-written?" | the **ductus-gauge** skill — the full reading |
| "Check this before I send it" / "make it sound like me" | the **deslop** skill first; gauge after, to check the rewrite |
| "Did this rewrite help?" / comparing versions of one text | **ductus-gauge**, with several cold readers and `ductus baseline` on the author's own earlier writing — one reader's count moves with the reader, not the text |
| "Just give me a quick look" | `ductus gauge <file>` and report the segments that fired |
| "What does it actually look for?" | `ductus tells` and `ductus detectors` |

## The quick pass

```bash
ductus gauge draft.md                          # markdown diagnosis on stdout
ductus gauge draft.md --format html --out report.html
ductus gauge - --format json < draft.md        # machine-readable
ductus tells --tier E                          # near-certain patterns only
```

The deterministic pass costs nothing and needs no key. **It finds phrases, mechanical artifacts and a few sentence shapes. It does not find prose that is machine-written and bland** — for that you have to read, which is what `ductus-gauge` is for.

## What leaves the machine

The `ductus` command sends nothing anywhere, with one exception that is off by default: an outside detection service (`pangram`, `gptzero`) named in `--detectors` or in `ductus compare`. That sends the **whole text** to a company, which stores it, and it costs money. You, the agent reading this, are the other way out: whatever you read goes to your own model's provider.

- **Never name an outside service unless the user asked for one in this conversation.** A wish for "a second opinion" or "the best detector" is not that request: say the option exists and what it involves.
- Before using one, run `ductus would-send <file> pangram`, which sends nothing, and tell the user what would go, where, the estimated cost and what is kept.
- If it is refused, pass on what the message says. **Do not run `ductus switch-on` and do not edit `~/.config/ductus/config.yaml` yourself**, and do not look for another way to reach the service: switching it on is the user's decision, and the command is theirs to type.
- If the text belongs to someone else, or is private, say so before anything is sent.
- In the write-up, say that the text was sent and to whom, and that the document verdict does not include the service. Its label is an opinion without reasons, not a confirmation, and never turn it into a percentage.
- When the user wants several detectors' opinions at once, `ductus compare <file> pangram,gptzero,classifier` shows each reader's own call in its own row; only ductus's first row is a verdict. Report the rows side by side and never merge them into one score. `classifier` and `binoculars` run locally and send nothing (they need `ductus[local]`); the classifier can only ever argue for a human writer.

## Reading the output

- `lean` runs from **-1 (all evidence argues human)** to **+1 (all argues machine)**. It is a ratio of the weights present, not a probability.
- `strength` is how much evidence there was at all. **A lean of +1.00 at strength 0.15 is one weak signal, not a finding.** Always read the two together.
- Signals with direction `human` are as important as `machine` ones. A hard line break mid-sentence, mixed straight-and-curly apostrophes, a missing final period — models do not produce these, and they are often the most decisive thing in the file.
- Zero findings is a real result and a weak one. Say so rather than reporting "clean".

## What tends to be true, when it is true

The pattern worth looking for is not "which sentences are flagged" but **what kind of sentence is flagged**. In mixed-authorship text the machine-leaning passages are usually the ones that *generalise* — naming a pattern, stating a principle, managing a relationship — while the human-leaning ones are the *specific* ones: a number someone measured, a named person, a particular grievance. When you see that split, say it. It is more informative than any score.

## Never

- Give a percentage, a confidence, or a verdict about a person.
- Report a document-level number without saying which segments drove it.
- Report a multi-reader consensus density without the author's baseline beside it.
- Use this to help someone evade detection. The package exists to describe text, and its sibling `deslop` exists to make writing *good*, not to launder it.
