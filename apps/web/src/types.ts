export type ScoringRun = {
  scoring_run_id: number;
  data_source: "uci_online_retail_ii";
  run_kind: "historical_demo";
  as_of: string;
  model_name: string;
  model_version: string;
  horizon_days: number;
};

export type DashboardSummary = {
  run: ScoringRun | null;
  customer_count: number;
  average_risk_score: number | null;
  highest_risk_score: number | null;
};

export type RankedCustomer = {
  rank: number;
  customer_id: number;
  source_customer_id: string;
  risk_score: number;
};

export type RankedCustomers = {
  run_id: number;
  page: number;
  page_size: number;
  total: number;
  customers: RankedCustomer[];
};

export type BehaviorFeatures = {
  recency_days: number;
  frequency_90d: number;
  monetary_90d_gbp: number;
  mean_purchase_gap_180d: number | null;
  recency_gap_ratio: number | null;
  frequency_change_90d: number;
  spend_change_90d_gbp: number;
};

export type CustomerRisk = {
  run_id: number;
  customer_id: number;
  source_customer_id: string;
  risk_score: number;
  features: BehaviorFeatures;
  shap_base_value: number;
  shap_contributions: Record<keyof BehaviorFeatures, number>;
};
