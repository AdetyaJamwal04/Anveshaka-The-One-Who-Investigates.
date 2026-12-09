/**
 * Anveshaka Frontend — TypeScript type definitions.
 * Maps to the FastAPI backend schemas and SSE event payloads.
 */

export interface SubQuestion {
  id: string;
  text: string;
  priority?: number;
  parent_intent?: string;
}

export interface Verdict {
  sub_question_id: string;
  verdict: "sufficient" | "needs_more";
}

export type PipelineStage =
  | "Synthesize"
  | "Decompose"
  | "Search"
  | "Extract"
  | "Reflect"
  | "Report"
  | "Complete";

export type CalmStage = "Understanding" | "Searching" | "Verifying" | "Writing";

export type StageStatus = "pending" | "active" | "completed";

export interface CalmStageState {
  name: CalmStage;
  status: StageStatus;
}

export interface StageState {
  name: PipelineStage;
  status: StageStatus;
}

export interface SSEEvent {
  node: string;
  stage: PipelineStage;
  status: string;

  sub_questions?: SubQuestion[];
  query_count?: number;
  result_count?: number;
  evidence_count?: number;
  source_count?: number;
  round_num?: number;
  verdicts?: Verdict[];
  will_continue?: boolean;
  report?: string;
  dossier_id?: string;
  error?: string;
}

export interface ReportSummary {
  filename: string;
  path: string;
  size_bytes: number;
  modified: string;
  query?: string;
  intent?: string;
  sources_count?: number;
  claims_count?: number;
  read_time_minutes?: number;
}

export interface ReportDetail {
  filename: string;
  content: string;
  id?: string;
  query?: string;
  created_at?: string;
  read_time_minutes?: number;
  sources_count?: number;
  claims_count?: number;
}
