# Outside detection services: which one, at what cost, and what they keep

**As of 23 December 2026.** Prices and policies are from each vendor's own pages on that date unless the text says otherwise. No account was opened, nothing was bought and no text was sent to any service to write this, so nothing here is a measurement by this package.

## The answer

**Use Pangram, if you use one.** In all four independent tests found it makes the fewest false accusations or ties for the fewest, and that is the error this package weighs most heavily. It is one of the two services in the most recent independent study of commercial detectors that looked at non-native writers. It returns a coarse label for each passage, so nothing has to be done with a probability. An individual can buy it with prepaid credit from $5, with no subscription.

**Its weak points are real.** It keeps the text you send until you ask for its deletion or 365 days after your license expires, whichever comes first [4], and it costs the most per word. If the text must not be stored, do not send it to Pangram on an ordinary account.

**The runner-up is GPTZero**, when not storing the text decides the matter or when you check more than about 90,000 words a month. Check the training setting in your own account first: the company changed owner in 2026 and its policies currently disagree with each other (below).

**The third candidate is Sapling**, which has the best retention switch and the lowest price. It is ruled out for now by false accusations: about 18% of human documents in the one large independent test found.

`ductus` ships adapters for Pangram and, since 29 December 2026, GPTZero (`../provider-facade-decision.md`). Both are off by default; the README says how one is switched on and what then leaves the machine.

## The services side by side

| Service | An individual can use the API | Price per 1,000 words | Least you can spend | Is the text kept? | Used for training? | Result per passage |
|---|---|---|---|---|---|---|
| **Pangram** [1–6] | yes | $0.50 ($0.05 per started 100 words; 20% less in bulk) | $5 prepaid (the suggested amounts start at $25) | **yes, until you ask for its deletion or 365 days after your license expires, whichever comes first**; zero retention only on a custom enterprise plan | no | yes: label, coarse confidence band, offsets |
| **GPTZero** [7–11] | yes | about $0.15 (third-party figure [11]) | about $45 a month (third-party figure [11]) | API page: no, on any plan | API page: never; the parent company's policy: yes, unless switched off | yes: per sentence and paragraph |
| **Sapling** [12–15] | yes | about $0.03 ($5 per million characters) | $5 once | 3-day cache, or not at all with `zero_retention: true` on the request | "only to improve the Service" unless zero retention is set | yes: per sentence and per token, with offsets |
| **Originality.ai** [16–18] | on the $179-a-month plan | about $0.12 | $179 a month ($136.58 a month paid yearly) | yes | yes, unless you opt out | partly |
| **Winston AI** [19–21] | yes; 2,000 free credits | about $0.06 | $18 a month ($10 a month paid yearly) | while the report exists, then 30 days, and up to 90 days in backups | only if you opt in | yes: per sentence |
| **Copyleaks** [22–24] | yes | not verified | not verified | not verified | not verified | yes: a label and offsets for each section [22] |

Three gaps in that table, stated rather than filled in. GPTZero's price table is drawn by the page's own script and could not be read, so its price is a third party's, checked by them on 3 December 2026 [11]. Copyleaks' main site refuses automated reading, so only its documentation was read, and its price, retention and use for training are marked not verified. Per-word prices for services that bill by character assume five to six characters a word.

## Where the text goes, and for how long

**Pangram** stores submitted text in the United States (AWS, US East, with backups in US West) and says it does not train on it [4–6]. It keeps a text until you ask for its deletion or 365 days after your license expires, whichever comes first [4]; you can also delete single texts from your history. Its privacy policy adds that content is deleted within 30 days of an account being closed [6]. Zero data retention exists only on a custom enterprise plan [5]. It offers a standard data processing agreement and EU standard contractual clauses, and lists SOC 2 Type II [6].

**GPTZero** says on its developer page that documents sent to the API "are not stored or collected on any plan, and are never used to train models" [7]. Its own May 2026 policy says API text is not stored by default [9]. Superhuman announced in June 2026 that it was buying GPTZero [10], and the policy now covering it says user content trains models unless you switch that off in the account settings [8]. Until those pages agree, check the setting in the account rather than relying on either one.

**Sapling** has the cleanest control found: `zero_retention: true` on each request means the text is not cached, not sampled and not logged [12]. Without it, text is cached for three days and may be used to improve the service [12, 14]. It is hosted in the United States [14] and states GDPR compliance and SOC 2 Type II certification [15].

**Originality.ai** may train on scanned text unless you opt out, and some features pass text on to OpenAI, which can hold it for up to 30 days [17]. Its API documentation says accounts top up their credits automatically by default, on the saved payment method, which can be changed in the account settings [18].

**Winston AI** keeps text while its report exists, for 30 days after you delete the report, and up to 90 days in backups [20].

**Copyleaks** documents an EU site with servers in Germany [23], the only EU-hosted option found. Its retention terms could not be read.

## How often they are wrong

What matters most here is the false accusation: human writing called machine-written. Vendor accuracy claims are left out of this section.

| Independent test | What it used | False accusations | Missed machine text |
|---|---|---|---|
| **Epoch AI**, July 2026 [25, 26] | 495 human passages; AI text told to imitate a style | Pangram 0, GPTZero 0 (90% interval up to 0.54%), Originality.ai 19 (3.8%) | Pangram 10.1%, GPTZero 10.8%, Originality.ai 17.9% |
| **Isley, Gaebler and Goel**, September 2026 [27] | about 7,500 real applications, with essays from before ChatGPT as the human control | Pangram "AI" 0.3% of applicants, GPTZero high-confidence "AI" 0.8% | no ground truth for later essays |
| **Jabarian and Imas**, University of Chicago, August 2025 [28] | human and AI passages in six genres | by genre: Pangram 0–0.75%, Originality.ai 0–2.2%, GPTZero 0–2.4% | Pangram was the only one to hold false accusations to 0.5% without losing detection |
| **Vals AI**, September 2026 [29] | private human documents and model rewrites of them | Pangram 0, GPTZero 0, Originality.ai 1.2%, Copyleaks 1.2%, Sapling 17.8% | balanced accuracy: Originality.ai 94.1, Pangram 93.9, GPTZero 78.1, Sapling 77.5, Copyleaks 64.6 |

**Non-native writers.** The well-known result is that seven detectors flagged 61.3% of non-native TOEFL essays in 2023 [30]. The best recent evidence is a footnote in Isley, Gaebler and Goel: "we find no evidence of a differential false positive rate for international applicants or for TOEFL and IELTS takers" [27]. It is about that paper's own detection, which is mainly GPTZero; Pangram was its robustness check, and the footnote gives no separate figure for either. So it is encouraging for GPTZero, weaker evidence for Pangram, and says nothing about any other product. It also covers one kind of text, applications to study, by people whose English was good enough to apply. The rest of the field is uneven: a 2026 study of 135,389 pairs of non-native academic manuscripts found false-accusation rates from 0% to 100% across 13 detectors, none of them commercial [31]. Vendors' own claims about non-native writers are not independent, and are not used here.

**"Mixed" verdicts are where the accusations hide.** The low rates above count only the firm "AI" label. Counting "mixed" or lower-confidence labels as accusations raised the false-positive rate a great deal for both products [27]. This is why the adapter treats Pangram's "AI-Assisted" as evidence in neither direction, and drops labels the service itself gives low confidence.

**The versions move.** Epoch tested Pangram 3.3.2; the API now serves version 4. Every figure here describes a version that may already have been replaced, which is why a report names the version that answered.

**No detector survives a determined writer**, and none of these studies says otherwise: about one in ten style-imitating passages got past the best two [25, 26].

## Something better than all of them?

On the Vals AI benchmark, two general language models asked to classify the text scored above every dedicated product: 98.4 and 95.8 balanced accuracy, against 94.1 for the best product [29]. That is one benchmark, on private data, so it is a reason to watch and not yet a reason to switch. `ductus` already has that route: the shipped agent skills have a model read the text and record what it saw, with quotes (`--judgments`). It gives reasons, which no service in the table does. It also sends the text to whoever runs that model, so it is not a private alternative.

## Why these three and not the others

- **Pangram**: fewest false accusations, or tied for fewest, in all four tests; usable labels, no subscription. Costs: storage and price.
- **GPTZero**: equally careful in two of the four tests, does not store API text by its own account, cheaper in volume. Costs: a monthly plan, unsettled policy, and it missed 44% of the rewrites in the Vals AI test [29].
- **Sapling**: the only one where a request itself can switch retention off, and about a fifteenth of Pangram's price. Cost: a false-accusation rate this package cannot stand behind.
- **Originality.ai**: 3.8% false accusations in Epoch's test, a high minimum spend, and training on by default.
- **Winston AI**: no independent evidence found, either way.
- **Copyleaks**: the lowest score in the Vals AI test, because it missed 70% of the rewrites [29], and terms that could not be read. Worth another look if EU hosting is a requirement.

## What this means for a reading

An outside label is one more opinion, from a system that gives no reasons. `ductus` turns it into an ordinary signal, capped at the weight of its own model-based detectors, and never repeats the service's probability ([why-no-percentage.md](../why-no-percentage.md)). The signal weighs in the passage it is about and never in the document verdict, because one label over a whole text would otherwise decide that verdict alone. The false-accusation rates measured for `ductus` do not cover any outside service, and the report says so. Before one could be more than an opt-in, it would have to be measured on this package's own corpora, which means sending them out and paying for it: about $0.50 for each 1,000 words.

## REFERENCES

[1] [Pangram. Pricing](https://www.pangram.com/pricing). Read 23 Dec 2026.

[2] [Pangram. AI detection API](https://www.pangram.com/solutions/api). Read 23 Dec 2026.

[3] [Pangram. API reference: AI detection](https://docs.pangram.com/api-reference/ai-detection). Read 23 Dec 2026.

[4] [Pangram. How does Pangram store my data?](https://www.pangram.com/knowledge-hub/how-does-pangram-store-my-data) Read 23 Dec 2026.

[5] [Pangram. Can Pangram not store my data?](https://www.pangram.com/knowledge-hub/can-pangram-not-store-my-data) Read 23 Dec 2026.

[6] [Pangram. Privacy policy](https://www.pangram.com/privacy-policy) and [trust center](https://trust.pangram.com). Read 23 Dec 2026.

[7] [GPTZero. Developers](https://gptzero.me/developers). Read 23 Dec 2026.

[8] [Superhuman. Privacy policy](https://superhuman.com/legal/privacy-policy). Read 23 Dec 2026.

[9] [GPTZero. Privacy policy of 20 May 2026](https://gptzero.me/privacy-policy-2026-05-20.html). Read 23 Dec 2026.

[10] [Superhuman. Superhuman to acquire GPTZero](https://blog.superhuman.com/superhuman-to-acquire-gptzero/). 23 Jun 2026.

[11] [ToolColumn. GPTZero subscription vs API pricing](https://www.toolcolumn.com/learn/gptzero-subscription-vs-api-pricing). Checked by its authors 3 Dec 2026. Third party.

[12] [Sapling. AI detector API](https://sapling.ai/docs/api/detector). Read 23 Dec 2026.

[13] [Sapling. Pricing](https://sapling.ai/pricing). Read 23 Dec 2026.

[14] [Sapling. Privacy](https://sapling.ai/privacy). Read 23 Dec 2026.

[15] [Sapling. Security](https://sapling.ai/security). Read 23 Dec 2026.

[16] [Originality.ai. Pricing](https://originality.ai/pricing). Read 23 Dec 2026.

[17] [Originality.ai. Privacy policy](https://originality.ai/privacy-policy). Read 23 Dec 2026.

[18] [Originality.ai. API documentation](https://docs.originality.ai). Read 23 Dec 2026.

[19] [Winston AI. Pricing](https://gowinston.ai/pricing/). Read 23 Dec 2026.

[20] [Winston AI. Privacy policy](https://gowinston.ai/privacy-policy/). Read 23 Dec 2026.

[21] [Winston AI. API documentation](https://docs.gowinston.ai). Read 23 Dec 2026.

[22] [Copyleaks. AI detector API](https://docs.copyleaks.com/concepts/products/ai-detector-api). Read 23 Dec 2026.

[23] [Copyleaks. Security overview](https://docs.copyleaks.com/concepts/security/overview). Read 23 Dec 2026.

[24] Copyleaks' pricing and privacy pages (copyleaks.com) refused automated reading on 23 Dec 2026.

[25] [Epoch AI. AI text detection challenges](https://epoch.ai/data-insights/ai-text-detection-challenges). Jul 2026.

[26] [Epoch AI. AI detectors' false negatives](https://epoch.ai/data-insights/ai-detectors-false-negatives). Jul 2026.

[27] [Isley, Gaebler, Goel. arXiv:2609.22549](https://arxiv.org/abs/2609.22549). Sep 2026.

[28] [Jabarian B, Imas A. BFI Working Paper 2025-116, University of Chicago](https://bfi.uchicago.edu/wp-content/uploads/2025/09/BFI_WP_2025-116.pdf). Aug 2025. The authors declare no conflicts of interest.

[29] [Vals AI. AI detection benchmark](https://www.vals.ai/research/ai-detection-benchmark). 30 Sep 2026.

[30] [Liang W, Yuksekgonul M, Mao Y, Wu E, Zou J. GPT detectors are biased against non-native English writers. *Patterns* 2023](https://arxiv.org/abs/2304.02819).

[31] [Park, Jeong, Kim. arXiv:2608.26710](https://arxiv.org/abs/2608.26710). Aug 2026.
