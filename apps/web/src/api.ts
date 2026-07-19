import type {
  CustomerRiskResponse,
  DashboardSummaryResponse,
  PricingRecommendationResponse,
} from "./types";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ??
  "http://localhost:8000/api/v1";

async function requestJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`);
  if (!response.ok) {
    throw new Error(`Request failed: ${response.status} ${response.statusText}`);
  }
  return (await response.json()) as T;
}

export function fetchDashboardSummary(): Promise<DashboardSummaryResponse> {
  return requestJson<DashboardSummaryResponse>("/dashboard/summary");
}

export function fetchCustomerRisk(customerId: number): Promise<CustomerRiskResponse> {
  return requestJson<CustomerRiskResponse>(`/customers/${customerId}/risk`);
}

export function fetchPricingRecommendations(
  customerId?: number,
  limit = 12,
): Promise<PricingRecommendationResponse[]> {
  const params = new URLSearchParams();
  if (customerId !== undefined) {
    params.set("customer_id", String(customerId));
  }
  params.set("limit", String(limit));
  return requestJson<PricingRecommendationResponse[]>(
    `/pricing/recommendations?${params.toString()}`,
  );
}

export function fetchPricingRecommendation(
  customerId: number,
  productId: number,
): Promise<PricingRecommendationResponse> {
  return requestJson<PricingRecommendationResponse>(
    `/pricing/recommendations/${customerId}/${productId}`,
  );
}
