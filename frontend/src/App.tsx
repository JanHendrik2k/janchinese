import {
  AlertCircle,
  Check,
  Download,
  FileText,
  FileUp,
  LoaderCircle,
  Minus,
  Plus,
  RefreshCw,
  Sparkles,
  X
} from "lucide-react";
import {
  type ChangeEvent,
  type FormEvent,
  type KeyboardEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState
} from "react";
import { API_URL, generateAnkiApkg, generateInfos, generatePlecoInfos, generateReadingStories, generateSheet, generateStoryPdf, retrieveCount, retrieveReadingStoryJob, retrieveSheet, retrieveStoryCaptchaConfig, trackClientEvent } from "./api";
import SupportDialog from "./SupportDialog";
import TurnstileWidget, { type TurnstileWidgetHandle } from "./TurnstileWidget";
import type { CharacterInfo, Guide, ReadingStory, ReadingStoryFailure, StoryCaptchaConfig, StoryLength, StoryLevel, StrokeOrderColor, WordInfo } from "./types";

const DEFAULT_CHARACTERS = "(你好)我(喜歡)學(中文)";
const MAX_INPUT_CHARACTERS = 100;
const MAX_STORY_VOCAB_CHARACTERS = 100;
const MAX_STORY_VOCAB_TERMS = 55;
const SHORT_STORY_VOCAB_CHARACTERS = 8;
const MEDIUM_STORY_VOCAB_CHARACTERS = 14;
const LONG_STORY_VOCAB_CHARACTERS = 20;
const SHORT_STORY_VOCAB_TERMS = 5;
const MEDIUM_STORY_VOCAB_TERMS = 8;
const LONG_STORY_VOCAB_TERMS = 11;
const MAX_READING_STORIES = 5;
const STORY_JOB_POLL_TIMEOUT_MS = 10 * 60 * 1000;
type StoryPlan = Record<StoryLength, number>;
type StoryTermCandidate = { term: string; sourceCharacters: number };

const guideOptions: Array<{ value: Guide; label: string; detail: string }> = [
  { value: "none", label: "None", detail: "Blank practice grid" },
  { value: "star", label: "X Star", detail: "Diagonal guides" },
  { value: "cross", label: "+ Cross", detail: "Centered guides" },
  { value: "cross_star", label: "Mi Grid", detail: "Full practice guide" },
  { value: "character", label: "Character", detail: "Character overlay" }
];

const strokeColors: Array<{ value: StrokeOrderColor; label: string; swatch: string }> = [
  { value: "black", label: "Black", swatch: "#202020" },
  { value: "red", label: "Red", swatch: "#9f2a2a" },
  { value: "blue", label: "Blue", swatch: "#2d5f8f" },
  { value: "green", label: "Green", swatch: "#2f6f58" }
];

const storyLengthOptions: Array<{ value: StoryLength; label: string }> = [
  { value: "short", label: "Short" },
  { value: "medium", label: "Medium" },
  { value: "long", label: "Long" }
];

function App() {
  const [charactersInput, setCharactersInput] = useState(DEFAULT_CHARACTERS);
  const [plecoImport, setPlecoImport] = useState<{ name: string; size: number } | null>(null);
  const [plecoFile, setPlecoFile] = useState<File | null>(null);
  const [title, setTitle] = useState("Vocabulary");
  const [guide, setGuide] = useState<Guide>("cross");
  const [strokeOrderColor, setStrokeOrderColor] = useState<StrokeOrderColor>("black");
  const [worksheetId, setWorksheetId] = useState<string | null>(null);
  const [characterInfos, setCharacterInfos] = useState<CharacterInfo[]>([]);
  const [wordInfos, setWordInfos] = useState<WordInfo[]>([]);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [sheetError, setSheetError] = useState<string | null>(null);
  const [ankiError, setAnkiError] = useState<string | null>(null);
  const [storyError, setStoryError] = useState<string | null>(null);
  const [isLoadingInfos, setIsLoadingInfos] = useState(false);
  const [isGeneratingSheet, setIsGeneratingSheet] = useState(false);
  const [isGeneratingAnki, setIsGeneratingAnki] = useState(false);
  const [isStoryPanelOpen, setIsStoryPanelOpen] = useState(false);
  const [isGeneratingStories, setIsGeneratingStories] = useState(false);
  const [isDownloadingStories, setIsDownloadingStories] = useState(false);
  const [storyCaptchaConfig, setStoryCaptchaConfig] = useState<StoryCaptchaConfig | null>(null);
  const [isLoadingStoryCaptcha, setIsLoadingStoryCaptcha] = useState(false);
  const [storyCaptchaError, setStoryCaptchaError] = useState<string | null>(null);
  const [storyCaptchaToken, setStoryCaptchaToken] = useState<string | null>(null);
  const [storyPlan, setStoryPlan] = useState<StoryPlan>({ short: 1, medium: 0, long: 0 });
  const [storyVocabularySeed, setStoryVocabularySeed] = useState(0);
  const [storyLevel, setStoryLevel] = useState<StoryLevel>("uploaded");
  const [includePinyin, setIncludePinyin] = useState(true);
  const [includeGlossary, setIncludeGlossary] = useState(true);
  const [includeTranslation, setIncludeTranslation] = useState(false);
  const [readingStories, setReadingStories] = useState<ReadingStory[]>([]);
  const [storyFailures, setStoryFailures] = useState<ReadingStoryFailure[]>([]);
  const [storyGenerationProgress, setStoryGenerationProgress] = useState({ completed: 0, total: 0 });
  const [hasCompletedExport, setHasCompletedExport] = useState(false);
  const [generatedCount, setGeneratedCount] = useState("...");
  const [generationScrollRequest, setGenerationScrollRequest] = useState(0);
  const [isSupportDialogOpen, setIsSupportDialogOpen] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const generationActionsRef = useRef<HTMLDivElement>(null);
  const turnstileWidgetRef = useRef<TurnstileWidgetHandle>(null);

  const inputVocabularyCharacters = useMemo(() => countInputVocabularyCharacters(charactersInput), [charactersInput]);
  const isInputOverLimit = inputVocabularyCharacters > MAX_INPUT_CHARACTERS;
  const previewCharacters = useMemo(() => collectPreviewCharacters(charactersInput), [charactersInput]);
  const storyTerms = useMemo(() => getRequiredStoryTerms(characterInfos, wordInfos), [characterInfos, wordInfos]);
  const storyTermsKey = useMemo(() => storyTerms.map((term) => `${term.term}:${term.sourceCharacters}`).join("\u0001"), [storyTerms]);
  const storyCount = useMemo(() => countStoryPlan(storyPlan), [storyPlan]);
  const storyVocabBudget = useMemo(() => getStoryPlanVocabBudget(storyPlan), [storyPlan]);
  const storyVocabTermBudget = useMemo(() => getStoryPlanVocabTermBudget(storyPlan), [storyPlan]);
  const totalStoryVocabCharacters = useMemo(() => countTermCharacters(storyTerms), [storyTerms]);
  const shuffledStoryTerms = useMemo(
    () => shuffleStoryTerms(storyTerms, storyVocabularySeed),
    [storyTerms, storyVocabularySeed]
  );
  const availableStoryTerms = useMemo(
    () => getLimitedStoryTerms(shuffledStoryTerms, MAX_STORY_VOCAB_CHARACTERS, MAX_STORY_VOCAB_TERMS),
    [shuffledStoryTerms]
  );
  const storyTermsForRun = useMemo(
    () => getLimitedStoryTerms(shuffledStoryTerms, storyVocabBudget, storyVocabTermBudget),
    [shuffledStoryTerms, storyVocabBudget, storyVocabTermBudget]
  );
  const storyVocabCharacters = useMemo(() => countTermCharacters(storyTermsForRun), [storyTermsForRun]);
  const availableStoryVocabCharacters = useMemo(() => countTermCharacters(availableStoryTerms), [availableStoryTerms]);
  const storyTermsPreview = useMemo(() => storyTermsForRun.slice(0, 14), [storyTermsForRun]);
  const hiddenStoryTerms = Math.max(0, storyTermsForRun.length - storyTermsPreview.length);
  const unusedStoryVocabCharacters = Math.max(0, availableStoryVocabCharacters - storyVocabCharacters);
  const storyPlanSummary = useMemo(() => formatStoryPlan(storyPlan), [storyPlan]);
  const hasInfos = worksheetId !== null && characterInfos.length > 0;
  const activeStep = hasCompletedExport ? 3 : hasInfos ? 2 : 1;

  useEffect(() => {
    retrieveCount()
      .then((response) => setGeneratedCount(response.count))
      .catch(() => setGeneratedCount("N/A"));
    trackClientEvent("app_loaded");
  }, []);

  useEffect(() => {
    setStoryPlan(getDefaultStoryPlan(storyTerms));
    setStoryVocabularySeed(createRandomSeed());
  }, [storyTermsKey]);

  useEffect(() => {
    if (generationScrollRequest === 0) {
      return;
    }

    generationActionsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [generationScrollRequest]);

  function completeExport(exportType: "worksheet" | "anki" | "reading_story") {
    setHasCompletedExport(true);
    setIsSupportDialogOpen(true);
    trackClientEvent("support_prompt_opened", { export_type: exportType });
  }

  function markSheetDirty() {
    setHasCompletedExport(false);
    setSheetError(null);
    setAnkiError(null);
    setReadingStories([]);
    setStoryFailures([]);
    setStoryGenerationProgress({ completed: 0, total: 0 });
    setStoryError(null);
  }

  function resetGeneratedData() {
    setWorksheetId(null);
    setCharacterInfos([]);
    setWordInfos([]);
    setWarnings([]);
    setHasCompletedExport(false);
    setSheetError(null);
    setAnkiError(null);
    setReadingStories([]);
    setStoryFailures([]);
    setStoryGenerationProgress({ completed: 0, total: 0 });
    setStoryError(null);
  }

  async function handleGenerateInfos(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setPlecoImport(null);
    setPlecoFile(null);
    setIsLoadingInfos(true);

    try {
      const response = await generateInfos(charactersInput);
      if (response.error) {
        setError(response.error);
        return;
      }

      const generatedWorksheetId = response.id ?? null;
      const generatedCharacters = response.characters ?? [];
      setWorksheetId(generatedWorksheetId);
      setCharacterInfos(generatedCharacters);
      setWordInfos(response.words ?? []);
      setWarnings(response.warnings ?? []);
      setHasCompletedExport(false);
      setSheetError(null);
      setAnkiError(null);
      setReadingStories([]);
      setStoryError(null);
      if (generatedWorksheetId !== null && generatedCharacters.length > 0) {
        setGenerationScrollRequest((current) => current + 1);
      }
    } catch (caught) {
      setError(getErrorMessage(caught));
    } finally {
      setIsLoadingInfos(false);
    }
  }

  async function handlePlecoFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) {
      return;
    }

    setError(null);
    setPlecoImport(null);
    setPlecoFile(null);
    resetGeneratedData();
    setIsLoadingInfos(true);

    try {
      const response = await generatePlecoInfos(file);
      if (response.error) {
        setError(response.error);
        return;
      }

      const characters = response.characters ?? [];
      const words = response.words ?? [];
      setWorksheetId(response.id ?? null);
      setCharacterInfos(characters);
      setWordInfos(words);
      setWarnings(response.warnings ?? []);
      setCharactersInput(formatImportedCharacters(characters, words));
      setPlecoImport({ name: file.name, size: file.size });
      setPlecoFile(file);
    } catch (caught) {
      setError(getErrorMessage(caught));
    } finally {
      setIsLoadingInfos(false);
    }
  }

  function removePlecoImport() {
    setPlecoImport(null);
    setPlecoFile(null);
    setCharactersInput("");
    resetGeneratedData();
    setError(null);
  }

  async function handleCreateWorksheet() {
    if (!worksheetId) {
      setSheetError("Generate character information before creating the worksheet.");
      return;
    }

    setSheetError(null);
    setIsGeneratingSheet(true);

    try {
      const response = await generateSheet(buildSheetPayload(worksheetId, title, guide, strokeOrderColor, characterInfos, wordInfos));
      if (response.error) {
        setSheetError(response.error);
        return;
      }

      const blob = await retrieveSheet(worksheetId);
      downloadBlob(blob, `${sanitizeFilename(title) || "worksheet"}.pdf`);
      completeExport("worksheet");
      retrieveCount()
        .then((countResponse) => setGeneratedCount(countResponse.count))
        .catch(() => undefined);
    } catch (caught) {
      setSheetError(getErrorMessage(caught));
    } finally {
      setIsGeneratingSheet(false);
    }
  }

  async function handleCreateAnkiFlashcards() {
    if (!hasInfos) {
      setAnkiError("Generate vocabulary information before creating Anki flashcards.");
      return;
    }

    setAnkiError(null);
    setIsGeneratingAnki(true);

    try {
      const source = plecoFile ?? {
        title,
        characters: characterInfos,
        words: wordInfos
      };
      const blob = await generateAnkiApkg(source);
      const baseName = plecoFile
        ? sanitizeFilename(plecoFile.name.replace(/\.[^/.]+$/, "")) || "pleco-flashcards"
        : sanitizeFilename(title) || "vocabulary";
      downloadBlob(blob, `${baseName}.apkg`);
      completeExport("anki");
    } catch (caught) {
      setAnkiError(getErrorMessage(caught));
    } finally {
      setIsGeneratingAnki(false);
    }
  }

  function handleCreateReadingStory() {
    setStoryError(null);
    setStoryVocabularySeed(createRandomSeed());
    setIsStoryPanelOpen(true);
    if (storyCaptchaConfig === null && !isLoadingStoryCaptcha) {
      loadStoryCaptchaConfig();
    }
    trackClientEvent("story_panel_opened", {
      characters: characterInfos.length,
      words: wordInfos.length
    });
  }

  async function loadStoryCaptchaConfig() {
    setStoryCaptchaError(null);
    setIsLoadingStoryCaptcha(true);
    try {
      setStoryCaptchaConfig(await retrieveStoryCaptchaConfig());
    } catch (caught) {
      setStoryCaptchaConfig(null);
      setStoryCaptchaError(getErrorMessage(caught));
    } finally {
      setIsLoadingStoryCaptcha(false);
    }
  }

  const handleStoryCaptchaTokenChange = useCallback((token: string | null) => {
    setStoryCaptchaToken(token);
  }, []);

  async function handleGenerateStories() {
    if (!hasInfos) {
      setStoryError("Generate vocabulary information before creating a reading story.");
      return;
    }
    if (!storyCaptchaToken) {
      setStoryError("Complete the human verification before generating a reading story.");
      return;
    }

    setStoryError(null);
    setReadingStories([]);
    setStoryFailures([]);
    setStoryGenerationProgress({ completed: 0, total: storyCount });
    setIsGeneratingStories(true);

    try {
      const queued = await generateReadingStories({
        characters: characterInfos,
        words: wordInfos,
        vocabularyTerms: storyTermsForRun.map((term) => term.term),
        storyLengths: expandStoryPlan(storyPlan),
        level: storyLevel,
        includePinyin,
        includeGlossary,
        includeTranslation,
        captchaToken: storyCaptchaToken
      });
      setStoryGenerationProgress({ completed: 0, total: queued.storyCount });
      const pollingStartedAt = Date.now();

      while (true) {
        const job = await retrieveReadingStoryJob(queued.jobId);
        setReadingStories(job.stories);
        setStoryFailures(job.failures);
        setStoryGenerationProgress({ completed: job.completedCount, total: job.storyCount });

        if (["completed", "partial", "failed"].includes(job.status)) {
          if (job.status === "failed" && job.stories.length === 0) {
            setStoryError(job.error || job.failures[0]?.error || "The AI could not generate any stories.");
          }
          break;
        }
        if (Date.now() - pollingStartedAt >= STORY_JOB_POLL_TIMEOUT_MS) {
          throw new Error("Story generation is still taking too long. Completed stories remain available below.");
        }
        await wait(1000);
      }
    } catch (caught) {
      setStoryError(getErrorMessage(caught));
    } finally {
      setIsGeneratingStories(false);
      setStoryCaptchaToken(null);
      turnstileWidgetRef.current?.reset();
    }
  }

  async function handleDownloadStoryPdf() {
    if (readingStories.length === 0) {
      setStoryError("Generate a story preview before downloading the PDF.");
      return;
    }

    setStoryError(null);
    setIsDownloadingStories(true);

    try {
      const blob = await generateStoryPdf("Reading Stories", readingStories);
      downloadBlob(blob, `${sanitizeFilename(title) || "reading-stories"}-stories.pdf`);
      completeExport("reading_story");
    } catch (caught) {
      setStoryError(getErrorMessage(caught));
    } finally {
      setIsDownloadingStories(false);
    }
  }

  function updateCharacterInfo(index: number, field: keyof Omit<CharacterInfo, "character">, value: string) {
    setCharacterInfos((current) =>
      current.map((info, currentIndex) => (currentIndex === index ? { ...info, [field]: value } : info))
    );
    markSheetDirty();
  }

  function updateWordDefinitions(index: number, definitions: string[]) {
    setWordInfos((current) =>
      current.map((word, currentIndex) => (currentIndex === index ? { ...word, definition: definitions } : word))
    );
    markSheetDirty();
  }

  function updateWordPinyin(index: number, pinyin: string) {
    setWordInfos((current) =>
      current.map((word, currentIndex) => (currentIndex === index ? { ...word, pinyin } : word))
    );
    markSheetDirty();
  }

  function updateStoryPlan(length: StoryLength, delta: number) {
    setReadingStories([]);
    setStoryError(null);
    setStoryPlan((current) => {
      const currentTotal = countStoryPlan(current);
      if (delta > 0 && currentTotal >= MAX_READING_STORIES) {
        return current;
      }

      const next = {
        ...current,
        [length]: Math.max(0, current[length] + delta)
      };

      if (countStoryPlan(next) === 0) {
        return current;
      }

      return next;
    });
  }

  function updateStoryLevel(level: StoryLevel) {
    setStoryLevel(level);
    setReadingStories([]);
    setStoryError(null);
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <a className="brand" href={getHomeUrl()} aria-label="Chinese Worksheet Generator home">
          <span className="brand-mark">字</span>
          <span>
            <strong>Chinese Worksheet Generator</strong>
            <small>Practice sheets with editable pinyin and definitions</small>
          </span>
        </a>
        <div className="topbar-meta">
          <span>{generatedCount === "N/A" ? "Count unavailable" : `${generatedCount} generated`}</span>
          <span title={`Backend API: ${API_URL}`}>{generatedCount === "N/A" ? "API offline" : "API connected"}</span>
          <span>No sign-in needed</span>
        </div>
      </header>

      <section className="workflow" aria-label="Worksheet workflow">
        <Step label="Compose" number={1} active={activeStep === 1} complete={activeStep > 1} />
        <Step label="Review" number={2} active={activeStep === 2} complete={activeStep > 2} />
        <Step label="Export" number={3} active={activeStep === 3} complete={false} />
      </section>

      <div className="workspace">
        <form className="panel composer-panel" onSubmit={handleGenerateInfos}>
          <div className="panel-header">
            <div>
              <p className="eyebrow">Input</p>
              <h1>Create a worksheet</h1>
            </div>
            <button className="icon-button" type="button" title="Reset form" onClick={() => {
              setCharactersInput(DEFAULT_CHARACTERS);
              setTitle("Vocabulary");
              setGuide("cross");
              setStrokeOrderColor("black");
              setPlecoImport(null);
              setPlecoFile(null);
              resetGeneratedData();
              setError(null);
            }}>
              <RefreshCw size={18} aria-hidden="true" />
            </button>
          </div>

          <label className="field">
            <span>Characters and words</span>
            <textarea
              value={charactersInput}
              readOnly={plecoImport !== null}
              aria-invalid={isInputOverLimit && plecoImport === null}
              className={[
                plecoImport ? "readonly-textarea" : "",
                isInputOverLimit && plecoImport === null ? "limit-exceeded" : ""
              ].filter(Boolean).join(" ") || undefined}
              onChange={(event) => {
                setCharactersInput(event.target.value);
                resetGeneratedData();
                setError(null);
              }}
              placeholder="(你好)我(喜歡)"
              rows={4}
            />
            <small>
              {plecoImport
                ? "Imported from Pleco. Remove the uploaded file to edit this text manually."
                : `Use parentheses to group characters into words. ${inputVocabularyCharacters}/${MAX_INPUT_CHARACTERS} worksheet chars`}
            </small>
          </label>

          <div className="form-grid">
            <label className="field">
              <span>Worksheet title</span>
              <input
                maxLength={20}
                value={title}
                onChange={(event) => {
                  setTitle(event.target.value);
                  markSheetDirty();
                }}
                placeholder="Vocabulary"
              />
            </label>

            <label className="field">
              <span>Guide style</span>
              <select
                value={guide}
                onChange={(event) => {
                  setGuide(event.target.value as Guide);
                  markSheetDirty();
                }}
              >
                {guideOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <fieldset className="swatch-field">
            <legend>Stroke order color</legend>
            <div className="swatch-list">
              {strokeColors.map((color) => (
                <button
                  key={color.value}
                  type="button"
                  className={`swatch-button ${strokeOrderColor === color.value ? "selected" : ""}`}
                  onClick={() => {
                    setStrokeOrderColor(color.value);
                    markSheetDirty();
                  }}
                >
                  <span className="swatch" style={{ backgroundColor: color.swatch }} />
                  {color.label}
                </button>
              ))}
            </div>
          </fieldset>

          {error && <Notice tone="error" messages={[error]} />}
          {warnings.length > 0 && <Notice tone="warning" messages={warnings} />}

          <div className="actions-row" ref={generationActionsRef}>
            <button className="primary-button" type="submit" disabled={isLoadingInfos || plecoImport !== null || isInputOverLimit}>
              {isLoadingInfos ? <LoaderCircle className="spin" size={18} aria-hidden="true" /> : <Sparkles size={18} aria-hidden="true" />}
              Generate info
            </button>
            <button className="secondary-button" type="button" disabled={isLoadingInfos} onClick={() => fileInputRef.current?.click()}>
              <FileUp size={18} aria-hidden="true" />
              Upload Pleco list
            </button>
            <input
              ref={fileInputRef}
              className="visually-hidden"
              type="file"
              accept=".txt,text/plain"
              onChange={handlePlecoFileChange}
            />
            {plecoImport && (
              <div className="uploaded-file" title={plecoImport.name}>
                <FileUp size={17} aria-hidden="true" />
                <span className="uploaded-file-name">{plecoImport.name}</span>
                <span className="uploaded-file-size">{formatFileSize(plecoImport.size)}</span>
                <button type="button" title="Remove uploaded Pleco file" aria-label="Remove uploaded Pleco file" onClick={removePlecoImport}>
                  <X size={15} aria-hidden="true" />
                </button>
              </div>
            )}
          </div>

          <div className="output-actions" aria-label="Output actions">
            <button className="primary-button" type="button" disabled={!hasInfos || isLoadingInfos || isGeneratingSheet} onClick={handleCreateWorksheet}>
              {isGeneratingSheet ? <LoaderCircle className="spin" size={18} aria-hidden="true" /> : <Download size={18} aria-hidden="true" />}
              Create worksheet
            </button>
            <button
              className="primary-button"
              type="button"
              disabled={!hasInfos || isLoadingInfos || isGeneratingAnki}
              title={
                !hasInfos
                  ? "Generate vocabulary information first"
                  : plecoFile
                    ? "Download Anki flashcards from the uploaded Pleco list"
                    : "Download Anki flashcards from the reviewed details"
              }
              onClick={handleCreateAnkiFlashcards}
            >
              {isGeneratingAnki ? <LoaderCircle className="spin" size={18} aria-hidden="true" /> : <Download size={18} aria-hidden="true" />}
              Create Anki flashcards
            </button>
            <button className="secondary-button" type="button" disabled={!hasInfos || isLoadingInfos} onClick={handleCreateReadingStory}>
              <FileText size={18} aria-hidden="true" />
              Create reading story
            </button>
          </div>

          {sheetError && <Notice tone="error" messages={[sheetError]} />}
          {ankiError && <Notice tone="error" messages={[ankiError]} />}
        </form>

        <aside className="panel preview-panel" aria-label="Worksheet preview">
          <div className="panel-header compact">
            <div>
              <p className="eyebrow">Preview</p>
              <h2>{title || "Untitled worksheet"}</h2>
            </div>
            <span className="guide-pill">{guideOptions.find((option) => option.value === guide)?.label}</span>
          </div>
          <div className="worksheet-preview">
            {previewCharacters.map((character, index) => (
              <div className={`preview-cell guide-${guide}`} key={`${character}-${index}`}>
                {guide === "character" && <span className="preview-guide-character">{character}</span>}
                <span className="preview-main-character">{character}</span>
              </div>
            ))}
          </div>
          <div className="preview-caption">
            <span style={{ backgroundColor: strokeColors.find((color) => color.value === strokeOrderColor)?.swatch }} />
            Stroke order in {strokeOrderColor}
          </div>
        </aside>
      </div>

      {isStoryPanelOpen && (
        <section className="story-section">
          <div className="panel story-panel">
            <div className="panel-header compact">
              <div className="story-panel-heading">
                <p className="eyebrow">Reading story</p>
                <h2>Generate a vocabulary story</h2>
                <p className="story-ai-disclaimer">
                  <Sparkles size={14} aria-hidden="true" />
                  <span>
                    <strong> Stories are generated with Cloudflare AI and may contain mistakes. Donations help fund access to stronger models so future stories can be even better.</strong>
                  </span>
                </p>
              </div>
              <button
                className="icon-button"
                type="button"
                title="Close story panel"
                onClick={() => {
                  setIsStoryPanelOpen(false);
                  setStoryError(null);
                  setStoryCaptchaToken(null);
                }}
              >
                <X size={18} aria-hidden="true" />
              </button>
            </div>

            <div className="story-options-grid">
              <div className="story-option">
                <span>Story mix</span>
                <div className="story-plan-list" aria-label="Story mix">
                  {storyLengthOptions.map((option) => (
                    <div className="story-plan-row" key={option.value}>
                      <span>{option.label}</span>
                      <div className="stepper-control">
                        <button
                          type="button"
                          title={`Remove ${option.label.toLowerCase()} story`}
                          disabled={storyPlan[option.value] === 0 || storyCount === 1}
                          onClick={() => updateStoryPlan(option.value, -1)}
                        >
                          <Minus size={15} aria-hidden="true" />
                        </button>
                        <strong>{storyPlan[option.value]}</strong>
                        <button
                          type="button"
                          title={`Add ${option.label.toLowerCase()} story`}
                          disabled={storyCount >= MAX_READING_STORIES}
                          onClick={() => updateStoryPlan(option.value, 1)}
                        >
                          <Plus size={15} aria-hidden="true" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="story-option">
                <span>Vocabulary range</span>
                <div className="story-level-choice" role="radiogroup" aria-label="Story level">
                  <button
                    type="button"
                    className={storyLevel === "uploaded" ? "selected" : ""}
                    aria-pressed={storyLevel === "uploaded"}
                    onClick={() => updateStoryLevel("uploaded")}
                  >
                    <span>Uploaded only</span>
                    <small>Strict practice with your words.</small>
                  </button>
                  <button
                    type="button"
                    className={storyLevel === "easy_extra" ? "selected" : ""}
                    aria-pressed={storyLevel === "easy_extra"}
                    onClick={() => updateStoryLevel("easy_extra")}
                  >
                    <span>Easy extras</span>
                    <small>Add beginner words for flow.</small>
                  </button>
                </div>
              </div>

              <div className="story-option">
                <span>Stories</span>
                <div className="story-count-chip" aria-label="Selected story count">
                  <strong>{storyCount}</strong>
                  <span>{storyPlanSummary}</span>
                </div>
              </div>

              <div className="story-option">
                <span>Include</span>
                <div className="check-list">
                  <label>
                    <input type="checkbox" checked={includePinyin} onChange={(event) => setIncludePinyin(event.target.checked)} />
                    Pinyin
                  </label>
                  <label>
                    <input type="checkbox" checked={includeGlossary} onChange={(event) => setIncludeGlossary(event.target.checked)} />
                    English glossary
                  </label>
                  <label>
                    <input type="checkbox" checked={includeTranslation} onChange={(event) => setIncludeTranslation(event.target.checked)} />
                    English translation
                  </label>
                </div>
              </div>

              <div className="story-option story-vocabulary-option">
                <span>Vocabulary used</span>
                <div className="story-vocabulary-strip">
                  <div className="story-vocabulary-meta">
                    <strong>{storyVocabCharacters}</strong>
                    <span>
                      of {availableStoryVocabCharacters} story-limit chars selected across {storyTermsForRun.length} terms
                    </span>
                  </div>
                  <p className="story-vocabulary-note">
                    {unusedStoryVocabCharacters > 0
                      ? `${unusedStoryVocabCharacters} chars from this sample are not used yet. Add more or longer stories to include them.`
                      : "All vocabulary in this random sample is included in the story mix."}
                    {` The sample is mixed from all ${totalStoryVocabCharacters} worksheet Hanzi, with at most ${MAX_STORY_VOCAB_CHARACTERS} per run.`}
                  </p>
                  <div className="story-term-preview" aria-label="Vocabulary selected for this story run">
                    {storyTermsPreview.length > 0 ? (
                      <>
                        {storyTermsPreview.map((term, index) => (
                          <span className="story-term-chip" key={`${term.term}-${index}`}>{term.term}</span>
                        ))}
                        {hiddenStoryTerms > 0 && <span className="story-term-more">+{hiddenStoryTerms}</span>}
                      </>
                    ) : (
                      <span className="story-term-empty">No vocabulary selected</span>
                    )}
                  </div>
                </div>
              </div>

              <div className="story-option story-captcha-option">
                <span>Human verification</span>
                {isLoadingStoryCaptcha && (
                  <div className="captcha-loading">
                    <LoaderCircle className="spin" size={18} aria-hidden="true" />
                    Loading verification…
                  </div>
                )}
                {storyCaptchaConfig && (
                  <TurnstileWidget
                    ref={turnstileWidgetRef}
                    siteKey={storyCaptchaConfig.siteKey}
                    action={storyCaptchaConfig.action}
                    onTokenChange={handleStoryCaptchaTokenChange}
                  />
                )}
                {storyCaptchaError && (
                  <div className="captcha-config-error" role="alert">
                    <span>{storyCaptchaError}</span>
                    <button className="secondary-button" type="button" onClick={loadStoryCaptchaConfig}>
                      <RefreshCw size={16} aria-hidden="true" />
                      Retry verification
                    </button>
                  </div>
                )}
              </div>
            </div>

            <div className="story-actions">
              <button
                className="primary-button"
                type="button"
                disabled={isGeneratingStories || !storyCaptchaToken}
                title={!storyCaptchaToken ? "Complete the human verification first" : undefined}
                onClick={handleGenerateStories}
              >
                {isGeneratingStories ? <LoaderCircle className="spin" size={18} aria-hidden="true" /> : <Sparkles size={18} aria-hidden="true" />}
                {isGeneratingStories
                  ? `Generating ${storyGenerationProgress.completed}/${storyGenerationProgress.total}…`
                  : readingStories.length > 0 ? "Regenerate" : "Generate story preview"}
              </button>
              <button className="primary-button" type="button" disabled={readingStories.length === 0 || isDownloadingStories || isGeneratingStories} onClick={handleDownloadStoryPdf}>
                {isDownloadingStories ? <LoaderCircle className="spin" size={18} aria-hidden="true" /> : <Download size={18} aria-hidden="true" />}
                Download story PDF
              </button>
            </div>

            {storyError && <Notice tone="error" messages={[storyError]} />}

            {isGeneratingStories && storyGenerationProgress.total > 0 && (
              <p className="story-generation-progress" role="status">
                <LoaderCircle className="spin" size={17} aria-hidden="true" />
                {storyGenerationProgress.completed} of {storyGenerationProgress.total} stories finished. Completed stories appear below as they become ready.
              </p>
            )}

            {storyFailures.length > 0 && (
              <Notice
                tone="warning"
                messages={storyFailures.map((failure) => `Story ${failure.story_index} failed: ${failure.error}`)}
              />
            )}

            {readingStories.length > 0 && (
              <div className="story-preview-list">
                {readingStories.map((story, index) => (
                  <article className="story-card" key={`${story.title}-${index}`}>
                    <div className="story-card-header">
                      <h3>Story {story.story_index ?? index + 1}: {story.title}</h3>
                      <div className="story-vocab">
                        {story.used_vocab.map((term) => (
                          <span key={term}>{term}</span>
                        ))}
                      </div>
                    </div>

                    {story.missing_vocab && story.missing_vocab.length > 0 && (
                      <p className="story-omission-warning">
                        <AlertCircle size={16} aria-hidden="true" />
                        <span>AI omitted after correction: {story.missing_vocab.join(", ")}</span>
                      </p>
                    )}

                    {story.quality_warnings?.map((warning) => (
                      <p className="story-omission-warning" key={warning}>
                        <AlertCircle size={16} aria-hidden="true" />
                        <span>Quality note: {warning}</span>
                      </p>
                    ))}

                    <p className="story-text">
                      {story.segments.map((segment, segmentIndex) =>
                        segment.bold ? (
                          <strong key={`${segment.text}-${segmentIndex}`} title={segment.vocab}>
                            {segment.text}
                          </strong>
                        ) : (
                          <span key={`${segment.text}-${segmentIndex}`}>{segment.text}</span>
                        )
                      )}
                    </p>

                    {story.pinyin && <p className="story-pinyin">{story.pinyin}</p>}

                    {story.translation && <p className="story-translation">{story.translation}</p>}

                    {story.glossary && story.glossary.length > 0 && (
                      <dl className="story-glossary">
                        {story.glossary.map((item) => (
                          <div key={item.term}>
                            <dt>{item.term}</dt>
                            <dd>{item.pinyin ? `${item.pinyin} - ${item.definition}` : item.definition}</dd>
                          </div>
                        ))}
                      </dl>
                    )}
                  </article>
                ))}
              </div>
            )}
          </div>
        </section>
      )}

      {hasInfos && (
        <section className="editor-section">
          <div className="section-heading">
            <div>
              <p className="eyebrow">Review</p>
              <h2>Edit generated details</h2>
              <p className="section-hint">
                If necessary, adjust pinyin and definitions here before creating a worksheet, Anki flashcards, or reading stories.
              </p>
            </div>
          </div>

          <div className="editor-grid">
            <div className="panel editor-panel">
              <div className="panel-header compact">
                <div>
                  <p className="eyebrow">Characters</p>
                  <h3>{characterInfos.length} entries</h3>
                </div>
              </div>
              <div className="character-list">
                {characterInfos.map((info, index) => (
                  <div className="character-row" key={`${info.character}-${index}`}>
                    <div className="character-token">{info.character}</div>
                    <label className="field compact-field">
                      <span>Pinyin</span>
                      <input value={info.pinyin} onChange={(event) => updateCharacterInfo(index, "pinyin", event.target.value)} />
                    </label>
                    <label className="field compact-field definition-field">
                      <span>Definition</span>
                      <input value={info.definition} onChange={(event) => updateCharacterInfo(index, "definition", event.target.value)} />
                    </label>
                  </div>
                ))}
              </div>
            </div>

            <div className="panel editor-panel">
              <div className="panel-header compact">
                <div>
                  <p className="eyebrow">Words</p>
                  <h3>{wordInfos.length} grouped words</h3>
                </div>
              </div>
              {wordInfos.length > 0 ? (
                <div className="word-list">
                  {wordInfos.map((word, index) => (
                    <div className="word-row" key={`${word.characters}-${index}`}>
                      <div className="word-token">{word.characters}</div>
                      <label className="field compact-field">
                        <span>Pinyin</span>
                        <input value={word.pinyin} onChange={(event) => updateWordPinyin(index, event.target.value)} />
                      </label>
                      <DefinitionTags values={word.definition} onChange={(definitions) => updateWordDefinitions(index, definitions)} />
                    </div>
                  ))}
                </div>
              ) : (
                <div className="empty-state">No grouped words found in the current input.</div>
              )}
            </div>
          </div>
        </section>
      )}

      <footer className="privacy-note">
        Anonymous usage metrics protect capacity. Worksheet text and Pleco uploads are not stored in analytics.
      </footer>

      <SupportDialog
        isOpen={isSupportDialogOpen}
        onClose={() => setIsSupportDialogOpen(false)}
        onDonate={() => trackClientEvent("support_kofi_opened")}
      />
    </main>
  );
}

function Step({ label, number, active, complete }: { label: string; number: number; active: boolean; complete: boolean }) {
  return (
    <div className={`step ${active ? "active" : ""} ${complete ? "complete" : ""}`}>
      <span>{complete ? <Check size={15} aria-hidden="true" /> : number}</span>
      {label}
    </div>
  );
}

function Notice({ tone, messages }: { tone: "error" | "warning"; messages: string[] }) {
  return (
    <div className={`notice ${tone}`} role={tone === "error" ? "alert" : "status"}>
      <AlertCircle size={18} aria-hidden="true" />
      <div>
        {messages.map((message) => (
          <p key={message}>{message}</p>
        ))}
      </div>
    </div>
  );
}

function DefinitionTags({ values, onChange }: { values: string[]; onChange: (values: string[]) => void }) {
  const [draft, setDraft] = useState("");
  const normalizedValues = values.filter(Boolean);

  function addDefinition() {
    const value = draft.trim();
    if (!value) {
      return;
    }
    onChange([...normalizedValues, value]);
    setDraft("");
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter" || event.key === ",") {
      event.preventDefault();
      addDefinition();
    }
  }

  return (
    <div className="tag-editor">
      <div className="tag-list" aria-label="Word definitions">
        {normalizedValues.map((value, index) => (
          <span className="tag" key={`${value}-${index}`}>
            {value}
            <button type="button" title={`Remove ${value}`} onClick={() => onChange(normalizedValues.filter((_, currentIndex) => currentIndex !== index))}>
              <X size={14} aria-hidden="true" />
            </button>
          </span>
        ))}
      </div>
      <div className="tag-input-row">
        <input
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Add definition"
        />
        <button className="icon-button" type="button" title="Add definition" onClick={addDefinition}>
          <Plus size={17} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}

function buildSheetPayload(
  id: string,
  title: string,
  guide: Guide,
  strokeOrderColor: StrokeOrderColor,
  characters: CharacterInfo[],
  words: WordInfo[]
) {
  const payload: Record<string, string> = {
    id,
    guide,
    title,
    stroke_order_color: strokeOrderColor
  };

  characters.forEach((info, index) => {
    payload[`pinyin${index}`] = info.pinyin;
    payload[`definition${index}`] = info.definition;
  });

  words.forEach((word, wordIndex) => {
    payload[`word${wordIndex}pinyin`] = word.pinyin;
    word.definition.filter(Boolean).forEach((definition, definitionIndex) => {
      payload[`word${wordIndex}definition${definitionIndex}`] = definition;
    });
  });

  return payload;
}

function getInputVocabularyCharacters(input: string) {
  return Array.from(input.replace(/[()\s（）]/g, ""));
}

function countInputVocabularyCharacters(input: string) {
  return getInputVocabularyCharacters(input).length;
}

function collectPreviewCharacters(input: string) {
  const characters = getInputVocabularyCharacters(input).slice(0, 8);
  return characters.length > 0 ? characters : ["练", "字", "習", "作"];
}

function formatImportedCharacters(characters: CharacterInfo[], words: WordInfo[]) {
  const rawCharacters = characters.map((info) => info.character).join("");
  if (!rawCharacters || words.length === 0) {
    return rawCharacters;
  }

  let cursor = 0;
  let formatted = "";

  words.forEach((word) => {
    if (word.characters.length < 2) {
      return;
    }

    const wordIndex = rawCharacters.indexOf(word.characters, cursor);
    if (wordIndex === -1) {
      return;
    }

    formatted += rawCharacters.slice(cursor, wordIndex);
    formatted += `(${word.characters})`;
    cursor = wordIndex + word.characters.length;
  });

  return formatted + rawCharacters.slice(cursor);
}

function getRequiredStoryTerms(characters: CharacterInfo[], words: WordInfo[]): StoryTermCandidate[] {
  const indexedTerms = getIndexedStoryTerms(characters, words);
  if (indexedTerms !== null) {
    return indexedTerms;
  }

  const characterCounts = new Map<string, number>();
  characters.forEach((info) => {
    if (!info.character) {
      return;
    }
    characterCounts.set(info.character, (characterCounts.get(info.character) ?? 0) + 1);
  });

  const terms: StoryTermCandidate[] = [];
  const usedTerms = new Set<string>();
  words.forEach((word) => {
    const term = word.characters;
    if (!term || usedTerms.has(term)) {
      return;
    }

    let sourceCharacters = 0;
    Array.from(term).forEach((character) => {
      const count = characterCounts.get(character) ?? 0;
      if (count > 0) {
        characterCounts.set(character, count - 1);
        sourceCharacters += 1;
      }
    });
    if (sourceCharacters > 0) {
      terms.push({ term, sourceCharacters });
      usedTerms.add(term);
    }
  });

  characters.forEach((info) => {
    const character = info.character;
    const count = characterCounts.get(character) ?? 0;
    if (character && count > 0 && !usedTerms.has(character)) {
      terms.push({ term: character, sourceCharacters: count });
      characterCounts.set(character, 0);
      usedTerms.add(character);
    }
  });

  return terms;
}

function getIndexedStoryTerms(characters: CharacterInfo[], words: WordInfo[]): StoryTermCandidate[] | null {
  if (words.length === 0) {
    return null;
  }

  const sourceCharacters = characters.map((info) => info.character);
  const ranges = new Map<number, { end: number; term: string }>();
  const coveredIndexes = new Set<number>();
  for (const word of words) {
    const begin = word.character_begin_index;
    const end = word.character_end_index;
    if (
      !Number.isInteger(begin) ||
      !Number.isInteger(end) ||
      begin === undefined ||
      end === undefined ||
      begin < 0 ||
      end < begin ||
      end >= sourceCharacters.length ||
      sourceCharacters.slice(begin, end + 1).join("") !== word.characters
    ) {
      return null;
    }
    for (let index = begin; index <= end; index += 1) {
      if (coveredIndexes.has(index)) {
        return null;
      }
      coveredIndexes.add(index);
    }
    ranges.set(begin, { end, term: word.characters });
  }

  const terms: StoryTermCandidate[] = [];
  const termsByText = new Map<string, StoryTermCandidate>();
  function addTerm(term: string, sourceCharacters: number) {
    if (!term || sourceCharacters <= 0) {
      return;
    }
    const existing = termsByText.get(term);
    if (existing) {
      existing.sourceCharacters += sourceCharacters;
      return;
    }
    const candidate = { term, sourceCharacters };
    terms.push(candidate);
    termsByText.set(term, candidate);
  }

  let index = 0;
  while (index < sourceCharacters.length) {
    const range = ranges.get(index);
    if (range) {
      addTerm(range.term, range.end - index + 1);
      index = range.end + 1;
    } else {
      addTerm(sourceCharacters[index], 1);
      index += 1;
    }
  }
  return terms;
}

function countTermCharacters(terms: StoryTermCandidate[]) {
  return terms.reduce((count, term) => count + term.sourceCharacters, 0);
}

function getLimitedStoryTerms(
  terms: StoryTermCandidate[],
  maxCharacters = MAX_STORY_VOCAB_CHARACTERS,
  maxTerms = MAX_STORY_VOCAB_TERMS
) {
  const limited: StoryTermCandidate[] = [];
  let count = 0;
  const characterLimit = Math.min(maxCharacters, MAX_STORY_VOCAB_CHARACTERS);
  for (const term of terms) {
    if (limited.length >= maxTerms) {
      break;
    }
    const termSize = term.sourceCharacters;
    if (termSize === 0) {
      continue;
    }
    if (count + termSize > characterLimit) {
      continue;
    }
    limited.push(term);
    count += termSize;
  }
  return limited;
}

function createRandomSeed() {
  if (typeof crypto !== "undefined" && typeof crypto.getRandomValues === "function") {
    return crypto.getRandomValues(new Uint32Array(1))[0];
  }
  return Math.floor(Math.random() * 0x100000000);
}

function shuffleStoryTerms(terms: StoryTermCandidate[], seed: number) {
  const shuffled = [...terms];
  let state = seed >>> 0;
  function nextRandom() {
    state += 0x6d2b79f5;
    let value = state;
    value = Math.imul(value ^ (value >>> 15), value | 1);
    value ^= value + Math.imul(value ^ (value >>> 7), value | 61);
    return ((value ^ (value >>> 14)) >>> 0) / 0x100000000;
  }

  for (let index = shuffled.length - 1; index > 0; index -= 1) {
    const swapIndex = Math.floor(nextRandom() * (index + 1));
    [shuffled[index], shuffled[swapIndex]] = [shuffled[swapIndex], shuffled[index]];
  }
  return shuffled;
}

function getDefaultStoryPlan(terms: StoryTermCandidate[]): StoryPlan {
  const limitedTerms = getLimitedStoryTerms(
    terms,
    MAX_STORY_VOCAB_CHARACTERS,
    MAX_STORY_VOCAB_TERMS
  );
  if (limitedTerms.length === 0) {
    return { short: 1, medium: 0, long: 0 };
  }

  const vocabCharacters = countTermCharacters(limitedTerms);
  const vocabTerms = limitedTerms.length;
  const maxUsefulStories = Math.min(MAX_READING_STORIES, limitedTerms.length);
  let bestPlan: StoryPlan = { short: 1, medium: 0, long: 0 };
  let bestScore = Number.POSITIVE_INFINITY;

  for (let short = 0; short <= maxUsefulStories; short += 1) {
    for (let medium = 0; medium <= maxUsefulStories - short; medium += 1) {
      for (let long = 0; long <= maxUsefulStories - short - medium; long += 1) {
        const storyTotal = short + medium + long;
        if (storyTotal === 0) {
          continue;
        }

        const capacity =
          short * SHORT_STORY_VOCAB_CHARACTERS +
          medium * MEDIUM_STORY_VOCAB_CHARACTERS +
          long * LONG_STORY_VOCAB_CHARACTERS;
        const termCapacity =
          short * SHORT_STORY_VOCAB_TERMS +
          medium * MEDIUM_STORY_VOCAB_TERMS +
          long * LONG_STORY_VOCAB_TERMS;
        const underfill =
          Math.max(0, vocabCharacters - capacity) +
          Math.max(0, vocabTerms - termCapacity);
        const overfill =
          Math.max(0, capacity - vocabCharacters) +
          Math.max(0, termCapacity - vocabTerms);
        const score = underfill * 1000 + overfill + storyTotal * 2;

        if (score < bestScore) {
          bestScore = score;
          bestPlan = { short, medium, long };
        }
      }
    }
  }

  return bestPlan;
}

function countStoryPlan(plan: StoryPlan) {
  return plan.short + plan.medium + plan.long;
}

function expandStoryPlan(plan: StoryPlan) {
  return storyLengthOptions
    .flatMap((option) => Array(plan[option.value]).fill(option.value))
    .slice(0, MAX_READING_STORIES);
}

function getStoryPlanVocabBudget(plan: StoryPlan) {
  return Math.min(
    MAX_STORY_VOCAB_CHARACTERS,
    plan.short * SHORT_STORY_VOCAB_CHARACTERS +
      plan.medium * MEDIUM_STORY_VOCAB_CHARACTERS +
      plan.long * LONG_STORY_VOCAB_CHARACTERS
  );
}

function getStoryPlanVocabTermBudget(plan: StoryPlan) {
  return Math.min(
    MAX_STORY_VOCAB_TERMS,
    plan.short * SHORT_STORY_VOCAB_TERMS +
      plan.medium * MEDIUM_STORY_VOCAB_TERMS +
      plan.long * LONG_STORY_VOCAB_TERMS
  );
}

function formatStoryPlan(plan: StoryPlan) {
  const selectedOptions = storyLengthOptions.filter((option) => plan[option.value] > 0);
  if (selectedOptions.length === 1) {
    return selectedOptions[0].label.toLowerCase();
  }

  const parts = selectedOptions.map((option) => `${plan[option.value]} ${option.label.toLowerCase()}`);

  return parts.length > 0 ? parts.join(", ") : "No stories";
}

function wait(milliseconds: number) {
  return new Promise((resolve) => window.setTimeout(resolve, milliseconds));
}

function downloadBlob(blob: Blob, filename: string) {
  const element = document.createElement("a");
  const objectUrl = window.URL.createObjectURL(blob);
  element.href = objectUrl;
  element.download = filename;
  document.body.appendChild(element);
  element.click();
  document.body.removeChild(element);
  window.URL.revokeObjectURL(objectUrl);
}

function sanitizeFilename(value: string) {
  return value.trim().replace(/[\\/:*?"<>|]+/g, "-");
}

function formatFileSize(bytes: number) {
  if (bytes < 1024) {
    return `${bytes} B`;
  }

  const kilobytes = bytes / 1024;
  if (kilobytes < 1024) {
    return `${kilobytes.toFixed(kilobytes < 10 ? 1 : 0)} KB`;
  }

  const megabytes = kilobytes / 1024;
  return `${megabytes.toFixed(megabytes < 10 ? 1 : 0)} MB`;
}

function getHomeUrl() {
  if (window.location.origin && window.location.origin !== "null") {
    return window.location.origin;
  }

  return window.location.href;
}

function getErrorMessage(caught: unknown) {
  return caught instanceof Error ? caught.message : "Failed to complete the request. Please try again.";
}

export default App;
