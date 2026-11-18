/** Pure, typed candidate domain and API helpers. No scoring or financial actions. */
namespace UPIShieldCore {
  export interface Candidate {
    id: number;
    account_id: string;
    from_id?: string;
    to_id?: string;
    amount: number;
    model_score?: number | null;
    source_row_position?: number | null;
    event_timestamp: number;
    detection_timestamp: number;
    flag_availability_timestamp: number;
    detection_time: string;
    expires_at: string;
    reason_codes: string[];
    decision: string;
    release_status: string;
  }
  export interface Health {
    status: string;
    store: string;
    recent_flags: number;
    dropped_events: number;
    history_evictions: number;
    subscribers: number;
    automated_actions_allowed: boolean;
  }
  export interface Filters {
    query?: string;
    family?: string;
    score?: string;
    min?: string;
    max?: string;
    from?: string;
    until?: string;
    window?: number;
    sort?: string;
  }
  export interface GraphNode {
    id: string;
    has_candidate: boolean;
  }
  export interface GraphEdge {
    id: string;
    candidate_id: number;
    source: string;
    target: string;
    amount: number;
    currency: null;
    event_timestamp: number;
    received_at: string;
    reason_codes: string[];
  }
  export interface GraphResponse {
    nodes: GraphNode[];
    edges: GraphEdge[];
    time_basis: string;
    window_seconds: number;
    until: number;
    scanned_candidates: number;
    missing_endpoint_candidates: number;
    omitted_edges: number;
    truncated: boolean;
    max_nodes: number;
    manual_review_only: boolean;
    scope: string;
  }
  export const MAX_RETAINED = 1000;
  export const number = (
    value: number | null | undefined,
    digits = 0,
  ): string =>
    value == null || !Number.isFinite(value)
      ? "Unavailable"
      : new Intl.NumberFormat("en-US", {
          maximumFractionDigits: digits,
          minimumFractionDigits: digits,
        }).format(value);
  export const percent = (
    value: number | null | undefined,
    digits = 2,
  ): string =>
    value == null ? "Undefined" : number(value * 100, digits) + "%";
  const amountFormatter = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 8,
  });
  export const amount = (value: number): string =>
    value !== 0 && Math.abs(value) < 1e-8
      ? value.toExponential(4)
      : amountFormatter.format(value);
  export const money = (value: number): string => amount(value) + " units";
  export const score = (value: number | null | undefined): string =>
    value == null || !Number.isFinite(value)
      ? "Not supplied"
      : value.toFixed(4);
  export function date(value: string | number | undefined): string {
    if (value == null) return "Not supplied";
    const d = new Date(typeof value === "number" ? value * 1000 : value);
    return Number.isNaN(d.valueOf())
      ? "Invalid time"
      : new Intl.DateTimeFormat("en-GB", {
          timeZone: "UTC",
          day: "2-digit",
          month: "short",
          year: "numeric",
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
          hour12: false,
        }).format(d) + " UTC";
  }
  export function duration(seconds: number): string {
    if (!Number.isFinite(seconds)) return "Unavailable";
    return seconds >= 86400
      ? number(seconds / 86400, 2) + " days"
      : seconds >= 3600
        ? number(seconds / 3600, 2) + " h"
        : number(seconds / 60, 1) + " min";
  }
  export function escape(value: unknown): string {
    return String(value ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c]!,
    );
  }
  export function family(code: string): string {
    if (code.startsWith("FANIN_")) return "FANIN";
    if (code.startsWith("FANOUT_")) return "FANOUT";
    if (code.startsWith("PASSTHRU_")) return "PASSTHRU";
    if (code.startsWith("HOLD_")) return "HOLD";
    if (code.startsWith("CYCLE_")) return "CYCLE";
    if (code.startsWith("CHAIN_")) return "CHAIN";
    if (code.startsWith("ML_")) return "ML";
    return "OTHER";
  }
  export const familyLabels: Record<string, string> = {
    FANIN: "Fan-in",
    FANOUT: "Fan-out",
    PASSTHRU: "Pass-through",
    HOLD: "Short holding",
    CYCLE: "Temporal cycle",
    CHAIN: "Forwarding chain",
    ML: "ML reason code",
    OTHER: "Other reason",
  };
  export function reason(code: string): { title: string; description: string } {
    const f = family(code),
      n = code.match(/\d+/)?.[0];
    const desc: Record<string, string> = {
      FANIN: `Producer reports ${n ?? "multiple"} inbound peers${code.endsWith("_6H") ? " within six hours" : ""}. Supporting transfers may be outside retained candidate evidence.`,
      FANOUT: `Producer reports ${n ?? "multiple"} outbound peers. This pattern is also possible in legitimate activity.`,
      PASSTHRU: `Producer-reported outgoing/incoming ratio rounded to ${n ?? "an unspecified"}%. Currency totals are not included in this payload.`,
      HOLD: `Producer-reported holding interval: ${n ?? "unspecified"} minutes. The underlying credit history is not included.`,
      CYCLE: `Producer reports a ${n ?? "bounded"}-transfer temporal cycle. The candidate feed may not contain every supporting edge.`,
      CHAIN: `Producer reports a ${n ?? "bounded"}-transfer forwarding chain. Supporting path reconstruction is not available from reason codes alone.`,
      ML: "Behavioural reason supplied by the producer. Model identity and feature attribution are not included; this is not proof of guilt.",
      OTHER:
        "Producer-supplied explanation. No independent verification or financial action is implied.",
    };
    return { title: familyLabels[f], description: desc[f] };
  }
  export function active(flag: Candidate, now = Date.now()): boolean {
    return (
      Boolean(flag?.account_id) &&
      Number.isFinite(flag.id) &&
      Date.parse(flag.expires_at) > now
    );
  }
  export function filter(
    rows: Candidate[],
    f: Filters,
    now = Date.now(),
  ): Candidate[] {
    const query = (f.query ?? "").trim().toLowerCase();
    const selected = rows.filter((r) => {
      if (!active(r, now)) return false;
      if (
        query &&
        ![
          r.account_id,
          r.from_id,
          r.to_id,
          r.id,
          r.source_row_position,
          ...r.reason_codes,
        ].some((v) =>
          String(v ?? "")
            .toLowerCase()
            .includes(query),
        )
      )
        return false;
      if (
        f.family &&
        f.family !== "all" &&
        !r.reason_codes.some((c) => family(c) === f.family)
      )
        return false;
      if (f.score === "supplied" && r.model_score == null) return false;
      if (f.score === "missing" && r.model_score != null) return false;
      if (f.min !== undefined && f.min !== "" && r.amount < Number(f.min))
        return false;
      if (f.max !== undefined && f.max !== "" && r.amount > Number(f.max))
        return false;
      if (f.window && Date.parse(r.detection_time) < now - f.window * 1000)
        return false;
      if (f.from && r.event_timestamp < utcInput(f.from)) return false;
      if (f.until && r.event_timestamp > utcInput(f.until)) return false;
      return true;
    });
    return selected.sort((a, b) =>
      f.sort === "amount"
        ? b.amount - a.amount
        : f.sort === "score"
          ? (b.model_score ?? -1) - (a.model_score ?? -1) || b.id - a.id
          : f.sort === "event"
            ? b.event_timestamp - a.event_timestamp
            : b.id - a.id,
    );
  }
  export function utcInput(value: string): number {
    return Date.parse(value.endsWith("Z") ? value : value + "Z") / 1000;
  }
  export function aggregate(rows: Candidate[]) {
    const accounts = new Set<string>(),
      participants = new Set<string>();
    const reasons: Record<string, number> = {};
    const arrivals: Record<string, number> = {};
    let scores = 0,
      explicit = 0;
    for (const r of rows) {
      accounts.add(r.account_id);
      if (r.from_id) participants.add(r.from_id);
      if (r.to_id) participants.add(r.to_id);
      if (r.from_id && r.to_id) explicit++;
      if (r.model_score != null) scores++;
      for (const fam of new Set(r.reason_codes.map(family)))
        reasons[fam] = (reasons[fam] ?? 0) + 1;
      const t = Date.parse(r.detection_time);
      if (Number.isFinite(t)) {
        const bucket = new Date(Math.floor(t / 60000) * 60000).toISOString();
        arrivals[bucket] = (arrivals[bucket] ?? 0) + 1;
      }
    }
    return {
      accounts: accounts.size,
      participants: participants.size,
      reasons,
      scores,
      explicit,
      arrivals: Object.entries(arrivals)
        .sort(([a], [b]) => a.localeCompare(b))
        .slice(-30),
    };
  }
  export function account(rows: Candidate[], id: string) {
    const related = rows.filter(
      (r) => r.account_id === id || r.from_id === id || r.to_id === id,
    );
    const incoming = related.filter((r) => r.to_id === id),
      outgoing = related.filter((r) => r.from_id === id);
    const peers = new Map<string, number>();
    for (const r of related) {
      const peer =
        r.from_id === id ? r.to_id : r.to_id === id ? r.from_id : undefined;
      if (peer && peer !== id) peers.set(peer, (peers.get(peer) ?? 0) + 1);
    }
    return {
      related,
      incoming,
      outgoing,
      peers: [...peers].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])),
      flagged: related.filter((r) => r.account_id === id),
    };
  }
  export function csv(rows: Candidate[]): string {
    const cell = (v: unknown) => {
      let s = String(v ?? "");
      if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;
      return '"' + s.replace(/"/g, '""') + '"';
    };
    const headers = [
      "CandidateID",
      "AccountID",
      "Sender",
      "Receiver",
      "EventTimeUTC",
      "ReceivedTimeUTC",
      "AmountSourceUnits",
      "Currency",
      "PaymentFormat",
      "ReportedModelScore",
      "SourceRowPosition",
      "ReasonCodes",
      "Decision",
      "ReleaseStatus",
    ];
    return [
      headers,
      ...rows.map((r) => [
        r.id,
        r.account_id,
        r.from_id ?? "",
        r.to_id ?? "",
        new Date(r.event_timestamp * 1000).toISOString(),
        r.detection_time,
        r.amount,
        "Not supplied",
        "Not supplied",
        r.model_score ?? "",
        r.source_row_position ?? "",
        r.reason_codes.join(";"),
        r.decision,
        r.release_status,
      ]),
    ]
      .map((row) => row.map(cell).join(","))
      .join("\r\n");
  }
  export async function request<T>(url: string, timeout = 6000): Promise<T> {
    const ctrl = new AbortController(),
      timer = setTimeout(() => ctrl.abort(), timeout);
    try {
      const response = await fetch(url, {
        headers: { Accept: "application/json" },
        cache: "no-store",
        signal: ctrl.signal,
      });
      if (!response.ok) throw new Error(`Request failed (${response.status})`);
      return (await response.json()) as T;
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError")
        throw new Error("Request timed out");
      throw error;
    } finally {
      clearTimeout(timer);
    }
  }
  export function graphElements(g: GraphResponse) {
    return [
      ...g.nodes.map((n) => ({
        data: { id: n.id, label: n.id, hasCandidate: n.has_candidate },
        classes: n.has_candidate ? "candidate" : "observed",
      })),
      ...g.edges.map((e) => ({
        data: {
          id: e.id,
          source: e.source,
          target: e.target,
          label: number(e.amount, 0) + " units",
          candidateID: e.candidate_id,
          reasons: e.reason_codes,
        },
      })),
    ];
  }
}
