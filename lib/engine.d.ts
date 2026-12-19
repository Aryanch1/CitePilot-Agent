export interface CiteSource {
  id: string;
  title: string;
  text: string;
  origin: string;
  addedOn: string;
}

export interface CiteState {
  sources: CiteSource[];
  preferences: Record<string, string>;
  followups: { question: string; status: string }[];
  nextId: number;
}

export interface HandleResult {
  state: CiteState;
  tool: string;
  reply: string;
  verified: boolean;
  plan: string;
  mode: string;
}

export function blankState(): CiteState;
export function handle(
  state: CiteState,
  command: string,
  options?: { geminiAnswer?: string | null; mode?: string }
): HandleResult;
export function ask(state: CiteState, question: string): string;
export function summarizeSource(source: CiteSource, maxSentences?: number): string;
export function splitSentences(text: string): string[];
export const HELP_TEXT: string;
export const SAMPLE_SOURCES: { title: string; text: string }[];
