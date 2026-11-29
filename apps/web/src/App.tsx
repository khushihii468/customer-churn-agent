import { useState } from "react";

import { useApi } from "./api";
import type { BehaviorFeatures, CustomerRisk, DashboardSummary, RankedCustomers, ScoringRun } from "./types";

const PAGE_SIZE = 10;
const dayFormat = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" });
const countFormat = new Intl.NumberFormat("en-GB");
const moneyFormat = new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP" });
const signedMoney = new Intl.NumberFormat("en-GB", {
  style: "currency", currency: "GBP", signDisplay: "exceptZero",
});
const signedNumber = new Intl.NumberFormat("en-GB", {
  signDisplay: "exceptZero", minimumFractionDigits: 2, maximumFractionDigits: 2,
});
const featureRows: { key: keyof BehaviorFeatures; label: string; format: (value: number) => string }[] = [
  { key: "recency_days", label: "Time since last purchase", format: (value) => value + " days" },
  { key: "frequency_90d", label: "Purchases · last 90 days", format: (value) => countFormat.format(value) },
  { key: "monetary_90d_gbp", label: "Spend · last 90 days", format: (value) => moneyFormat.format(value) },
  { key: "mean_purchase_gap_180d", label: "Average purchase gap · 180 days", format: (value) => value.toFixed(1) + " days" },
  { key: "recency_gap_ratio", label: "Time since purchase / average gap", format: (value) => value.toFixed(2) + "×" },
  { key: "frequency_change_90d", label: "Purchase count change", format: (value) => value > 0 ? "+" + value : String(value) },
  { key: "spend_change_90d_gbp", label: "Spend change", format: (value) => signedMoney.format(value) },
];

function score(value: number | null) {
  return value === null ? "—" : (value * 100).toFixed(1);
}

function snapshotDate(value: string) {
  return dayFormat.format(new Date(value + "T00:00:00Z"));
}

function RequestError({ message, retry }: { message: string; retry: () => void }) {
  return (
    <div className="notice notice-error" role="alert">
      <p>{message}</p>
      <button className="button" type="button" onClick={retry}>Try again</button>
    </div>
  );
}

function Loading({ children }: { children: string }) {
  return <p className="notice" role="status">{children}</p>;
}

function CustomerExplanation({ customer }: { customer: CustomerRisk }) {
  return (
    <>
      <div className="customer-heading">
        <div>
          <h3>Customer {customer.source_customer_id}</h3>
          <p>Model baseline <strong>{score(customer.shap_base_value)}</strong></p>
        </div>
        <div className="score-tile">
          <span>Risk score</span>
          <strong>{score(customer.risk_score)} <small>/ 100</small></strong>
        </div>
      </div>
      <table className="feature-table">
        <caption className="visually-hidden">Customer behavioral features and SHAP contributions</caption>
        <thead>
          <tr><th scope="col">Behavioral feature</th><th scope="col">Value</th><th scope="col">SHAP points</th></tr>
        </thead>
        <tbody>
          {featureRows.map(({ key, label, format }) => {
            const value = customer.features[key];
            const contribution = customer.shap_contributions[key] * 100;
            const impact = contribution > 0 ? "impact-up" : contribution < 0 ? "impact-down" : "";
            return (
              <tr key={key}>
                <th scope="row">{label}</th>
                <td>{value === null ? <span className="muted">Unavailable</span> : format(value)}</td>
                <td className={impact}>{signedNumber.format(contribution)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="panel-note">Positive points raise the score above the model baseline. Negative points lower it.</p>
      <p className="panel-note">Purchase and spend changes compare the latest 90 days with the preceding 90 days.</p>
    </>
  );
}

function SnapshotDashboard({ run }: { run: ScoringRun }) {
  const [page, setPage] = useState(1);
  const [customerId, setCustomerId] = useState<number | null>(null);
  const runQuery = "run_id=" + run.scoring_run_id;
  const summary = useApi<DashboardSummary>("/dashboard/summary?" + runQuery);
  const ranking = useApi<RankedCustomers>("/customers?" + runQuery + "&page=" + page + "&page_size=" + PAGE_SIZE);
  const rows = ranking.data?.customers ?? [];
  const selected = rows.find((row) => row.customer_id === customerId) ?? rows[0];
  const detail = useApi<CustomerRisk>(selected ? "/customers/" + selected.customer_id + "/risk?" + runQuery : null);
  const total = ranking.data?.total ?? 0;

  function changePage(nextPage: number) {
    setCustomerId(null);
    setPage(nextPage);
  }

  return (
    <>
      <section className="summary" aria-label="Snapshot summary">
        {summary.loading && <Loading>Loading snapshot summary…</Loading>}
        {summary.error && <RequestError message={summary.error} retry={summary.retry} />}
        {summary.data && (
          <dl className="metrics">
            <div><dt>Customers scored</dt><dd>{countFormat.format(summary.data.customer_count)}</dd></div>
            <div><dt>Average risk score</dt><dd>{score(summary.data.average_risk_score)} <small>/ 100</small></dd></div>
            <div><dt>Highest risk score</dt><dd>{score(summary.data.highest_risk_score)} <small>/ 100</small></dd></div>
          </dl>
        )}
      </section>

      <main className="dashboard-grid">
        <section className="panel" aria-labelledby="ranking-title">
          <div className="panel-heading">
            <h2 id="ranking-title">Ranked customers</h2>
            <p>Highest risk first</p>
          </div>
          {ranking.loading && <Loading>Loading customer ranking…</Loading>}
          {ranking.error && <RequestError message={ranking.error} retry={ranking.retry} />}
          {ranking.data && rows.length === 0 && <p className="notice">No customer scores on this page.</p>}
          {rows.length > 0 && (
            <>
              <div className="rank-row rank-columns" aria-hidden="true"><span>Rank</span><span>Customer</span><span>Risk score</span></div>
              <ol className="ranking" start={rows[0].rank}>
                {rows.map((row) => (
                  <li key={row.customer_id}>
                    <button type="button" className="rank-row rank-button"
                      aria-label={"Rank " + row.rank + ", Customer " + row.source_customer_id + ", risk score " + score(row.risk_score)}
                      aria-pressed={selected?.customer_id === row.customer_id}
                      onClick={() => setCustomerId(row.customer_id)}>
                      <span className="position">{row.rank}</span>
                      <span>Customer {row.source_customer_id}</span>
                      <strong>{score(row.risk_score)}</strong>
                    </button>
                  </li>
                ))}
              </ol>
            </>
          )}
          {(ranking.data || page > 1) && (
            <nav className="pagination" aria-label="Ranking pagination">
              <button type="button" className="button" disabled={page === 1} onClick={() => changePage(page - 1)}>Previous</button>
              <span aria-live="polite">
                {rows.length ? countFormat.format(rows[0].rank) + "–" + countFormat.format(rows.at(-1)!.rank) + " of " + countFormat.format(total) : "Page " + page}
              </span>
              <button type="button" className="button" disabled={!ranking.data || page * PAGE_SIZE >= total} onClick={() => changePage(page + 1)}>Next</button>
            </nav>
          )}
        </section>

        <section className="panel explanation-panel" aria-labelledby="explanation-title">
          <div className="panel-heading">
            <h2 id="explanation-title">Risk explanation</h2>
            <p>Customer features and SHAP contributions</p>
          </div>
          {detail.loading && <Loading>Loading customer explanation…</Loading>}
          {detail.error && <RequestError message={detail.error} retry={detail.retry} />}
          {detail.data && <CustomerExplanation customer={detail.data} />}
          {!selected && <p className="notice">Select a ranked customer to view their explanation.</p>}
        </section>
      </main>
    </>
  );
}

export function App() {
  const runs = useApi<ScoringRun[]>("/scoring-runs");
  const [runId, setRunId] = useState<number | null>(null);
  const selected = runs.data?.find((run) => run.scoring_run_id === runId) ?? runs.data?.[0];

  return (
    <div className="app-shell">
      <header className="masthead">
        <span className="wordmark">RetailIQ</span>
        <span className="demo-label">Historical demonstration</span>
      </header>
      <div className="hero">
        <div>
          <p className="source">UCI Online Retail II</p>
          <h1>Customer churn risk</h1>
          <p className="intro">Prioritize retention review with historical risk scores on a 0–100 scale.</p>
        </div>
        {selected && (
          <div className="snapshot">
            <label htmlFor="snapshot">Historical scoring date</label>
            <select id="snapshot" value={selected.scoring_run_id} onChange={(event) => setRunId(Number(event.target.value))}>
              {runs.data?.map((run, _, allRuns) => {
                const sameDate = allRuns.some((other) => other.as_of === run.as_of && other.scoring_run_id !== run.scoring_run_id);
                const label = snapshotDate(run.as_of) + (sameDate ? " · " + run.model_version.slice(0, 8) : "");
                return <option key={run.scoring_run_id} value={run.scoring_run_id}>{label}</option>;
              })}
            </select>
            <span>{selected.model_name === "random_forest" ? "Random Forest" : selected.model_name} · {selected.horizon_days}-day horizon</span>
          </div>
        )}
      </div>
      {runs.loading && <Loading>Loading historical scoring dates…</Loading>}
      {runs.error && <RequestError message={runs.error} retry={runs.retry} />}
      {runs.data?.length === 0 && <p className="notice">No historical scoring runs have been imported.</p>}
      {selected && <SnapshotDashboard key={selected.scoring_run_id} run={selected} />}
    </div>
  );
}
