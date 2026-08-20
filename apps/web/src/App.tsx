import { startTransition, useDeferredValue, useEffect, useState } from "react";

import {
  fetchCustomerRisk,
  fetchDashboardSummary,
  fetchPricingRecommendation,
  fetchPricingRecommendations,
} from "./api";
import type {
  CustomerRiskResponse,
  DashboardSummaryResponse,
  DashboardCustomerRiskItem,
  PricingRecommendationResponse,
} from "./types";

const metricLabels: Record<string, string> = {
  churn_accuracy: "Churn Accuracy",
  churn_roc_auc: "Churn ROC AUC",
  demand_test_rmse: "Demand RMSE",
  pricing_recommendations: "Pricing Rows",
};

function formatPercent(value: number): string {
  return `${Math.round(value * 100)}%`;
}

function formatMetric(label: string, value: number): string {
  if (label.includes("accuracy") || label.includes("auc")) {
    return value.toFixed(3);
  }
  if (label.includes("rmse")) {
    return value.toFixed(2);
  }
  return Number.isInteger(value) ? value.toString() : value.toFixed(2);
}

function riskTone(level: string): string {
  if (level === "high") {
    return "tone-high";
  }
  if (level === "medium") {
    return "tone-medium";
  }
  return "tone-low";
}

export function App() {
  const [summary, setSummary] = useState<DashboardSummaryResponse | null>(null);
  const [selectedCustomerId, setSelectedCustomerId] = useState<number>(17);
  const [customerRisk, setCustomerRisk] = useState<CustomerRiskResponse | null>(null);
  const [pricingList, setPricingList] = useState<PricingRecommendationResponse[]>([]);
  const [selectedRecommendation, setSelectedRecommendation] =
    useState<PricingRecommendationResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const deferredPricingList = useDeferredValue(pricingList);

  useEffect(() => {
    let cancelled = false;

    async function loadDashboard() {
      setIsLoading(true);
      setErrorMessage(null);

      try {
        const dashboard = await fetchDashboardSummary();
        if (cancelled) {
          return;
        }

        setSummary(dashboard);

        const nextCustomerId =
          dashboard.top_at_risk_customers[0]?.customer_id ?? selectedCustomerId;

        startTransition(() => {
          setSelectedCustomerId(nextCustomerId);
        });
      } catch (error) {
        if (!cancelled) {
          setErrorMessage(error instanceof Error ? error.message : "Unknown dashboard error");
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    }

    void loadDashboard();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function loadCustomerContext(customerId: number) {
      try {
        const [risk, recommendations] = await Promise.all([
          fetchCustomerRisk(customerId),
          fetchPricingRecommendations(customerId, 12),
        ]);

        if (cancelled) {
          return;
        }

        setCustomerRisk(risk);
        setPricingList(recommendations);
        setSelectedRecommendation(recommendations[0] ?? null);
      } catch (error) {
        if (!cancelled) {
          setErrorMessage(error instanceof Error ? error.message : "Unknown customer error");
        }
      }
    }

    void loadCustomerContext(selectedCustomerId);
    return () => {
      cancelled = true;
    };
  }, [selectedCustomerId]);

  useEffect(() => {
    let cancelled = false;
    if (!selectedRecommendation) {
      return;
    }

    const recommendation = selectedRecommendation;

    async function hydrateRecommendation() {
      try {
        const detail = await fetchPricingRecommendation(
          recommendation.customer_id,
          recommendation.product_id,
        );
        if (!cancelled) {
          setSelectedRecommendation(detail);
        }
      } catch (error) {
        if (!cancelled) {
          setErrorMessage(error instanceof Error ? error.message : "Unknown recommendation error");
        }
      }
    }

    void hydrateRecommendation();
    return () => {
      cancelled = true;
    };
  }, [
    selectedRecommendation?.customer_id,
    selectedRecommendation?.product_id,
  ]);

  const selectedCustomerCard =
    summary?.top_at_risk_customers.find((item) => item.customer_id === selectedCustomerId) ?? null;

  return (
    <div className="app-shell">
      <header className="hero">
        <div className="hero-copy-block">
          <p className="eyebrow">RetailIQ Control Center</p>
          <h1>Retention pressure and pricing movement, surfaced clearly.</h1>
          <p className="hero-copy">
            This dashboard is driven by the FastAPI analytics endpoints from Milestone 9 and
            highlights where churn risk and pricing pressure intersect.
          </p>
          <div className="hero-inline-stats">
            <div className="hero-inline-stat">
              <span>Focus customer</span>
              <strong>#{selectedCustomerId}</strong>
            </div>
            <div className="hero-inline-stat">
              <span>Churn risk</span>
              <strong>
                {customerRisk ? formatPercent(customerRisk.churn_probability) : "Loading"}
              </strong>
            </div>
            <div className="hero-inline-stat">
              <span>Priority</span>
              <strong>{customerRisk?.risk_level ?? "Loading"}</strong>
            </div>
          </div>
        </div>
        <div className="hero-card">
          <div className="hero-card-top">
            <span className="hero-card-label">Selected Customer</span>
            <span className={`badge ${riskTone(customerRisk?.risk_level ?? "low")}`}>
              {customerRisk?.risk_level ?? "loading"}
            </span>
          </div>
          <div className="hero-card-main">
            <strong>#{selectedCustomerId}</strong>
            <p>
              {customerRisk
                ? `${formatPercent(customerRisk.churn_probability)} churn probability`
                : "Loading customer risk"}
            </p>
          </div>
          <div className="hero-card-grid">
            <div className="hero-card-metric">
              <span>Primary driver</span>
              <strong>{customerRisk?.top_reasons[0]?.label ?? "Loading"}</strong>
            </div>
            <div className="hero-card-metric">
              <span>Recommended move</span>
              <strong>{customerRisk?.recommended_actions[0] ?? "Loading"}</strong>
            </div>
          </div>
        </div>
      </header>

      {errorMessage ? (
        <section className="panel error-panel">
          <h2>Data Load Error</h2>
          <p>{errorMessage}</p>
          <p className="muted">
            Confirm the API is running on `http://localhost:8000` and that Milestones 5 to 9 have
            generated the expected artifacts.
          </p>
        </section>
      ) : null}

      <section className="metrics-grid">
        {summary?.metrics.map((metric) => (
          <article key={metric.label} className="metric-card">
            <span>{metricLabels[metric.label] ?? metric.label}</span>
            <strong>{formatMetric(metric.label, Number(metric.value))}</strong>
          </article>
        )) ?? (
          <>
            <article className="metric-card loading-card" />
            <article className="metric-card loading-card" />
            <article className="metric-card loading-card" />
            <article className="metric-card loading-card" />
          </>
        )}
      </section>

      <main className="dashboard-grid">
        <section className="panel">
          <div className="panel-head">
            <h2>At-Risk Customers</h2>
            <p>Pick a customer to inspect risk drivers and tailored pricing actions.</p>
          </div>
          <div className="risk-list">
            {(summary?.top_at_risk_customers ?? []).map((customer) => (
              <button
                key={customer.customer_id}
                className={`risk-row ${
                  customer.customer_id === selectedCustomerId ? "risk-row-active" : ""
                }`}
                onClick={() => {
                  startTransition(() => {
                    setSelectedCustomerId(customer.customer_id);
                  });
                }}
                type="button"
              >
                <div>
                  <strong>Customer #{customer.customer_id}</strong>
                  <span className={`badge ${riskTone(customer.risk_level)}`}>{customer.risk_level}</span>
                </div>
                <span>{formatPercent(customer.churn_probability)}</span>
              </button>
            ))}
          </div>
        </section>

        <section className="panel">
          <div className="panel-head">
            <h2>Customer Detail</h2>
            <p>Explainability panel for the currently selected risk profile.</p>
          </div>
          {customerRisk ? (
            <div className="customer-detail">
              <div className="risk-score-ring">
                <div className="risk-score-value">{formatPercent(customerRisk.churn_probability)}</div>
                <div className="risk-score-label">churn risk</div>
              </div>
              <div className="detail-copy">
                <div className={`risk-banner ${riskTone(customerRisk.risk_level)}`}>
                  {customerRisk.risk_level.toUpperCase()} PRIORITY
                </div>
                <h3>Top reasons</h3>
                <ul className="reason-list">
                  {customerRisk.top_reasons.map((reason) => (
                    <li key={reason.label}>
                      <span>
                        {reason.label}
                        {reason.direction ? ` • ${reason.direction.replaceAll("_", " ")}` : ""}
                      </span>
                      <strong>{reason.value}</strong>
                    </li>
                  ))}
                </ul>
                <h3>Recommended actions</h3>
                <ul className="action-list">
                  {customerRisk.recommended_actions.map((action) => (
                    <li key={action}>{action}</li>
                  ))}
                </ul>
              </div>
            </div>
          ) : (
            <div className="empty-state">Loading customer detail...</div>
          )}
        </section>

        <section className="panel">
          <div className="panel-head">
            <h2>Pricing Opportunities</h2>
            <p>Recommended product-level moves for the selected customer.</p>
          </div>
          <div className="opportunity-chart">
            {deferredPricingList.slice(0, 6).map((item) => (
              <button
                key={`${item.customer_id}-${item.product_id}`}
                type="button"
                className={`chart-bar ${
                  selectedRecommendation?.product_id === item.product_id ? "chart-bar-active" : ""
                }`}
                onClick={() => {
                  setSelectedRecommendation(item);
                }}
              >
                <span className="chart-label">P{item.product_id}</span>
                <span
                  className="chart-fill"
                  style={{ height: `${Math.max(item.recommended_discount_pct / 15, 0.12) * 100}%` }}
                />
                <strong>{item.recommended_discount_pct.toFixed(1)}%</strong>
              </button>
            ))}
          </div>
          <div className="recommendation-list">
            {deferredPricingList.slice(0, 8).map((item) => (
              <button
                key={`${item.customer_id}-${item.product_id}-row`}
                type="button"
                className={`recommendation-row ${
                  selectedRecommendation?.product_id === item.product_id ? "recommendation-row-active" : ""
                }`}
                onClick={() => {
                  setSelectedRecommendation(item);
                }}
              >
                <div>
                  <strong>Product #{item.product_id}</strong>
                  <span>{item.predicted_units_next_7d.toFixed(2)} units forecast</span>
                </div>
                <div>
                  <strong>{item.recommended_discount_pct.toFixed(1)}%</strong>
                  <span>₹ {item.recommended_price.toFixed(2)}</span>
                </div>
              </button>
            ))}
          </div>
        </section>

        <section className="panel">
          <div className="panel-head">
            <h2>Recommendation Detail</h2>
            <p>Why this discount was recommended and how the price compares to the market.</p>
          </div>
          {selectedRecommendation ? (
            <div className="recommendation-detail">
              <div className="price-callout">
                <span>Recommended Price</span>
                <strong>₹ {selectedRecommendation.recommended_price.toFixed(2)}</strong>
                <em>{selectedRecommendation.recommended_discount_pct.toFixed(1)}% off list</em>
              </div>
              <div className="detail-metrics">
                <div>
                  <span>Base Price</span>
                  <strong>₹ {selectedRecommendation.base_price.toFixed(2)}</strong>
                </div>
                <div>
                  <span>Competitor Avg</span>
                  <strong>₹ {selectedRecommendation.avg_competitor_price.toFixed(2)}</strong>
                </div>
                <div>
                  <span>Inventory Cover</span>
                  <strong>{selectedRecommendation.inventory_cover_days.toFixed(1)} days</strong>
                </div>
                <div>
                  <span>Demand Forecast</span>
                  <strong>{selectedRecommendation.predicted_units_next_7d.toFixed(2)} units</strong>
                </div>
              </div>
              <div className="explain-strip">
                {selectedRecommendation.reasons.map((reason) => (
                  <span key={reason} className="explain-chip">
                    {reason}
                  </span>
                ))}
              </div>
              <div className="driver-list">
                <h3>Demand model drivers</h3>
                <ul className="reason-list">
                  {selectedRecommendation.demand_explanations.map((factor) => (
                    <li key={factor.feature}>
                      <span>
                        {factor.label}
                        {` • ${factor.direction.replaceAll("_", " ")}`}
                      </span>
                      <strong>{factor.feature_value}</strong>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="comparison-track">
                <div className="comparison-row">
                  <span>Base</span>
                  <div className="comparison-bar comparison-bar-base" />
                </div>
                <div className="comparison-row">
                  <span>Recommended</span>
                  <div
                    className="comparison-bar comparison-bar-rec"
                    style={{
                      width: `${
                        (selectedRecommendation.recommended_price / selectedRecommendation.base_price) * 100
                      }%`,
                    }}
                  />
                </div>
                <div className="comparison-row">
                  <span>Competitor</span>
                  <div
                    className="comparison-bar comparison-bar-competitor"
                    style={{
                      width: `${
                        (selectedRecommendation.avg_competitor_price / selectedRecommendation.base_price) * 100
                      }%`,
                    }}
                  />
                </div>
              </div>
            </div>
          ) : (
            <div className="empty-state">Choose a pricing recommendation to inspect.</div>
          )}
        </section>
      </main>

      <footer className="footer-note">
        <span>
          API-driven demo
          {selectedCustomerCard ? ` • Customer #${selectedCustomerCard.customer_id}` : ""}
        </span>
        <span>{isLoading ? "Loading dashboard..." : "Dashboard synced with FastAPI analytics endpoints"}</span>
      </footer>
    </div>
  );
}
