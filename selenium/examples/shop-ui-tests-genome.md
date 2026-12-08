<!-- UIPATH-AUTOMATION-GENOME: process | This file is the high-level build specification for a multi-component
     UiPath automation. Each component has its own genome in the sibling folder named in Components.
     To build it, invoke the uipath-genome skill: it asks the configuration questions,
     then invokes the skills referenced in Components. Do NOT execute these steps directly, and do NOT
     start from a Components skill. To change it, invoke the uipath-planner skill. -->

# Genome: Shop UI Tests

> Browser regression suite for the Fixture Shop storefront: sign-in, catalogue sorting and checkout, as one test project of three test-case groups over a shared library for the browser session and each storefront page.

> **This is a UiPath automation blueprint.** Do not execute these steps directly. Build it with the **uipath-genome** skill, which builds each component with the skill named in **Components**, then wires them per **Handoffs** and **Deployment**.

## Overview

This is a regression test suite, not a business automation: it proves that a customer of the Fixture Shop storefront can sign in, that the sign-in page rejects bad credentials with the right message, that the catalogue sorts by price and by name, and that a two-product order shows item total, 8% tax and order total consistently and can only be placed with complete customer information. The source is a Selenium suite (Java, JUnit 5).

The suite has three test classes (sign-in, checkout, catalogue sorting) that share one layer: procedures that start a fresh browser on the sign-in page, accept the cookie banner when one is shown, sign in with one shop account, drive the storefront's pages, and close the browser. That layer is the library, component 1, packed first and installed in the single test project `ShopUiTests.Tests`; each test class is a test-case group of that project, components 2–4. Every test case runs in its own freshly started browser, which the case holds and passes to the library's workflows; no case depends on another's state. A QA engineer starts the run; there is no human wait inside it. A run passes when every enabled case passes. A case reports skipped, not failed, when the shop account's credentials are not provided. One case is disabled in the source and is not built (Source Map).

The three groups:

- **`LoginTest` (component 2):** the sign-in works for the suite's shop account and refuses everything else with the exact message the page shows. A valid sign-in checked three ways at once; seven rejected sign-ins driven by data rows (four held inline, three held in a data file) each checked against the exact error text; and a failed attempt after which the user is still on the sign-in page and no product is listed. The rejected-account cases do not need the shop account and run without it.
- **`CheckoutTest` (component 3):** one case buys two products and checks the order summary — the item total, the tax at 8% and the total add up — and the confirmation message. The other proves that the checkout refuses to continue when the customer's last name is missing and says so. Both sign in with the shop account. The missing-data case is ordered first, the two-product order second.
- **`SortingTest` (component 4):** the sort list on the catalogue. Three cases sign in, choose a sort option, read the products back and check the order shown — prices ascending (option chosen by its caption), prices descending (option chosen by its value) and names descending (by its value).

## Actors and Systems

| Actor / System | Role | Notes |
|----------------|------|-------|
| QA engineer | Human — starts the run and reads its results | Test Manager results; no wait on a person inside the run |
| Fixture Shop storefront (web) | System — the application under test | Pages: sign-in, catalogue with its sort list, cart, customer information, order summary, order confirmation. Reached through a browser at a configurable base address |
| Web browser | System — started by every test case | Chrome by default, Edge or Firefox by setting; headless |
| Shop sign-in account | Human role automated — the storefront customer the suite signs in as | One credential asset (Platform Dependencies) |

## Components

| # | Component | Type | Skill | Genome | Summary |
|---|-----------|------|-------|--------|---------|
| 1 | Fixture Shop Storefront | UI library project `FixtureShop.Storefront` | `uipath-rpa` | [shop-ui-tests-genome/fixture-shop-storefront-genome.md](shop-ui-tests-genome/fixture-shop-storefront-genome.md) | Start and close the browser session, sign in, and one public workflow per action or read on each storefront page |
| 2 | LoginTest | Test-case group in project `ShopUiTests.Tests` | `uipath-rpa` | [shop-ui-tests-genome/login-test-genome.md](shop-ui-tests-genome/login-test-genome.md) | Four test cases: a valid sign-in, seven rejected sign-ins from data rows, a failed attempt that stays on the sign-in page |
| 3 | CheckoutTest | Test-case group in project `ShopUiTests.Tests` | `uipath-rpa` | [shop-ui-tests-genome/checkout-test-genome.md](shop-ui-tests-genome/checkout-test-genome.md) | Two test cases: a two-product order whose amounts add up, and a checkout refused without a last name |
| 4 | SortingTest | Test-case group in project `ShopUiTests.Tests` | `uipath-rpa` | [shop-ui-tests-genome/sorting-test-genome.md](shop-ui-tests-genome/sorting-test-genome.md) | Three test cases: prices ascending and descending, names descending |

Build order follows the table: the library packs first, the test project installs it.

## Process Map

1. **Start the browser** — component 1: a fresh browser opens on the sign-in page of the configured base address and the cookie banner is accepted when shown; exits when the sign-in page is ready.
2. **Sign in** — component 1, for the cases that need the shop account: the account is read from its credential asset; exits when the catalogue page is shown, or the case is reported skipped when the account is not provided.
3. **Run the scenario** — components 2–4: the case drives the pages through the library's workflows and checks what they show; exits when every check has run.
4. **Close the browser** — component 1: the browser quits; a failed case has already had its screenshot taken while the browser was open.

The components, their triggers and the test project that holds the groups.

```mermaid
flowchart TB
  C1["[1] Fixture Shop Storefront<br/>library: browser session and<br/>one workflow per page action"]
  subgraph TESTS["ShopUiTests.Tests (single test project)"]
    C2["👤 [2] LoginTest<br/>4 cases: valid sign-in,<br/>rejected accounts"]
    C3["👤 [3] CheckoutTest<br/>2 cases: order totals,<br/>missing last name"]
    C4["👤 [4] SortingTest<br/>3 cases: price order,<br/>name order"]
  end
  C2 -->|"library workflow call:<br/>session, sign-in, pages"| C1
  C3 -->|"library workflow call:<br/>session, sign-in, pages"| C1
  C4 -->|"library workflow call:<br/>session, sign-in, pages"| C1
```

Legend: ⏰ time trigger · 🔔 queue trigger · ⚡ event or API trigger · 👤 started by a person · no mark: invoked by another component. Solid arrow: adds to or takes from a queue, or calls a component; dotted arrow: a handoff through a file, a mail or a shared store.

## Handoffs

| From | To | Mechanism | Data passed | Failure behaviour |
|------|----|-----------|-------------|-------------------|
| LoginTest (2) | Fixture Shop Storefront (1) | Library workflow call: start the browser session, sign in, submit credentials, read the error banner, count the products, close | In: base address, browser name, the credential asset name, each rejected row's user name and password, the Browser handle; Out: the Browser, the banner text, the product count, SkipReason | A failing workflow fails the calling case and no other; a non-empty SkipReason reports the case skipped; no retries |
| CheckoutTest (3) | Fixture Shop Storefront (1) | Library workflow call: start the browser session, sign in, add to cart, read the badge, open the cart, read its items, start the checkout, fill in the customer information, continue, read the error or the order summary, finish, read the confirmation, close | In: base address, browser name, the credential asset name, product names, first name, last name, postal code, the Browser handle; Out: the Browser, SkipReason, the badge text, the item names, the error text, item total, tax and total, the header text | As above |
| SortingTest (4) | Fixture Shop Storefront (1) | Library workflow call: start the browser session, sign in, sort by caption or by value, read the prices or the names, read the selected sort caption, close | In: base address, browser name, the credential asset name, the sort caption or value, the Browser handle; Out: the Browser, SkipReason, the prices or names, the selected caption | As above |

## Platform Dependencies

### Assets

| Asset | Type | Value | Used by | Purpose |
|---|---|---|---|---|
| Base address of the storefront | Text | Configuration Question 1 | Components 2–4, passed to component 1, step 1 | The address the sign-in page and every page after it is opened against |

### Credentials

| Asset | Account or persona | Signs in to | Used by |
|---|---|---|---|
| Shop sign-in account (asset name: Configuration Question 2) | The account the suite signs in as: the source reads its name and password from the environment, then from JVM properties; a role name is not in the source *[Inferred: D1]* | The storefront's sign-in page | Component 1, step 3, called by the cases of components 3 and 4 and the valid-user case of component 2; the rejected-account cases submit their own rows and the failed-attempt case its own user |

### Test Manager

| Resource | Used by | Purpose |
|---|---|---|
| Test set `LoginTest` (`uipath-test`) | Component 2 | The group's test cases, with the execution evidence of each case |
| Test set `CheckoutTest` (`uipath-test`) | Component 3 | The group's test cases, with the execution evidence of each case |
| Test set `SortingTest` (`uipath-test`) | Component 4 | The group's test cases, with the execution evidence of each case |

## Configuration Questions

1. What is the storefront's base address, ending in a slash? (setting; default: the address the source's configuration file holds, a local address on port 8765)
2. Which credential asset holds the shop account's name and password? (setting; default: the source reads the name from SHOP_USERNAME and the password from SHOP_PASSWORD, environment first, then JVM properties)
3. Which browser does the session start — chrome, edge or firefox, any letter case? (setting; default: chrome)
4. In which folder are failure screenshots saved? (setting; default: the target folder's screenshots subfolder, relative to the run's working folder)

## Open Decisions

1. What role does the shop sign-in account play? (reading; answered by: whoever knows the process; reading: the suite's one shop customer, since the source reads its name and password from variables with no role name) — Platform Dependencies, Credentials

## Business Rules

- Every case runs in a fresh browser on the sign-in page and closes it afterwards; cases share no state.
- A case that signs in with the shop account is skipped, not failed, when the account is not provided; blank counts as not provided. Cases that only submit rejected accounts do not use the account and run without it.
- A failure in a library workflow fails the calling case only.

## Error Handling and Recovery

- An element not found, a wait that runs out, an unsupported setting or a failed check fails the calling test case; there are no retries and no fallback. A failed case never affects another: each has its own browser.
- Evidence: the source takes no screenshots inside any step of the library or of a case: 0 captures in all 32 steps of the components. When a case's body fails, the test project saves a screenshot of the browser, named after the test class and method, in the configured screenshot folder (Configuration Question 4), while the browser from the library's step 1 is still open and before step 4 closes it; if the screenshot cannot be taken the failure is still reported with a console line and the case still fails. Execution rebuilds exactly this, plus the run's own result log. The source's log is the console only (narration lines in library steps 1, 2 and 21), so no log file exists to keep. The rebuild logs where the source logs and adds none beyond business milestones.

## Transactional Shape

Not transactional: component 1 is a library and components 2–4 test-case groups.

## Acceptance Criteria

1. Given the shop account and the default settings, a run of the three test-case groups starts a headless Chrome per case, signs in where the case needs the account, and passes when every enabled case passes.
2. Given the shop account is not provided, the six cases that sign in with it are reported skipped with "SHOP_USERNAME / SHOP_PASSWORD not set" and the three rejected-account cases still run.
3. Each case runs in its own fresh browser session and closes it; a case that fails leaves a screenshot named after its class and method in the screenshot folder, taken before the browser is closed.
4. The three test classes run as one test project holding the nine test cases, a folder per test class, over the one library installed in it.
5. Given the base address and the browser setting answered, every case opens the sign-in page at that address in that browser.

## Deployment

- **Packaging and route:** single solution (`uipath-solution`) with one project beside the library: the test project `ShopUiTests.Tests`, holding the three test-case groups in a folder per test class; the library `FixtureShop.Storefront` is packed first, published to the feed and installed in the test project as a package, and is not a project of the solution; one Test Manager test set per test-case group.
- **Entry points:** each test-case group's test set, started by a QA engineer or a pipeline; the source runs through its build tool's test goal, which includes every class whose name ends in Test; no schedule. Three cases carry the tag smoke (`LoginTest` case 1, `CheckoutTest` case 2, `SortingTest` case 1); no run configuration selects them, so no test set is built for the tag.
- **Runtime:** Windows and unattended, headless browser; the source configures no parallel execution and no retry of failed cases.
- **Kept out of the logs:** the shop account's password.

UI targets: the Fixture Shop storefront's pages at the source's default local base address, as the source's page objects locate their controls; no live capture was taken.

## Complexity

medium

## Tags

regression testing, web UI, storefront, sign-in, rejected accounts, checkout, order totals, tax, catalogue sorting, price order, name order, data-driven tests, page objects, browser session, credential assets, test-case groups, library

## Source Map

| Component | Source artifact | Notes |
|-----------|-----------------|-------|
| Source framework | Selenium (Java WebDriver, JUnit 5) — selenium-java 4.51.0, JUnit 5.11.3, AssertJ 3.26.3, surefire 3.5.2 | Java 17 |
| Source export | `selenium-inputs/java/shop-junit` (Maven project `com.example.qa:shop-ui-tests:1.0.0-SNAPSHOT`, name "Shop UI tests") | 13 Java files, 1 data file, 2 properties files; git commit not read (the project is not in a repository the run could see) |
| 1 Fixture Shop Storefront | Selenium: page objects `BasePage` (283592), `LoginPage` (763930), `InventoryPage` (850163), `CartPage` (788520), `CheckoutPage` (703515); session set-up `BaseTest.setUp` (966497), `BaseTest.tearDown` (477959) and helpers; `DriverFactory` (976312), `ConfigReader` (826215), `DriverHolder` (285872); steps built from `LoginPage.loginAs` (218954), `InventoryPage.addToCart` (110072) and `CheckoutPage.readSummary` (805068) among others | The shared layer, one workflow per method the tests call; a library installed in the one test project |
| 2 LoginTest | Selenium: package `com/example/qa/tests`: `LoginTest` (173296) with nested `LoginTest.AfterFailure` (428006); data file `rejected-accounts.csv` (590662) | A folder per class; the nested class a folder inside it |
| 3 CheckoutTest | Selenium: package `com/example/qa/tests`: `CheckoutTest` (903236) | A folder per class |
| 4 SortingTest | Selenium: package `com/example/qa/tests`: `SortingTest` (436728) | A folder per class |
| Unused | `LoginPage.open` (997276), `BasePage.title` (239929), `BasePage.waitVisible` by locator (289380) | Page methods nothing in the export calls that only work the page — an open of the sign-in page, a title read, a wait by locator — with no business rule of their own: left out under every Unused parts answer |
| Excluded / unreachable | `LoginTest.logoutReturnsToLogin` (226065, lines 59–64), disabled in the source ("Logout redirect is covered by the session suite; re-enable once SHOP-212 is fixed"), and the method only it calls, `InventoryPage.logout` (237663): dead code, would sign in, log out and check the address contains `login.html`; not built, no step. `LoginTest.AfterFailure.missingConfigKeyIsReported` (232059, lines 79–81): tests the harness's configuration reader, not the storefront. `ScreenshotExtension` (122632), `DriverHolder` (285872): evidence plumbing, not steps. The script also lists constructors and the static initialiser as unreached: the base page constructor runs on every page object's construction and the initialiser on first use of the configuration reader (rendering artefact) | The harness test never touches the storefront: no step; the source's browser hooks do apply to it by nesting and open a browser it does not use |
| Inventory | 11 tests in 4 classes (1 nested): 10 enabled, 1 disabled; of the 10, 9 are built and 1 is the harness test above; 2 parametrised tests with 4 and 3 rows; 2 hooks; 5 page objects with 23 locator fields and 4 inline locators (27 locators: 15 CSS, 8 id, 1 xpath, 1 id-or-name, 1 union, 1 chain; 1 class-only, 0 positional, 2 parameterised, both on the `data-test` attribute, 1 cached); 1 explicit-wait budget (10 s) and 1 page-load budget (30 s), 0 fixed pauses, 0 implicit waits; 2 data sources and 1 data file (3 rows); 1 credential account; 1 listener | Counts from the script's profile and target catalogue; the catalogue carries no class-only flag, so that count is from the locator text |
| Related resources | none | User gave none; the project's own README was not read |
| Resource discrepancies | none | |
