<!-- UIPATH-AUTOMATION-GENOME: component | This file is a build specification for one UiPath automation project.
     To build it, invoke the uipath-genome skill: it asks the configuration questions,
     then invokes the skills referenced in Build With. Do NOT execute these steps directly, and do NOT
     start from a Build With skill. To change it, invoke the uipath-planner skill. -->

# Genome: LoginTest

> Test-case group for the Fixture Shop sign-in: a valid sign-in checked three ways, seven rejected sign-ins checked against the exact error text, and a failed attempt that leaves the user on the sign-in page.

> **This is a UiPath automation blueprint.** Do not execute these steps directly. Build it with the **uipath-genome** skill, which hands each part to the skill listed in **Build With** below.

> Part of: [Shop UI Tests](../shop-ui-tests-genome.md) — the sign-in group of the single test project; its cases invoke the browser session and sign-in workflows of the storefront library.

## Overview

This is a test, not a business automation: it proves that the sign-in works for the suite's shop account and refuses everything else with the exact message the page shows. A valid sign-in is checked three ways at once; seven rejected sign-ins are driven by data rows (four held inline, three held in a data file), each checked against the exact error text; and a failed attempt is followed by a check that the user is still on the sign-in page and no product is listed.

The rejected-account cases do not need the shop account and run without it. The valid-user case signs in with the shop account and is reported skipped, not failed, when the account is not provided. Every case runs in its own freshly started browser; no case depends on another's state. One further test of the source's class is disabled and one tests the harness's configuration reader; neither is built (Source Map).

## Target Applications

| Application | Role | Notes |
|---|---|---|
| Fixture Shop storefront (web) | Both — the application under test | Pages used: sign-in, catalogue. Reached through a browser at the configured base address |

## Build With

| Step | Skill | Rationale |
|------|-------|-----------|
| 1–4 | `uipath-rpa` | Test cases of the test project `ShopUiTests.Tests`, in the folder `LoginTest` of the package folder `com/example/qa/tests`, the nested case in `LoginTest/AfterFailure`; steps 2 and 3 are data-driven test cases with variation data. The browser steps and page actions are invocations of the storefront library's public workflows |

## Platform Dependencies

### Credentials

| Asset | Account or persona | Signs in to | Used by |
|---|---|---|---|
| Shop sign-in account (asset name: process Configuration Question 2) | The account the suite signs in as; a role name is not in the source *[Inferred: process D1]* | The storefront's sign-in page, through the library's sign-in | Step 1; steps 2 and 3 submit their own rows and step 4 its own user |

### Test Manager

| Resource | Used by | Purpose |
|---|---|---|
| Test set `LoginTest` (`uipath-test`) | Steps 1–4 | The group's test cases, with the execution evidence of each case |

## Interface

Test component: the four test cases take no arguments and run unattended; the base address, the browser name and the credential asset name come from the test project's configuration (process Configuration Questions 1, 3 and 2). Step 1 carries the tag smoke; no run configuration selects it, so no test set is built for the tag.

Per-scenario row schema of the test cases, apart from the project's configuration:

| Step | Data set | Columns | Rows | Kept |
|---|---|---|---|---|
| 2 | Inline rows | User (String), Password (String, masked in the export, never copied), ExpectedMessage (String) | 4 | In the test method's annotation; rebuilt as a variation file named after the case |
| 3 | Data file | Username, Password (masked, never copied), ExpectedMessage | 3 | A data file shipped with the project, first line a header and skipped |

Rows stay in the export. In both data sets an empty cell is an empty text (typed as nothing), and the password cells are test inputs of rejected sign-ins: their values are masked in the export, so which rows carry the account's true password is not shown *[Inferred: D1]*. Every row's ExpectedMessage is the banner text of that rejection. Step 1 uses the shop account's credential asset by its name. Steps 1, 3 and 4 take no other input; steps 1 and 4 have no data rows.

## Configuration Questions

No open values — no configuration needed.

## Open Decisions

1. What role does each masked password cell play in its row? (reading; answered by: whoever holds the source; reading: a wrong password for a rejected sign-in, since the row expects a rejection message; the values are masked in the export, so no row is known to hold the account's own) — Interface
2. Does the nested case's browser tear-down apply as its set-up does? (reading; answered by: whoever knows the process; reading: yes, the enclosing class's hooks apply to the nested class, so the browser is closed after the case; the profile lists hooks for the class and its subclasses only, not for the nested class) — step 4

## Workflow

Steps 1–4 are the group's test cases; the source fixes no order among them. Each starts its own browser (library step 1), holds the Browser it returns, passes it to every later library workflow and closes it last (library step 4).

### Folder `LoginTest`

1. **Test case: a valid user reaches the catalogue** (input: the shop account's credential asset name; output: none; tagged smoke; fails when it runs over 60 seconds):
   a. Start the browser session (library step 1).
   b. Sign in with the shop account (library step 3); when it returns a SkipReason, the case is reported skipped with it.
   c. Check three things together, every check running and every failure reported at the end: the address ends with `inventory.html` (failure message "url"); the page title is exactly "Products - Fixture Shop"; the catalogue lists exactly 4 products (library step 7).
   d. Close the browser session (library step 4).
2. **Test case: rejected accounts see an error** (input: each of the 4 inline rows; output: none; reported as "[row number] <user> is rejected"):
   a. Start the browser session (library step 1).
   b. Submit the row's user name and password on the sign-in page (library step 5).
   c. Read the sign-in error banner (library step 6).
   d. Check the banner text is exactly the row's expected message.
   e. Close the browser session (library step 4).
3. **Test case: rejected accounts from file** (input: each of the 3 file rows; output: none; reported as "csv row <row number>: <user>"):
   a. Start the browser session (library step 1).
   b. Submit the row's user name and password (library step 5), then read the sign-in error banner (library step 6).
   c. Check the banner text is exactly the row's expected message, with the failure message "banner for <user>".
   d. Check the address contains `login.html`.
   e. Close the browser session (library step 4).

### Folder `LoginTest/AfterFailure`

4. **Test case: a failed attempt leaves the user on the sign-in page** (input: none; output: none; part of the nested group "after a failed attempt"):
   a. Start the browser session (library step 1). The group's browser set-up is the enclosing class's; the nested class inherits it (vendor documentation, JUnit user guide, nested tests: the outer class's before-each hook applies to every level below). The tear-down applies the same way *[Inferred: D2]*.
   b. Submit the user name `standard_user` with a password that is not the account's (library step 5).
   c. Check the address contains `login.html`.
   d. Check that looking up a product card at once, without waiting, finds none — the lookup is expected to fail.
   e. Close the browser session (library step 4).

## Business Rules

### Step 1: a valid user reaches the catalogue
- The three checks of 1c all run; a failure of one does not stop the others, and the case fails with all failures listed.
- The case is skipped when the library's sign-in returns a SkipReason; the rejected-account cases do not use the account and run without it.

### Steps 2 and 3: rejected accounts
- The expected message is compared as written, case-sensitive, every character, with no trimming of the expected text; the banner text is the trimmed text of the banner.
- A row whose user or password cell is empty is submitted with that field empty.

### Step 4: a failed attempt
- The product-card absence check has no wait, so it asserts absence at that moment only.

## Error Handling

### Global
- A failed check, or a failure of a library workflow, fails the case; there are no retries and no fallback. A failed case never affects another: each has its own browser.
- The evidence policy is the process genome's (Error Handling and Recovery): the failure screenshot is taken while the case's browser is still open, before library step 4 closes it. The source takes 0 captures inside any of the four cases.

## Transactional Shape

Not transactional: a test-case group.

## Acceptance Criteria

1. Given a valid shop account, the case signs in and the address ends with `inventory.html`, the title is exactly "Products - Fixture Shop" and 4 products are listed; a wrong title and a wrong count are both reported together.
2. Given the shop account is not provided, the valid-user case is reported skipped with "SHOP_USERNAME / SHOP_PASSWORD not set", and the rejected-account cases still run.
3. Given each of the 4 inline rows, the sign-in page shows a banner whose text is exactly the row's expected message.
4. Given the row with an empty user name, the page shows exactly "Epic sadface: Username is required"; given the row with an empty password, exactly "Epic sadface: Password is required".
5. Given each of the 3 file rows, the banner text is exactly the row's expected message, and the address still contains `login.html`.
6. Given a failed sign-in of `standard_user` with a wrong password, the address contains `login.html` and no product card exists at that moment.
7. Given the valid-user case runs over 60 seconds, it fails.

## Complexity

medium

## Tags

regression testing, sign-in, rejected accounts, data-driven tests, test-case group, credential assets

## Source Map

Inherits Source framework, Source export and Inventory from [Shop UI Tests](../shop-ui-tests-genome.md).

| Row | Source artifact | Notes |
|-----|-----------------|-------|
| Verification | Selenium: `LoginTest` (173296) | First pass: cards read in full; second pass: `LoginTest` read through `dump` in the Java lines. No source defect: the call graph shows no hook for the two nested cases, which the Java and the JUnit guide show to be a rendering gap (nested class inherits the enclosing hooks), not a source defect |

### Steps

| Step | Source objects | Data sets | Captures | Notes |
|------|----------------|-----------|----------|-------|
| 1 | `LoginTest.validUserSignsIn` (327103, lines 31–37) | none | 0 | Tags smoke; 60-second limit |
| 2 | `LoginTest.rejectedAccountsSeeAnError` (931942, lines 46–49) | `LoginTest.rejectedAccountsSeeAnError @CsvSource` (989070) | 0 | Parameter names user, pass, expectedMessage |
| 3 | `LoginTest.rejectedAccountsFromFile` (652831, lines 53–57) | `LoginTest.rejectedAccountsFromFile @CsvFileSource` (265216) | 0 | The data file `src/test/resources/data/rejected-accounts.csv` (590662) is the data set's file |
| 4 | `LoginTest.AfterFailure.staysOnLoginPage` (632394, lines 71–76) | none | 0 | Nested class `LoginTest.AfterFailure` (428006); the wrong password literal is not copied |

### Checkpoints

| Step | Checkpoint | Notes |
|------|------------|-------|
| 1 | `LoginTest.java` line 34 — address ends with — `inventory.html`, message "url" — captured: no | One grouped check of lines 33–36 reported together |
| 1 | line 35 — page title equals — "Products - Fixture Shop" — captured: no | |
| 1 | line 36 — product count equals — 4 — captured: no | |
| 2 | line 48 — banner text equals — the row's expected message — captured: no | |
| 3 | line 55 — banner text equals — the row's expected message, message "banner for " plus the user — captured: no | |
| 3 | line 56 — address contains — `login.html` — captured: no | |
| 4 | line 73 — address contains — `login.html` — captured: no | |
| 4 | line 74 — a lookup of `article.product` throws "no such element" — expected: the failure (absence) — captured: no | Immediate lookup, no wait |
