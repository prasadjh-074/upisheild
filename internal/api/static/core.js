"use strict";
/** Pure, typed candidate domain and API helpers. No scoring or financial actions. */
var UPIShieldCore;
(function (UPIShieldCore) {
    UPIShieldCore.MAX_RETAINED = 1000;
    UPIShieldCore.number = (value, digits = 0) => value == null || !Number.isFinite(value)
        ? "Unavailable"
        : new Intl.NumberFormat("en-US", {
            maximumFractionDigits: digits,
            minimumFractionDigits: digits,
        }).format(value);
    UPIShieldCore.percent = (value, digits = 2) => value == null ? "Undefined" : UPIShieldCore.number(value * 100, digits) + "%";
    const amountFormatter = new Intl.NumberFormat("en-US", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 8,
    });
    UPIShieldCore.amount = (value) => value !== 0 && Math.abs(value) < 1e-8
        ? value.toExponential(4)
        : amountFormatter.format(value);
    UPIShieldCore.money = (value) => UPIShieldCore.amount(value) + " units";
    UPIShieldCore.score = (value) => value == null || !Number.isFinite(value)
        ? "Not supplied"
        : value.toFixed(4);
    function date(value) {
        if (value == null)
            return "Not supplied";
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
    UPIShieldCore.date = date;
    function duration(seconds) {
        if (!Number.isFinite(seconds))
            return "Unavailable";
        return seconds >= 86400
            ? UPIShieldCore.number(seconds / 86400, 2) + " days"
            : seconds >= 3600
                ? UPIShieldCore.number(seconds / 3600, 2) + " h"
                : UPIShieldCore.number(seconds / 60, 1) + " min";
    }
    UPIShieldCore.duration = duration;
    function escape(value) {
        return String(value ?? "").replace(/[&<>"']/g, (c) => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;",
        })[c]);
    }
    UPIShieldCore.escape = escape;
    function family(code) {
        if (code.startsWith("FANIN_"))
            return "FANIN";
        if (code.startsWith("FANOUT_"))
            return "FANOUT";
        if (code.startsWith("PASSTHRU_"))
            return "PASSTHRU";
        if (code.startsWith("HOLD_"))
            return "HOLD";
        if (code.startsWith("CYCLE_"))
            return "CYCLE";
        if (code.startsWith("CHAIN_"))
            return "CHAIN";
        if (code.startsWith("ML_"))
            return "ML";
        return "OTHER";
    }
    UPIShieldCore.family = family;
    UPIShieldCore.familyLabels = {
        FANIN: "Fan-in",
        FANOUT: "Fan-out",
        PASSTHRU: "Pass-through",
        HOLD: "Short holding",
        CYCLE: "Temporal cycle",
        CHAIN: "Forwarding chain",
        ML: "ML reason code",
        OTHER: "Other reason",
    };
    function reason(code) {
        const f = family(code), n = code.match(/\d+/)?.[0];
        const desc = {
            FANIN: `Producer reports ${n ?? "multiple"} inbound peers${code.endsWith("_6H") ? " within six hours" : ""}. Supporting transfers may be outside retained candidate evidence.`,
            FANOUT: `Producer reports ${n ?? "multiple"} outbound peers. This pattern is also possible in legitimate activity.`,
            PASSTHRU: `Producer-reported outgoing/incoming ratio rounded to ${n ?? "an unspecified"}%. Currency totals are not included in this payload.`,
            HOLD: `Producer-reported holding interval: ${n ?? "unspecified"} minutes. The underlying credit history is not included.`,
            CYCLE: `Producer reports a ${n ?? "bounded"}-transfer temporal cycle. The candidate feed may not contain every supporting edge.`,
            CHAIN: `Producer reports a ${n ?? "bounded"}-transfer forwarding chain. Supporting path reconstruction is not available from reason codes alone.`,
            ML: "Behavioural reason supplied by the producer. Model identity and feature attribution are not included; this is not proof of guilt.",
            OTHER: "Producer-supplied explanation. No independent verification or financial action is implied.",
        };
        return { title: UPIShieldCore.familyLabels[f], description: desc[f] };
    }
    UPIShieldCore.reason = reason;
    function active(flag, now = Date.now()) {
        return (Boolean(flag?.account_id) &&
            Number.isFinite(flag.id) &&
            Date.parse(flag.expires_at) > now);
    }
    UPIShieldCore.active = active;
    function filter(rows, f, now = Date.now()) {
        const query = (f.query ?? "").trim().toLowerCase();
        const selected = rows.filter((r) => {
            if (!active(r, now))
                return false;
            if (query &&
                ![
                    r.account_id,
                    r.from_id,
                    r.to_id,
                    r.id,
                    r.source_row_position,
                    ...r.reason_codes,
                ].some((v) => String(v ?? "")
                    .toLowerCase()
                    .includes(query)))
                return false;
            if (f.family &&
                f.family !== "all" &&
                !r.reason_codes.some((c) => family(c) === f.family))
                return false;
            if (f.score === "supplied" && r.model_score == null)
                return false;
            if (f.score === "missing" && r.model_score != null)
                return false;
            if (f.min !== undefined && f.min !== "" && r.amount < Number(f.min))
                return false;
            if (f.max !== undefined && f.max !== "" && r.amount > Number(f.max))
                return false;
            if (f.window && Date.parse(r.detection_time) < now - f.window * 1000)
                return false;
            if (f.from && r.event_timestamp < utcInput(f.from))
                return false;
            if (f.until && r.event_timestamp > utcInput(f.until))
                return false;
            return true;
        });
        return selected.sort((a, b) => f.sort === "amount"
            ? b.amount - a.amount
            : f.sort === "score"
                ? (b.model_score ?? -1) - (a.model_score ?? -1) || b.id - a.id
                : f.sort === "event"
                    ? b.event_timestamp - a.event_timestamp
                    : b.id - a.id);
    }
    UPIShieldCore.filter = filter;
    function utcInput(value) {
        return Date.parse(value.endsWith("Z") ? value : value + "Z") / 1000;
    }
    UPIShieldCore.utcInput = utcInput;
    function aggregate(rows) {
        const accounts = new Set(), participants = new Set();
        const reasons = {};
        const arrivals = {};
        let scores = 0, explicit = 0;
        for (const r of rows) {
            accounts.add(r.account_id);
            if (r.from_id)
                participants.add(r.from_id);
            if (r.to_id)
                participants.add(r.to_id);
            if (r.from_id && r.to_id)
                explicit++;
            if (r.model_score != null)
                scores++;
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
    UPIShieldCore.aggregate = aggregate;
    function account(rows, id) {
        const related = rows.filter((r) => r.account_id === id || r.from_id === id || r.to_id === id);
        const incoming = related.filter((r) => r.to_id === id), outgoing = related.filter((r) => r.from_id === id);
        const peers = new Map();
        for (const r of related) {
            const peer = r.from_id === id ? r.to_id : r.to_id === id ? r.from_id : undefined;
            if (peer && peer !== id)
                peers.set(peer, (peers.get(peer) ?? 0) + 1);
        }
        return {
            related,
            incoming,
            outgoing,
            peers: [...peers].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])),
            flagged: related.filter((r) => r.account_id === id),
        };
    }
    UPIShieldCore.account = account;
    function csv(rows) {
        const cell = (v) => {
            let s = String(v ?? "");
            if (/^[=+\-@\t\r]/.test(s))
                s = "'" + s;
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
    UPIShieldCore.csv = csv;
    async function request(url, timeout = 6000) {
        const ctrl = new AbortController(), timer = setTimeout(() => ctrl.abort(), timeout);
        try {
            const response = await fetch(url, {
                headers: { Accept: "application/json" },
                cache: "no-store",
                signal: ctrl.signal,
            });
            if (!response.ok)
                throw new Error(`Request failed (${response.status})`);
            return (await response.json());
        }
        catch (error) {
            if (error instanceof DOMException && error.name === "AbortError")
                throw new Error("Request timed out");
            throw error;
        }
        finally {
            clearTimeout(timer);
        }
    }
    UPIShieldCore.request = request;
    function graphElements(g) {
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
                    label: UPIShieldCore.number(e.amount, 0) + " units",
                    candidateID: e.candidate_id,
                    reasons: e.reason_codes,
                },
            })),
        ];
    }
    UPIShieldCore.graphElements = graphElements;
})(UPIShieldCore || (UPIShieldCore = {}));
