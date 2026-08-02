export type Guide = "none" | "star" | "cross" | "cross_star" | "character";

export type StrokeOrderColor = "black" | "red" | "blue" | "green";

export interface CharacterInfo {
  character: string;
  pinyin: string;
  definition: string;
}

export interface WordInfo {
  characters: string;
  pinyin: string;
  definition: string[];
  character_begin_index?: number;
  character_end_index?: number;
}

export interface InfosResponse {
  id?: string;
  characters?: CharacterInfo[];
  words?: WordInfo[];
  warnings?: string[];
  error?: string;
}

export interface SheetResponse {
  error?: string;
}

export interface CountResponse {
  count: string;
}

export interface UsageStatsResponse {
  worksheets: number;
  stories: number;
  anki_exports: number;
  pleco_imports: number;
}

export interface StoryCaptchaConfig {
  provider: "turnstile";
  siteKey: string;
  action: string;
}

export type StoryLength = "short" | "medium" | "long";

export type StoryLevel = "uploaded" | "easy_extra";

export interface ReadingStorySegment {
  text: string;
  bold: boolean;
  vocab?: string;
}

export interface ReadingStoryGlossaryItem {
  term: string;
  pinyin: string;
  definition: string;
}

export interface ReadingStory {
  story_index?: number;
  title: string;
  segments: ReadingStorySegment[];
  used_vocab: string[];
  missing_vocab?: string[];
  quality_warnings?: string[];
  pinyin?: string;
  translation?: string;
  glossary?: ReadingStoryGlossaryItem[];
}

export interface ReadingStoryFailure {
  story_index: number;
  error: string;
}

export interface ReadingStoryJob {
  jobId: string;
  status: "queued" | "running" | "completed" | "partial" | "failed";
  storyCount: number;
  completedCount: number;
  stories: ReadingStory[];
  failures: ReadingStoryFailure[];
  pendingStoryIndexes: number[];
  error?: string | null;
}
