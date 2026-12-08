# Selenium Selectors Guide — locator grammar and attribute translation

Companion to [source-guide.md § UI Target Locators](source-guide.md): how a locator names a control and which UiPath attribute each part becomes. UiPath tag and attribute vocabulary, matching semantics and reliability tiers: the UI Automation package's Selector Reference, which the uipath-genome skill's selector translation routes to. Criteria mapping, `<nav>` paths, node identity and confidence tiers: that selector translation — read both first. The source platform drives a web browser through its driver, so every control is a browser element: one technology, `html` + `webctrl`. Work from the normalized `selenium-targets.json` the source guide's `targets` command derives, never from the strings scattered through the code or the recording. Read § Browser and page, § Locator grammar and § Pitfalls in full; § Recorded targets when the catalog holds `recordedControls`.

## Browser and page

| Source | `<html>` attribute | Notes |
|---|---|---|
| `new ChromeDriver(…)`, `new EdgeDriver(…)`, `new FirefoxDriver(…)`, `new SafariDriver()` and their options classes | `app` of that browser (the skill's rule on the tag chain by technology, the browser's `app`) | `profile` § RUN CONFIGURATION and the catalog's `browsers` list every construction |
| `new InternetExplorerDriver(options)` | `app` of Internet Explorer, or of Edge's Internet Explorer mode when its options call `attachToEdgeChrome()` (the skill's rule on the tag chain by technology, the browser's `app`) | the options are on the construction's line in `profile` § RUN CONFIGURATION (platform source) |
| A switch choosing among them (a `browser` property, a `<parameter name="browser">`) | `app` per the switch's default; the other values are a Configuration Question | the switch's default is the code's or the suite file's |
| `new RemoteWebDriver(url, options)` | `app` from the options class passed | the Grid address is a Configuration Question, never a target |
| A recording (`.side`) | none recorded — the browser is chosen by whoever runs it | Configuration Question, its default and `app` as the skill's rule on the tag chain by technology, the browser's `app`, gives |
| `driver.get(url)`, `navigate().to(url)`, a recording's `open` target joined to the project `url`, a `baseUrl` property or suite parameter | `url='https://<host>/*'` — host kept, path wildcarded | a host read from configuration is a selector variable of the screen's scope (the skill's rule that window level discriminates, it does not identify) |

A browser dialog (`switchTo().alert()`, a recording's `assertAlert` / `…OnNextConfirmation` / `…OnNextPrompt` / `webdriver…OnVisible…`) is not an element of the page, and its controls are no `webctrl` targets: the browser draws it (the skill's rule that one browser window can hold two scopes). The answer names the control: `accept()` / `acceptAlert`, `acceptConfirmation`, `answerPrompt` → OK; `dismiss()` / `dismissConfirmation`, `dismissPrompt` → Cancel; `sendKeys(t)` / `answerPrompt t` → the prompt's text field, then OK; `getText()` / `assert…` → the dialog's message.

## Locator grammar

| Source form | What it matches | Parsed into (`targets`) |
|---|---|---|
| `By.id(v)`, recorded `id=v` | the element whose `id` equals `v` (sent to the browser as the CSS `#v`, special characters escaped) (platform source) | `strategy: id` |
| `By.name(v)`, recorded `name=v` | the element whose `name` attribute equals `v` (sent as `*[name='v']`) (platform source) | `strategy: name` |
| `By.className(v)` | the element whose class list holds the one class `v`; a value with a space is refused before the search (platform source) | `strategy: className` |
| `By.tagName(v)` | elements of tag `v` | `strategy: tagName` |
| `By.linkText(v)`, recorded `linkText=v` or `link=v` | an `A` element whose visible text equals `v`, case-sensitive: the text `getText()` returns ([source-guide.md § Matching rules and budgets](source-guide.md)), every space trimmed at its ends (platform source) | `strategy: linkText` |
| `By.partialLinkText(v)`, recorded `partialLinkText=v` | an `A` whose visible text contains `v`, case-sensitive (platform source); `findElement` takes the first | `strategy: partialLinkText` |
| `By.cssSelector(v)`, recorded `css=v` | CSS — tag, `#id`, `.class`, `[attr op "v"]`, pseudo-classes, combinators | `parsed.css[alternative][compound]` = `{combinator, tag, id, classes, attrs[{name, op, value}], pseudos[{name, arg}]}` |
| `By.xpath(v)`, recorded `xpath=v` or a target starting `//` | XPath 1.0, `//` from the document, `.//` under the element it is called on (platform source) | `parsed.xpath[step]` = `{axis, test, predicates[{text, conditions[{subject, op, value} \| {position}]}]}` |
| `new ByIdOrName(v)`; a PageFactory `WebElement` field with no annotation | the element whose `id` equals `v`, else the one whose `name` equals `v`; for an unannotated field `v` is the field's name (platform source) | `strategy: idOrName` |
| `new ByChained(a, b, …)`, `@FindBys({…})` | each locator searched under every match of the previous one (platform source) | `strategy: chained`, `parts` |
| `new ByAll(a, b, …)`, `@FindAll({…})` | the matches of every locator, in argument order; `findElement` takes the first match of the first locator that has one, a locator with none skipped (platform source) | `strategy: all`, `parts` |
| `RelativeLocator.with(a).above(b)`, `below`, `toLeftOf`, `toRightOf`, `near(b[, px])`, `straight…` | the matches of `a` whose rectangle lies on that side of the anchor `b` (`near`: within 50 px unless given; `straight…`: overlapping on the other axis), nearest first (platform source) | `strategy: relative`, `parts` (the root), `relations[{how, anchor, args}]` |
| `@FindBy(id = …)`, `css`, `xpath`, `name`, `className`, `tagName`, `linkText`, `partialLinkText`, or `how = How.X, using = "…"` | the same strategies as `By.*` | `source: FindBy`, `field` |
| `parent.findElement(locator)` | a control inside the element `parent` matched | `parents` (catalog ids of the enclosing controls) |
| `host.getShadowRoot().findElement(By.cssSelector(v))` | a control inside an element's shadow root; the lookup takes CSS, link text and partial link text, not XPath or tag name, which the specification allows and current browser drivers do not support (platform source) | `shadow: true`, `parents` |
| `driver.findElements(locator)`, a `List<WebElement>` field, `.get(i)`, a loop over the list | every match; one by position; each in turn | `list: true`; an action's `position` (`.get(i)`, 0-based) or `each` |
| `String.format("…%s…", x)`, `"…" + x + "…"` | a run-time part | the value with `{{x}}` and `parameters: [x]`; `parameterValues` lists the values `x` takes at the call sites |

### Format-wide conventions

- **Exact is the default.** `id`, `name`, `linkText`, an XPath `@attr='v'` or `text()='v'` and a CSS `[attr="v"]` compare the whole value, case-sensitively (a CSS attribute value unless the document language or quirks mode says otherwise or the selector carries the `i` flag). Translate per the skill's rule that criteria carry over unchanged: verbatim. Only `partialLinkText`, XPath `contains()`, `starts-with()`, CSS `*=`, `^=`, `$=`, `~=` (a whole word of a space-separated list), `|=` (exact, or `v-` prefix) and the `i` flag loosen it.
- **XPath text tests differ.** `text()='v'` compares one of the element's own text nodes as written; `.='v'` and `normalize-space()='v'` compare the element's whole text, the latter after collapsing runs of whitespace and trimming the ends; `contains(., 'v')` is a case-sensitive substring of the whole text, and `contains(text(), 'v')` of the element's **first** own text node only — a node set passed as a string is its first node's (XPath 1.0 string function), so a caption that follows a child tag is missed only when a text node, whitespace included, comes before that tag. The whole text is every descendant text node, hidden ones included (XPath 1.0 string-value). On a `webctrl` the own text takes the skill's row for a finder that compares the element's own text, the whole text its row for a finder that compares text with the descendants' included; a normalised comparison takes its row for equals after whitespace normalisation.
- **A visibility filter is a criterion.** A lookup matches hidden elements too. Where the source keeps only displayed matches of a list (`stream().filter(WebElement::isDisplayed)`, a loop that acts on the elements whose `isDisplayed()` holds), the tag carries `uipath-visible='1'` (the skill's rule that how the source finds an element is part of its criteria, its row for a finder that considers visible elements only).
- **Position.** An XPath `(//x)[n]` is the n-th match in document order — `idx='n'`; `//x[n]` and CSS `:nth-of-type(n)` count the siblings of that tag, `:nth-child(n)` all element siblings, which `idx` does not: one `css-selector`, step for step, flagged positional (the skill's rule that a positional web path is one `css-selector`). `findElements(…).get(i)` is 0-based; `idx` is 1-based.
- **Relations are a recorded tree.** XPath axes (`parent::`, `..`, `following-sibling::`, `preceding-sibling::`, `ancestor::`) say how the control sits against another node — the evidence the skill's rule that a recorded caption is the control's neighbour asks for before a `<nav>` path is written. A relative locator (`above`, `toRightOf`, `near`) is geometry, not a tree: no path follows from it; the anchor and the relation go into the element description, the target is the root locator alone, flagged positional.
- **Negative parts never translate.** `not(…)`, `:not(…)`, `!=` → drop the part and name it in the element description (the skill's rule that criteria carry over unchanged).
- **A chain is one tag per hop**, ancestors first; a hop that only scopes (`ByChained(By.id("inventory"), By.cssSelector("article.product"))`) stays when the leaf is not unique without it.
- **A union is one control with two markups** (`ByAll`, `@FindAll`, a CSS `a, b`): execution builds the alternative the live page has and keeps the other in the description.
- **Values are the source's.** A locator is the author's choice and a recorded target is the recorder's; neither says what else the element carries. What the export knows about a control is its locators, its field name and Javadoc, and its actions; everything else is a live question (the skill's rule to verify the node with the driver).

## Translation → `html` + `webctrl`

Right-hand side vocabulary: the Selector Reference's `webctrl` attributes.

| Source part | UiPath | Confidence | Notes |
|---|---|---|---|
| `id` (`By.id`, `#id`, `@id='v'`, `id=v`) | `id` | high when stable; dropped when hash-like (the skill's identifier hygiene) | |
| `name` (`By.name`, `[name="v"]`, `@name='v'`, `name=v`) | `name` | alright | |
| `idOrName` | `id` when the live element carries the value as its `id`, else `name` — a live question | as the attribute | a PageFactory field named `password` is `id='password'` or `name='password'` |
| `className`, `.class` | `class='*token*'`, one semantic token | last resort | utility tokens are never used; a class-only locator is a no-selector outcome with the field's name and Javadoc as description (the skill's rule that no selector is a valid outcome) |
| `tagName`, a CSS or XPath tag | `tag` | — | upper-case |
| `[data-test="v"]`, `[data-testid="v"]`, `[data-qa="v"]`, other `data-*` | the same attribute | high when the value names an instance (`login-button`), medium when it names a component type repeated per instance (the skill's rule that one tag is one node) | |
| `[aria-label="v"]` | `aria-label` | high | |
| `[role="v"]` | `aria-role='v'` | high | `role` on `webctrl` is a constant — never emit it |
| `[type="v"]`, `[value="v"]`, `[placeholder="v"]`, `[title="v"]`, `[href="v"]`, `[alt="v"]` | `type`, `value`, `placeholder`, `uipath-html-title`, `href`, `alt` | alright / last resort per the Selector Reference's reliability tiers | |
| `[attr^="v"]`, `[attr$="v"]`, `[attr*="v"]`, `contains(@attr, 'v')`, `starts-with(@attr, 'v')` | `v*`, `*v`, `*v*`, `*v*`, `v*` | as the attribute | |
| `[attr~="v"]` | `matching:attr='regex'` with `(?:[\s\S]*\s)?v(?:\s[\s\S]*)?`, `v` regex-escaped | as the attribute | a whole word of a space-separated list: the skill's row for a regular expression that must match the whole value |
| `[attr\|="v"]` | `matching:attr='regex'` with `v(?:-[\s\S]*)?`, `v` regex-escaped | as the attribute | exact, or `v-` and more: the same row |
| `linkText` | `tag='A'` and `v`, by the skill's rows for a finder that compares text with the descendants' included, considers visible elements only and equals after whitespace normalisation | high when unique | |
| `partialLinkText` | `<webctrl tag='A' visibleinnertext='*v*' uipath-visible='1' />` | medium | case-sensitive, as the source; same rows |
| `text()='v'`, `contains(text(), 'v')` | the skill's row for a finder that compares the element's own text; a step with no tag takes the skill's form for text with no `tag` | medium | an XPath matches hidden elements: no `uipath-visible` |
| `.='v'`, `normalize-space(.)='v'`, `contains(., 'v')` | the skill's row for a finder that compares text with the descendants' included (`innertext`, since hidden descendants' text counts); whitespace-tolerant when normalised, `*v*` for contains | medium | a container's whole text |
| XPath axis to a neighbour | a `<nav>` path from the neighbour's tag, ending on a tag that names the control | as the path | the skill's rule that a recorded caption is the control's neighbour; the axis is the recorded relation |
| `(//x)[n]`, `.get(i)` | `idx` (1-based), flagged positional | low | only when the live page shows several matches |
| `//x[n]`, `:nth-child(n)`, `:nth-of-type(n)` | one `css-selector`, step for step, flagged positional (the skill's rule that a positional web path is one `css-selector`) | low | |
| a `frame` switch before the action (`switchTo().frame("name or id")`, `frame(element)`, `frameToBeAvailableAndSwitchToIt`, a recording's `selectFrame`) | one `<webctrl tag='IFRAME' … />` per level with the frame's `id` or `name`, before the control's tags | — | `frame("x")` tries the frame's name, then its id (platform source); `frame(n)` (an index) and `index=n` give no attribute: `frame-unresolved` until the frame is seen live |
| a `getShadowRoot()` before the lookup | the host's own tag, then `shadowhostid` on every tag inside the shadow root (the skill's row for a finder that enters shadow roots, and its note for a live pass) | — | the Selector Reference's `webctrl` attributes, `shadowhostid` |
| a relative locator | the root locator's translation, flagged positional; relation and anchor in the description | low | |
| `{{x}}` from a template | selector variable `{{X}}` bound to the workflow argument | as the attribute | the derivation of `x` (a slug from a product name) is a step of the workflow |

Source action → activity, so substep wording and build agree: `click` / `Actions.click` → Click; `sendKeys(text)` and `clear()` (`clear` alone empties the field): the skill's composite-interaction row for set versus type; `sendKeys(Keys.X)`: the skill's composite-interaction row for keystrokes; a file path into an `input type=file` → the file-selection activity, never typing; `select.selectByVisibleText(t)`: the skill's composite-interaction row for an option list, caption `t`; `selectByValue(v)`: the same row, the caption of the option whose `value` is `v`, read once live; `selectByIndex(n)` → the option before which `n` options come in the list (0-based, the option's `index` property — platform source), flagged positional; `deselect…` → Check on the option of a multi-select; `Actions.moveToElement` → Hover; `dragAndDrop(a, b)` → drag `a` to `b`; `dragAndDropBy(a, x, y)` → drag by offset, flagged positional; `doubleClick` / `contextClick` → Click with the double or right button; `getText` → Get Text (visible text); `getAttribute(a)` / `getDomAttribute(a)` / `getDomProperty(a)` → Get Attribute `a`; `isDisplayed` / `isEnabled` / `isSelected` / a `wait.*` condition → Check App State or the acting activity's verification with the source's budget; `getCssValue` → Get Attribute of the style, a live question; `executeScript` on an element → Inject JS, named as a gap when no UI route exists.

## Recorded targets

An IDE command keeps one `target` — the locator the run uses: split at its first `=` into strategy and value, a target starting with `//` an XPath (one starting with `(` needs `xpath=`); the first match is taken, with no uniqueness check (platform source). A recorded command also keeps its alternatives — `targets`, renamed `targetFallback` when a project is migrated to format `3.0` — each `[locator, strategy]`, every one resolving to the element the recorder clicked, `target` the first. The run never falls back to them (platform source); they are evidence of the element's attributes, the strategies in the recorder's default order:

| Strategy | What it records | Use |
|---|---|---|
| `css:data-test-id` | `css=[data-test-id="v"]` or `css=[data-test="v"]` | that attribute — high when it names an instance |
| `id` | `id=v` | `id` |
| `linkText` | `linkText=v`, a link's trimmed text | `tag='A'` + `visibleinnertext` |
| `name` | `name=v` | `name` |
| `css:data-attr` | the element's first `data-*` attribute | that attribute |
| `css:finder` | a short unique CSS path (`#id`, a class, `:nth-child`) | the attributes it names; its `:nth-child` parts are positions |
| `xpath:link` | `//a[contains(text(),'v')]` | the link's own text, contains |
| `xpath:img` | an image by `alt`, `title` or `src` | that attribute |
| `xpath:attributes` | `//tag[@a='v' and …]` from `id`, `name`, `value`, `type`, `action`, `onclick` | tag and attributes |
| `xpath:idRelative` | a path from the nearest ancestor with an `id` | the ancestor's `id` as a scope tag; the rest positions |
| `xpath:href` | `//a[@href=…]` or `contains(@href, …)` | `href` |
| `xpath:position` | positions of a `//`-rooted path built upward from the element, the shortest unique tail | positional only, last resort |
| `xpath:innerText` | `//tag[contains(.,'v')]` | the element's whole text, contains |
| empty | a target the recorder kept as written | `target` alone |

When `target` and an alternative differ, `target` is the identity the source ran with; an alternative adds attributes only where it describes the same node (`id`, `name`, `css:data-*`, `xpath:attributes` do; `xpath:idRelative` and `css:finder` name ancestors and positions too). A command an author typed by hand has `target` only.

**Option locators** (the value of `select`, `addSelection`, `removeSelection`), resolved under the select (platform source): `label=t` the option whose text equals `t`, an exact comparison of the option text untrimmed (the expected value's own ends are trimmed); `label=mostly-equals:t` normalises no-break spaces and collapses and trims whitespace; the recorder writes it for a caption holding a no-break space, with regex characters backslash-escaped and compared as written; no prefix is a label; `value=v` the option whose `value` attribute is `v`; `id=x`; `index=n` is `*:nth-child(n)` under the select, counting from 1; with `optgroup`s the match can be an element inside a group.

**Frames and windows** in a recording: `selectFrame index=n` (0-based, a `\`-separated path, `..` the parent), `relative=parent`, `relative=top`, or a locator of the frame element; `selectWindow handle=${var}` with the handle a command flagged `opensWindow` stored under its `windowHandleName` (platform source). The catalog carries each recorded control's frame path and window variable.

## Pitfalls

1. **`findElement` takes the first match without saying so.** A locator matching several elements returns the first in document order; nothing in the source shows that it was ambiguous. Carry an `idx` only when the live page shows several matches.
2. **An implicit wait hides in every lookup.** `manage().timeouts().implicitlyWait(…)` makes every `findElement` poll up to that budget (default 0, vendor documentation); a translation that drops it loses the wait every step relied on — it becomes the acting activity's timeout, stated once for the suite.
3. **A `frame` switch is state.** Every lookup after `switchTo().frame(…)` searches inside that frame until `defaultContent()` or `parentFrame()`; the catalog carries the frame on the actions it saw in the same method and the same recorded test — a frame entered in one method and used in another is read from the call order.
4. **A recorded `xpath:position` or `css:finder` with `:nth-child` breaks with the layout.** The recorder used it because nothing better identified the element; prefer any alternative that carries an attribute, and flag the element positional when none does.
