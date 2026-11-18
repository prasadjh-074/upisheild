/** Reusable typed HTML component. All record text is escaped before rendering. */
namespace UPIShieldComponents {
  const C = UPIShieldCore,
    h = C.escape,
    n = C.number;
  export interface TableOptions {
    limit?: number;
    page?: number;
    compact?: boolean;
    paginate?: boolean;
    context?: "explorer" | "alerts" | "live";
  }
  export interface Presenters {
    icon(name: string): string;
    chips(codes: string[]): string;
    empty(title: string, description: string): string;
  }
  export function candidateTable(
    rows: UPIShieldCore.Candidate[],
    presenters: Presenters,
    {
      limit = 25,
      page = 1,
      compact = false,
      paginate = true,
      context = "explorer",
    }: TableOptions = {},
  ): string {
    const { icon, chips, empty } = presenters;
    const start = (page - 1) * limit,
      shown = rows.slice(start, start + limit);
    if (!shown.length)
      return empty(
        "No matching candidates",
        "Try adjusting filters, or wait for a producer to submit new evidence. No activity is simulated.",
      );
    return `<div class="table-scroll"><table><thead><tr><th>Candidate / account</th>${compact ? "" : "<th>Observed flow</th>"}<th class="table-number">Amount</th><th>Reported score</th><th>Reasons</th><th>Event time (UTC)</th><th><span class="sr-only">Inspect</span></th></tr></thead><tbody>${shown.map((r) => `<tr data-candidate-row="${r.id}"><td><button class="table-link mono" data-detail="${r.id}">#${r.id}</button><span class="secondary-line"><button class="table-link mono" data-account="${h(r.account_id)}">${h(r.account_id)}</button></span>${r.source_row_position != null ? `<span class="secondary-line">Source row ${h(r.source_row_position)}</span>` : ""}</td>${compact ? "" : `<td>${r.from_id && r.to_id ? `<span class="mono">${h(r.from_id)} → ${h(r.to_id)}</span>` : '<span class="muted">Endpoints not supplied</span>'}<span class="secondary-line">Producer-reported context</span></td>`}<td class="table-number mono">${h(C.amount(r.amount))}<span class="secondary-line">Currency not supplied</span></td><td class="mono">${h(C.score(r.model_score))}<span class="secondary-line">${r.model_score == null ? "No model score in payload" : "Model identity not reported"}</span></td><td>${chips(r.reason_codes)}</td><td class="mono">${h(new Date(r.event_timestamp * 1000).toISOString().slice(11, 19))}<span class="secondary-line">${h(new Date(r.event_timestamp * 1000).toISOString().slice(0, 10))}</span></td><td><button class="row-action" data-detail="${r.id}" aria-label="Inspect candidate ${r.id}">Inspect ${icon("arrow")}</button></td></tr>`).join("")}</tbody></table></div>${paginate ? `<div class="pagination"><span>${start + 1}–${start + shown.length} of ${n(rows.length)} retrieved records</span><div class="button-group"><button class="button secondary" data-page="-1" data-context="${context}" ${page <= 1 ? "disabled" : ""}>Previous</button><span>Page ${page} / ${Math.max(1, Math.ceil(rows.length / limit))}</span><button class="button secondary" data-page="1" data-context="${context}" ${start + limit >= rows.length ? "disabled" : ""}>Next</button></div></div>` : ""}`;
  }
}
