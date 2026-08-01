export type Guide = "none" | "star" | "cross" | "cross_star" | "character";

export type StrokeOrderColor = "black" | "red" | "blue" | "green";

export interface CharacterInfo {
  character: string;
  pinyin: string;
  definition: string;
}

export interface WordInfo {
  characters: string;
  definition: string[];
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
  title: string;
  segments: ReadingStorySegment[];
  used_vocab: string[];
  pinyin?: string;
  translation?: string;
  glossary?: ReadingStoryGlossaryItem[];
}
