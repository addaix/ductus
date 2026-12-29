// Generated from this service's own OpenAPI by `ductus.http.export_client()`.
// Do not edit by hand: `python misc/generate_frontend_sources.py` rewrites it,
// and tests/test_generated_sources.py fails if this file and the Python disagree.

export interface GaugeParams {
  source: string;
  format?: string;
  segmenter?: string;
  detectors?: string | string[] | null;
  judgments?: string | string[] | null;
  k?: number;
  baseline?: string | Record<string, any> | null;
  out?: string | null;
  title?: string | null;
}

export interface BaselineParams {
  sources: string[];
  judgments_dir?: string | null;
  k?: number;
  format?: string;
  out?: string | null;
}

export interface CompareParams {
  source: string;
  readers: string | string[];
  format?: string;
  segmenter?: string;
}

export interface DetectorsParams {

}

export interface ProvidersParams {

}

export interface SegmentersParams {

}

export interface TellsParams {
  tier?: string | null;
}

export interface Would_sendParams {
  source: string;
  service: string;
}

/**
 * Generated API client
 */
export class DuctusClient {
  private baseUrl: string;

  constructor(baseUrl: string = '') {
    this.baseUrl = baseUrl;
  }

  /**
   * Gauge how machine-written a text reads, and render the result.
   *
   * ``source`` is a file path, a literal string, or ``-`` for stdin.
   * ``format`` is one of markdown, json, html. ``detectors`` is a comma-separated
   * subset of the available detectors, where ``default`` stands for the default ones.
   * Naming an outside service (``default,pangram``) sends the whole text to that company;
   * it is refused unless the user has switched the service on in their own configuration,
   * and :func:`would_send` shows what would go. ``title`` overrides the heading of the
   * markdown and html renderings (each has its own default). ``judgments`` is a path to a
   * JSON file of an agent's own readings, folded in alongside the deterministic ones. With
   * ``out``, the result is written there and a one-line summary is returned.
   *
   * Give ``judgments`` several times -- one file per independent reader -- and what is
   * folded in is no longer each reader's flags but the sentences at least ``k`` readers
   * flag; the report shows each reader's count and that consensus per 1,000 words.
   * ``baseline`` is the output of :func:`baseline` on reference texts (a path, the
   * JSON text, or the parsed dict), shown beside the consensus; a previous reading's
   * ``meta["readers"]`` works too, as a one-text baseline.
   *
   * >>> gauge("Sent it Friday. Two sites, not five.").splitlines()[0]
   * '# Reading'
   */
  async gauge(source: string, format?: string, segmenter?: string, detectors?: string | string[] | null, judgments?: string | string[] | null, k?: number, baseline?: string | Record<string, any> | null, out?: string | null, title?: string | null): Promise<string> {
    let url = `${this.baseUrl}/gauge`;
    const data = { source, format, segmenter, detectors, judgments, k, baseline, out, title };
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
    if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
    return await response.json() as string;
  }

  /**
   * The multi-reader consensus density on reference texts, to read a new text beside.
   *
   * ``sources`` are files -- typically the author's own writing from before the
   * question arose. Each one's readers are found by name: ``<stem>.*.json`` in
   * ``judgments_dir`` (default: beside the file), or ``<stem>/*.json`` under it. Every
   * text needs at least ``k`` readers.
   *
   * The result pools the texts by words and keeps the per-text spread; pass the JSON to
   * ``gauge(baseline=...)`` so a report can say *next to this author's own writing*
   * instead of giving a bare number. ``format`` is json or markdown. Quotes from the
   * reference texts are not included -- only counts.
   *
   * It works on files only, so over HTTP (which refuses server paths) it always
   * refuses; it is for the CLI, a local MCP host, and the library.
   */
  async baseline(sources: string[], judgments_dir?: string | null, k?: number, format?: string, out?: string | null): Promise<string> {
    let url = `${this.baseUrl}/baseline`;
    const data = { sources, judgments_dir, k, format, out };
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
    if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
    return await response.json() as string;
  }

  /**
   * Put one text to several readers and show what each said, side by side.
   *
   * ``readers`` is a comma-separated list of providers (see :func:`providers`): outside
   * services such as ``pangram`` or ``gptzero``, and detectors such as ``classifier`` or
   * ``binoculars``. ductus's own deterministic reading is always the first row, and the
   * only one that is a verdict. An outside service is asked only if you have switched
   * it on, exactly as in :func:`gauge`; one that is not is listed with what is missing,
   * and nothing is sent to it. ``format`` is markdown or json.
   *
   * >>> print(compare("Sent it Friday. Two sites, not five.", "").splitlines()[0])
   * # Side by side
   */
  async compare(source: string, readers: string | string[], format?: string, segmenter?: string): Promise<string> {
    let url = `${this.baseUrl}/compare`;
    const data = { source, readers, format, segmenter };
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
    if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
    return await response.json() as string;
  }

  /**
   * The available detectors and what each one looks at.
   *
   * >>> {d["name"] for d in detectors()} == set(DETECTORS)
   * True
   */
  async detectors(): Promise<Record<string, string>[]> {
    let url = `${this.baseUrl}/detectors`;
    const response = await fetch(url, { method: 'POST' });
    if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
    return await response.json() as Record<string, string>[];
  }

  /**
   * Every reader ductus can put to a text, where it runs, and what it would take.
   *
   * The facade's registry, in one list: the detectors that run here (``kind``:
   * ``here``, or ``local model`` for those that need the ``[local]`` extra), and the
   * outside services, with their host, price, what they keep, what they return, and,
   * from your own command line or Python only, whether you have switched them on and
   * whether a key is set (never the key).
   *
   * >>> by_kind = {p["name"]: p["kind"] for p in providers()}
   * >>> "switched_on" in next(p for p in providers() if p["name"] == "pangram")
   * False
   * >>> by_kind["tells"], by_kind["classifier"], by_kind["pangram"]
   * ('here', 'local model', 'outside service')
   */
  async providers(): Promise<Record<string, any>[]> {
    let url = `${this.baseUrl}/providers`;
    const response = await fetch(url, { method: 'POST' });
    if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
    return await response.json() as Record<string, any>[];
  }

  /**
   * The available ways of cutting the text into scored units.
   *
   * >>> segmenters()
   * ['paragraph', 'sentence', 'document']
   */
  async segmenters(): Promise<string[]> {
    let url = `${this.baseUrl}/segmenters`;
    const response = await fetch(url, { method: 'POST' });
    if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
    return await response.json() as string[];
  }

  /**
   * The tells catalogue, optionally filtered to one tier (E, W or S).
   *
   * >>> len(tells()) > 10
   * True
   * >>> {t["tier"] for t in tells(tier="E")}
   * {'E'}
   */
  async tells(tier?: string | null): Promise<Record<string, any>[]> {
    let url = `${this.baseUrl}/tells`;
    const data = { tier };
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
    if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
    return await response.json() as Record<string, any>[];
  }

  /**
   * Show exactly what an outside service would be sent, and the cost. Sends nothing.
   *
   * ``source`` is a file path, a literal string, or ``-`` for stdin, as in :func:`gauge`.
   * ``service`` is the outside service to ask about, for example ``pangram``. The answer
   * has the address, the whole request body, the word count, the estimated cost, what the
   * service keeps, and ``missing``: whatever still stops the text from being sent.
   *
   * >>> shown = would_send("word " * 120, "pangram")
   * >>> shown["sent"], shown["n_words"], shown["estimated_cost_usd"]
   * (False, 120, 0.1)
   */
  async would_send(source: string, service: string): Promise<Record<string, any>> {
    let url = `${this.baseUrl}/would_send`;
    const data = { source, service };
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
    if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
    return await response.json() as Record<string, any>;
  }

}
