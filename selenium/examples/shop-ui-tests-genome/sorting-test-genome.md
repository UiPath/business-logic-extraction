<!-- UIPATH-AUTOMATION-GENOME: component | This file is a build specification for one UiPath automation project.
     To build it, invoke the uipath-genome skill: it asks the configuration questions,
     then invokes the skills referenced in Build With. Do NOT execute these steps directly, and do NOT
     start from a Build With skill. To change it, invoke the uipath-planner skill. -->

# Genome: SortingTest

> Test-case group for the Fixture Shop catalogue's sort list: prices ascending and descending, and names descending.

> **This is a UiPath automation blueprint.** Do not execute these steps directly. Build it with the **uipath-genome** skill, which hands each part to the skill listed in **Build With** below.

> Part of: [Shop UI Tests](../shop-ui-tests-genome.md) — the sorting group of the single test project; its cases invoke the sign-in and catalogue workflows of the storefront library.

## Overview

This is a test, not a business automation: it proves that the catalogue's sort list orders the products by price and by name. Three cases sign in, choose a sort option, read the products back and check the order shown — prices ascending (option chosen by its caption), prices descending (option chosen by its value) and names descending (by its value).

Every case signs in with the shop account and is reported skipped, not failed, when the account is not provided. Every case runs in its own freshly started browser.

## Target Applications

| Application | Role | Notes |
|---|---|---|
| Fixture Shop storefront (web) | Both — the application under test | Pages used: sign-in, catalogue with its sort list. Reached through a browser at the configured base address |

## Build With

| Step | Skill | Rationale |
|------|-------|-----------|
| 1–3 | `uipath-rpa` | Test cases of the test project `ShopUiTests.Tests`, in the folder `SortingTest` of the package folder `com/example/qa/tests`. The browser steps and page actions are invocations of the storefront library's public workflows |

## Platform Dependencies

### Credentials

| Asset | Account or persona | Signs in to | Used by |
|---|---|---|---|
| Shop sign-in account (asset name: process Configuration Question 2) | The account the suite signs in as; a role name is not in the source *[Inferred: process D1]* | The storefront's sign-in page, through the library's sign-in | Steps 1–3 |

### Test Manager

| Resource | Used by | Purpose |
|---|---|---|
| Test set `SortingTest` (`uipath-test`) | Steps 1–3 | The group's test cases, with the execution evidence of each case |

## Interface

Test component: the three test cases take no arguments and run unattended; the base address, the browser name and the credential asset name come from the test project's configuration (process Configuration Questions 1, 3 and 2). Step 1 carries the tag smoke; no run configuration selects it, so no test set is built for the tag. No case has data rows; they take their values from the constants below and the steps, held in the project's configuration.

| Constant | Type | Value |
|---|---|---|
| Sort option caption and values (steps 1–3) | String | "Price (low to high)", "hilo" and "za", written in the steps |

## Configuration Questions

No open values — no configuration needed.

## Open Decisions

No open decisions.

## Workflow

Steps 1–3 are the group's test cases; the source fixes no order among them. Each starts its own browser (library step 1), holds the Browser it returns, passes it to every later library workflow and closes it last (library step 4).

### Folder `SortingTest`

1. **Test case: price low to high, chosen by caption** (input: the shop account's credential asset name; output: none; tagged smoke):
   a. Start the browser session and sign in with the shop account (library steps 1 and 3); the case is skipped, with the SkipReason, when the account is not provided.
   b. Sort the catalogue by the option whose caption is exactly "Price (low to high)" (library step 10).
   c. Read the product prices (library step 9).
   d. Check the prices are exactly the same list, in the same order, as an ascending sort of themselves.
   e. Read the selected sort caption (library step 12) and check it is exactly "Price (low to high)".
   f. Close the browser session (library step 4).
2. **Test case: price high to low, chosen by value** (input: the shop account's credential asset name; output: none):
   a. Start the browser session and sign in with the shop account (library steps 1 and 3); skipped when the account is not provided.
   b. Sort the catalogue by the option whose value is exactly "hilo" (library step 11).
   c. Read the product prices (library step 9).
   d. Check the prices equal a descending sort of themselves, in order, and that there are 4 of them.
   e. Close the browser session (library step 4).
3. **Test case: name Z to A** (input: the shop account's credential asset name; output: none):
   a. Start the browser session and sign in with the shop account (library steps 1 and 3); skipped when the account is not provided.
   b. Sort the catalogue by the option whose value is exactly "za" (library step 11).
   c. Read the product names (library step 8).
   d. Check the names contain "Backpack" and "Fleece Jacket", and are in descending order by plain text comparison.
   e. Check the first name starts with "F", case-sensitive.
   f. Close the browser session (library step 4).

## Business Rules

### Steps 1 and 2: price order
- The expected order is the shown prices sorted by the test itself, so the case proves ordering, not particular prices; step 2 also proves the catalogue lists 4 products.
- Prices are compared as decimal numbers, not as text.

### Step 3: name order
- Descending order means by the natural text comparison of the names, case-sensitive (every upper-case letter before every lower-case letter).
- The checks of 3d run in order and the first failing one ends the case; the name containment does not depend on order.

### General
- A case is skipped, not failed, when the shop account is not provided; blank counts as not provided.

## Error Handling

### Global
- A failed check, or a failure of a library workflow, fails the case; there are no retries and no fallback. A failed case never affects another: each has its own browser.
- The evidence policy is the process genome's (Error Handling and Recovery): the failure screenshot is taken while the case's browser is still open, before library step 4 closes it. The source takes 0 captures inside any of the three cases.

## Transactional Shape

Not transactional: a test-case group.

## Acceptance Criteria

1. Given the shop account is not provided, the three cases are reported skipped with "SHOP_USERNAME / SHOP_PASSWORD not set".
2. Given the catalogue sorted by the caption "Price (low to high)", the prices read back are in ascending order.
3. Given that sort, the sort list's selected caption is exactly "Price (low to high)".
4. Given the catalogue sorted by the value "hilo", the prices read back are in descending order and there are 4.
5. Given the catalogue sorted by the value "za", the names include "Backpack" and "Fleece Jacket" and are in descending text order.
6. Given that sort, the first name starts with "F".

## Complexity

simple

## Tags

regression testing, catalogue sorting, price order, name order, test-case group, credential assets

## Source Map

Inherits Source framework, Source export and Inventory from [Shop UI Tests](../shop-ui-tests-genome.md).

| Row | Source artifact | Notes |
|-----|-----------------|-------|
| Verification | Selenium: `SortingTest` (436728) | First pass: cards read in full; second pass: `SortingTest` read through `dump` in the Java lines. No source defect and no rendering mismatch |

### Steps

| Step | Source objects | Data sets | Captures | Notes |
|------|----------------|-----------|----------|-------|
| 1 | `SortingTest.priceLowToHighByVisibleText` (610282, lines 20–28) | none | 0 | Tag smoke; expected list built at lines 24–25 |
| 2 | `SortingTest.priceHighToLowByValue` (165346, lines 31–37) | none | 0 | Expected list built at lines 34–35 |
| 3 | `SortingTest.nameZtoA` (936971, lines 40–44) | none | 0 | |

### Checkpoints

| Step | Checkpoint | Notes |
|------|------------|-------|
| 1 | `SortingTest.java` line 26 — prices equal, in order — their ascending sort — captured: no | |
| 1 | line 27 — selected caption equals — "Price (low to high)" — captured: no | |
| 2 | line 36 — prices equal their descending sort, and size equals — 4 — captured: no | One chained assertion |
| 3 | line 42 — names contain "Backpack", "Fleece Jacket" and are sorted in reverse natural order — captured: no | One chained assertion |
| 3 | line 43 — first name starts with — "F" — captured: no | |
