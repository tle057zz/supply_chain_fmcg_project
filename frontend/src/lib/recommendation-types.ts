export type RecommendationStatus = "pending_review" | "approved" | "rejected" | "assigned";

export type RecommendationHypothesis = {
  label: "hypothesis";
  statement: string;
};

export type RecommendationEvidence = {
  source: string;
  metric: string;
  scope: string;
  baseline_rate: string;
  observed_rate: string;
  baseline_outcome_count: number;
  observed_outcome_count: number;
  baseline_late_count: number;
  observed_late_count: number;
  batch_id: string;
  threshold_rule: string;
  min_sample_size: number;
  grain: string;
};

export type Recommendation = {
  recommendation_id: number;
  alert_id: number;
  snapshot_at: string;
  run_id: number;
  scope: string;
  metric: string;
  title: string;
  severity: string;
  summary: string;
  evidence: RecommendationEvidence[];
  hypotheses: RecommendationHypothesis[];
  recommended_actions: string[];
  assumptions: string[];
  status: RecommendationStatus;
  requires_human_approval: boolean;
  created_at: string;
};

export type RecommendationList = {
  snapshot_at: string;
  total: number;
  recommendations: Recommendation[];
};

export type DecisionRecord = {
  decision_id: number;
  recommendation_id: number;
  from_status: RecommendationStatus;
  to_status: RecommendationStatus;
  reviewer: string;
  rationale: string;
  evidence: RecommendationEvidence[];
  decided_at: string;
};

export type ActionTask = {
  task_id: number;
  recommendation_id: number;
  owner: string;
  due_date: string;
  reviewer: string;
  rationale: string;
  status: "open";
  created_at: string;
};

export type RecommendationDetail = {
  recommendation: Recommendation;
  decisions: DecisionRecord[];
  task: ActionTask | null;
};
