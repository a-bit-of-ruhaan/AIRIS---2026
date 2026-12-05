export type DataOrigin = 'real' | 'synthetic';
export type PeriodType = 'weekly' | 'daily';
export type SeriesType = 'A' | 'B';
export type PriceConcept = 'all_inclusive' | 'base_fare';
export type CoverageGrade = 'A' | 'B' | 'C' | 'D';
export type PublicationStatus = 'provisional' | 'revised' | 'final';
export type WeightProvenance = 'DGCA' | 'illustrative';
export type IdentityMethod = 'fare_basis' | 'rbd' | 'surrogate';
export type Stratum = 'metro_trunk' | 'metro_tier2' | 'thin_regional';
export type SourceDailyStatus = 'working' | 'blocked' | 'degraded';
export type CollectionRunStatus = 'ok' | 'degraded' | 'blocked' | 'failed';
export type EstimatorName = 'geks_jevons' | 'tpd' | 'naive_mean' | 'true_index';

export interface MethodologyMetadata {
  formula: string;
  level1_formula?: string;
  level2_formula?: string;
  tpd_formula?: string;
  aggregation_formula?: string;
  outlier_rule?: string;
  weights: string;
  weight_provenance: WeightProvenance;
  data_origin: DataOrigin;
  proxies_used: string[];
  caveats: string[];
  splice_method?: string;
  window_length?: number;
}

export interface IndexPoint {
  index_id: string | null;
  series_id: string;
  series_type: SeriesType;
  estimator: EstimatorName;
  splice_method: string;
  price_concept: PriceConcept;
  level: string;
  entity_id: string;
  period_id: string;
  period_label?: string;
  value: number | null;
  tpd_value: number | null;
  naive_value: number | null;
  tpd_index_id?: string | null;
  matched_obs: number;
  contributing_cells: number;
  thin_cell_share: number;
  spliced_share: number;
  surrogate_share: number;
  dispersion: number;
  ci_lower: number | null;
  ci_upper: number | null;
  contributing_sources: string[];
  coverage_grade: CoverageGrade;
  grade_reason: string;
  status: PublicationStatus;
  updated_at: string;
  is_missing_gap?: boolean;
  is_degraded_excluded?: boolean;
  degraded_note?: string | null;
}

export interface IndexSeriesResponse {
  data_origin: DataOrigin;
  period_type: PeriodType;
  series_type: SeriesType;
  horizon_days: number | null;
  stratum: Stratum | 'all';
  base_period: string;
  latest_index_id: string | null;
  series: IndexPoint[];
  methodology: MethodologyMetadata;
}

export interface QualityComponent {
  key:
    | 'matched_obs'
    | 'contributing_cells'
    | 'thin_cell_share'
    | 'surrogate_share'
    | 'spliced_share';
  label: string;
  measured_value: number;
  formatted_value: string;
  unit: 'count' | 'share';
  direction: 'gte' | 'lte';
  thresholds: {
    A: number;
    B: number;
    C: number;
  };
  grade: CoverageGrade;
  is_binding_worst: boolean;
}

export interface QualityResponse {
  index_id: string;
  series_id: string;
  series_type: SeriesType;
  period_id: string;
  entity_id: string;
  level: string;
  value: number;
  overall_grade: CoverageGrade;
  grade_reason: string;
  status: PublicationStatus;
  ci_lower: number | null;
  ci_upper: number | null;
  dispersion: number;
  contributing_sources: string[];
  components: QualityComponent[];
  methodology: MethodologyMetadata;
}

export type ContributionDimension = 'route' | 'carrier' | 'horizon';

export interface ContributionItem {
  series_id: string;
  parent_level: string;
  parent_entity_id: string;
  component_type: ContributionDimension;
  component_id: string;
  component_label: string;
  period_id: string;
  weight: number;
  component_index_prev: number;
  component_index_curr: number;
  contribution: number;
}

export interface ContributionsResponse {
  index_id: string;
  series_id: string;
  period_id: string;
  dimension: ContributionDimension;
  total_index_prev: number;
  total_index_curr: number;
  total_movement_pts: number;
  sum_of_contributions: number;
  reconciliation_diff: number;
  items: ContributionItem[];
  methodology: MethodologyMetadata;
}

export interface DecompositionPoint {
  period_id: string;
  naive_log_rel: number;
  matched_log_rel: number;
  composition_effect: number;
  naive_pct_change: number;
  matched_pct_change: number;
  composition_pct_effect: number;
}

export interface DecompositionResponse {
  index_id: string;
  series_id: string;
  level: string;
  entity_id: string;
  points: DecompositionPoint[];
  methodology: MethodologyMetadata;
}

export interface LineageObservationRow {
  obs_id: number;
  raw_id: number;
  cell_id: number | null;
  collection_date: string;
  period_id: string;
  departure_date: string;
  price_used: number | null;
  base_fare: number | null;
  taxes: number | null;
  is_valid: boolean;
  rejection_reason: string | null;
  is_duplicate: boolean;
  is_outlier: boolean;
  outlier_z: number;
  is_degraded_run: boolean;
  run_id: string;
  source: string;
  collected_at: string;
  raw_json: Record<string, unknown>;
  parsed_fields: Record<string, unknown>;
  collection_run: {
    run_id: string;
    source: string;
    started_at: string;
    ended_at: string | null;
    queries_sent: number;
    quotes_captured: number;
    status: CollectionRunStatus;
    canary_result: string;
  };
}

export interface LineageCellRow {
  cell_id: number;
  route_id: string;
  origin: string;
  destination: string;
  stratum: Stratum;
  carrier: string;
  cabin: string;
  product_identity: string;
  identity_method: IdentityMethod;
  horizon_days: number;
  source: string;
  geom_mean: number;
  obs_count: number;
  dispersion: number;
  ht_weight: number;
  observations: LineageObservationRow[];
}

export interface LineageResponse {
  index: {
    index_id: string;
    series_id: string;
    series_type: SeriesType;
    estimator: EstimatorName;
    splice_method: string;
    price_concept: PriceConcept;
    level: string;
    entity_id: string;
    period_id: string;
    value: number;
    coverage_grade: CoverageGrade;
    grade_reason: string;
    status: PublicationStatus;
    updated_at: string;
  };
  cells: LineageCellRow[];
  methodology: MethodologyMetadata;
}

export interface VintageEntry {
  vintage_id: number;
  index_id: string;
  series_id: string;
  series_type: SeriesType;
  level: string;
  entity_id: string;
  period_id: string;
  previous_value: number | null;
  published_value: number;
  delta: number | null;
  published_at: string;
  reason: string;
  status: PublicationStatus;
}

export interface VintagesResponse {
  series_id: string;
  period_id: string;
  available_periods: string[];
  available_series: Array<{ series_id: string; label: string; series_type: SeriesType }>;
  vintages: VintageEntry[];
  methodology: MethodologyMetadata;
}

export type SensitivityTab = 'price_concept' | 'splice_method' | 'geks_vs_tpd';

export interface SensitivityPoint {
  period_id: string;
  all_inclusive: number | null;
  base_fare: number | null;
  mean_splice: number | null;
  movement_splice: number | null;
  window_splice: number | null;
  geks_jevons: number | null;
  tpd: number | null;
  is_degraded_excluded?: boolean;
}

export interface DivergenceFinding {
  level: string;
  entity_id: string;
  period_id: string;
  geks_value: number;
  tpd_value: number;
  abs_diff: number;
  rel_diff: number;
  tolerance: number;
  flagged: boolean;
  interpretation: string;
}

export interface SensitivityResponse {
  series_type: SeriesType;
  level: string;
  entity_id: string;
  points: SensitivityPoint[];
  divergence_findings: DivergenceFinding[];
  methodology: MethodologyMetadata;
}

export interface CollectionRunEntry {
  run_id: string;
  source: string;
  started_at: string;
  ended_at: string | null;
  queries_sent: number;
  quotes_captured: number;
  expected_min: number;
  expected_max: number;
  status: CollectionRunStatus;
  canary_result: string;
  error_message: string | null;
}

export interface RequestPolitenessEntry {
  log_id: number;
  run_id: string;
  host: string;
  url_path: string;
  robots_allowed: boolean;
  request_succeeded: boolean;
  http_status: number | null;
  delay_sec: number;
  robots_directives: string | null;
  host_req_rate: number | null;
  logged_at: string;
}

export interface CollectionLogResponse {
  runs: CollectionRunEntry[];
  request_logs: RequestPolitenessEntry[];
  methodology: MethodologyMetadata;
}

export interface SourceStatusEntry {
  status_date: string;
  source: string;
  status: SourceDailyStatus;
  details: string | null;
}

export interface SourcesStatusResponse {
  dates: string[];
  sources: string[];
  entries: SourceStatusEntry[];
  summary: {
    working_count: number;
    degraded_count: number;
    blocked_count: number;
  };
  methodology: MethodologyMetadata;
}

export type SyntheticScenarioId =
  | 'steady_trend'
  | 'festival_spike'
  | 'heavy_mix_shift'
  | 'missing_days'
  | 'route_entry_exit'
  | 'outlier_burst';

export interface SyntheticSeriesPoint {
  period_id: string;
  true_index: number | null;
  geks_jevons: number | null;
  tpd: number | null;
  naive_mean: number | null;
}

export interface SyntheticMetricRow {
  estimator: 'geks_jevons' | 'tpd' | 'naive_mean';
  label: string;
  mae: number;
  rmse: number;
  max_abs_error: number;
  drift_error: number;
  recovered_truth: boolean;
}

export interface SyntheticScenarioResult {
  scenario: SyntheticScenarioId;
  title: string;
  description: string;
  run_timestamp: string;
  series: SyntheticSeriesPoint[];
  metrics: SyntheticMetricRow[];
}

export interface SyntheticCheckResponse {
  data_origin: 'synthetic';
  db_path: string;
  scenarios: SyntheticScenarioResult[];
  methodology: MethodologyMetadata;
}
