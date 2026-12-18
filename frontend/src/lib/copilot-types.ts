export type CopilotAnswerStatus = "answered" | "evidence_only" | "withheld" | "unsupported";

export type CopilotClaim = {
  tool: string;
  metric: string;
  scope: string;
  grain: string;
  source: string;
  path: string;
  value: string;
};

export type CopilotAnswer = {
  schema_version: "copilot_answer_v1";
  model_version: "template";
  prompt_version: "copilot_template_v1";
  answer_status: CopilotAnswerStatus;
  snapshot_at: string | null;
  tool: string | null;
  arguments: {
    market: string | null;
    shipping_mode: string | null;
    limit: number | null;
  };
  answer: string;
  hypotheses: { label: "hypothesis"; statement: string }[];
  evidence: CopilotClaim[];
  validation: {
    status: "matched" | "rejected";
    checked_numbers: number;
    mismatches: string[];
  };
  latency_ms: number;
  score_model_version: string | null;
};
