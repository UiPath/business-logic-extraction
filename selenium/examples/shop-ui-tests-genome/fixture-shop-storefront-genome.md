<!-- UIPATH-AUTOMATION-GENOME: component | This file is a build specification for one UiPath automation project.
     To build it, invoke the uipath-genome skill: it asks the configuration questions,
     then invokes the skills referenced in Build With. Do NOT execute these steps directly, and do NOT
     start from a Build With skill. To change it, invoke the uipath-planner skill. -->

# Genome: Fixture Shop Storefront

> Shared library for the browser tests of the Fixture Shop storefront: start and close the browser session, and one public workflow per action or read on each storefront page.

> **This is a UiPath automation blueprint.** Do not execute these steps directly. Build it with the **uipath-genome** skill, which hands each part to the skill listed in **Build With** below.

> Part of: [Shop UI Tests](../shop-ui-tests-genome.md) — the library every test case of the three test-case groups invokes to start a browser, sign in, drive the storefront's pages and close the browser.

## Overview

Every test of the Fixture Shop suite starts the same way: a fresh browser on the sign-in page, the cookie banner accepted when one is shown, a sign-in with one shop account; and ends the same way: the browser closed. Between the two, the tests drive the storefront's pages: sign-in, catalogue (count, names, prices, sorting, add to cart, cart badge, open the cart), cart, and the two-step checkout. This library is that shared layer as UiPath workflows, so that every group of test cases invokes the same start, sign-in, page actions and close, and a fix lands once.

The workflows are independent public entry points, one per action or read on a page, not one execution. How their interactions behave is part of the contract, because every test case inherits it: a click waits until its control is shown and enabled; typing waits until the field is shown, clears it, then types; reads of a few labels wait until they are shown. All waits use one budget and one polling interval (Business Rules, General).

The library holds no state between calls. The browser is one instance per test case, held by the test case: the start workflow returns it, every other workflow takes it, and the close workflow ends it.

## Target Applications

| Application | Role | Notes |
|---|---|---|
| Fixture Shop storefront (web) | Both — the application under test; input and output of every workflow | Pages: sign-in, catalogue with its sort list, cart, customer information, order summary, order confirmation. Reached through a browser at a configurable base address |
| Web browser | Both | Chrome by default, Edge or Firefox by setting; headless; window 1366 by 900 pixels in Chrome and Edge |

## Build With

| Step | Skill | Rationale |
|------|-------|-----------|
| 1–23 | `uipath-rpa` | Library project `FixtureShop.Storefront`, packed first and installed in the test project `ShopUiTests.Tests` as a package; public workflows in a folder per screen: UI workflows over one web application, one Object Repository screen per page, one element per locator field. Not a coded function: every step drives a browser page |

## Platform Dependencies

### Credentials

| Asset | Account or persona | Signs in to | Used by |
|---|---|---|---|
| Shop sign-in account (asset name: process Configuration Question 2) | The account the suite signs in as: the source reads its name and password from the environment, then from JVM properties; a role name is not in the source *[Inferred: process D1]* | The storefront's sign-in page | Step 3, which reads the credential in its own scope; the rejected-account test cases submit their own rows through step 5 |

## Interface

Library project; its workflows are public and run inside the caller's job; no schedule, no arguments of the library as a whole.

**State kept between calls.** The browser is one instance per test case, held by the test case. Step 1 returns it as Out `Browser`, every other workflow takes it as In `Browser`, and step 4 closes it. The tables below list each workflow's other arguments; each argument is a contract name.

**Step 1: Start the browser session**

| Argument | Direction | Type | Description |
|---|---|---|---|
| BaseAddress | In | String | The storefront's base address, ending in a slash; process Configuration Question 1, held in the test project's configuration |
| BrowserName | In | String | chrome, edge or firefox, any letter case; process Configuration Question 3 |
| Browser | Out | Browser | The started browser, open on the sign-in page, cookie banner handled |

**Step 3: Sign in with the shop account**

| Argument | Direction | Type | Description |
|---|---|---|---|
| CredentialAssetName | In | String | The credential asset holding the shop account's name and password (process Configuration Question 2); the workflow reads it in its own scope, so no secret crosses the call |
| SkipReason | Out | String | "SHOP_USERNAME / SHOP_PASSWORD not set" when the account is not provided, otherwise empty; the calling test case reports itself skipped with it |

**Step 5: Submit credentials on the sign-in page**

| Argument | Direction | Type | Description |
|---|---|---|---|
| UserName | In | String | Typed after clearing the field; an empty or missing value leaves the field cleared |
| Password | In | String | As UserName; the value is the caller's, never stored in the library |

**Step 6: Read the sign-in error banner**

| Argument | Direction | Type | Description |
|---|---|---|---|
| BannerText | Out | String | The banner's text with leading and trailing spaces removed |

**Step 7: Count the catalogue's products**

| Argument | Direction | Type | Description |
|---|---|---|---|
| ProductCount | Out | Int32 | Number of product cards inside the catalogue container |

**Step 8: Read the catalogue's product names**

| Argument | Direction | Type | Description |
|---|---|---|---|
| ProductNames | Out | List of String | In the order shown |

**Step 9: Read the catalogue's product prices**

| Argument | Direction | Type | Description |
|---|---|---|---|
| ProductPrices | Out | List of Double | In the order shown; the currency sign removed |

**Step 10: Sort the catalogue by option caption**

| Argument | Direction | Type | Description |
|---|---|---|---|
| Caption | In | String | The option's visible caption, matched exactly |

**Step 11: Sort the catalogue by option value**

| Argument | Direction | Type | Description |
|---|---|---|---|
| Value | In | String | The option's value attribute, matched exactly |

**Step 12: Read the selected sort caption**

| Argument | Direction | Type | Description |
|---|---|---|---|
| SelectedCaption | Out | String | Visible text of the first selected option |

**Step 13: Add a product to the cart**

| Argument | Direction | Type | Description |
|---|---|---|---|
| ProductName | In | String | The product's name as shown, for example "Fleece Jacket"; the button is derived from it |

**Step 14: Read the cart badge**

| Argument | Direction | Type | Description |
|---|---|---|---|
| CartCount | Out | String | The badge's text, for example "2" |

**Step 16: Read the cart's items**

| Argument | Direction | Type | Description |
|---|---|---|---|
| ItemNames | Out | List of String | Item names in the order shown; empty for an empty cart |

**Step 18: Fill in the customer information**

| Argument | Direction | Type | Description |
|---|---|---|---|
| FirstName | In | String | Typed after clearing; empty leaves the field cleared |
| LastName | In | String | As FirstName |
| PostalCode | In | String | As FirstName |

**Step 20: Read the customer information error**

| Argument | Direction | Type | Description |
|---|---|---|---|
| ErrorText | Out | String | Waits until the error is shown; not trimmed |

**Step 21: Read the order summary**

| Argument | Direction | Type | Description |
|---|---|---|---|
| ItemTotal | Out | Double | Amount after the first currency sign of the item-total label |
| Tax | Out | Double | Same rule, tax label |
| Total | Out | Double | Same rule, total label |

**Step 23: Read the confirmation header**

| Argument | Direction | Type | Description |
|---|---|---|---|
| HeaderText | Out | String | Waits until the header is shown |

Steps 2, 4, 15, 17, 19 and 22 take only `Browser`. Step 1 returns with the browser open on the sign-in page, cookie banner handled; step 3 leaves the catalogue page shown, or returns SkipReason. Steps 15 and 17 return when the address shows the cart page and the checkout page. Steps 19 and 22 click Continue and Finish and do not wait for the next page.

## Configuration Questions

No open values — no configuration needed.

## Open Decisions

No open decisions.

## Workflow

Steps 1–23 are independent public workflows the test cases invoke, not one execution; step 1 invokes step 2, and step 3 invokes step 5 for its typing and clicking.

### Shared folder: browser session

1. **Start the browser session** (input: BaseAddress, BrowserName; output: Browser, open on the sign-in page):
   a. Take the base address and the browser name from the arguments; a value the caller's configuration lacks fails the run with "Missing configuration key: <key>".
   b. Lower-case the browser name. The browser runs headless.
   c. Log "Starting <browser> (headless)".
   d. Build the browser by name. Chrome: window 1366 by 900, GPU disabled, no sandbox, no shared-memory use, new-style headless mode. Edge: window 1366 by 900 and new-style headless mode. Firefox: headless mode, no window size. Any other name fails with "Unsupported browser: <name>".
   e. Set the page-load timeout to 30 seconds.
   f. Return the browser as Browser: the calling test case holds it for its whole run, so the failure-evidence handler can capture it while it is open.
   g. Open the sign-in page: the base address followed by the page name `login.html`.
   h. Accept the cookie banner when shown (step 2).
2. **Accept the cookie banner when shown** (input: Browser; output: none):
   a. Look up the accept control at once, without waiting; when it exists click it.
   b. When it does not exist, log "No cookie banner shown" and continue.
3. **Sign in with the shop account** (input: Browser, CredentialAssetName; output: SkipReason, the catalogue page shown):
   a. Read the account's name and password from the credential asset, in this step's own scope.
   b. When the account's name or password is not provided, return SkipReason "SHOP_USERNAME / SHOP_PASSWORD not set" and stop here: nothing is typed, and the calling case reports itself skipped with it. Otherwise SkipReason is empty.
   c. Submit the account's name and password on the sign-in page (step 5).
   d. Wait until the address contains `inventory.html`.
4. **Close the browser session** (input: Browser; output: none):
   a. When a browser is open, quit it.
   b. The handle is invalid afterwards: the failure-evidence handler finds no browser.

### Shared folder: sign-in page

5. **Submit credentials on the sign-in page** (input: Browser, UserName, Password; output: none):
   a. In the user-name field, wait until shown, clear it, and type UserName unless it is empty.
   b. In the password field, same with Password.
   c. Click the sign-in button once it is shown and enabled. The page stays current; no wait for navigation.
6. **Read the sign-in error banner** (input: Browser; output: BannerText):
   a. Wait until the error banner is shown, then read its text and remove leading and trailing spaces.

### Shared folder: catalogue page

7. **Count the catalogue's products** (input: Browser; output: ProductCount): count the product cards inside the catalogue container.
8. **Read the catalogue's product names** (input: Browser; output: ProductNames): read the text of every product name, in the order shown.
9. **Read the catalogue's product prices** (input: Browser; output: ProductPrices): for every price, remove every currency sign from its text, remove surrounding spaces and read it as a decimal number.
10. **Sort the catalogue by option caption** (input: Browser, Caption; output: none): in the sort list, choose the option whose caption is exactly Caption.
11. **Sort the catalogue by option value** (input: Browser, Value; output: none): in the sort list, choose the option whose value attribute is exactly Value.
12. **Read the selected sort caption** (input: Browser; output: SelectedCaption): read the visible text of the sort list's first selected option.
13. **Add a product to the cart** (input: Browser, ProductName; output: none):
    a. Derive the product key: lower-case ProductName, remove surrounding spaces, replace every run of whitespace by one hyphen.
    b. Find at once, without waiting, the add button whose test attribute is "add-to-cart-" plus the key; a missing button fails the step.
    c. Click it once it is shown and enabled.
    d. Wait until the button whose test attribute is "remove-" plus the key exists.
14. **Read the cart badge** (input: Browser; output: CartCount): wait until the badge is shown, then read its text.
15. **Open the cart** (input: Browser; output: none):
    a. Click the cart link once it is shown and enabled. The link is the element with the cart-link test attribute or, when none has it, the shopping-cart anchor; the first alternative that matches is used.
    b. Wait until the address contains `cart.html`.

### Shared folder: cart page

16. **Read the cart's items** (input: Browser; output: ItemNames): read the text of every item name in the cart list, in the order shown; an empty cart gives an empty list.
17. **Start the checkout** (input: Browser; output: none):
    a. Click the checkout button once it is shown and enabled.
    b. Wait until the address contains `checkout.html`.

### Shared folder: checkout pages

18. **Fill in the customer information** (input: Browser, FirstName, LastName, PostalCode; output: none):
    a. In each of the first-name, last-name and postal-code fields, in this order, wait until shown, clear the field, and type the value unless it is empty.
19. **Continue to the order summary** (input: Browser; output: none): click Continue once it is shown and enabled.
20. **Read the customer information error** (input: Browser; output: ErrorText): wait until the error inside the customer step is shown, then read its text without trimming.
21. **Read the order summary** (input: Browser; output: ItemTotal, Tax, Total):
    a. Wait until the item-total label is shown; read it. Read the tax and total labels at once, without waiting.
    b. For each label, take the text after the first currency sign, remove surrounding spaces and read it as a decimal number.
    c. Log "Summary: item=<ItemTotal> tax=<Tax> total=<Total>" with each amount to two decimals.
22. **Finish the order** (input: Browser; output: none): click Finish once it is shown and enabled.
23. **Read the confirmation header** (input: Browser; output: HeaderText): wait until the header is shown, then read its text.

## Business Rules

### Step 1: Start the browser session
- The browser name is matched ignoring letter case.
- The headless mode and the page-load budget of 30 seconds are fixed by the library, not by the caller.

### Step 3: Sign in with the shop account
- A name or a password that is missing or blank counts as not provided.
- The skipped outcome applies to the case that called the sign-in, not to the suite.

### Step 5: Submit credentials on the sign-in page
- An empty or missing value is not typed; the field is still cleared, so an empty user name or password is submitted as empty.

### Steps 13 and 15: Add a product to the cart, Open the cart
- The add and remove buttons are found by a test attribute built from the product key; a product name with several words yields one hyphen between words.

### General
- One explicit-wait budget of 10 seconds and the wait's polling interval of 500 ms apply to every wait named above. No implicit wait is set, so a lookup that says "at once" fails immediately when the element is absent.
- Each page's elements are looked up again at every use. The catalogue page waits up to 10 seconds, polling every 250 ms, for each element to be present before a lookup fails; the sign-in, cart and checkout pages do not wait. On the sign-in page the user-name field is looked up once per sign-in page instance and kept.
- A click waits until its control is shown and enabled; it does not prove nothing covers the control.
- A text read returns the text the control shows.
- Kept out of the logs: the shop account's password.

## Error Handling

### Step 1: Start the browser session
- Unsupported browser name: the message above and the workflow fails, so the calling case fails.

### Global
- An element not found, a wait that runs out or an unsupported setting fails the workflow and with it the calling test case; there are no retries and no fallback.
- Evidence: the library takes no screenshots inside any step: 0 captures in all 23. The failure screenshot is taken by the test project while the browser from step 1 is open (process genome, Error Handling and Recovery). The narration lines of steps 1, 2 and 21 are logged where the source logs them, and no other log line is added beyond business milestones.
- Runtime: the browser the caller names (default chrome, headless) is started by step 1. The source can address a Selenium Grid through a JVM property, which UiPath robots replace, so no Grid address is built and its "Bad grid.url: <address>" failure has no counterpart.

## Transactional Shape

Not transactional: a library.

## Acceptance Criteria

1. Given the browser name "chrome" and a base address, Start the browser session returns a headless Chrome of window size 1366 by 900 open on the base address's sign-in page.
2. Given the browser name "firefox", Start the browser session starts Firefox headless without a window size; given an unknown name it fails with "Unsupported browser: <name>".
3. Given a cookie banner is shown, Accept the cookie banner clicks it; given none, it logs "No cookie banner shown" and continues.
4. Given the account is provided, Sign in with the shop account leaves the catalogue page shown within the explicit-wait budget and returns an empty SkipReason; given it is not provided, it types nothing and returns SkipReason "SHOP_USERNAME / SHOP_PASSWORD not set".
5. Given an empty value, Submit credentials on the sign-in page clears the field and types nothing.
6. Given a failed sign-in, Read the sign-in error banner returns the banner text without surrounding spaces.
7. Given the catalogue page, Read the catalogue's product prices returns decimal numbers in the order shown, with currency signs removed.
8. Given the product name "Fleece Jacket", Add a product to the cart clicks the add button keyed "fleece-jacket" and returns once the matching remove button exists; given a name with no such button, the step fails at once.
9. Given the cart page, Open the cart returns when the address contains `cart.html`; Start the checkout returns when it contains `checkout.html`.
10. Given the order summary page, Read the order summary returns three decimal numbers parsed after the first currency sign and logs them to two decimals.
11. Given the sort list, Sort the catalogue by option caption chooses the option with exactly that caption, and by option value the option with exactly that value; Read the selected sort caption returns the chosen option's visible text.
12. Given an unsupported setting or an element that never appears, the workflow fails and the calling case fails; no other case is affected.
13. Given an open browser, Close the browser session quits it, and the failure-evidence handler finds no browser afterwards.

## Complexity

medium

## Tags

web UI, storefront, page objects, browser session, sign-in, catalogue, cart, checkout, library, credential assets

## Source Map

Inherits Source framework, Source export and Inventory from [Shop UI Tests](../shop-ui-tests-genome.md).

| Row | Source artifact | Notes |
|-----|-----------------|-------|
| Configuration file | `src/test/resources/config.properties` (keys baseUrl, browser, headless, timeout.explicit, timeout.pageLoad, screenshot.dir) | baseUrl, browser and screenshot.dir are the process genome's Configuration Questions 1, 3 and 4. headless (true), the explicit wait (10 s) and the page load (30 s) are facts in steps 1 and General; the source read them as text, trimmed, then as a truth value or a whole number. The source let a JVM system property of the same name override each configuration value at run time; that override is not carried (no JVM), nor is the JVM-property fallback of the account's name and password, which the credential asset replaces |
| Rendering artefacts | Selenium: `BasePage.type` (789141) | The card reads the empty-text condition as a "count" use of the text parameter; the lines show `text != null && !text.isEmpty()` (lines 39–41), written as the empty-value rule of steps 5 and 18 |
| Verification | Selenium: all shared workflows | First pass: cards and call graph read in full. Second pass: every method read through `dump` in the Java lines. No source defect arose; the one rendering mismatch is the row above |
| Platform facts | Selenium: `InventoryPage` (850163) constructor line 49 | The 10 s and 250 ms of the catalogue page's lookups come from the pack's schema table, not from vendor pages read in this run; how the lookup treats lists is not stated there |

### Steps

| Step | Source objects | Data sets | Captures | Notes |
|------|----------------|-----------|----------|-------|
| 1 | `BaseTest.setUp` (966497, `src/test/java/com/example/qa/tests/BaseTest.java` lines 26–32); `DriverFactory.create` (850470); `DriverFactory.remote` (237383); `DriverHolder.set` (372197); `ConfigReader.get` (984461); `ConfigReader.getBoolean` (991084); `ConfigReader.getInt` (942844) | none | 0 | Hook run before each test; step 2 is a step of its own, called at line 31. Browser construction at lines 26–61 |
| 2 | `BaseTest.acceptCookiesIfPresent` (890768) | none | 0 | Catch of the missing-element error at lines 45–47 logs the message |
| 3 | `BaseTest.signIn` (280656); `BaseTest.requireCredentials` (817206); `LoginPage.loginAs` (218954); `ConfigReader.username` (731257); `ConfigReader.password` (909502); `ConfigReader.hasCredentials` (305923); `ConfigReader.credential` (515362); `InventoryPage.InventoryPage` (267907) | none | 0 | Calls step 5 (`LoginPage.submit`); the wait at `LoginPage` line 40 is the step's checkpoint |
| 4 | `BaseTest.tearDown` (477959); `DriverHolder.clear` (513325) | none | 0 | Hook run after each test |
| 5 | `LoginPage.submit` (680730); `BasePage.type` (789141); `BasePage.click` (153808) | none | 0 | Called by step 3 and directly by the rejected-account cases; user-name field cached |
| 6 | `LoginPage.errorMessage` (751380); `BasePage.waitVisible` (759550) | none | 0 | |
| 7 | `InventoryPage.productCount` (924382) | none | 0 | The cards locator is a chain: id `inventory`, then `article.product` inside it |
| 8 | `InventoryPage.productNames` (557161) | none | 0 | |
| 9 | `InventoryPage.productPrices` (667201) | none | 0 | Lines 61–65; every `$` removed |
| 10 | `InventoryPage.sortByVisibleText` (269295) | none | 0 | |
| 11 | `InventoryPage.sortByValue` (400700) | none | 0 | |
| 12 | `InventoryPage.selectedSortCaption` (805853) | none | 0 | |
| 13 | `InventoryPage.addToCart` (110072, lines 82–89); `BasePage.click` (153808) | none | 0 | Key derivation at line 83; parameterised locators at lines 84 and 87, both on the `data-test` attribute |
| 14 | `InventoryPage.cartCount` (515081); `BasePage.waitVisible` (759550) | none | 0 | |
| 15 | `InventoryPage.openCart` (547846); `BasePage.click` (153808); `CartPage.CartPage` (398062) | none | 0 | Cart link is a union of two locators |
| 16 | `CartPage.itemNames` (242852) | none | 0 | |
| 17 | `CartPage.checkout` (988510); `BasePage.click` (153808); `CheckoutPage.CheckoutPage` (494836) | none | 0 | |
| 18 | `CheckoutPage.fillCustomer` (870918); `BasePage.type` (789141) | none | 0 | |
| 19 | `CheckoutPage.next` (782538); `BasePage.click` (153808) | none | 0 | |
| 20 | `CheckoutPage.errorMessage` (988146); `BasePage.waitVisible` (759550) | none | 0 | |
| 21 | `CheckoutPage.readSummary` (805068, lines 66–72); `CheckoutPage.amount` (272966) | none | 0 | Log line at line 70 |
| 22 | `CheckoutPage.finish` (581070); `BasePage.click` (153808) | none | 0 | |
| 23 | `CheckoutPage.completeHeaderText` (419543); `BasePage.waitVisible` (759550) | none | 0 | |

### Checkpoints

| Step | Checkpoint | Notes |
|------|------------|-------|
| 3 | `LoginPage.java` line 40 — waits for the address to contain `inventory.html` — expected: `inventory.html` — captured: no | The explicit wait ends the step; no branch depends on it |
| 13 | `InventoryPage.java` lines 86–87 — waits for the remove button of the product — expected: `remove-` plus the product key present — captured: no | |
| 15 | `InventoryPage.java` line 97 — waits for the address to contain `cart.html` — captured: no | |
| 17 | `CartPage.java` line 32 — waits for the address to contain `checkout.html` — captured: no | |
