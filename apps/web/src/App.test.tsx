// @vitest-environment jsdom

import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";
import type { CustomerRisk, RankedCustomer, ScoringRun } from "./types";

const run = (id: number, asOf: string): ScoringRun => ({
  scoring_run_id: id, as_of: asOf, run_kind: "historical_demo", data_source: "uci_online_retail_ii",
  model_name: "random_forest", model_version: "a".repeat(64), horizon_days: 90,
});
const september = run(3, "2011-09-01");
const july = run(1, "2011-07-01");

function customer(id: number, rank: number, score = 0.72): RankedCustomer {
  return { customer_id: id, source_customer_id: String(12000 + id), rank, risk_score: score };
}

function explanation(customerId: number, runId: number): CustomerRisk {
  return {
    customer_id: customerId, run_id: runId, source_customer_id: String(12000 + customerId), risk_score: 0.72,
    features: {
      recency_days: 32, frequency_90d: 2, monetary_90d_gbp: 218.5, mean_purchase_gap_180d: null,
      recency_gap_ratio: null, frequency_change_90d: -1, spend_change_90d_gbp: -36.5,
    },
    shap_base_value: 0.38,
    shap_contributions: {
      recency_days: 0.17, frequency_90d: -0.02, monetary_90d_gbp: 0.12,
      mean_purchase_gap_180d: 0, recency_gap_ratio: 0, frequency_change_90d: 0.07, spend_change_90d_gbp: 0,
    },
  };
}

function mockApi(override?: (url: URL) => Response | Promise<Response> | undefined) {
  const request = vi.fn(async (path: string) => {
    const url = new URL(path, "http://localhost");
    const supplied = override?.(url);
    if (supplied) return supplied;

    const runId = Number(url.searchParams.get("run_id"));
    const page = Number(url.searchParams.get("page"));
    if (url.pathname === "/api/v1/scoring-runs") return Response.json([september, july]);
    if (url.pathname === "/api/v1/dashboard/summary") return Response.json({
      run: runId === 3 ? september : july, customer_count: runId === 3 ? 11 : 1,
      average_risk_score: 0.48, highest_risk_score: 0.72,
    });
    if (url.pathname === "/api/v1/customers") {
      const customers = runId === 1 ? [customer(4, 1)] : page === 2 ? [customer(3, 11)] : [customer(1, 1), customer(2, 2)];
      return Response.json({ run_id: runId, total: runId === 3 ? 11 : 1, page, page_size: 10, customers });
    }
    const match = url.pathname.match(/\/customers\/(\d+)\/risk$/);
    if (match) return Response.json(explanation(Number(match[1]), runId));
    throw new Error("Unexpected request " + path);
  });
  vi.stubGlobal("fetch", request);
  return request;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("historical churn dashboard", () => {
  it("loads the latest snapshot and displays all seven values with signed score points", async () => {
    mockApi();
    render(<App />);
    expect(screen.getByRole("status").textContent).toContain("Loading historical");
    expect(screen.getByText("Historical demonstration")).toBeTruthy();
    expect(screen.getByText("UCI Online Retail II")).toBeTruthy();
    await screen.findByRole("heading", { name: "Customer 12001" });

    const table = screen.getByRole("table", { name: /customer behavioral features/i });
    expect(within(table).getAllByRole("row")).toHaveLength(8);
    expect(within(table).getByText("+17.00")).toBeTruthy();
    expect(within(table).getByText("-2.00")).toBeTruthy();
    expect(within(table).getByText("£218.50")).toBeTruthy();
    expect(within(table).getAllByText("Unavailable")).toHaveLength(2);
    expect(screen.queryByText(/churn probability/i)).toBeNull();
  });

  it("paginates and resets to the first page when the scoring date changes", async () => {
    const request = mockApi();
    render(<App />);
    await screen.findByRole("heading", { name: "Customer 12001" });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByRole("button", { name: /Rank 11, Customer 12003/ });
    await screen.findByRole("heading", { name: "Customer 12003" });

    fireEvent.change(screen.getByLabelText("Historical scoring date"), { target: { value: "1" } });
    expect(screen.queryByRole("heading", { name: "Customer 12003" })).toBeNull();
    await screen.findByRole("heading", { name: "Customer 12004" });
    expect(request.mock.calls.map(([path]) => path)).toContain("/api/v1/customers?run_id=1&page=1&page_size=10");
    expect((screen.getByRole("button", { name: "Previous" }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Next" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("shows an API error and can retry into an empty state", async () => {
    let attempts = 0;
    mockApi((url) => {
      if (url.pathname !== "/api/v1/scoring-runs") return;
      attempts += 1;
      return attempts === 1
        ? Response.json({ detail: "Historical scoring data is unavailable." }, { status: 503 })
        : Response.json([]);
    });
    render(<App />);
    expect((await screen.findByRole("alert")).textContent).toContain("Historical scoring data is unavailable.");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await screen.findByText("No historical scoring runs have been imported.");
    expect(screen.queryByLabelText("Historical scoring date")).toBeNull();
  });

  it("ignores a late response for a customer who is no longer selected", async () => {
    let finish: (response: Response) => void = () => {};
    const pending = new Promise<Response>((resolve) => { finish = resolve; });
    mockApi((url) => url.pathname === "/api/v1/customers/1/risk" ? pending : undefined);
    render(<App />);
    await screen.findByText("Loading customer explanation…");
    fireEvent.click(screen.getByRole("button", { name: /Rank 2, Customer 12002/ }));
    await screen.findByRole("heading", { name: "Customer 12002" });
    await act(async () => { finish(Response.json(explanation(1, 3))); });
    expect(screen.queryByRole("heading", { name: "Customer 12001" })).toBeNull();
    expect(screen.getByRole("heading", { name: "Customer 12002" })).toBeTruthy();
  });
});
