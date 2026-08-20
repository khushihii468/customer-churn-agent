import { startTransition, useDeferredValue, useEffect, useState } from "react";

import {
  fetchCustomerRisk,
  fetchDashboardSummary,
  fetchPricingRecommendation,
  fetchPricingRecommendations,
} from "./api";
import type {
  CustomerRiskReason,
  CustomerRiskResponse,
  DashboardCustomerRiskItem,
  DashboardSummaryResponse,
  ExplanationFactor,
  PricingRecommendationResponse,
} from "./types";

const metricMetadata: Record<
  string,
  { label: string; description?: string }
> = {
  churn_accuracy: {
    label: "Churn Accuracy",
    description: "Percentage of churn predictions classified correctly.",
  },
  churn_roc_auc: {
    label: "ROC-AUC",
    description: "Measures how well the churn model distinguishes churners from non-churners.",
  },
  demand_test_rmse: {
    label: "Demand RMSE",
    description: "Measures the typical error magnitude in demand forecasts. Lower values indicate better predictions.",
  },
  pricing_recommendations: {
    label: "Pricing Recommendations",
  },
};

function formatPercent(value: number): string {
  return `${Math.round(value * 100)}%`;
}

function formatDecimal(value: number, digits = 2): string {
  return value.toFixed(digits);
}

function formatCurrency(value: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  }).format(value);
}

function formatMetricValue(label: string, value: number): string {
  if (label === "churn_accuracy") {
    return formatPercent(value);
  }
  if (label === "churn_roc_auc") {
    return formatDecimal(value, 2);
  }
  if (label === "demand_test_rmse") {
    return formatDecimal(value, 2);
  }
  return Number.isInteger(value) ? value.toString() : formatDecimal(value, 2);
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

function formatPriority(level: string): string {
  return `${level.toUpperCase()} PRIORITY`;
}

function humanizeDirection(direction?: string, domain: "risk" | "demand" = "risk"): string {
  if (!direction) {
    return domain === "risk" ? "Model signal" : "Demand signal";
  }

  if (direction.includes("increase")) {
    return domain === "risk" ? "Increases risk" : "Increases demand";
  }

  if (direction.includes("decrease")) {
    return domain === "risk" ? "Decreases risk" : "Decreases demand";
  }

  return direction.replaceAll("_", " ");
}

function directionTone(direction?: string): string {
  if (!direction) {
    return "effect-neutral";
  }
  if (direction.includes("increase")) {
    return "effect-up";
  }
  if (direction.includes("decrease")) {
    return "effect-down";
  }
  return "effect-neutral";
}

function formatSignedDecimal(value: number, digits = 2): string {
  return `${value >= 0 ? "+" : ""}${value.toFixed(digits)}`;
}

function formatFeatureValue(label: string, value: number, feature?: string): string {
  const descriptor = `${label} ${feature ?? ""}`.toLowerCase();

  if (
    descriptor.includes("days") ||
    descriptor.includes("tenure") ||
    descriptor.includes("inactivity")
  ) {
    return `${Math.round(value)} days`;
  }

  if (
    descriptor.includes("rate") ||
    descriptor.includes("ratio") ||
    descriptor.includes("discount dependency") ||
    descriptor.includes("engagement")
  ) {
    return value <= 1 ? formatPercent(value) : `${formatDecimal(value, 1)}%`;
  }

  if (descriptor.includes("price")) {
    return formatCurrency(value);
  }

  if (descriptor.includes("units")) {
    return `${formatDecimal(value, 2)} units`;
  }

  return Number.isInteger(value) ? value.toString() : formatDecimal(value, 2);
}

function primaryDriverSummary(reason?: CustomerRiskReason): string | null {
  if (!reason) {
    return null;
  }
  return `${reason.label} · ${formatFeatureValue(reason.label, Number(reason.value), reason.feature)}`;
}

function normalizeReasonText(reason: string): string {
  if (!reason) {
    return reason;
  }
  return `${reason.charAt(0).toUpperCase()}${reason.slice(1)}`;
}

function recommendationReasonSentence(reasons: string[]): string | null {
  if (!reasons.length) {
    return null;
  }

  const normalized = reasons.map((reason) => normalizeReasonText(reason).toLowerCase());
  if (normalized.length === 1) {
    return `Recommended because ${normalized[0]}.`;
  }
  if (normalized.length === 2) {
    return `Recommended because ${normalized[0]} and ${normalized[1]}.`;
  }
  return `Recommended because ${normalized.slice(0, -1).join(", ")}, and ${normalized.at(-1)}.`;
}

function TooltipInfo({ description }: { description: string }) {
  return (
    <span className="tooltip-trigger" aria-label={description} title={description}>
      i
    </span>
  );
}

function RiskBadge({ level }: { level: "low" | "medium" | "high" }) {
  return <span className={`badge ${riskTone(level)}`}>{level}</span>;
}

function MetricCard({
  label,
  value,
}: {
  label: string;
  value: number;
}) {
  const metadata = metricMetadata[label] ?? { label };

  return (
    <article className="metric-card">
      <div className="metric-card-head">
        <span>{metadata.label}</span>
        {metadata.description ? <TooltipInfo description={metadata.description} /> : null}
      </div>
      <strong>{formatMetricValue(label, value)}</strong>
    </article>
  );
}

function EmptyState({
  title,
  message,
}: {
  title: string;
  message: string;
}) {
  return (
    <div className="empty-state">
      <strong>{title}</strong>
      <p>{message}</p>
    </div>
  );
}

function SkeletonRows({ count = 4 }: { count?: number }) {
  return (
    <div className="skeleton-list" aria-hidden="true">
      {Array.from({ length: count }).map((_, index) => (
        <div key={index} className="skeleton-row" />
      ))}
    </div>
  );
}

function CustomerRow({
  customer,
  insight,
  selected,
  onSelect,
}: {
  customer: DashboardCustomerRiskItem;
  insight?: CustomerRiskResponse;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      className={`risk-row ${selected ? "risk-row-active" : ""}`}
      onClick={onSelect}
    >
      <div className="risk-row-main">
        <strong>Customer #{customer.customer_id}</strong>
        <span className="risk-row-summary">
          {formatPercent(customer.churn_probability)} churn risk
          {" · "}
          {customer.risk_level.toUpperCase()}
        </span>
        {insight?.top_reasons[0] || insight?.recommended_actions[0] ? (
          <p>
            {insight?.top_reasons[0] ? `Driver: ${primaryDriverSummary(insight.top_reasons[0])}` : ""}
            {insight?.top_reasons[0] && insight?.recommended_actions[0] ? " · " : ""}
            {insight?.recommended_actions[0] ? `Action: ${insight.recommended_actions[0]}` : ""}
          </p>
        ) : null}
      </div>
      <div className="risk-row-side">
        <RiskBadge level={customer.risk_level} />
      </div>
    </button>
  );
}

function ProductRow({
  item,
  selected,
  onSelect,
}: {
  item: PricingRecommendationResponse;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      className={`pricing-table-row ${selected ? "recommendation-row-active" : ""}`}
      onClick={onSelect}
    >
      <span className="pricing-table-cell pricing-table-product">Product #{item.product_id}</span>
      <span className="pricing-table-cell">{formatDecimal(item.predicted_units_next_7d, 2)} units</span>
      <span className="pricing-table-cell">{formatCurrency(item.recommended_price)}</span>
      <strong className="pricing-table-cell pricing-table-discount">
        {formatDecimal(item.recommended_discount_pct, 1)}%
      </strong>
    </button>
  );
}

function DriverTable({
  rows,
  domain,
}: {
  rows: Array<
    | CustomerRiskReason
    | ExplanationFactor
  >;
  domain: "risk" | "demand";
}) {
  return (
    <div className="driver-table">
      <div className="driver-table-head">
        <span>Driver</span>
        <span>Customer Value</span>
        <span>Effect</span>
      </div>
      {rows.map((row) => {
        const feature = "feature" in row ? row.feature : undefined;
        const contribution = "shap_value" in row ? row.shap_value : row.impact_score;
        const featureValue = "value" in row ? row.value : row.feature_value;
        const effectDirection =
          "shap_value" in row
            ? row.shap_value >= 0
              ? domain === "risk"
                ? "increases_risk"
                : "increases_demand"
              : domain === "risk"
                ? "decreases_risk"
                : "decreases_demand"
            : row.direction;

        return (
          <div key={`${row.label}-${feature ?? "driver"}`} className="driver-table-row">
            <div>
              <strong>{row.label}</strong>
              {contribution !== undefined ? (
                <p>
                  {"shap_value" in row
                    ? `Model contribution ${formatSignedDecimal(contribution, 2)}`
                    : `Impact score ${formatDecimal(contribution, 2)}`}
                </p>
              ) : null}
            </div>
            <div>{formatFeatureValue(row.label, Number(featureValue), feature)}</div>
            <div className={`effect-pill ${directionTone(effectDirection)}`}>
              {humanizeDirection(effectDirection, domain)}
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function App() {
  const [summary, setSummary] = useState<DashboardSummaryResponse | null>(null);
  const [customerInsights, setCustomerInsights] = useState<Record<number, CustomerRiskResponse>>({});
  const [selectedCustomerId, setSelectedCustomerId] = useState<number>(17);
  const [customerRisk, setCustomerRisk] = useState<CustomerRiskResponse | null>(null);
  const [pricingList, setPricingList] = useState<PricingRecommendationResponse[]>([]);
  const [selectedRecommendation, setSelectedRecommendation] =
    useState<PricingRecommendationResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isDashboardLoading, setIsDashboardLoading] = useState(true);
  const [isCustomerLoading, setIsCustomerLoading] = useState(true);
  const [isRecommendationLoading, setIsRecommendationLoading] = useState(false);
  const [reviewedCustomers, setReviewedCustomers] = useState<Record<number, boolean>>({});
  const [showAllProducts, setShowAllProducts] = useState(false);

  const deferredPricingList = useDeferredValue(pricingList);

  useEffect(() => {
    let cancelled = false;

    async function loadDashboard() {
      setIsDashboardLoading(true);
      setErrorMessage(null);

      try {
        const dashboard = await fetchDashboardSummary();
        if (cancelled) {
          return;
        }

        const sortedCustomers = [...dashboard.top_at_risk_customers].sort(
          (left, right) => right.churn_probability - left.churn_probability,
        );

        setSummary({
          ...dashboard,
          top_at_risk_customers: sortedCustomers,
        });

        const nextCustomerId = sortedCustomers[0]?.customer_id ?? selectedCustomerId;
        startTransition(() => {
          setSelectedCustomerId(nextCustomerId);
        });

        const detailResults = await Promise.allSettled(
          sortedCustomers.map((customer) => fetchCustomerRisk(customer.customer_id)),
        );

        if (cancelled) {
          return;
        }

        const nextInsights: Record<number, CustomerRiskResponse> = {};
        detailResults.forEach((result) => {
          if (result.status === "fulfilled") {
            nextInsights[result.value.customer_id] = result.value;
          }
        });

        setCustomerInsights(nextInsights);
      } catch (error) {
        if (!cancelled) {
          setErrorMessage(error instanceof Error ? error.message : "Unknown dashboard error");
        }
      } finally {
        if (!cancelled) {
          setIsDashboardLoading(false);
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
      setIsCustomerLoading(true);

      try {
        const [risk, recommendations] = await Promise.all([
          fetchCustomerRisk(customerId),
          fetchPricingRecommendations(customerId, 12),
        ]);

        if (cancelled) {
          return;
        }

        setCustomerRisk(risk);
        setCustomerInsights((current) => ({ ...current, [customerId]: risk }));
        setPricingList(recommendations);
        setSelectedRecommendation(recommendations[0] ?? null);
      } catch (error) {
        if (!cancelled) {
          setErrorMessage(error instanceof Error ? error.message : "Unknown customer error");
          setPricingList([]);
          setSelectedRecommendation(null);
        }
      } finally {
        if (!cancelled) {
          setIsCustomerLoading(false);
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
      setIsRecommendationLoading(true);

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
      } finally {
        if (!cancelled) {
          setIsRecommendationLoading(false);
        }
      }
    }

    void hydrateRecommendation();
    return () => {
      cancelled = true;
    };
  }, [selectedRecommendation?.customer_id, selectedRecommendation?.product_id]);

  const sortedCustomers = summary?.top_at_risk_customers ?? [];
  const primaryReason = customerRisk?.top_reasons[0];
  const primaryAction = customerRisk?.recommended_actions[0];
  const selectedReviewed = reviewedCustomers[selectedCustomerId] ?? false;
  const visibleProducts = showAllProducts ? deferredPricingList : deferredPricingList.slice(0, 6);
  const recommendationPrices = selectedRecommendation
    ? [
        {
          label: "Base Price",
          value: selectedRecommendation.base_price,
          className: "comparison-bar-base",
        },
        {
          label: "Recommended Price",
          value: selectedRecommendation.recommended_price,
          className: "comparison-bar-rec",
        },
        {
          label: "Competitor Avg",
          value: selectedRecommendation.avg_competitor_price,
          className: "comparison-bar-competitor",
        },
      ]
    : [];
  const maxRecommendationPrice = recommendationPrices.length
    ? Math.max(...recommendationPrices.map((item) => item.value))
    : 1;

  return (
    <div className="app-shell">
      <header className="hero">
        <div className="hero-copy-block">
          <p className="eyebrow">RetailIQ Control Center</p>
          <h1>Customer Retention</h1>
        </div>

        <div className="hero-card">
          <div className="hero-card-top">
            <span className="hero-card-label">Selected Customer</span>
            {customerRisk ? <RiskBadge level={customerRisk.risk_level} /> : null}
          </div>
          <div className="hero-card-main">
            <strong>#{selectedCustomerId}</strong>
            <p>{customerRisk ? `${formatPercent(customerRisk.churn_probability)} churn probability` : "Loading customer risk"}</p>
          </div>
          <div className="hero-card-grid">
            <div className="hero-card-metric">
              <span>Primary Risk Driver</span>
              <strong>{primaryReason ? primaryDriverSummary(primaryReason) : "Loading driver"}</strong>
            </div>
            <div className="hero-card-metric">
              <span>Recommended Action</span>
              <strong>{primaryAction ?? "Loading recommendation"}</strong>
            </div>
          </div>
        </div>
      </header>

      {errorMessage ? (
        <section className="status-banner">
          <strong>Dashboard error</strong>
          <span>{errorMessage}</span>
        </section>
      ) : null}

      <main className="dashboard-grid">
        <section className="panel panel-priority">
          <div className="panel-head">
            <h2>Customer Detail</h2>
          </div>
          {isCustomerLoading && !customerRisk ? (
            <SkeletonRows count={3} />
          ) : customerRisk ? (
            <div className="customer-detail">
              <div className="detail-copy">
                <div className="detail-section">
                  <h3>Why this customer is at risk</h3>
                  {customerRisk.top_reasons.length ? (
                    <DriverTable rows={customerRisk.top_reasons} domain="risk" />
                  ) : (
                    <EmptyState
                      title="No explanation data"
                      message="The API did not return customer-level driver details for this account."
                    />
                  )}
                </div>

                <div className="detail-section action-section">
                  <h3>Recommended Action</h3>
                  <p>{primaryAction ?? "No action is currently available for this customer."}</p>
                  <div className="action-buttons">
                    <button
                      type="button"
                      className={`action-button action-button-primary ${selectedReviewed ? "action-button-reviewed" : ""}`}
                      onClick={() => {
                        setReviewedCustomers((current) => ({
                          ...current,
                          [selectedCustomerId]: !selectedReviewed,
                        }));
                      }}
                    >
                      {selectedReviewed ? "Reviewed" : "Mark as Reviewed"}
                    </button>
                    <button type="button" className="action-button action-button-secondary" disabled>
                      Create Retention Action
                    </button>
                  </div>
                  <small>Action controls are UI-only placeholders. No CRM workflow is connected.</small>
                </div>
              </div>

              <aside className="detail-side-summary">
                <div className={`detail-priority ${riskTone(customerRisk.risk_level)}`}>
                  <span>{formatPriority(customerRisk.risk_level)}</span>
                </div>
                <div className="detail-side-card">
                  <span>Primary driver</span>
                  <strong>{primaryReason ? primaryDriverSummary(primaryReason) : "No explanation available"}</strong>
                </div>
                <div className="detail-side-card">
                  <span>Recommended action</span>
                  <strong>{primaryAction ?? "No action available"}</strong>
                </div>
              </aside>
            </div>
          ) : (
            <EmptyState
              title="Customer detail unavailable"
              message="Select a customer to inspect churn drivers and the current recommendation."
            />
          )}
        </section>

        <section className="panel">
          <div className="panel-head">
            <h2>At-Risk Customers</h2>
          </div>
          {isDashboardLoading && !summary ? (
            <SkeletonRows count={5} />
          ) : sortedCustomers.length ? (
            <div className="risk-list">
              {sortedCustomers.map((customer) => (
                <CustomerRow
                  key={customer.customer_id}
                  customer={customer}
                  insight={customerInsights[customer.customer_id]}
                  selected={customer.customer_id === selectedCustomerId}
                  onSelect={() => {
                    startTransition(() => {
                      setSelectedCustomerId(customer.customer_id);
                    });
                  }}
                />
              ))}
            </div>
          ) : (
            <EmptyState
              title="No customers available"
              message="The API did not return any at-risk customers for this dashboard view."
            />
          )}
        </section>

        <section className="panel">
          <div className="panel-head">
            <h2>Recommendation Detail</h2>
          </div>
          {selectedRecommendation ? (
            <div className="recommendation-detail">
              <div className="price-callout">
                <span>Recommended Offer for Customer #{selectedRecommendation.customer_id}</span>
                <strong>{formatCurrency(selectedRecommendation.recommended_price)}</strong>
                <em>{formatDecimal(selectedRecommendation.recommended_discount_pct, 1)}% below list price</em>
                <p>Product #{selectedRecommendation.product_id}</p>
              </div>

              <div className="detail-metrics">
                <div>
                  <span>Base Price</span>
                  <strong>{formatCurrency(selectedRecommendation.base_price)}</strong>
                </div>
                <div>
                  <span>Competitor Avg</span>
                  <strong>{formatCurrency(selectedRecommendation.avg_competitor_price)}</strong>
                </div>
                <div>
                  <span>Inventory Cover</span>
                  <strong>{formatDecimal(selectedRecommendation.inventory_cover_days, 1)} days</strong>
                </div>
                <div>
                  <span>Demand Forecast</span>
                  <strong>{formatDecimal(selectedRecommendation.predicted_units_next_7d, 2)} units</strong>
                </div>
              </div>

              <div className="detail-section">
                <h3>Why this recommendation?</h3>
                {recommendationReasonSentence(selectedRecommendation.reasons) ? (
                  <p className="recommendation-summary">
                    {recommendationReasonSentence(selectedRecommendation.reasons)}
                  </p>
                ) : null}
                {selectedRecommendation.reasons.length ? (
                  <div className="explain-strip">
                    {selectedRecommendation.reasons.map((reason) => (
                      <span key={reason} className="explain-chip">
                        {normalizeReasonText(reason)}
                      </span>
                    ))}
                  </div>
                ) : (
                  <EmptyState
                    title="No pricing rationale available"
                    message="The backend did not return business explanations for this recommendation."
                  />
                )}
              </div>

              <div className="detail-section">
                <h3>Demand model drivers</h3>
                {selectedRecommendation.demand_explanations.length ? (
                  <DriverTable rows={selectedRecommendation.demand_explanations} domain="demand" />
                ) : (
                  <EmptyState
                    title="No demand explanation data"
                    message="This recommendation does not include product-level driver details."
                  />
                )}
              </div>

              <div className="detail-section">
                <h3>Price Comparison</h3>
                <div className="comparison-track">
                  {recommendationPrices.map((item) => (
                    <div key={item.label} className="comparison-row">
                      <div className="comparison-copy">
                        <span>{item.label}</span>
                        <strong>{formatCurrency(item.value)}</strong>
                      </div>
                      <div className="comparison-track-bar">
                        <div
                          className={`comparison-bar ${item.className}`}
                          style={{ width: `${(item.value / maxRecommendationPrice) * 100}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {isRecommendationLoading ? <small className="panel-footnote">Refreshing recommendation detail...</small> : null}
            </div>
          ) : isCustomerLoading ? (
            <SkeletonRows count={4} />
          ) : (
            <EmptyState
              title="No recommendation selected"
              message="Choose a pricing recommendation to inspect the rationale and price comparison."
            />
          )}
        </section>

        <section className="panel panel-wide">
          <div className="panel-head">
            <h2>Pricing Opportunities</h2>
          </div>
          {isCustomerLoading && !pricingList.length ? (
            <SkeletonRows count={4} />
          ) : deferredPricingList.length ? (
            <div className="pricing-layout">
              <div className="pricing-table">
                <div className="pricing-table-head">
                  <span>Product</span>
                  <span>Demand Forecast</span>
                  <span>Recommended Price</span>
                  <span>Discount</span>
                </div>
                <div className="recommendation-list">
                  {visibleProducts.map((item) => (
                    <ProductRow
                      key={`${item.customer_id}-${item.product_id}`}
                      item={item}
                      selected={selectedRecommendation?.product_id === item.product_id}
                      onSelect={() => {
                        setSelectedRecommendation(item);
                      }}
                    />
                  ))}
                </div>
              </div>
              {deferredPricingList.length > 6 ? (
                <div className="table-actions">
                  <button
                    type="button"
                    className="action-button action-button-secondary"
                    onClick={() => {
                      setShowAllProducts((current) => !current);
                    }}
                  >
                    {showAllProducts ? "Show fewer" : `Show more (${deferredPricingList.length - 6} more)`}
                  </button>
                </div>
              ) : null}
            </div>
          ) : (
            <EmptyState
              title="No pricing recommendations"
              message="The selected customer does not currently have pricing recommendations from the API."
            />
          )}
        </section>
      </main>

      <section className="metrics-section">
        <div className="panel-head panel-head-compact">
          <h2>Model Performance</h2>
        </div>
        <div className="metrics-grid">
          {summary?.metrics.length ? (
            summary.metrics.map((metric) => (
              <MetricCard key={metric.label} label={metric.label} value={Number(metric.value)} />
            ))
          ) : (
            <>
              <article className="metric-card loading-card" />
              <article className="metric-card loading-card" />
              <article className="metric-card loading-card" />
              <article className="metric-card loading-card" />
            </>
          )}
        </div>
      </section>

      <footer className="footer-note">
        <span>{isDashboardLoading ? "Refreshing dashboard..." : "Live retention workspace"}</span>
        <span>{customerRisk ? `${formatPercent(customerRisk.churn_probability)} current churn risk` : "Awaiting customer context"}</span>
      </footer>
    </div>
  );
}
