export type NavPage =
  | 'overview'
  | 'inventory'
  | 'predictions'
  | 'expiry'
  | 'redistribution'
  | 'procurement'
  | 'insights'
  | 'facilities'
  | 'reports'
  | 'settings';

export type UserRole =
  | 'System Administrator'
  | 'Facility Administrator'
  | 'Supply Chain Manager'
  | 'Inventory Operator';

export interface User {
  id: number;
  username: string;
  full_name: string;
  email: string;
  role: UserRole;
  facility_id: number | null;
  facility_name: string | null;
  is_active: boolean;
}

export interface FacilitySummary {
  id: number;
  code: string;
  name: string;
  facility_type: string;
  address: string;
  city: string;
  state: string;
  contact_name: string;
  contact_phone: string;
  contact_email: string;
  storage_capacity_units: number;
  status: string;
  supported_categories: string;
  is_demo: boolean;
  total_units: number;
  unique_medicines: number;
  critical_count: number;
  expiry_risk_units: number;
  surplus_opportunities: number;
}

export interface Medicine {
  id: number;
  medicine_code: string;
  name: string;
  generic_name: string;
  category: string;
  manufacturer: string;
  dosage: string;
  strength: string;
  unit_of_measurement: string;
  unit_cost: number;
  requires_cold_chain: boolean;
}

export interface InventoryRecord {
  batch_id: number;
  medicine_id: number;
  medicine_code: string;
  medicine_name: string;
  generic_name: string;
  category: string;
  manufacturer: string;
  dosage: string;
  strength: string;
  unit_of_measurement: string;
  unit_cost: number;
  requires_cold_chain: boolean;
  facility_id: number;
  facility_code: string;
  facility_name: string;
  available_quantity: number;
  reserved_quantity: number;
  usable_quantity: number;
  min_stock_threshold: number;
  safety_stock: number;
  lead_time_days: number;
  batch_number: string;
  expiry_date: string;
  days_until_expiry: number;
  expiry_window: string;
  stock_status: string;
  supplier: string;
  last_updated: string;
  is_demo: boolean;
}

export interface StockoutPrediction {
  facility_id: number;
  facility_name: string;
  facility_code: string;
  medicine_id: number;
  medicine_code: string;
  medicine_name: string;
  generic_name: string;
  category: string;
  unit_of_measurement: string;
  unit_cost: number;
  available_stock: number;
  reserved_stock: number;
  usable_stock: number;
  expired_stock: number;
  min_stock_threshold: number;
  safety_stock: number;
  lead_time_days: number;
  supplier: string;
  confirmed_incoming_lead_time: number;
  confirmed_incoming_total: number;
  pending_transfer_in: number;
  baseline_adc: number;
  average_daily_consumption: number;
  total_window_consumption: number;
  window_days: number;
  trend_direction: string;
  trend_slope_per_day: number;
  r2_score: number | null;
  data_points: number;
  forecast_status: string;
  methodology: string;
  days_of_inventory: number | null;
  predicted_days_remaining: number | null;
  estimated_stockout_date: string | null;
  forecast_consumption_during_lead_time: number;
  projected_stock_after_lead_time: number;
  below_safety_after_lead_time: boolean;
  shortage_risk: string;
  health_status: string;
  recommended_action: string;
}

export interface ExpiryRisk {
  batch_id: number;
  batch_number: string;
  facility_id: number;
  facility_name: string;
  medicine_id: number;
  medicine_name: string;
  category: string;
  unit_of_measurement: string;
  available_units: number;
  usable_units: number;
  expiry_date: string;
  days_until_expiry: number;
  expiry_bucket: string;
  average_daily_consumption: number;
  expected_consumption_before_expiry: number;
  estimated_units_at_risk: number;
  estimated_wastage_value: number;
  risk_severity: string;
  transfer_eligible: boolean;
  suggested_action: string;
}

export interface RedistributionRecommendation {
  recommendation_key: string;
  medicine_id: number;
  medicine_name: string;
  category: string;
  unit_of_measurement: string;
  unit_cost: number;
  source_facility_id: number;
  source_facility_name: string;
  source_facility_code: string;
  destination_facility_id: number;
  destination_facility_name: string;
  destination_facility_code: string;
  source_batch_id: number;
  source_batch_number: string;
  batch_expiry_date: string;
  days_until_batch_expiry: number;
  remaining_shelf_life_on_arrival_days: number;
  source_usable_stock: number;
  available_donor_surplus: number;
  recipient_usable_stock: number;
  recipient_predicted_shortage: number;
  recipient_days_remaining: number | null;
  recipient_risk: string;
  recommended_transfer_quantity: number;
  distance_km: number;
  estimated_transit_hours: number;
  transport_mode: string;
  expiry_units_rescued: number;
  score: number;
  reason: string;
  expected_impact: string;
}

export interface TransferProposal {
  id: number;
  transfer_code: string;
  medicine_id: number;
  medicine_name: string;
  unit_of_measurement: string;
  source_facility_id: number;
  source_facility_name: string;
  destination_facility_id: number;
  destination_facility_name: string;
  source_batch_id: number | null;
  source_batch_number: string | null;
  batch_expiry_date: string | null;
  quantity: number;
  status: string;
  estimated_transit_hours: number;
  reason: string;
  expected_impact: string;
  requested_by: string;
  approved_by: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProcurementPlanItem {
  facility_id: number;
  facility_name: string;
  medicine_id: number;
  medicine_name: string;
  category: string;
  unit_of_measurement: string;
  current_inventory: number;
  confirmed_incoming_supply: number;
  pending_unapproved_transfers: number;
  average_daily_consumption: number;
  forecast_demand: number;
  planning_horizon_days: number;
  lead_time_days: number;
  safety_stock: number;
  target_inventory: number;
  recommended_order_quantity: number;
  suggested_procurement_date: string;
  priority: string;
  unit_cost: number;
  estimated_purchasing_cost: number;
  supplier: string;
}

export interface PurchaseOrder {
  id: number;
  po_number: string;
  facility_id: number;
  facility_name: string;
  medicine_id: number;
  medicine_name: string;
  unit_of_measurement: string;
  quantity: number;
  supplier: string;
  unit_cost: number;
  total_cost: number;
  status: string;
  expected_delivery_date: string;
  created_by: string;
  approved_by: string | null;
  notes: string;
  created_at: string;
}

export interface AIInsightCard {
  id: string;
  category: string;
  severity: string;
  title: string;
  what_detected: string;
  why_happened: string;
  affected_facilities: string[];
  evidence: string;
  recommended_action: string;
  expected_impact: string;
  assumptions_and_limitations: string;
  linked_module: NavPage;
  related_medicine: string;
}

export interface SystemSettings {
  forecast_window_days: number;
  critical_days_threshold: number;
  high_days_threshold: number;
  moderate_days_threshold: number;
  expiry_alert_days: number;
  min_arrival_shelf_life_days: number;
  procurement_review_period_days: number;
  trend_adjustment_weight: number;
}
