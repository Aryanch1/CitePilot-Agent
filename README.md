# CitePilot Agent

A Jarvis like research assistant built by Aryanmouli Cherupalli. Add your
sources, ask in plain words, and every claim comes back with a citation.
When your sources do not cover a question, CitePilot says so plainly
instead of inventing an answer.

## Who it helps

Students, writers, analysts, and anyone who reads reports and articles
and wants answers they can check. If a sentence matters, you can see
exactly which source it came from.

## What it does

- Add sources by pasting text with a title, loading a local text or
  markdown file, or fetching a web page address. Sources persist locally.
- Ask a question and get an extractive answer built only from your
  sources, ranked by keyword overlap, with a citation like [S1] on every
  claim sentence.
- Summarize one source, or brief across every source with citations.
- Extract key claims: sentences carrying numbers, dates, or strong verbs.
- Compare two sources: shared topics, points only in each, and possible
  numeric conflicts flagged honestly as possible, never certain.
- Credibility checklist score with plain reasons. It is a checklist of
  signals, not a truth verdict.
- Follow up questions generated from gaps between your sources.
- Follow up tracking: save open questions, list them, close them when
  resolved. They are remembered and surfaced in the briefing.
- Memory of your preferences, such as brief length, persisted between
  sessions, viewable, and clearable.
- A daily research briefing: sources added, open follow ups, top claims.
- Voice output where the platform allows, with a typed fallback that is
  labelled plainly when no voice engine exists.
- Every command shows its plan first: understand, plan, use the tool,
  report back. Saved state is verified by reading it back from disk.

## Gemini governing and demo mode honesty

When a Gemini key is present, general synthesis questions are answered by
Gemini. The key is read only from the environment or pasted by you into
the app on your own device. It is never in the code and never logged.

With no key, CitePilot runs in clearly labelled offline demo mode. Every
local research tool still works in full, because answers come from your
sources. A key that fails falls back to demo mode with a plain message.
It never crashes and never invents an answer to fill the gap.

## How to run on desktop

Download route: the GitHub Actions workflow in this repo builds a Windows
exe with PyInstaller and publishes it to the repo Releases page as
CitePilot.exe. Download it and double click. No install needed. The exe
is unsigned, so Windows SmartScreen may ask you to confirm the first
time. Choose More info, then Run anyway.

Python route, standard library only:

```bash
cd desktop
python cli.py "sample sources"
python cli.py "ask what does solar cost per watt?"
python cli.py            # interactive session
python app.py            # desktop window
```

For live Gemini synthesis on desktop, set your free key first:

```bash
# Windows PowerShell
$env:GEMINI_API_KEY = "your key here"
# macOS or Linux
export GEMINI_API_KEY="your key here"
```

## How to run on mobile and online

Android route: the GitHub Actions workflow builds an installable APK and
publishes it to the repo Releases page as CitePilot.apk. It is signed
with a debug key, so Android may ask you to allow installing from your
browser or files the first time.

Expo route:

```bash
npm install
npm run web        # Expo web in your browser
npm start          # scan the QR code with Expo Go
npm run export:web # static web build into dist
```

On the web build, Gemini runs server side through `api/ask.js`, which
reads `GEMINI_API_KEY` from the hosting environment. On mobile you can
paste your own free key in the app; it stays on your device.

## Example session

Real output from a local run in offline demo mode. The full session,
including summaries, comparison, credibility, and briefing, lives in
`examples/trial-session.txt`.

```text
$ python cli.py "sample sources"
Plan: store the source, then verify it saved.
[offline demo mode (no Gemini key set)] tool=add_source verified=True
Loaded sample sources: [S1] Solar Cost Report 2024, [S2] Home Energy Study, [S3] Grid Storage Brief. Try: ask what does solar cost per watt?

$ python cli.py "ask what does solar cost per watt?"
Plan: search your sources, rank matching sentences, cite each claim.
[offline demo mode (no Gemini key set)] tool=ask verified=True
From your sources:
- Rooftop solar systems cost $3.40 per watt installed according to installer invoices gathered in 2025. [S2]
- The average installed cost of rooftop solar fell to $2.80 per watt in 2024, down from $3.10 per watt in 2022. [S1]
- The study shows households saved $1,400 per year on electricity bills after installing solar. [S2]
- The report found that solar payback periods shortened to 7 years in sunny states. [S1]
- Solar farms paired with batteries delivered power during evening peaks. [S3]
Cited: [S1], [S2], [S3].

$ python cli.py "ask what is the best recipe for banana bread?"
Plan: search your sources, rank matching sentences, cite each claim.
[offline demo mode (no Gemini key set)] tool=ask verified=True
None of your 3 source(s) cover that, so I will not invent an answer. Add a source on this topic, or try follow up questions to see the gaps.
```

## Tests

```bash
pip install -r requirements.txt
python -m pytest tests/test_agent.py -q   # 26 tests
npm test                                   # 13 node tests
npm run typecheck
```

## Tech used

Python standard library for the desktop core and Tkinter window. Expo and
React Native with TypeScript for mobile and web, AsyncStorage for
persistence, a small JavaScript mirror of the engine, and a serverless
endpoint for Gemini on the web. GitHub Actions builds the Windows exe
with PyInstaller and the Android APK with Gradle.

## License

MIT License. Copyright (c) 2026 Aryanmouli Cherupalli. See LICENSE.
