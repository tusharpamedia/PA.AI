export type DashboardRole = "super_admin" | "admin" | "normal";
export type Organization = "PA" | "HOMMEA";

export type User = {
  id: number;
  username: string;
  role: DashboardRole;
  organization: Organization | "";
  is_active: boolean;
};

export type AiProviderId = "anthropic";

export type AnalyticsReport = {
  window_days: number;
  scope: string;
  model: string;
  totals: {
    events: number;
    active_users: number;
    asks: number;
    uploads: number;
    searches: number;
    sign_ins: number;
    projects_created: number;
    summaries_completed: number;
    summaries_failed: number;
    summaries_open: number;
    input_tokens: number;
    output_tokens: number;
    estimated_cost_usd: string;
    average_summary_seconds: number;
  };
  features: Array<{ feature: string; count: number }>;
  users: Array<{
    username: string;
    organization: string;
    events: number;
    asks: number;
    uploads: number;
    input_tokens: number;
    output_tokens: number;
    estimated_cost_usd: string;
  }>;
  trend: Array<{
    date: string;
    events: number;
    asks: number;
    uploads: number;
    input_tokens: number;
    estimated_cost_usd: string;
  }>;
};

export type AiProviderChoice = {
  id: AiProviderId;
  label: string;
  model: string;
  available: boolean;
  detail: string;
};

export type AiProviderSettings = {
  provider: AiProviderId;
  choices: AiProviderChoice[];
};

export type Page<T> = {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
};

export type Project = {
  id: number;
  name: string;
  description: string;
  owner: string;
  organization: Organization | "";
  document_count: number;
  member_count: number;
  summary_excerpt: string;
  permissions: { edit: boolean; manage_members: boolean; delete: boolean };
  created_at: string;
  updated_at: string;
};

export type Membership = {
  id: number;
  user_id: number;
  username: string;
  role: "owner" | "member";
  created_at: string;
};

export type ProcessingItem = {
  id: number;
  filename: string;
  project_id: number;
  project_name: string;
  uploader: string;
  organization: Organization | "";
  processing_status: DocumentItem["processing_status"];
  uploaded_at: string;
  updated_at: string;
  safe_error: string;
};

export type DocumentItem = {
  id: number;
  project: number;
  filename: string;
  uploader: string;
  content_hash: string;
  processing_status: "pending" | "processing" | "completed" | "failed";
  safe_error: string;
  uploaded_at: string;
  updated_at: string;
  chunk_count: number;
  permissions: { review: boolean; delete: boolean; retry: boolean };
  markdown_text?: string;
};

export type EvidenceItem = {
  text: string;
  source_passage_ids?: string[];
  uncertainty_note?: string;
};

export type SummaryContent = {
  overview: string;
  overview_passage_ids?: string[];
  key_learnings: EvidenceItem[];
  decisions: EvidenceItem[];
  completed_work: EvidenceItem[];
  open_tasks: EvidenceItem[];
  blockers: EvidenceItem[];
  next_steps: EvidenceItem[];
};

export type SourceReference = {
  passage_id: string;
  document_id: number;
  filename: string;
  heading: string;
  start_line: number;
  end_line: number;
  excerpt: string;
};

export type ReviewEvent = {
  id: number;
  action: string;
  reviewer: string | null;
  corrections: SummaryContent | null;
  created_at: string;
};

export type Summary = {
  document: number;
  filename: string;
  processing_status: DocumentItem["processing_status"];
  display: SummaryContent;
  original: SummaryContent;
  corrections: SummaryContent | null;
  source_references: SourceReference[];
  model_name: string;
  generated_at: string;
  review_status: "unreviewed" | "approved" | "corrected";
  ai_generated: boolean;
  label: string;
  reviewer: string | null;
  reviewed_at: string | null;
  history: ReviewEvent[];
};

export type SearchHit = {
  kind: "passage" | "summary";
  passage_id: string | null;
  document_id: number;
  project_id: number;
  filename: string;
  heading: string;
  snippet: string;
  start_line: number | null;
  end_line: number | null;
  uploaded_at: string | null;
  score: number;
  retrieval: "keyword";
};

export type Answer = {
  answer: string;
  insufficient_evidence: boolean;
  retrieval: "keyword";
  passage_count: number;
  citations: Array<{
    passage_id: string;
    document_id: number;
    project_id?: number | null;
    filename: string;
    heading: string;
    start_line: number;
    end_line: number;
    excerpt: string;
  }>;
};
