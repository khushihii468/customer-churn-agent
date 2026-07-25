export type DashboardMetric = {
  label: string;
  value: number;
};

export type DashboardCustomerRiskItem = {
  customer_id: number;
  churn_probability: number;
  risk_level: "low" | "medium" | "high";
};

export type DashboardPricingItem = {
  customer_id: number;
  product_id: number;
  recommended_discount_pct: number;
  recommended_price: number;
  churn_probability: number;
};

export type DashboardSummaryResponse = {
  metrics: DashboardMetric[];
  top_at_risk_customers: DashboardCustomerRiskItem[];
  top_pricing_opportunities: DashboardPricingItem[];
};

export type CustomerRiskReason = {
  feature?: string;
  label: string;
  value: number;
  direction?: string;
  impact_score?: number;
};

export type ExplanationFactor = {
  feature: string;
  label: string;
  feature_value: number;
  shap_value: number;
  direction: string;
  impact_score: number;
};

export type CustomerRiskResponse = {
  customer_id: number;
  churn_probability: number;
  risk_level: "low" | "medium" | "high";
  top_reasons: CustomerRiskReason[];
  recommended_actions: string[];
};

export type PricingRecommendationResponse = {
  customer_id: number;
  product_id: number;
  category_id: number;
  churn_probability: number;
  predicted_units_next_7d: number;
  available_inventory_units: number;
  inventory_cover_days: number;
  base_price: number;
  avg_competitor_price: number;
  competitor_gap_pct: number;
  recommended_discount_pct: number;
  recommended_price: number;
  reasons: string[];
  demand_explanations: ExplanationFactor[];
};
