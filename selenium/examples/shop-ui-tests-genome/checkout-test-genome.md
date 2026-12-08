<!-- UIPATH-AUTOMATION-GENOME: component | This file is a build specification for one UiPath automation project.
     To build it, invoke the uipath-genome skill: it asks the configuration questions,
     then invokes the skills referenced in Build With. Do NOT execute these steps directly, and do NOT
     start from a Build With skill. To change it, invoke the uipath-planner skill. -->

# Genome: CheckoutTest

> Test-case group for the Fixture Shop checkout: a two-product order whose item total, 8% tax and order total add up, and a checkout that refuses to continue without the customer's last name.

> **This is a UiPath automation blueprint.** Do not execute these steps directly. Build it with the **uipath-genome** skill, which hands each part to the skill listed in **Build With** below.

> Part of: [Shop UI Tests](../shop-ui-tests-genome.md) — the checkout group of the single test project; its cases invoke the sign-in, catalogue, cart and checkout workflows of the storefront library.

## Overview

This is a test, not a business automation: it proves that a two-product order shows item total, 8% tax and order total consistently and can only be placed with complete customer information. One case buys two products and checks the order summary — the item total, the tax at 8% and the total add up — and the confirmation message. The other proves that the checkout refuses to continue when the customer's last name is missing and says so.

Both cases sign in with the shop account and are reported skipped, not failed, when the account is not provided. The missing-data case is ordered first, the two-product order second. Every case runs in its own freshly started browser.

## Target Applications

| Application | Role | Notes |
|---|---|---|
| Fixture Shop storefront (web) | Both — the application under test | Pages used: sign-in, catalogue, cart, customer information, order summary, order confirmation. Reached through a browser at the configured base address |

## Build With

| Step | Skill | Rationale |
|------|-------|-----------|
| 1–2 | `uipath-rpa` | Test cases of the test project `ShopUiTests.Tests`, in the folder `CheckoutTest` of the package folder `com/example/qa/tests`. The browser steps and page actions are invocations of the storefront library's public workflows |

## Platform Dependencies

### Credentials

| Asset | Account or persona | Signs in to | Used by |
|---|---|---|---|
| Shop sign-in account (asset name: process Configuration Question 2) | The account the suite signs in as; a role name is not in the source *[Inferred: process D1]* | The storefront's sign-in page, through the library's sign-in | Steps 1 and 2 |

### Test Manager

| Resource | Used by | Purpose |
|---|---|---|
| Test set `CheckoutTest` (`uipath-test`) | Steps 1–2 | The group's test cases, with the execution evidence of each case |

## Interface

Test component: the two test cases take no arguments and run unattended; the base address, the browser name and the credential asset name come from the test project's configuration (process Configuration Questions 1, 3 and 2). Step 2 carries the tag smoke; no run configuration selects it, so no test set is built for the tag. Neither case has data rows; both take their values from the constants below and the steps, held in the project's configuration.

| Constant | Type | Value |
|---|---|---|
| Tax rate | Double | 0.08 |
| Customer first name, last name, postal code (step 1) | String | the values written in the step |

## Configuration Questions

No open values — no configuration needed.

## Open Decisions

No open decisions.

## Workflow

Steps 1–2 are the group's test cases; step 1 runs first, then step 2. Each starts its own browser (library step 1), holds the Browser it returns, passes it to every later library workflow and closes it last (library step 4).

### Folder `CheckoutTest`

1. **Test case: missing customer data blocks the order** (input: the shop account's credential asset name; output: none; first in order):
   a. Start the browser session and sign in with the shop account (library steps 1 and 3); the case is skipped, with the SkipReason, when the account is not provided.
   b. Add the product "Fleece Jacket" to the cart (library step 13), open the cart (library step 15) and start the checkout (library step 17).
   c. Fill in the customer information with first name "Ada", an empty last name and postal code "10115" (library step 18), then continue (library step 19).
   d. Read the customer information error (library step 20) and check that it contains "Last Name is required", case-sensitive.
   e. Close the browser session (library step 4).
2. **Test case: two products: item total plus 8% tax equals the total** (input: the shop account's credential asset name; output: none; second in order; tagged smoke):
   a. Start the browser session and sign in with the shop account (library steps 1 and 3); skipped when the account is not provided.
   b. Add "Backpack", then "Bike Light" to the cart (library step 13). Read the cart badge (library step 14) and check it is exactly "2".
   c. Open the cart (library step 15). Read the cart's items (library step 16) and check they are exactly "Backpack", "Bike Light", in this order.
   d. Start the checkout (library step 17), fill in first name "Ada", last name "Lovelace", postal code "10115" (library step 18), and continue (library step 19).
   e. Read the order summary (library step 21). Compute the expected tax as the item total times 0.08, times 100, rounded to the nearest whole number, divided by 100.
   f. Check three things together, every check running and failures reported at the end under the title "order summary": the item total equals 39.98 within 0.001; the tax equals the expected tax within 0.001; the total equals item total plus tax within 0.001.
   g. Finish the order (library step 22) and read the confirmation header (library step 23); check it is exactly "Thank you for your order!".
   h. Close the browser session (library step 4).

## Business Rules

### Step 1: missing customer data
- The error is matched by containment, case-sensitive; the text read is not trimmed.
- The case does not read or check the checkout's next page.

### Step 2: two products
- Rounding is half up to the cent (round to the nearest whole number of cents, ties upward).
- The three amount checks run together; a failure of one does not stop the others. The two-product amounts are checked after the cart contents.
- When the grouped check fails, the case fails there and the order is not finished.

### General
- A case is skipped, not failed, when the shop account is not provided; blank counts as not provided.
- Amount comparisons use a tolerance of 0.001.

## Error Handling

### Global
- A failed check, or a failure of a library workflow, fails the case; there are no retries and no fallback. A failed case never affects another: each has its own browser.
- The evidence policy is the process genome's (Error Handling and Recovery): the failure screenshot is taken while the case's browser is still open, before library step 4 closes it. The source takes 0 captures inside either case.

## Transactional Shape

Not transactional: a test-case group.

## Acceptance Criteria

1. Given the shop account is not provided, both cases are reported skipped with "SHOP_USERNAME / SHOP_PASSWORD not set".
2. Given Fleece Jacket in the cart and an empty last name, continuing the checkout stays on the customer step and shows an error containing "Last Name is required".
3. Given Backpack then Bike Light added, the cart badge reads exactly "2".
4. Given the cart, its items are exactly "Backpack" then "Bike Light".
5. Given the order summary of the two-product order, the item total equals 39.98 within 0.001.
6. Given the item total, the tax equals the item total times 0.08 rounded to cents, within 0.001.
7. Given the summary, the total equals item total plus tax within 0.001; the three amount checks are reported together.
8. Given the order is finished, the confirmation header reads exactly "Thank you for your order!".
9. Step 1 runs before step 2.

## Complexity

medium

## Tags

regression testing, checkout, order totals, tax, customer information, test-case group, credential assets

## Source Map

Inherits Source framework, Source export and Inventory from [Shop UI Tests](../shop-ui-tests-genome.md).

| Row | Source artifact | Notes |
|-----|-----------------|-------|
| Verification | Selenium: `CheckoutTest` (903236) | First pass: cards read in full; second pass: `CheckoutTest` read through `dump` in the Java lines. No source defect and no rendering mismatch |

### Steps

| Step | Source objects | Data sets | Captures | Notes |
|------|----------------|-----------|----------|-------|
| 1 | `CheckoutTest.customerInformationIsRequired` (646495, lines 55–59) | none | 0 | `@Order(1)`; the product literal "Fleece Jacket" is at line 56 |
| 2 | `CheckoutTest.purchaseTwoProducts` (753966, lines 31–50) | none | 0 | `@Order(2)`, tag smoke; `TAX_RATE` constant at line 25; expected tax computed at line 41 |

### Checkpoints

| Step | Checkpoint | Notes |
|------|------------|-------|
| 1 | `CheckoutTest.java` line 58 — error text contains — "Last Name is required" — captured: no | |
| 2 | line 34 — cart badge equals — "2" — captured: no | |
| 2 | line 37 — cart items equal — "Backpack", "Bike Light" in order — captured: no | |
| 2 | line 44 — item total equals — 39.98, tolerance 0.001 — captured: no | Grouped check of lines 43–46 |
| 2 | line 45 — tax equals — expected tax, tolerance 0.001 — captured: no | |
| 2 | line 46 — total equals — item total plus tax, tolerance 0.001 — captured: no | |
| 2 | line 49 — confirmation header equals — "Thank you for your order!" — captured: no | |
