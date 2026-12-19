// CitePilot Agent engine for mobile and web.
// Author: Aryanmouli Cherupalli. The same plain language research tools
// as the desktop agent: add sources, ask with a citation on every claim,
// summaries, key claims, comparisons, credibility checklists, follow ups,
// preferences and a daily briefing. State is held by the caller
// (AsyncStorage on device) and every answer is built only from sources.

const STOPWORDS = new Set(
  ('the a an and or of to in on for with is are was were be been being ' +
    'it its this that these those as at by from has have had will would ' +
    'can could should may might do does did what when where who why how ' +
    'which than then there their they them he she we you not no yes if ' +
    'but so such into about over under more most other some any each per ' +
    'also one two down typical full see according gathered during').split(' ')
);
const STRONG_VERBS = new Set(
  ('shows found proves proved increases increased decreases decreased ' +
    'grows grew falls fell rises rose costs cost saves saved causes ' +
    'caused leads led reaches reached reports reported finds reveals ' +
    'revealed confirms confirmed warns warned').split(' ')
);

const HELP_TEXT = [
  'Plain language commands I understand:',
  '  add source <title>: <paste the text>',
  '  sample sources',
  '  list sources',
  '  ask <your question>   (answered only from your sources, cited)',
  '  summarize S1          (or: summarize all)',
  '  brief',
  '  claims S1',
  '  compare S1 and S2',
  '  credibility S1        (checklist, not a truth verdict)',
  '  follow up questions',
  '  remember question <text>',
  '  list follow ups',
  '  close follow up <number>',
  '  briefing',
  '  set preference brief length short',
  '  what do you remember',
  '  clear memory',
  '  help',
].join('\n');

const SAMPLE_SOURCES = [
  {
    title: 'Solar Cost Report 2024',
    text:
      'By Priya Nair, published March 2024. The average installed cost of ' +
      'rooftop solar fell to $2.80 per watt in 2024, down from $3.10 per ' +
      'watt in 2022. Panel efficiency reached 22 percent for mainstream ' +
      'modules in 2024. Battery storage adds about $900 per kilowatt hour ' +
      'of capacity. The report found that solar payback periods shortened ' +
      'to 7 years in sunny states. See https://example.com/solar-costs ' +
      'for the full dataset. Installers reported that permitting delays ' +
      'added 45 days to typical projects in 2024.',
  },
  {
    title: 'Home Energy Study',
    text:
      'Author Daniel Osei, 2025. Rooftop solar systems cost $3.40 per watt ' +
      'installed according to installer invoices gathered in 2025. Panel ' +
      'efficiency for budget modules stayed near 20 percent. The study ' +
      'shows households saved $1,400 per year on electricity bills after ' +
      'installing solar. Battery storage prices fell 18 percent in one ' +
      'year. Homeowners said roof condition mattered more than panel ' +
      'brand when choosing a system.',
  },
  {
    title: 'Grid Storage Brief',
    text:
      'Grid scale batteries stored 26 gigawatt hours in 2024. Storage ' +
      'deployment grew 60 percent year over year. Solar farms paired with ' +
      'batteries delivered power during evening peaks. Analysts warn that ' +
      'interconnection queues delay new solar projects by 3 years on ' +
      'average. The brief reports that battery costs will decide how fast ' +
      'solar replaces evening gas generation.',
  },
];

function blankState() {
  return { sources: [], preferences: {}, followups: [], nextId: 1 };
}

function words(text) {
  return String(text || '').toLowerCase().match(/[a-z][a-z0-9']+/g) || [];
}

function keywords(text, minLen = 4) {
  return words(text).filter((w) => w.length >= minLen && !STOPWORDS.has(w));
}

function splitSentences(text) {
  const clean = String(text || '').replace(/\s+/g, ' ').trim();
  if (!clean) return [];
  return clean
    .split(/(?<=[.!?])\s+(?=[A-Z0-9"'])/)
    .map((s) => s.trim())
    .filter((s) => s.length >= 25);
}

function numbersIn(text) {
  return String(text || '').match(/\$?\d[\d,]*(?:\.\d+)?%?/g) || [];
}

function counter(list) {
  const map = {};
  for (const item of list) map[item] = (map[item] || 0) + 1;
  return map;
}

function addSource(state, title, text, origin) {
  const body = String(text || '').trim();
  if (body.length < 40) return null;
  const source = {
    id: `S${state.nextId}`,
    title: String(title || 'Untitled source').trim().slice(0, 120),
    text: body,
    origin: origin || 'pasted text',
    addedOn: new Date().toISOString().slice(0, 10),
  };
  state.nextId += 1;
  state.sources.push(source);
  return source;
}

function findSource(state, ref) {
  const wanted = String(ref || '').trim().toUpperCase();
  return (
    state.sources.find((s) => s.id === wanted) ||
    state.sources.find((s) => wanted && s.title.toLowerCase().includes(wanted.toLowerCase())) ||
    null
  );
}

function rankedSentences(state, question, limit = 5) {
  const qTerms = counter(keywords(question, 3));
  if (!Object.keys(qTerms).length) return [];
  const scored = [];
  for (const source of state.sources) {
    const docTerms = counter(keywords(source.text, 3));
    for (const sentence of splitSentences(source.text)) {
      const sTerms = counter(keywords(sentence, 3));
      let score = 0;
      let overlap = 0;
      for (const term of Object.keys(qTerms)) {
        if (sTerms[term]) {
          overlap += Math.min(qTerms[term], sTerms[term]);
          score += Math.min(qTerms[term], sTerms[term]) / (1 + Math.sqrt(docTerms[term] || 1));
        }
      }
      if (overlap > 0) scored.push({ score: sentence.includes('http') ? score * 0.3 : score, overlap, source, sentence });
    }
  }
  scored.sort((a, b) => b.score - a.score || b.overlap - a.overlap);
  const seen = new Set();
  const picked = [];
  for (const item of scored) {
    const key = item.sentence.toLowerCase().slice(0, 80);
    if (seen.has(key)) continue;
    seen.add(key);
    picked.push(item);
    if (picked.length >= limit) break;
  }
  return picked;
}

function ask(state, question) {
  if (!state.sources.length) {
    return 'I have no sources yet, so I cannot answer from evidence. Add a source first, then ask again.';
  }
  const picked = rankedSentences(state, question);
  if (!picked.length) {
    return (
      `None of your ${state.sources.length} source(s) cover that, so I will ` +
      'not invent an answer. Add a source on this topic, or try follow up ' +
      'questions to see the gaps.'
    );
  }
  const lines = ['From your sources:'];
  for (const item of picked) lines.push(`- ${item.sentence} [${item.source.id}]`);
  const used = [...new Set(picked.map((p) => p.source.id))].sort();
  lines.push(`Cited: ${used.map((u) => `[${u}]`).join(', ')}.`);
  return lines.join('\n');
}

function summarizeSource(source, maxSentences = 3) {
  const sentences = splitSentences(source.text);
  if (!sentences.length) return `[${source.id}] ${source.title} has no full sentences to summarize.`;
  const freq = counter(keywords(source.text));
  const pool = sentences.filter((s) => !s.includes('http'));
  const top = (pool.length ? pool : sentences)
    .map((sentence, index) => ({
      sentence,
      index,
      score: keywords(sentence).reduce((sum, w) => sum + (freq[w] || 0), 0),
    }))
    .sort((a, b) => b.score - a.score)
    .slice(0, maxSentences)
    .sort((a, b) => a.index - b.index);
  return [
    `Summary of [${source.id}] ${source.title}:`,
    ...top.map((t) => `- ${t.sentence} [${source.id}]`),
  ].join('\n');
}

function brief(state) {
  if (!state.sources.length) return 'No sources yet, so there is nothing to brief. Add a source first.';
  const per = { short: 1, medium: 2, long: 4 }[state.preferences['brief length']] || 2;
  return [
    `Research brief across ${state.sources.length} source(s):`,
    ...state.sources.map((s) => `\n${summarizeSource(s, per)}`),
  ].join('\n');
}

function keyClaims(source) {
  const claims = splitSentences(source.text).filter(
    (s) =>
      numbersIn(s).length > 0 ||
      /\b(19|20)\d{2}\b/.test(s) ||
      words(s).some((w) => STRONG_VERBS.has(w))
  );
  if (!claims.length) return `[${source.id}] ${source.title}: no numeric, dated, or strong verb claims found.`;
  return [
    `Key claims in [${source.id}] ${source.title}:`,
    ...claims.slice(0, 8).map((c) => `- ${c} [${source.id}]`),
  ].join('\n');
}

function topTerms(source, n = 12) {
  const freq = counter(keywords(source.text));
  return new Set(Object.keys(freq).sort((a, b) => freq[b] - freq[a]).slice(0, n));
}

function numericConflicts(first, second) {
  const byTerm = (source) => {
    const map = {};
    for (const sentence of splitSentences(source.text)) {
      const nums = numbersIn(sentence);
      if (!nums.length) continue;
      for (const term of new Set(keywords(sentence))) {
        map[term] = map[term] || new Set();
        nums.forEach((n) => map[term].add(n.replace(/,/g, '').replace(/^\$/, '')));
      }
    }
    return map;
  };
  const a = byTerm(first);
  const b = byTerm(second);
  const out = [];
  for (const term of Object.keys(a).filter((t) => b[t]).sort()) {
    const av = [...a[term]].sort().join(', ');
    const bv = [...b[term]].sort().join(', ');
    if (av !== bv) out.push(`'${term}' appears with ${av} in [${first.id}] and ${bv} in [${second.id}].`);
    if (out.length >= 5) break;
  }
  return out;
}

function compare(first, second) {
  const aTerms = topTerms(first);
  const bTerms = topTerms(second);
  const shared = [...aTerms].filter((t) => bTerms.has(t)).sort();
  const onlyA = [...aTerms].filter((t) => !bTerms.has(t)).sort().slice(0, 8);
  const onlyB = [...bTerms].filter((t) => !aTerms.has(t)).sort().slice(0, 8);
  const lines = [
    `Comparing [${first.id}] ${first.title} with [${second.id}] ${second.title}:`,
    `Shared topics: ${shared.join(', ') || 'none obvious'}.`,
    `Only in [${first.id}]: ${onlyA.join(', ') || 'nothing distinct'}.`,
    `Only in [${second.id}]: ${onlyB.join(', ') || 'nothing distinct'}.`,
  ];
  const conflicts = numericConflicts(first, second);
  if (conflicts.length) {
    lines.push('Possible numeric conflicts (check the context, these may measure different things):');
    conflicts.forEach((c) => lines.push(`- ${c}`));
  } else {
    lines.push('No possible numeric conflicts spotted on shared topics.');
  }
  return lines.join('\n');
}

function credibility(source) {
  const text = source.text;
  const checks = [
    ['names an author', /\b(?:[Bb]y|[Aa]uthor)\s+[A-Z][a-z]+/.test(text)],
    ['carries a date or year', /\b(19|20)\d{2}\b/.test(text)],
    ['gives concrete numbers', numbersIn(text).length >= 2],
    ['links to further evidence', text.includes('http')],
    ['has real length (400+ characters)', text.length >= 400],
    ['multiple full sentences', splitSentences(text).length >= 4],
  ];
  const score = checks.filter(([, ok]) => ok).length;
  return [
    `Credibility checklist for [${source.id}] ${source.title}: ${score} of ${checks.length} signals present.`,
    'This is a checklist of signals, not a truth verdict.',
    ...checks.map(([label, ok]) => `- ${label}: ${ok ? 'yes' : 'no'}`),
  ].join('\n');
}

function followUpQuestions(state) {
  if (!state.sources.length) return 'Add sources first, then I can spot the gaps between them.';
  const holderCount = {};
  const freq = {};
  for (const source of state.sources) {
    for (const term of new Set(keywords(source.text))) holderCount[term] = (holderCount[term] || 0) + 1;
    for (const term of keywords(source.text)) freq[term] = (freq[term] || 0) + 1;
  }
  const singletons = Object.keys(holderCount)
    .filter((t) => holderCount[t] === 1)
    .sort((a, b) => freq[b] - freq[a])
    .slice(0, 5);
  const lines = ['Follow up questions worth researching:'];
  for (const term of singletons) {
    const holder = state.sources.find((s) => keywords(s.text).includes(term));
    lines.push(`- Only [${holder.id}] mentions '${term}'. What do other sources say about ${term}?`);
  }
  state.followups
    .filter((f) => f.status === 'open')
    .forEach((f) => lines.push(`- Still open: ${f.question}`));
  if (lines.length === 1) lines.push('- No obvious gaps. Your sources overlap well.');
  return lines.join('\n');
}

function briefing(state) {
  const today = new Date().toISOString().slice(0, 10);
  const addedToday = state.sources.filter((s) => s.addedOn === today);
  const open = state.followups.filter((f) => f.status === 'open');
  const lines = [
    `Daily research briefing for ${today}.`,
    `Sources in your library: ${state.sources.length} (${addedToday.length} added today).`,
    ...addedToday.map((s) => `- Added [${s.id}] ${s.title}`),
    `Open follow ups: ${open.length}.`,
    ...open.map((f) => `- ${f.question}`),
  ];
  let shown = 0;
  for (const source of state.sources) {
    for (const sentence of splitSentences(source.text)) {
      if (numbersIn(sentence).length && shown < 3) {
        if (shown === 0) lines.push('Top claims right now:');
        lines.push(`- ${sentence} [${source.id}]`);
        shown += 1;
      }
    }
    if (shown >= 3) break;
  }
  return lines.join('\n');
}

function planFor(lower) {
  if (/^(add source|sample)/.test(lower)) return 'Plan: store the source, then verify it saved.';
  if (/^(remember question|list follow|close follow)/.test(lower)) return 'Plan: update your open follow up list and verify it saved.';
  if (lower.startsWith('claims')) return 'Plan: extract numeric, dated, and strong verb claims from that source.';
  if (lower === 'briefing' || lower === 'daily briefing') return 'Plan: gather today\'s sources, open follow ups, and top claims.';
  if (lower.startsWith('ask') || lower.endsWith('?')) return 'Plan: search your sources, rank matching sentences, cite each claim.';
  if (lower.includes('summar') || lower.startsWith('brief')) return 'Plan: pull the strongest sentences from your sources, with citations.';
  if (lower.includes('compare')) return 'Plan: line up shared topics, unique points, and possible numeric conflicts.';
  if (lower.includes('credib')) return 'Plan: run the credibility checklist on that source.';
  if (lower.includes('follow')) return 'Plan: check open follow ups and gaps between sources.';
  return 'Plan: understand the request, use the right tool, report back.';
}

// handle(state, command, options) -> { state, tool, reply, verified, plan, mode }
// options: { geminiAnswer?: string|null, mode?: string }
function handle(inputState, command, options = {}) {
  const state = JSON.parse(JSON.stringify(inputState || blankState()));
  if (!state.sources) Object.assign(state, blankState());
  const mode = options.mode || 'offline demo mode (no Gemini key set)';
  const text = String(command || '').trim();
  const lower = text.toLowerCase();
  const plan = planFor(lower);
  const result = (tool, reply, verified = true) => ({ state, tool, reply, verified, plan, mode });

  if (!text || lower === 'help' || lower === 'commands') return result('help', HELP_TEXT);

  if (lower.startsWith('sample sources')) {
    const added = SAMPLE_SOURCES.map((s) => {
      const source = addSource(state, s.title, s.text, 'sample');
      return source ? `[${source.id}] ${s.title}` : null;
    }).filter(Boolean);
    return result('add_source', `Loaded sample sources: ${added.join(', ')}. Try: ask what does solar cost per watt?`);
  }

  if (lower.startsWith('add source')) {
    const rest = text.slice('add source'.length).trim();
    const colon = rest.indexOf(':');
    const title = colon >= 0 ? rest.slice(0, colon) : 'Pasted source';
    const body = colon >= 0 ? rest.slice(colon + 1) : rest;
    const source = addSource(state, title, body);
    if (!source) return result('add_source', 'That source text is too short to research from. Paste a fuller passage.', false);
    return result(
      'add_source',
      `Added [${source.id}] ${source.title} (${splitSentences(source.text).length} sentences). Ask me a question and I will answer only from your sources, with citations.`
    );
  }

  if (lower === 'list sources' || lower === 'sources') {
    if (!state.sources.length) return result('list_sources', 'No sources yet. Say sample sources, or add source with a title and text.');
    return result(
      'list_sources',
      ['Your sources:', ...state.sources.map((s) => `- [${s.id}] ${s.title} (${s.origin})`)].join('\n')
    );
  }

  if (lower.startsWith('ask ')) return result('ask', ask(state, text.slice(4).trim()));

  if (lower.startsWith('summarize') || lower.startsWith('summarise')) {
    const rest = text.split(/\s+/).slice(1).join(' ').trim() || 'all';
    if (rest.toLowerCase() === 'all') return result('summarize', brief(state));
    const source = findSource(state, rest);
    if (!source) return result('summarize', 'I cannot find that source. Say list sources to see the ids.', false);
    return result('summarize', summarizeSource(source));
  }

  if (lower === 'brief' || lower === 'research brief') return result('brief', brief(state));

  if (lower.startsWith('claims')) {
    const source = findSource(state, text.split(/\s+/).slice(1).join(' '));
    if (!source) return result('claims', 'Tell me which source, like claims S1.', false);
    return result('claims', keyClaims(source));
  }

  if (lower.startsWith('compare')) {
    const refs = text.match(/\bS\d+\b/gi) || [];
    if (refs.length < 2) return result('compare', 'Name two sources, like compare S1 and S2.', false);
    const first = findSource(state, refs[0]);
    const second = findSource(state, refs[1]);
    if (!first || !second) return result('compare', 'One of those source ids is not in your library.', false);
    return result('compare', compare(first, second));
  }

  if (lower.startsWith('credibility')) {
    const source = findSource(state, text.split(/\s+/).slice(1).join(' '));
    if (!source) return result('credibility', 'Tell me which source, like credibility S1.', false);
    return result('credibility', credibility(source));
  }

  if (lower.startsWith('remember question')) {
    const question = text.slice('remember question'.length).trim();
    if (!question) return result('followup', 'Give me the question to remember.', false);
    state.followups.push({ question, status: 'open' });
    return result('followup', `Saved as an open follow up: ${question}`);
  }

  if (['list follow ups', 'follow ups', 'open follow ups'].includes(lower)) {
    const open = state.followups.filter((f) => f.status === 'open');
    if (!open.length) return result('followup', 'No open follow ups. Say remember question to save one.');
    return result('followup', ['Open follow ups:', ...open.map((f, i) => `${i + 1}. ${f.question}`)].join('\n'));
  }

  if (lower.startsWith('close follow up')) {
    const match = lower.match(/(\d+)/);
    const open = state.followups.filter((f) => f.status === 'open');
    if (!match || Number(match[1]) < 1 || Number(match[1]) > open.length) {
      return result('followup', 'Say close follow up with the number from list follow ups.', false);
    }
    const item = open[Number(match[1]) - 1];
    item.status = 'closed';
    return result('followup', `Closed follow up: ${item.question}`);
  }

  if (lower.startsWith('follow up questions') || lower.startsWith('followup questions')) {
    return result('followup', followUpQuestions(state));
  }

  if (lower === 'briefing' || lower === 'daily briefing') return result('briefing', briefing(state));

  if (lower.startsWith('set preference')) {
    const rest = text.slice('set preference'.length).trim();
    const match = rest.match(/^(.+?)\s+(?:to|=)\s+(.+)$/) || rest.match(/^(.+?)\s+(\S+)$/);
    if (!match) return result('memory', 'Say it like: set preference brief length short.', false);
    const key = match[1].trim().toLowerCase();
    state.preferences[key] = match[2].trim();
    return result('memory', `Remembered: ${key} is ${match[2].trim()}.`);
  }

  if (['what do you remember', 'memory', 'preferences', 'show preferences'].includes(lower)) {
    const keys = Object.keys(state.preferences).sort();
    if (!keys.length) return result('memory', 'No saved preferences yet. Say set preference brief length short.');
    return result('memory', ['Saved preferences:', ...keys.map((k) => `- ${k}: ${state.preferences[k]}`)].join('\n'));
  }

  if (lower === 'clear memory' || lower === 'forget preferences') {
    state.preferences = {};
    return result('memory', 'Preferences cleared. Your sources and follow ups are untouched.');
  }

  if (state.sources.length && rankedSentences(state, text).length) {
    return result('ask', ask(state, text));
  }
  if (options.geminiAnswer) return result('answer', options.geminiAnswer);
  return result(
    'answer',
    `Offline demo mode: no Gemini key is set, so I only answer from your sources.\n${ask(state, text)}`
  );
}

module.exports = {
  blankState,
  handle,
  ask,
  summarizeSource,
  splitSentences,
  HELP_TEXT,
  SAMPLE_SOURCES,
};
