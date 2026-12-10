# Design decisions

## 10 Dec 2026: a second AI judge (Gemini) checks the Claude judge's grounding labels, while the human spot check is postponed

**Decision.** `evaluation/second_judge.py` sends the same 20 spot-check segments (seed 20261118), each with the excerpts it cites, the question and the rubric copied from `docs/grounding.md`, to Gemini through LiteLLM at temperature 0. The Gemini judge never sees the Claude judge's label: items come from `spot_check_labels.yaml`, which holds none, and the Claude labels file is read only after every call is made. The result is reported as agreement between two AI judges from different model families (percent, 3x3 table, Cohen's kappa), never as accuracy.

**Why.** Arnav's 20-segment hand check is postponed, which left the grounding numbers with no outside check at all. A judge from another model family can catch labels one model family gets wrong. It costs at most 25 free-tier calls and no database.

**Alternatives considered.**
- Wait for the human spot check. Not rejected, only postponed: the README says a human spot check is planned, and only that can measure accuracy.
- A second Claude judge. Rejected: the same model family is likely to share the same blind spots, so agreement would say little.
- Show the second judge the first label and ask it to confirm or reject. Rejected: anchoring would push agreement up.

**Limits.** Two AI judges can agree and both be wrong. With n = 20, one label moves agreement by 5 points, and kappa is unstable or undefined when one label dominates, which is expected here.

## 18 Nov 2026: every model attempt in generate() has a 45-second timeout

**Decision.** `generate()` passes `timeout=MODEL_TIMEOUT_S` (45) to `litellm.completion`. LiteLLM applies it to each attempt in a fallback chain (checked against the installed version with a fake provider call: both attempts received `timeout=45`), so the primary model plus one backup take at most 90 seconds. A timeout is an ordinary exception, so `generate()` still returns an error field and never raises, and `/ask` answers 502.

**Why.** During the final evaluation one gemini-3.6-flash call did not return for about five minutes. `generate()` set no timeout and LiteLLM's default is 6000 s, so one hung call could hold a request, and a worker, for up to 100 minutes. This was the one change to `app/` allowed after the finish run froze it, by Arnav's instruction.

**Alternatives considered.**
- A `REQUEST_TIMEOUT` environment variable on Render. Rejected: invisible in the code, and a configuration that can be forgotten is how the gap arose.
- A longer limit (60 or 90 s). Rejected: two attempts would then exceed 100 s, and the measured median answer takes about 7 s on the laptop.
- A shorter limit (20 s). Rejected: the slowest healthy requests in the log took 27 s (production, 27.1 s).

**Consequences.** A healthy answer slower than 45 s is now cut off and the backup tries. Two timeouts in a row give a 502. The strict `xfail` test became three normal tests in `tests/test_known_bugs.py`.

## 18 Nov 2026: final evaluation decisions (finish run, made by Claude Code under the approved plan)

**Decision.** (1) A second, AI-written question set (`evaluation/golden_set_agent.yaml`, `author: claude-code`) and AI grounding labels (`evaluation/grounding_labels_agent.yaml`) are kept in their own files and scored on their own, never added to Arnav's labels. (2) Answers for evaluation go through the real `/ask` route with FastAPI's TestClient on the dev branch, never through a direct model call. (3) `log_stats.py` reads a CSV from `export_logs.py` instead of querying the database. (4) Scripts that write, or should never touch production, call `evaluation/dev_guard.py`, which prints only the host and stops unless it is the dev branch. (5) The evaluation runner sets LiteLLM's `REQUEST_TIMEOUT` (120 s) for its own process; `app/` is unchanged.

**Why.** (1) 19 hand-labelled questions are too few, but numbers from AI labels must stay distinguishable from human ones. (2) Only the real route exercises the live prompt, retrieval, fallback and logging together. (3) Production numbers then come from one read-only SELECT, and the same file can be re-scored offline. (4) A wrong `.env` should stop a script before it writes, not after. (5) One Gemini call hung for about 5 minutes; LiteLLM's default timeout is 6000 s.

**Alternatives considered.**
- Merging AI questions into `golden_set.yaml`. Rejected: the human labels are Arnav's judgement and must stay his.
- Calling Gemini directly for answers. Rejected: it would skip the code being evaluated.
- Fixing the missing timeout in `app/generation.py`. Rejected for this run: the deployed code was frozen; the bug is a strict xfail test in `tests/test_known_bugs.py`.

**Consequences.** Grounding results rest mostly on an AI judge until Arnav's spot check and labels exist. Production latency and the production citation rate are measured only when Arnav runs the export and live-latency scripts.

## 10 Nov 2026: the paste route's status codes, the progress route, and the panel's real layout

**Decision.** POST /videos/paste returns 202 while embedding is pending and 200 once every chunk is embedded. Resending the same paste to a video that exists resumes it, and a different paste gets 409. A body over the size limit is 422, not 413, so the codes match rule 6. The raw body limit is 2 x 300 KB + 4 KB, because JSON escaping can double newlines and quotes; the transcript itself is checked separately. GET /videos/{id} is public and returns counts only.

**Why.** The caller needs one status family for every input problem (rule 6), and "200 means done" is what a person checking progress expects. Counts only means the progress route cannot leak transcript text.

**The panel's real layout (checked 10 Nov on a real copy, by shape only).** The copy puts each timestamp and its words on one line, with the time written again in words glued to the timestamp ("2:42" followed by "2 minutes, 42 ..."), and it includes "Chapter N:" title lines. [CORRECTED on 10 Nov, see the entry above: the glued digits were not fractions.] The first version of the parser assumed the timestamp sat alone on its own line and rejected the real copy. The parser now accepts both layouts. On the sample: 133 segments, first 0:00, last 17:06, timestamps never go backwards.

**Alternatives considered.**
- 413 for an oversized body. Rejected: rule 6 says 422 for invalid input, and one family is easier to explain.
- Keep the progress route behind the token. Rejected: it is needed after a paste, and it carries no transcript text.

## 10 Nov 2026: two real copies, two layouts; the hours label is unconfirmed; a safety net for unseen layouts

**Two layouts.** Two real copies have come in, and they differ. The habits talk (under an hour) has each timestamp and its words on one line, with the time written again in words glued straight onto the timestamp ("2:42" followed by "2 minutes, 42 ..."). The CS229 lecture (over an hour) has each timestamp alone on its own line, with the words on the lines below, and no glued text on any timestamp line. The parser accepts both.

**The hours label is unconfirmed.** No copy checked so far shows an hours label. The CS229 copy switches from m:ss to h:mm:ss at 1:00:00 and carries no glued text at all. The hours candidates ("1 hour, 2 minutes, 15 seconds", "1 hour, 2 minutes", "1 hour, 15 seconds", "1 hour", and the plural "hours") are built from the digits by analogy with the minutes form. They are only removed on an exact match, so a wrong guess removes nothing. They are not confirmed against any real copy.

**Matching rules, for both minutes and hours.** A candidate is removed only when the glued text starts with it exactly, case-insensitively. A form that ends in a bare number must not be followed by another digit. A form that ends in a unit word must not be followed by a comma and a number, because the label goes on there. A space and a number after a unit word are ambiguous with speech, so they are allowed. Known edge: a no-comma label such as "1 hour 2 minutes" matches its bare "1 hour" prefix, and the leftover "2 minutes ..." is then counted by the safety net.

**Safety net.** If more than half of the h:mm:ss lines still have a digit glued straight on at the start of their text after any removal, the paste is refused with 422 ("this copy format isn't supported yet for videos over an hour"). Nothing is stored. Only h:mm:ss lines count. Two m:ss lines with unmatched glued digits do not trigger it.

## 10 Nov 2026: glued digits are spelled-out time, not fractions; every start is a whole second

**Decision.** After an m:ss or h:mm:ss timestamp, the parser builds the spelled-out time from the timestamp's own digits ("2 minutes, 42", "2 minutes, 42 seconds", "1 minute, 5 seconds", "10 minutes", and under a minute the seconds digits alone, with or without "seconds"). It removes that form from the start of the words only when the text there matches exactly, case-insensitively. A form ending in a bare number must not be followed by a digit. A form ending in a unit word may be followed directly by speech, letters or digits. Nothing else is removed, and the spelled part is never parsed on its own. Digits are never read as a fraction, so every start is a whole second.

**Why.** The first reading treated the glued digits as tenths or hundredths of a second. Checked against the 10 Nov sample by counts and masked shapes: the glued digit is the minutes count, and the number after "minutes," is the seconds count, in all 121 minute-led lines. The fraction reading was a misreading, so the starts were wrong by up to 0.9 s and the spelled words stayed in the transcript text.

**Alternatives considered.**
- Parse the spelled time on its own. Rejected: it would also read speech such as "5 minutes later" as a time.
- Keep the fraction reading and only strip the words. Rejected: the digits are not a fraction, and a same-second pair would then look out of order.

**Still open.** One segment, at 13:08, starts with digits after the removed form: "13 minutes, 10…" directly after "seconds". It is kept as speech. Arnav to confirm it is speech and not a leftover.

**Also decided.** Hours (h:mm:ss) have no spelled form in the sample, so nothing is removed there; digits after an hours timestamp stay as speech.

## 10 Nov 2026: a paste whose segments run past 1,000 characters is refused as missing timestamps

**Decision.** Unreadable lines after a timestamp are still joined to the words before them. But if any one segment ends up longer than 1,000 characters, the paste is refused with 422 and the message says the timestamps look missing. Nothing is stored.

**Why.** A paste with its timestamps stripped would otherwise become one huge segment: one snippet, one chunk, and no citation point. Real panel segments are a line or two of speech.

**Alternatives considered.** Reject every unreadable line (rejects wrapped sentences too). Split long segments at arbitrary points (invents timings, which citations then point at).

## 10 Nov 2026: pasting is public, with limits; PASTE_TOKEN is an admin override

**Decision.** Anyone can add a video by pasting its transcript. A request with the right `X-Paste-Token` is the admin and skips the public limits. A wrong token is 401. No header, an empty header, or no `PASTE_TOKEN` configured makes a visitor. Visitors get, in `app/limits.py`:
1. At most 150 chunks per new paste. Over that is 422 with the count and the limit. Checked before anything is written.
2. A daily cap, `PUBLIC_PASTE_DAILY_CHUNKS` (default 600), across all visitors. It counts chunks stored for visitor pastes in the last 24 hours, read from the database, so a restart does not reset it. Over the cap is 429 with the cap and the amount used. The check and the write run under one lock.
3. Visitor pastes are marked `added_by = 'visitor'` (new nullable column, expand-only migration). `GET /videos` lists videos with `added_by` and `checked`; `checked` is false for visitor pastes, so the page can label them "not checked".
4. `HIDDEN_VIDEO_IDS` (comma-separated 11-character ids). Hidden videos are left out of `GET /videos`, return 404 from `GET /videos/{id}` and `POST /ask` (the same message as a video that was never added), and refuse a new paste with 409. Hiding writes nothing: chunks stay append-only.

Resending the same paste to a video that exists is a resume and does not count against the cap again.

**Why.** The use case is strangers adding their own videos, so pasting cannot require the owner. The limits bound the quota a stranger can spend (a 150-chunk paste is three embedding batches; 600 chunks a day is 12). Hiding is a setting so a vandalised video can be removed from view at once without losing any chunk, which the log rows still point at.

**Alternatives considered.**
- Keep pasting behind the token. Rejected: it defeats the purpose.
- Count *embedded* chunks for the cap. Rejected: two pastes in flight would both see the same headroom. Counting stored chunks is checked and written under one lock.
- A calendar-day cap. Rejected for now: a rolling 24 hours has no midnight edge where a burst can double the allowance. Revisit if the Gemini quota reset time makes a calendar day the better match.
- Delete a vandalised video. Rejected: its chunks back logged answers, and chunks are append-only.

**Also decided.**
- A visitor's wrong token is 401, not "treated as a visitor". A wrong token means someone thinks they are the owner, and failing loudly says so.
- Hiding and the cap are environment settings, so a change takes effect on the next restart. Both are checked at startup.
- The list is capped at 200 videos, newest first, and contains ids, sources and labels only.
- A hidden id cannot be pasted again until it is removed from the setting.

## 10 Nov 2026: a missing PASTE_TOKEN disables paste without stopping the app (refines rule 7) [SUPERSEDED same day: see the public-paste entry above]

*Superseded later on 10 Nov: pasting is public, and PASTE_TOKEN is now an admin override. The reasoning about rule 7 still holds: a bad PUBLIC_PASTE_DAILY_CHUNKS or HIDDEN_VIDEO_IDS stops the app.*


**Decision.** Rule 7 says invalid configuration stops the app at startup. An unset PASTE_TOKEN is not invalid configuration; it is a missing optional feature. So the app starts, prints one line saying paste is disabled, and POST /videos/paste answers 503 "paste is disabled on this server" before it reads the body. The app still fails closed: with no token configured, no paste is accepted. A token that is set but wrong gets 401. The token value is never printed.

**Why.** /ask must not stop because a feature it does not use is unconfigured. Stopping would take the whole live app down for a missing feature flag. Failing closed keeps the public endpoint from spending quota when nobody set a gate.

**Alternatives considered.**
- Stop at startup when PASTE_TOKEN is unset, like RETRIEVAL_METHOD. Rejected: it ties the availability of /ask to an optional feature.
- Leave the route open when the token is unset. Rejected: a public quota drain and a way to attach wrong transcripts to real video ids.

**Also decided.** The token is an environment variable only. It is never in the repo, in page code, in a query string, or in a log line. The web page asks the viewer to type it, sends it as the X-Paste-Token header, and keeps it in memory only.

## 10 Nov 2026: pasted transcripts are embedded in a background thread, resumed by sending the same request again

**Decision.** POST /videos/paste parses the paste, stores the video and its chunks, starts a daemon thread that embeds the missing chunks, and returns 202 at once. The thread opens its own database session. "Already running" is tracked in memory, so a second request does not start a duplicate run. Progress is read from the database by GET /videos/{id}. After a restart nothing runs by itself: sending the same paste (or the same URL) again embeds only the missing chunks. This assumes one worker process.

**Why.** Embedding 300 chunks takes about three minutes; Render cuts requests at about 100 s. Progress lives in the database (embed_missing_chunks commits per batch), so a crash loses at most one batch of work and the restart story is "send it again", which needs no state beyond the database.

**Alternatives considered.**
- FastAPI BackgroundTasks. Rejected: they run with the request's session, which is closed once the response is sent. A thread with its own session is simpler to reason about.
- A separate worker process or a queue. Rejected: a second process and a queue are new services and new memory on a 512 MB instance (rule 10).
- Resume automatically at boot. Rejected for now: it spends free-tier quota with no request behind it. Revisit if restarts become frequent.

**Also decided.** While a video is partly embedded, questions about it are answered from word search and logged as lexical_fallback:MissingEmbeddings. No question embedding is attempted, because dense_search checks for missing chunks first. This is tested.

## 10 Nov 2026: the captions route POST /videos stays synchronous

**Decision.** POST /videos (captions path) is unchanged and still embeds inside the request.

**Why.** YouTube blocks transcript requests from Render, so this route only runs from the laptop, which has no 100 second limit.

**Revisit when.** The captions path ever runs on the server. At that point, move it to the same background job as the paste route, in its own commit.

## 10 Nov 2026: paste parsing limits, the 4.0 s final duration, and whole-second timestamps

**Decision.** The parser (app/paste.py) refuses a transcript over 300 KB of UTF-8 bytes, over 5,000 segments, over 12 hours, with timestamps that go backwards, or with control characters (NUL included). The final segment gets a fixed 4.0 s duration, because the panel gives no end time. Timestamps are whole seconds, so citations land on the whole second. Pasted videos are never added to evaluation/golden_set.yaml, because their timings are coarser than the captions API's.

**Why.** The paste is untrusted public input, so every limit is checked in code. A NUL would make Postgres reject the row, which would be a 500 from our code. Chunking reads only text and start, and the final duration is used only for the last snippet, so the 4.0 s estimate changes no chunk boundary.

**Alternatives considered.**
- Use the median gap between snippets for the last duration. Deferred: no evidence yet that it matters, and the estimate is only used for duration_seconds and the last chunk's end time.
- Store only the parsed snippets, not the raw paste. Rejected: the raw text is what Arnav copied, and it is kept word for word in videos.raw_paste so a parser change can be re-run on the original.

**Also decided.** Injection: the paste reaches the model only as excerpts, through the existing path. The model has no tools, render_prompt is single pass, and citations are checked in code. Accepted residue: a "[3]" typed into the transcript can be echoed by the model. The link still resolves to the number the code assigned, so no wrong link results. The future web page must render transcript text escaped, never as HTML.

## 10 Nov 2026: GET /videos is one route: an array the page reads, with the added_by and checked labels

**Decision.** The branches had two definitions of GET /videos. The merged route keeps main's shape: a top-level array, with video_id, title, duration_seconds, source and fetched_at (the page reads video_id and title). It adds added_by ('captions', 'admin' or 'visitor') and checked (false only for visitor pastes). It lists only videos with chunks in fixed_1000_200, as /ask does. Hidden ids are removed before the cap, which is 200, and the list is newest first.

**Why.** The page already reads the array; changing its shape would break it. The labels are needed so a visitor's paste is not shown as checked. The cap comes after hidden removal, so a hidden video never takes one of the 200 places.

**Alternatives considered.** Keep my object shape with a `videos` key. Rejected: the page on main reads the array, and changing the page for this would widen the change. Keep both routes under different paths. Rejected: two list endpoints drift apart and the page would need to choose.

## 10 Nov 2026: titles come from YouTube's oEmbed endpoint, and a missing title is NULL, never an error

**Decision.** A video's title is fetched from YouTube's public oEmbed endpoint (`https://www.youtube.com/oembed`, no key). It is fetched at ingestion, after the transcript succeeds, and by `evaluation/backfill_titles.py` for videos that have none. Any failure leaves the title NULL and the ingestion goes on. The page shows the title under each thumbnail and falls back to the video id. The backfill script is a dry run unless given `--write`.

**Why.** The `videos.title` column had existed since the first migration and was never filled, so the page could only show ids. oEmbed needs no key and no new package: `httpx` is already pinned. A title is decoration, so it must never cost a video its transcript, and a failed lookup prints its reason to the logs rather than raising.

**Alternatives considered.**
- Scrape the watch page for the title. Rejected: it depends on page markup that can change without notice, and oEmbed is the documented route.
- Use the YouTube Data API. Rejected: it needs a key and a quota, and CLAUDE.md asks before any hosted service.
- Fail ingestion when the title lookup fails. Rejected: a transcript is the expensive part, and a title is not worth losing one over.
- Backfill with an automatic write. Rejected: the production `videos` table is written only when the owner runs `--write`, after reading the dry-run output.
- Page size and paging on the server. Rejected for 23 videos: the page pages the one `/videos` response, so no page parameter exists.

**Consequences.** Ingestion now makes one more outbound request, to YouTube's oEmbed endpoint. It is not yet verified from Render, which YouTube already blocks for transcripts, so a live ingest may keep the title NULL until the backfill runs from the laptop. The backfill spaces its requests a second apart, one video at a time, to stay within YouTube's rate limits.

## 10 Nov 2026: the web page is one static file served by the API, at /ui/

**Decision.** The web page is one HTML file (`app/static/index.html`, inline CSS and JS, no build step) served by FastAPI at `/ui/` from the same origin as the API. It uses two endpoints: `GET /videos` to list the videos `/ask` can answer, and `POST /ask`. Each video shows a YouTube thumbnail, loaded by the visitor's browser, next to its id. `GET /` stays JSON for Render's probe and now includes `"ui": "/ui/"`. The branch's commits do not use `[skip render]`, because Render deploys the newest pushed commit and a skip would leave the page undeployed.

**Why.** The page is a simple form and a list. A second service adds a deploy to keep in step, a hosted account, CORS rules, and a framework. The viva rule ("explain every line without notes") and the time left before 23 Nov both count against that. The static file adds about 0 MB to the server, needs no new package, and is one deploy. Thumbnails come from the visitor's browser, so the server makes no request to YouTube and no server change is needed.

**Alternatives considered.**
- Next.js on Vercel. Rejected for now: the first page load would be instant, but that is the only gain. It adds a hosted service (CLAUDE.md asks first), a second deploy, CORS, and React, which the author has not yet learned. Revisit only if the cold start after Render's 15-minute sleep is a real problem in production, measured there.
- Fetching titles at ingestion (YouTube oEmbed) or backfilling the 23 existing rows. Rejected for now: oEmbed adds an outbound request from Render, which YouTube already blocks for transcripts, and the backfill writes to the production `videos` table. The list shows the video id until titles are decided separately.
- A `<select>` dropdown. Rejected: it cannot show thumbnails.
- Serving the page from `/` instead of `/ui/`. Rejected: `/` must answer Render's HEAD probe with the JSON it already returns.
- Building the page with `innerHTML`. Rejected: model output is untrusted text. The page builds elements with `createElement` and `textContent`, and a test fails if the code sets `innerHTML`.

**Consequences.** The page's JavaScript is not run by the tests, which check the file's text only; it is checked by hand in a browser. The first visit after Render's sleep waits for the service to wake. The `videos` listing filter is checked by hand on the dev branch, not in tests.


## 4 Nov 2026: a citation at the start of an answer belongs to the claim after it, and non-golden answers are examples

**Decision.** A citation run at the very start of an answer ("[1] The climber said X.") is held and attached to the next claim, so the claim is one segment cited 1. The segment is flagged `leads_with_citation`, and the scorer reports how many scored segments used the rule. A saved answer whose question is not in the golden set is listed as an example and left out of every rate, refusal result and segment count.

**Why.** Before this, the bare "[1]" became its own segment, and the claim after it counted as uncited. That penalised the model for where it put a bracket. Counting the example would also mix a question nobody chose to measure into the numbers.

**Alternatives considered.**
- Keep the bare "[1]" as its own segment. Rejected: it counts a claim as uncited because of layout.
- Treat a leading citation as a formatting error reported on its own. Rejected for now: it would hide a real case of citing before the claim, and the report count gives the same visibility.
- Flag examples with a label field in the labels file. Rejected: the golden set already decides what is judged, so a second switch could disagree with it.

**Also decided.** The count is shown per answer set, so a rule that fires often is visible. row26.json is kept as the worked "This is because" example and is not a scored answer.

## 4 Nov 2026: the scorer groups models by name without the provider prefix

**Decision.** `score_grounding.model_name` removes the text before the first `/` from a saved answer's model name. "gemini/gemini-3.6-flash" and "gemini-3.6-flash" are one model, so their rows and their per-model section are one.

**Why.** The request is logged with the provider prefix, but LiteLLM's response reports the bare name. Grouping on the raw string would split one model into two sections and halve each sample size without saying so.

**Alternatives considered.**
- Group on `model_requested` instead. Rejected: a fallback would then be counted under the model that failed, and the fallback must stay visible (design rule 8).
- Strip everything before the last `/`. Rejected: "openrouter/google/gemma" would become "gemma", merging it with any other gemma.

**Also decided.** Only the scorer's grouping changes. Stored answers and query_logs keep the raw names.

## 4 Nov 2026: the scorer stops on untrustworthy labels, reports unlabelled and unsent citations, and the parsers are pure

**Decision.** The scorer stops, printing every problem and no numbers, when a label block cannot be trusted: a missing answer file, a stale hash, a label outside the three values, or a refused value that is not true or false. Blocks that are not yet labelled are listed and left out of every number. A citation to an excerpt the model was never sent is counted and reported, not treated as a scorer error, because it is a real model failure that the hand label already judges. The citation parser and the segmenter live in app/citations.py, and the relevance rule in evaluation/relevance.py. Both are pure, so the helpers and the scorer run with no DATABASE_URL.

**Why.** The integrity checks guard against scoring a label against text it was not written for, which is the one error that would silently corrupt a number. An unlabelled block is work in progress, not an error, so stopping on it would make partial reporting impossible. A bad citation is data about the model. The pure modules exist because importing app.generation or run_eval loads app.db, which raises when DATABASE_URL is unset, and the helpers must run in a worktree with no .env.

**Alternatives considered.**
- Stop on any unlabelled block. Rejected: the report could never be run mid-labelling.
- Stop on a citation to an unsent excerpt, as the plan first said. Changed: it would block scoring on a model behaviour the label already captures.
- Keep the parser in app/generation.py and import it. Rejected: the import chain reaches the database layer.

**Also decided.** The skeleton has a blank note per segment, so a "support found in [n]" note can be counted as a wrong-link citation without a new label category.

## 4 Nov 2026: grounding is measured per citation segment, refusal is a hand label scored by gold spans

**Decision.** An answer is split into segments at citation runs, using the existing `cited_numbers` parser. Each segment is labelled supported, partly supported or unsupported, judged only against the excerpts its own run cites. The grounding rate is reported next to an answer-level rate (every segment supported). Refusal is a hand label per answer. Its correctness is decided by the gold spans: a refusal is correct only when the gold spans are empty, and a refusal on a non-empty span is a false refusal with a retrieval or generation cause. Refusal accuracy is never combined with the grounding rate. Rules are in docs/grounding.md.

**Why.** Sentences can join two facts under one citation ("This is because"), and a segment is the smallest text the citation can be checked against. A hand refusal label avoids inferring refusal from missing citations, which is the known gap. Gold spans, not retrieval, decide correctness, so a retrieval miss cannot count as a correct refusal.

**Alternatives considered.**
- Sentence-level, two labels. Rejected: one unsupported clause fails the whole sentence, so the sklearn partial answer and the Everest link cannot be told apart.
- Refusal inferred from "no citations" or from an empty retrieval. Rejected: that is the known gap, and an empty retrieval is a retrieval failure, not a decision the model made.
- Refusal judged only by whether a retrieved chunk overlaps a gold span. Rejected: "how to be consistent" retrieves nothing and would count as a correct refusal, though the answer is in the video.
- Grounding and refusal as one combined score. Rejected: a refusal scores well on grounding trivially, which hides the failure.

**Also decided.** Labels live in evaluation/grounding_labels.yaml and hold no transcript text. Saved answers, which do hold excerpt text, are gitignored. Labels are never filled by a script; the helper only prints and writes a skeleton.

## 3 Nov 2026: tests isolate configuration in conftest.py, not by changing app code

**Decision.** The test suite runs with no network, no database and no .env. tests/conftest.py, before any app module is imported, disables python-dotenv (PYTHON_DOTENV_DISABLED), overwrites DATABASE_URL with an unreachable local address, tells LiteLLM to use its bundled price list (LITELLM_LOCAL_MODEL_COST_MAP), removes GEMINI_API_KEY, and replaces Python's socket connect so any HTTP call (Gemini, GitHub, YouTube) raises. The socket guard does not stop the database driver: psycopg connects through libpq in C, bypassing Python's socket module (verified 3 Nov). The overwritten DATABASE_URL is the database protection.

**Why it was needed.** Every module under test imports app/db.py, directly or through app.models or app.embeddings. db.py reads .env and raises at import if DATABASE_URL is unset. Importing litellm downloads a price list from GitHub.

**Alternatives considered.**
- Make db.py create the engine lazily, inside a function. Rejected: changes production code in a test branch, and design rule 7 wants missing configuration to stop the app at startup, which db.py does correctly now.
- Move the pure functions into modules that never import the database. Rejected for now for the same reason; worth revisiting if test import time becomes a problem.

**Also decided.** pytest goes in requirements-dev.txt, not requirements.txt. The Dockerfile installs only requirements.txt, so test tools never reach Render. tests/, pytest.ini and requirements-dev.txt are in .dockerignore so test-only commits do not change the image.
