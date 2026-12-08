<!-- UIPATH-AUTOMATION-GENOME: component | This file is a build specification for one UiPath automation project.
     To build it, invoke the uipath-genome skill: it asks the configuration questions,
     then invokes the skills referenced in Build With. Do NOT execute these steps directly, and do NOT
     start from a Build With skill. To change it, invoke the uipath-planner skill. -->

# Genome: Wiki Lookup

> Looks up encyclopedia articles for a daily briefing: records an article's lead paragraph and a country's capital as briefing files, and proves that a misspelt term lands on the search results page instead of an article.

> **This is a UiPath automation blueprint.** Do not execute these steps directly. Build it with the **uipath-genome** skill, which hands each part to the skill listed in **Build With** below.

## Overview

A daily briefing needs two facts pulled from a public encyclopedia and a guard that the lookup itself is honest. The automation opens the encyclopedia, searches for a configured term, lands on the article the search matches best, and records what it reads: the article's lead paragraph as one briefing record, and the capital of a country read from that article's fact box as another. Each record is written as a small structured file into a configured folder, which is the run's deliverable — the briefing is assembled from those files, not from the run log.

The third scenario is a negative one. A misspelt term must not be resolved to an article silently: the automation submits a deliberately misspelt term and confirms the browser lands on the search results page, so that a future change in the site's search behaviour (a term quietly redirected to a near match) cannot slip a wrong article into the briefing unnoticed. The three scenarios run one at a time against the live public site with no sign-in, on a one-minute budget each.

## Target Applications

| Application | Role | Notes |
|-------------|------|-------|
| Wikipedia (English encyclopedia website) | Input source | Public site, browsed anonymously over the configured host; article pages, the site search box, the article fact box (infobox) and the search results page. Driven in a browser through the browser driver, which requests English (United States) as the display language |

## Build With

| Step | Skill | Rationale |
|------|-------|-----------|
| Steps 1, 3 and 4: open the article for a term, read the lead paragraph, read a fact-box value | `uipath-rpa` | Browser UI automation with Object Repository targets in the single test project `WikiLookup.Tests`, as reusable workflows the test cases invoke. Not `uipath-api-workflow`: the facts are read off the rendered page, and the negative scenario asserts browser navigation behaviour, which an HTTP sequence cannot observe |
| Step 2: write the briefing record file | `uipath-rpa` | A file write inside the same project, driven by values the browser steps returned. Not `uipath-functions`: nothing else invokes it, so a separately deployed unit would add a package boundary the source does not have |
| Steps 5, 6 and 7: the three scenarios with their assertions | `uipath-rpa` | Test cases in the `EncyclopediaLookup/` folder of `WikiLookup.Tests`, each invoking the reusable workflows above and asserting on what they return |

## Platform Dependencies

### Assets

| Asset | Type | Value | Used by | Purpose |
|---|---|---|---|---|
| LookupTerm | Text | Configuration Question 2 | step 5 | The term the lead-paragraph scenario looks up, per environment; the configured default when unset |
| BriefingOutputFolder | Text | Configuration Question 3 | step 2 | The folder the briefing records are written to, per environment; the folder beside the project when unset |

### Storage buckets

| Bucket | Holds | Written by | Read by |
|---|---|---|---|
| Briefings | the briefing records, when the automation runs unattended *[Inferred: D1]* — the source writes to a local folder only | step 2 | the daily briefing, off the robot |

### Test Manager

| Resource | Used by | Purpose |
|---|---|---|
| WikiLookup test set (`uipath-test`) | the `EncyclopediaLookup/` folder's cases | Runs them one case at a time; holds the verdicts and the attachments |

No credentials: the encyclopedia is browsed anonymously and the source carries no login of any kind.

## Interface

Test component — one folder of `WikiLookup.Tests`. Row schema (one row per scenario):

| Field | Type | Description |
|---|---|---|
| CaseName | Text | `Lead paragraph briefing`, `Capital from fact box`, `Misspelt term falls back to search` |
| Term | Text | The term submitted to the site search |
| ExpectsArticle | Boolean | True: the search must land on an article; false: it must land on the search results page |
| ExpectedTitle | Text | The article heading the case requires, compared ignoring case; empty when no article is expected |
| LeadMustMatch | Text | The pattern the recorded lead paragraph must match (empty when the case reads no lead) |
| FactBoxLabel | Text | The fact-box row label whose value the case reads (empty when the case reads no fact box) |
| ExpectedValueContains | Text | The text the fact-box value must contain |
| BriefingRecordName | Text | The name of the briefing record the case writes (empty when the case writes none) |
| ExpectedResultsHeading | Text | The heading that must show when no article is expected |

Values in the shared `Config/` workflow (not per row): encyclopedia host, browser and briefing folder (Configuration Questions 1, 4 and 3), locale English (United States), lead-paragraph minimum length of 40 characters, per-case budget of 60 seconds.

- **Outputs:** one briefing record per fact-reading scenario — the lead record (term, article title, lead paragraph, article address, capture timestamp) and the capital record (country, capital value) — written into the configured folder, plus the lead record attached to its case result.
- **Side effects:** creates the briefing folder when it does not exist; overwrites a briefing record of the same name from a previous run.

## Configuration Questions

1. Which encyclopedia host does the automation browse? (setting; default: https://en.wikipedia.org)
2. Which term does the lead-paragraph scenario look up? (setting; default: Robotic process automation)
3. Where are the briefing records written? (setting; default: the `output` folder beside the project)
4. Which browser runs the scenarios? (setting; default: Chrome — the source leaves the choice to the runner's bundled browser) *[Inferred: CQ4]*

## Open Decisions

1. Where are the briefing records written when the automation runs unattended? (run behaviour; answered by: the process owner; recommended: the Briefings storage bucket, so the daily briefing can collect them off the robot; instead: the local folder only, as the source writes) — Platform Dependencies; Source Map

## Workflow

Steps 1–4 are the reusable interactions; the three scenarios in steps 5–7 invoke them and hold the assertions.

1. **Look up a term and land on its article** (input: term; output: article title) — reusable, invoked by steps 5 and 6:
   a. Open the encyclopedia's home page on the configured host in the browser.
   b. Enter the term into the site's search box and submit it with Enter. The site resolves a well-spelt term to its best-matching article directly, so no results page is expected here.
   c. Wait until the browser address is an article address; this is what proves the lookup landed on an article rather than on a results page.
   d. Confirm the article heading is displayed, then read it and strip surrounding whitespace — that is the article title the scenarios assert on.
2. **Write a briefing record** (input: record name, the fields to record; output: the record's location) — reusable, invoked by steps 5 and 6:
   a. Create the configured briefing folder, including any missing parent folders, when it is not already there.
   b. Write the record as one indented structured file named after the record name, replacing a file of that name from an earlier run.
3. **Read the article's lead paragraph** (input: the open article; output: lead paragraph text) — reusable, invoked by step 5:
   a. Count the article body's paragraphs, skipping the ones the page renders empty.
   b. Walk them in page order and take the first whose trimmed text is longer than 40 characters — an article's body often opens with a short disambiguation note or an image caption, and those are not the lead.
   c. When no paragraph is long enough, fail the run with the message that the article has no lead paragraph.
4. **Read a value from the article's fact box** (input: row label; output: the value text) — reusable, invoked by step 6:
   a. Find the fact-box row whose header cell contains the given label, and take the first such row.
   b. Confirm that row is displayed.
   c. Read the row's first value cell and strip surrounding whitespace. The cell may carry more than the value itself (the capital row also carries the coordinates on a second line), so the text is recorded as read.
5. **Scenario — record the lead paragraph of the configured term** (input: configured term; output: the lead briefing record):
   a. Look up the configured term (step 1).
   b. Assert the article title equals the configured term, ignoring case — the search must have landed on the term's own article, not on a near match.
   c. Read the lead paragraph (step 3).
   d. Assert the lead paragraph mentions software or automation (either one, ignoring case) — a lead that mentions neither is not about the subject.
   e. Write the briefing record (step 2) holding the term, the article title, the lead paragraph, the article's address and the moment of capture.
   f. Log where the record was written and attach it to the case result.
6. **Scenario — record a country's capital from its fact box** (input: the case's country article, Romania, and row label, Capital; output: the capital briefing record):
   a. Look up Romania (step 1).
   b. Assert the article title is exactly Romania.
   c. Read the value of the fact-box row labelled Capital (step 4).
   d. Assert the value contains Bucharest — a containment, because the cell carries the coordinates as well.
   e. Write the briefing record (step 2) holding the country and the value as read.
7. **Scenario — a misspelt term falls back to the search results page** (input: the case's misspelt term, Rbotic prcess automaton; output: verdict):
   a. Open the encyclopedia's home page on the configured host.
   b. Enter the misspelt term into the site's search box and submit it with Enter.
   c. Assert the browser address carries a search query — the site must not have resolved the misspelling to an article.
   d. Assert the page shows the heading Search results.

## Business Rules

### Step 1: Look up a term and land on its article
- Submitting the search box with Enter is expected to open the best-matching article directly; the lookup is complete only once the browser address is an article address.
- The article title is the page heading with surrounding whitespace removed.

### Step 3: Read the article's lead paragraph
- Only body paragraphs the page renders with content are considered; paragraphs the page renders empty are skipped.
- The lead is the first considered paragraph, in page order, whose trimmed text is longer than 40 characters. Shorter opening paragraphs (disambiguation notes, image captions) are passed over.
- An article with no paragraph over that length has no lead, and the run says so rather than recording a short or empty lead.

### Step 4: Read a value from the article's fact box
- The row is matched by its header cell *containing* the given label, ignoring case — not by an exact label — and the first matching row wins when several match.
- The value is the row's first value cell, recorded exactly as the page shows it including any second line.

### Step 5: Record the lead paragraph of the configured term
- The article title must equal the configured term, compared with case ignored on both sides.
- The recorded lead must mention software or automation (either one, ignoring case).
- The briefing record carries the term as searched, the title as shown, the lead as read, the article's address and the capture timestamp.

### Step 6: Record a country's capital from its fact box
- The article title must match the case's country (Romania) exactly, case included.
- The capital value must contain the case's expected text (Bucharest); it is not compared for equality, because the cell also carries the coordinates.

### Step 7: A misspelt term falls back to the search results page
- A misspelt term must not open an article: the address must carry a search query and the page must show the search-results heading. Both conditions are required.

### General
- The term the lead-paragraph scenario looks up is configurable per run; every other scenario's term is fixed by the scenario.
- Scenarios run one at a time, never in parallel, so two cases cannot drive the same browser session.

## Error Handling

### Step 1: Look up a term and land on its article
- The browser address never becomes an article address within the case budget (the search opened a results page, or the site is slow) → the wait expires and the case fails naming the term it looked up.
- The article heading is not displayed → the case fails on the missing heading rather than recording an empty title.

### Step 2: Write a briefing record
- The briefing folder does not exist → it is created, parents included, before the record is written; a missing folder is never a failure.
- A record of the same name exists from an earlier run → it is overwritten.

### Step 3: Read the article's lead paragraph
- No body paragraph is longer than 40 characters → the run fails with the message that the article has no lead paragraph. No briefing record is written for that case.

### Step 4: Read a value from the article's fact box
- No fact-box row's header contains the given label → the visibility check on the matched row fails and the case fails on the missing row, rather than recording an empty value.

### Step 7: A misspelt term falls back to the search results page
- The site resolves the misspelt term to an article (address carries no search query) → the case fails, which is the point of the scenario.

### Global
- Each scenario has its own budget of 60 seconds covering the whole case, navigation included; a case that exceeds it fails naming the step it was in.
- **Evidence policy.** The source captures nothing routinely: its only automatic artifact is one screenshot per *failed* case, and its results are a textual run list plus one structured result file per run. The single attachment it makes is the lead briefing record, which is the scenario's deliverable rather than evidence. The rebuilt automation attaches a screenshot to the test result at every verification point and on every failure, plus the run log, so a reviewer can compare a source run with a rebuilt one; the robot's own screenshot-on-failure covers unexpected exceptions.

## Transactional Shape

Not transactional: a test-case group.

## Acceptance Criteria

1. Given the configured term, the automation opens the encyclopedia, submits the term and lands on an article whose heading equals that term ignoring case.
2. Given the article for the configured term, the recorded lead paragraph is the first body paragraph longer than 40 characters and it mentions software or automation.
3. Given a recorded lead paragraph, a briefing record named for the lead is written to the configured folder holding the term, the article title, the lead text, the article address and the capture timestamp, and it is attached to the case result.
4. Given the Romania article, the fact-box row labelled Capital yields a value containing Bucharest, and a briefing record named for the capital is written holding the country and that value as shown.
5. Given the misspelt term Rbotic prcess automaton, the browser address carries a search query, the page shows the Search results heading, and no article is opened.
6. Given an article whose body has no paragraph longer than 40 characters, the run fails stating the article has no lead paragraph, and writes no briefing record for that case.
7. Given an article with no fact-box row whose header contains the given label, the case fails on the missing row instead of recording an empty value.
8. Given the briefing folder does not exist, the automation creates it, parents included, before writing the record.
9. Given the briefing folder configured to another location, the records are written there and nothing is written beside the project.
10. Given a fact-box value that carries the coordinates after the capital name, the case still passes on the containment check and records the cell as shown.
11. Given any scenario, the test result carries a screenshot at each verification point and, on failure, a screenshot of the page at the failure plus the run log.
12. Given a scenario that exceeds its 60-second budget, it fails naming the step it was in rather than hanging the run.

## Complexity

simple

## Tags

encyclopedia-lookup, wikipedia, browser-automation, ui-testing, data-extraction, briefing-report, regression, test-manager

## Source Map

| Row | Source artifact | Notes |
|-----|-----------------|-------|
| Source framework | Playwright — `@playwright/test` ^1.63.0, TypeScript suite; no Electron anywhere, so every page is a browser page (`technologySource: suite`) | |
| Source export | `C:\Work\playwright-suites\wiki-lookup` — package `@acme/wiki-lookup` 1.0.4 ("Looks up encyclopedia articles and records facts from them for a daily briefing"), config `playwright.config.ts` with one project `briefing`, base URL `https://en.wikipedia.org`, locale `en-US`, 60-second timeout, single worker, no retries, reporters `list` + `json`; scope: the whole suite, 3 source files (1 config, 1 spec, 1 helper module) | Not a git repository, so no commit can be recorded (`git log -1` at the suite path fails). The config names neither a browser nor a channel, so the source runs the runner's bundled Chromium; the rebuild's browser is Configuration Question 4, flagged `*[Inferred: CQ4]*` |
| Checkpoints | Step 1: `helpers/article.ts` line 19 — the article heading is displayed — expected: shown — not captured. Step 4: `helpers/article.ts` line 42 — the matched fact-box row is displayed — expected: shown — not captured. Step 5: spec line 9 — the article title equals the configured term ignoring case — expected `robotic process automation` (from the term variable); spec line 12 — the lead paragraph matches a pattern — expected: contains `software` or `automation`, case-insensitive; spec line 16 attaches the briefing record to the result. Step 6: spec line 21 — the article title — expected `Romania`; spec line 23 — the fact-box value — expected: contains `Bucharest`. Step 7: spec line 32 — the browser address — expected: matches `search=`; spec line 33 — the search-results heading is displayed — expected: shown. Step 3 asserts nothing; its failure path throws at `helpers/article.ts` line 33. No checkpoint is captured: the config screenshots only on failure | 8 checkpoints across 3 cases; 5 of them in the test bodies, 3 in the helpers the tests call. Parity: the rebuilt run's checkpoint log lines and Test Manager verdicts replace the source's run list and structured result file |
| Data files | The config project `briefing` (811933) is the only recordset — it selects `tests/lookup.spec.ts` and every test runs under it. No data file and no in-code record table drives any test; the two environment variables (`LOOKUP_TERM` at spec line 4, `BRIEFING_OUTPUT_DIR` at helper line 6) are the only run parameters, neither sensitive | Both variables appear in the data catalog with their code defaults |
| Row schema | Derived from the literals in the three test bodies and the helpers they call — the term and its case-insensitive title check, the lead pattern, the fact-box label and its expected containment, the record names, and the negative case's expected heading. The source has no data rows | The table makes those literals editable per scenario; the constants stay in the project's shared configuration |
| Inventory | 3 source files; 3 tests in 1 project, 1 describe group, 0 fixtures, 0 page objects, 0 selector constant modules, 4 exported helper functions (2 shared by two tests), 0 unreferenced functions, 0 unit tests; 6 distinct locators, all browser (4 CSS, 2 role), of which 1 carries a negative part, 1 is class-only, 2 carry a position and 1 is qualified by a descendant filter; 2 navigations, 0 launches, 2 Enter confirmations on the search box, 0 in-page DOM queries, 0 browser dialogs, 0 fixed waits, 0 external processes; 2 environment variables, neither sensitive, 0 credential accounts; 1 file write; 1 result attachment | Counts from `playwright-suite-inventory.py profile` / `targets` / `data`; execution re-derives the catalogs from the suite. Nothing excluded as dead code: no skipped, focused or fixme test, no unreferenced function |
| Excluded | The two structured files under the suite's `output/` folder are the run's **own briefing deliverables** (the folder is gitignored), one written by each fact-reading scenario — outputs of step 2, not source data (the inventory skips the folder). The suite's `test-results/` folder (the run list, the structured result file and the attached briefing copy) is run output. Nothing is excluded as dead code: no skipped, focused or fixme test, no unreferenced function, no unit specs | The output files' keys did confirm the record shapes in Interface: term / title / lead / address / timestamp, and country / capital. The source writes them to a local folder only, so the storage bucket under Platform Dependencies is `*[Inferred: D1]*` for an unattended rebuild |

### Steps

| Step | Source objects | Data sets | Captures | Notes |
|------|----------------|-----------|----------|-------|
| 1 | `openArticle` (623964, `helpers/article.ts` lines 12–21) | none | 0 | Invoked by `finds the article for the configured term and records its lead paragraph` (173937) and `reads the capital of a country from its infobox` (139725), project `briefing`. Substep c is the `waitForURL` arrival check at line 17 — the page-arrived verification (listed with the navigations in the target catalog) |
| 2 | `saveBriefing` (888752, `helpers/article.ts` lines 47–52) | `BRIEFING_OUTPUT_DIR` (574660) | 0 | The folder comes from the `BRIEFING_OUTPUT_DIR` variable at line 6, code default the `output` folder beside the suite; invoked by tests 173937 and 139725. Non-UI step: folder creation plus one structured file write |
| 3 | `leadParagraph` (536629, `helpers/article.ts` lines 24–34) | none | 0 | Invoked by test 173937. The paragraph locator carries two actions in the catalog — the count at line 25 and the per-paragraph text read at line 28. The paragraph locator's negative part (empty paragraphs excluded) is a description rule, not a target attribute |
| 4 | `infoboxValue` (582057, `helpers/article.ts` lines 37–44) | none | 0 | Invoked by test 139725. The row is matched by a descendant filter on its header cell (line 40) — a qualifier of the row, not a control of its own; the first match is taken (line 41) and the first value cell read (line 43) |
| 5 | `finds the article for the configured term and records its lead paragraph` (173937, `tests/lookup.spec.ts` lines 7–17) | `briefing` (811933) | 0 | Describe `Encyclopedia lookup`, project `briefing`; term from the `LOOKUP_TERM` variable (spec line 4, default `Robotic process automation`). Substep f is the run's narration line plus the attachment of the briefing record at line 16 |
| 6 | `reads the capital of a country from its infobox` (139725, `tests/lookup.spec.ts` lines 19–25) | `briefing` (811933) | 0 | Describe `Encyclopedia lookup`, project `briefing`; literals `Romania` and `Capital`. Writes its record with no attachment |
| 7 | `a misspelt term lands on the search results page instead of an article` (884563, `tests/lookup.spec.ts` lines 27–34) | `briefing` (811933) | 0 | Describe `Encyclopedia lookup`, project `briefing`; calls no helper — the interactions are inline |
