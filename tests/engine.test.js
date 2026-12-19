// CitePilot JS engine tests. Author: Aryanmouli Cherupalli.
const test = require('node:test');
const assert = require('node:assert');
const { blankState, handle } = require('../lib/engine');

function loaded() {
  return handle(blankState(), 'sample sources').state;
}

test('sample sources load three', () => {
  assert.strictEqual(loaded().sources.length, 3);
});

test('add source pasted text', () => {
  const out = handle(
    blankState(),
    'add source Ocean Notes: Ocean temperatures rose by 1.2 degrees over ' +
      'forty years of satellite records. Coral bleaching events doubled ' +
      'in frequency during the same period.'
  );
  assert.strictEqual(out.state.sources.length, 1);
  assert.strictEqual(out.state.sources[0].title, 'Ocean Notes');
});

test('ask answers with citations on every claim line', () => {
  const out = handle(loaded(), 'ask what does solar cost per watt?');
  assert.ok(out.reply.includes('[S1]'));
  const claims = out.reply.split('\n').filter((l) => l.startsWith('- '));
  assert.ok(claims.length > 0);
  assert.ok(claims.every((l) => l.includes('[S')));
});

test('ask with no coverage is honest, never invents', () => {
  const out = handle(loaded(), 'ask what is the best recipe for banana bread?');
  assert.ok(out.reply.includes('will not invent'));
});

test('summarize and brief cite sources', () => {
  const state = loaded();
  assert.ok(handle(state, 'summarize S1').reply.includes('[S1]'));
  const brief = handle(state, 'brief').reply;
  assert.ok(brief.includes('[S1]') && brief.includes('[S3]'));
});

test('claims extracts numeric claims', () => {
  assert.ok(handle(loaded(), 'claims S1').reply.includes('$2.80'));
});

test('compare finds shared topics and possible conflicts', () => {
  const reply = handle(loaded(), 'compare S1 and S2').reply;
  assert.ok(reply.includes('Shared topics'));
  assert.ok(reply.includes('Possible numeric conflicts'));
});

test('credibility is a checklist, not a verdict', () => {
  const reply = handle(loaded(), 'credibility S1').reply;
  assert.ok(reply.includes('not a truth verdict'));
  assert.ok(reply.includes('names an author: yes'));
});

test('follow ups save, list, close', () => {
  let state = blankState();
  state = handle(state, 'remember question What is the 2026 solar cost?').state;
  assert.ok(handle(state, 'list follow ups').reply.includes('2026 solar cost'));
  state = handle(state, 'close follow up 1').state;
  assert.ok(handle(state, 'list follow ups').reply.includes('No open follow ups'));
});

test('preferences save, view, clear', () => {
  let state = blankState();
  state = handle(state, 'set preference brief length short').state;
  assert.ok(handle(state, 'what do you remember').reply.includes('brief length: short'));
  state = handle(state, 'clear memory').state;
  assert.ok(handle(state, 'what do you remember').reply.includes('No saved preferences'));
});

test('briefing counts sources and open follow ups', () => {
  let state = loaded();
  state = handle(state, 'remember question Check battery prices').state;
  const reply = handle(state, 'briefing').reply;
  assert.ok(reply.includes('Sources in your library: 3'));
  assert.ok(reply.includes('Open follow ups: 1'));
});

test('follow up questions spot gaps', () => {
  assert.ok(handle(loaded(), 'follow up questions').reply.includes('Only [S'));
});

test('offline demo answer is labelled', () => {
  const out = handle(blankState(), 'tell me a story about dragons');
  assert.ok(out.reply.includes('Offline demo mode'));
  assert.ok(out.plan.startsWith('Plan:'));
});
