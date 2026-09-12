import type { CharacterInfo, CountResponse, InfosResponse, ReadingStory, ReadingStoryJob, SheetResponse, StoryCaptchaConfig, StoryLength, StoryLevel, UsageStatsResponse, WordInfo } from "./types";

const DEFAULT_API_URL = "http://127.0.0.1:5002";
const GENERATOR_UNAVAILABLE_MSG = "Generator is unavailable. Please try again later.";

function trimTrailingSlash(url: string) {
  return url.replace(/\/+$/, "");
}

export function getApiUrl() {
  const queryApiUrl = new URLSearchParams(window.location.search).get("api");
  if (queryApiUrl) {
    return trimTrailingSlash(queryApiUrl);
  }

  if (window.CWG_API_URL) {
    return trimTrailingSlash(window.CWG_API_URL);
  }

  const viteApiUrl = import.meta.env.VITE_CWG_API_URL;
  if (viteApiUrl) {
    return trimTrailingSlash(viteApiUrl);
  }

  if (window.location.hostname) {
    // Keep the current two-port setup convenient for local Docker and Vite use.
    // Production is served through a TLS reverse proxy, with the API mounted at
    // /api on the same origin so browsers never make mixed-content requests.
    if (import.meta.env.DEV || window.location.port === "8000") {
      return `http://${window.location.hostname}:5002`;
    }

    if (window.location.origin && window.location.origin !== "null") {
      return `${trimTrailingSlash(window.location.origin)}/api`;
    }
  }

  return DEFAULT_API_URL;
}

export const API_URL = getApiUrl();

const JSON_HEADERS = {
  "Content-Type": "application/json"
};

const CREDENTIALS: RequestCredentials = "include";

async function readJson<T>(response: Response): Promise<T> {
  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw new Error(GENERATOR_UNAVAILABLE_MSG);
  }

  if (!response.ok) {
    const error = typeof payload === "object" && payload !== null && "error" in payload
      ? String((payload as { error: unknown }).error)
      : GENERATOR_UNAVAILABLE_MSG;
    throw new Error(error);
  }

  return payload as T;
}

export async function retrieveCount() {
  const response = await fetch(`${API_URL}/retrieve_count`, {
    credentials: CREDENTIALS
  });
  return readJson<CountResponse>(response);
}

export async function retrieveUsageStats() {
  const response = await fetch(`${API_URL}/usage_stats`, {
    credentials: CREDENTIALS
  });
  return readJson<UsageStatsResponse>(response);
}

export async function generateInfos(characters: string) {
  const response = await fetch(`${API_URL}/generate_infos`, {
    method: "POST",
    credentials: CREDENTIALS,
    headers: JSON_HEADERS,
    body: JSON.stringify({ characters })
  });
  return readJson<InfosResponse>(response);
}

export async function generatePlecoInfos(file: File) {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(`${API_URL}/generate_pleco_infos`, {
    method: "POST",
    credentials: CREDENTIALS,
    body: formData
  });

  return readJson<InfosResponse>(response);
}

interface GenerateAnkiApkgPayload {
  title: string;
  characters: CharacterInfo[];
  words: WordInfo[];
}

export async function generateAnkiApkg(source: File | GenerateAnkiApkgPayload) {
  const init: RequestInit = { method: "POST", credentials: CREDENTIALS };

  if (source instanceof File) {
    const formData = new FormData();
    formData.append("file", source);
    init.body = formData;
  } else {
    init.headers = JSON_HEADERS;
    init.body = JSON.stringify(source);
  }

  const response = await fetch(`${API_URL}/generate_anki_apkg`, init);

  if (!response.ok) {
    let message = GENERATOR_UNAVAILABLE_MSG;
    try {
      const payload = await response.json();
      if (payload && typeof payload.error === "string") {
        message = payload.error;
      }
    } catch {
      // Keep the generic message when the backend returns a non-JSON error.
    }
    throw new Error(message);
  }

  return response.blob();
}

export async function generateSheet(payload: Record<string, string>) {
  const response = await fetch(`${API_URL}/generate_sheet`, {
    method: "POST",
    credentials: CREDENTIALS,
    headers: JSON_HEADERS,
    body: JSON.stringify(payload)
  });

  return readJson<SheetResponse>(response);
}

export async function retrieveSheet(id: string) {
  const params = new URLSearchParams({ id });
  const response = await fetch(`${API_URL}/retrieve_sheet?${params.toString()}`, {
    credentials: CREDENTIALS
  });
  if (!response.ok) {
    throw new Error(GENERATOR_UNAVAILABLE_MSG);
  }

  return response.blob();
}

export async function generateStoryPdf(title: string, stories: ReadingStory[]) {
  const response = await fetch(`${API_URL}/generate_story_pdf`, {
    method: "POST",
    credentials: CREDENTIALS,
    headers: JSON_HEADERS,
    body: JSON.stringify({ title, stories })
  });

  if (!response.ok) {
    let message = GENERATOR_UNAVAILABLE_MSG;
    try {
      const payload = await response.json();
      if (payload && typeof payload.error === "string") {
        message = payload.error;
      }
    } catch {
      // Keep the generic message when the backend returns a non-JSON error.
    }
    throw new Error(message);
  }

  return response.blob();
}

interface GenerateReadingStoriesPayload {
  characters: CharacterInfo[];
  words: WordInfo[];
  vocabularyTerms: string[];
  storyLengths: StoryLength[];
  level: StoryLevel;
  includePinyin: boolean;
  includeGlossary: boolean;
  includeTranslation: boolean;
  captchaToken: string;
}

export async function retrieveStoryCaptchaConfig() {
  const response = await fetch(`${API_URL}/story_captcha_config`, {
    credentials: CREDENTIALS
  });
  return readJson<StoryCaptchaConfig>(response);
}

export async function generateReadingStories(payload: GenerateReadingStoriesPayload) {
  const response = await fetch(`${API_URL}/generate_reading_stories`, {
    method: "POST",
    credentials: CREDENTIALS,
    headers: JSON_HEADERS,
    body: JSON.stringify(payload)
  });

  return readJson<{ jobId: string; status: "queued"; storyCount: number }>(response);
}

export async function retrieveReadingStoryJob(jobId: string) {
  const response = await fetch(`${API_URL}/reading_story_jobs/${encodeURIComponent(jobId)}`, {
    credentials: CREDENTIALS
  });
  return readJson<ReadingStoryJob>(response);
}

export async function trackClientEvent(event: string, metadata?: Record<string, string | number | boolean>) {
  try {
    await fetch(`${API_URL}/client_event`, {
      method: "POST",
      credentials: CREDENTIALS,
      headers: JSON_HEADERS,
      body: JSON.stringify({ event, metadata: metadata ?? {} })
    });
  } catch {
    // Usage tracking should never interrupt worksheet creation.
  }
}
