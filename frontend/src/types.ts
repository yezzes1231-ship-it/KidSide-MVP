export type Kind = 'character' | 'word' | 'sentence';
export type TeachingObject = {kind: Kind | 'passage'; text: string};
export type ContentItem = { id: string; kind: Kind; text: string };
export type ContentInput = Record<Kind, string> & { note?: string };
export type ActivityStatus = 'awaiting_content' | 'analyzing' | 'awaiting_review' | 'published' | 'insufficient_evidence' | 'failed';
export type PerformanceResult = 'independent' | 'prompted' | 'repeated' | 'incorrect' | 'mixed' | 'not_observed' | 'uncertain';
export type Activity = {
  id: string;
  createdAt: string;
  timezone: string;
  recordingStartedAt: string | null;
  source: 'browser_recording' | 'imported';
  durationMs: number;
  partial: boolean;
  audio?: Blob;
  fileName?: string;
  lessonFiles?: File[];
  lessonSource?: string;
  items: ContentItem[];
  revision: number;
  status: ActivityStatus;
  sample?: boolean;
  title?: string;
  reportId?: string;
  analysis?: Analysis;
  awaitingConfirmation?: boolean;
  previousReading?: IndependentReading;
  savedLocally: boolean;
  input?: ContentInput;
};
export type Observation = { startMs: number; endMs: number; text: string };
export type Performance = { itemId: string; result: PerformanceResult; note: string; observation?: Observation };
export type Feedback = { title: string; text: string; observation: Observation };
export type Report = {
  id: string;
  activityId: string;
  sample: boolean;
  performances: Performance[];
  effective: Feedback[];
  adjustments: Feedback[];
  followUpItemIds: string[];
  summary: string;
};
export type Capture = { id: string; createdAt: string; timezone: string; mimeType: string; chunks: Blob[] };

export type GeneratedReport = {
  detectedItems?: ContentItem[];
  performances: Omit<Performance, 'itemId'>[];
  effective: Feedback[];
  adjustments: Feedback[];
  followUp: number[];
  summary: string;
};
export type Segment = { start: number; end: number; speaker: number | null; text: string };
export type ReadingDetail = {
  kind?: string;
  skipped?: string;
  segment?: {
    index: number; start_ms: number; end_ms: number;
    audio_group?: { id: string; title?: string; type: Kind; sourceKind?: TeachingObject['kind']; units: { id: string; text: string; decision?: string; startMs?: number | null; reason?: string }[] };
  };
  rows?: { character: string | null; decision: string; originalDecision?: string; userConfirmed?: boolean; unit_id?: string | null; position?: number | null }[];
};
export type IndependentReading = {
  pi?: {usage?:{input:number;cacheRead:number;output:number}; speechRequests?:number; inlineChecks?:{text:string;startMs:number|null;reason:string}[]; corrected?:boolean; summary:string; review:string; speakers:string; calls:number; archive:boolean; lessonIds?:string[]; runId?:string; model?:string; thinking?:string};
  decisionVersion?: string;
  independentCount: number;
  independentCharacters: string[];
  nonIndependentCharacters?: string[];
  sentenceReviewVersion?: number;
  details?: ReadingDetail[];
};
export type Analysis = { segments?: Segment[] } & (
  | { report: GeneratedReport }
  | { reason: string }
  | IndependentReading
  | { analysisError?: string; segments: Segment[]; summary?: string; observations?: { note: string; evidence: number[] }[] }
);
