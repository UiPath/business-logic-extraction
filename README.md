# business-logic-extraction

Enables organizations to extract the business logic of their existing automations to a Markdown file format that can be implemented in UiPath. Per framework: an inventory script that reads the framework's export, a **source guide** (detection, inventory, signals, component → UiPath skill mapping, composite actions, UI target locators, test data, evidence) and a **selectors guide** (locator formats and their attribute-by-attribute translation into UiPath targets). Consumed by two skills of the [UiPath/skills](https://github.com/UiPath/skills) plugin: `uipath-planner` extracts the genome, `uipath-genome` builds it, from a local checkout the user points to. Not part of the public plugin — never copy a folder of this repository into `skills/`.

## Layout

```
README.md                      this index — § Frameworks is what both skills read first
CONTRACT.md                    what every framework pack provides
LICENSE                        Apache License 2.0
automation-anywhere/
  source-guide.md              framework facts; command block at the top runs the script
  selectors-guide.md           locator formats → UiPath tag.attribute, one table per technology
  schema.md                    every key path (or API member) of the export, and what the script does with it
  scripts/a360-export-inventory.py   profile | cards | dump | targets | data | check
  docs/                        records for people — § For people
blue-prism/
  source-guide.md              framework facts; command block at the top runs the script
  selectors-guide.md           locator formats → UiPath tag.attribute, one table per technology
  schema.md                    every key path (or API member) of the export, and what the script does with it
  scripts/bprelease-inventory.py   profile | cards | dump | targets | data | check
  docs/                        records for people — § For people
playwright/
  source-guide.md              framework facts; command block at the top runs the script
  selectors-guide.md           locator formats → UiPath tag.attribute, one table per technology
  schema.md                    every key path (or API member) of the export, and what the script does with it
  scripts/playwright-suite-inventory.py   profile | cards | dump | targets | data | check
  examples/                    worked genomes extracted from that framework (depth calibration)
  docs/                        records for people — § For people
workfusion-studio/
  source-guide.md              framework facts; command block at the top runs the script
  selectors-guide.md           locator formats → UiPath tag.attribute, one table per technology
  schema.md                    every key path (or API member) of the export, and what the script does with it
  scripts/wf-project-inventory.py   profile | cards | dump | targets | data | check
  docs/                        records for people — § For people
selenium/
  source-guide.md              framework facts; command block at the top runs the script
  selectors-guide.md           locator formats → UiPath tag.attribute, one table per technology
  schema.md                    every key path (or API member) of the export, and what the script does with it
  scripts/selenium-inventory.py   profile | cards | dump | targets | data | check
  examples/                    worked genomes extracted from that framework (depth calibration)
  docs/                        records for people — § For people
```

## Frameworks

`<PACK_DIR>` is the root of this checkout. Every script is run before any export file is read. Every `<framework>/docs/` is for people and holds no source facts: an agent extracting or building a migration never reads or cites it.

| Framework | Detection | Folder | Script |
|---|---|---|---|
| Automation Anywhere (Automation 360 Control Room export, incl. bots migrated from Enterprise 11) | Folder with `Bots/My Tasks/…` and/or `Bots/My MetaBots/…` holding extension-less JSON bot files (`nodes`, `variables`, `packages`), `<Bot>Metadata/*.png` beside them — or such files with no `Bots/` folder above them (a project folder copied out of the repository); a Control Room bot export adds `manifest.json` (`files[]` with content types and scanned dependencies) at the root | [automation-anywhere/](automation-anywhere/) — selectors guide covers Java (Access Bridge), HTML, Active Accessibility, UI Automation, SAP GUI (recorder captures and scripting-wrapper ids) | `<PACK_DIR>/automation-anywhere/scripts/a360-export-inventory.py` (`check`, `profile`, `cards`, `dump <bot id> [--compact]`, `raw <bot id> --lines/--find/--var`, `targets`, `data`) — `check` first; never read a bot file raw (base64 blobs, repeated variable dictionaries), check a finding against its nodes through `raw` |
| Blue Prism (release package or single process / object exports) | A `.bprelease` file (XML, root `<release>` with `<contents count>` holding `process`, `object`, `work-queue`, `environment-variable` and group items), or `.bpprocess` / `.bpobject` files (root `<process>`), or a folder holding several of them; processes and objects are `<stage>` graphs linked by stage ids across `<subsheet>` pages; business objects carry an `<appdef>` application model | [blue-prism/](blue-prism/) — selectors guide covers SAP GUI (scripting mode), web (browser extension), Win32, UI Automation, Active Accessibility | `<PACK_DIR>/blue-prism/scripts/bprelease-inventory.py` (`check`, `profile`, `cards`, `dump <id>[::<page>] [--full]`, `raw <id>[::<page>] --stage/--find/--element`, `targets`, `data`) — `check` first; never read the release raw (stages are unordered in the file; the flow is the links), check a finding against its stages through `raw` |
| Playwright (`@playwright/test` suite — browser pages or an Electron application launched through `_electron`) | Folder with `playwright.config.ts` (or `.js` / `.mts` / `.mjs`) and `@playwright/test` in `package.json`; specs `*.spec.ts` / `*.test.ts` under the config's `testDir`s, fixture modules calling `test.extend(...)`, page-object classes taking a `Page`, optional `*.setup.ts` projects, `.env.example` and JSON data files; a single spec path given → that spec plus its fixture, page-object and import closure | [playwright/](playwright/) — selectors guide covers browser pages (`html` + `webctrl`), Electron renderer windows (`wnd` + `uia`) | `<PACK_DIR>/playwright/scripts/playwright-suite-inventory.py` (`check`, `profile`, `cards [--scope]`, `dump <spec path \| id \| name>`, `targets [--scope]`, `data [--scope]`, each writing command with `--out <scratch dir>`) — `check` first; a spec is read through its fixture, page-object and import closure, never alone |
| WorkFusion (Maven Bot Config Bundle project: hand-written web-harvest bot tasks on the IBA Intelia framework or ODF 1, ODF 2 `@BotTask` projects with their Asset Bundle, and digital workers on the Java Native Worker toolkit) | Hand-written: folder with `pom.xml` depending on `com.workfusion.spa.bot:bot-execution-core` (and `com.ibagroup.wf:ia-framework-core-10x` or `com.workfusion.intake`), `.project` nature `com.workfusion.studio.mcb.mcbProjectNature`, bot tasks `src/main/resources/configs/**/*.xml` (web-harvest `<config>` whose script calls `defaultSetup(binding, …).getInstance(X.class)` or ODF 1 `Intake`), optional `wfs-data/{datastore,input,output}/*.csv`. ODF 2: root `pom.xml` (packaging `pom`) with modules `<a>-bcb`, `<a>-package`, `<a>-test`, `com.workfusion.odf2:*` dependencies, classes annotated `@BotTask`, a package with `business-process/*.zip` (or a `project.xml` beside its `meta-info.json`), `bp-scheduler/*.json`, `meta-info.json`, `configuration.json`, `datastore/migrations/**`. Digital worker: modules `<a>-model` / `<a>-schema`, `<a>-worker` / `<a>-jnw` (`com.workfusion.jnw.toolkit:*`, classes annotated `@TaskProcessor` or methods `@AutoTaskProcessor`), `<a>-package`. Run at the project root | [workfusion-studio/](workfusion-studio/) — selectors guide covers system-library page objects and inline RPA API locators: web (Chrome), Java Swing, WinForms / Win32, SAP GUI, UI Automation desktop XPath, object selectors (window descriptors), images, keyboard | `<PACK_DIR>/workfusion-studio/scripts/wf-project-inventory.py` (`check`, `profile`, `cards`, `dump <bot task \| Class \| Class.method \| id>`, `targets`, `data`, each writing command with `--out <scratch dir>`) — `check` first; the source is code, so a finding is checked in the cited lines, never through a rendering |
| Selenium (Java WebDriver test projects on JUnit 4, JUnit 5 or TestNG and automations run from `main` or a scheduler — page objects with `By` fields or PageFactory, API and database tests over REST Assured, `java.net.http` and JDBC, Java exported from Selenium IDE — and Selenium IDE recordings) | A folder with `pom.xml` / `build.gradle(.kts)` depending on `org.seleniumhq.selenium:selenium-java` (or `selenium-api`, `selenium-support`) and Java sources importing `org.openqa.selenium`, test methods annotated `@Test` / `@ParameterizedTest`, optional `testng*.xml`, `*.properties` and data files under `src/test/resources`; or a `.side` file (JSON with `tests` of `{command, target, value}` commands, `suites`, `url`, `version` `2.0` / `3.0`), or a folder of them. Run at the project root | [selenium/](selenium/) — selectors guide covers web pages (`html` + `webctrl`), browser dialogs, recorded alternatives | `<PACK_DIR>/selenium/scripts/selenium-inventory.py` (`check`, `profile`, `cards`, `dump <Class \| Class.method \| recorded test \| id>`, `raw <recorded test> --command/--find \| --suite \| --project` (recordings), `targets`, `data`, each writing command with `--out <scratch dir>`, `--scope` a test class or recording) — `check` first; Java is checked in the cited lines, a recording through `raw` |

No row matches the given files → the skill says which framework they appear to come from and that this repository has no pack for it; it never improvises. Adding one: [CONTRACT.md § Adding a framework](CONTRACT.md).

## How the skill uses this repository

1. `uipath-planner` asks for the location of this checkout when the source is not a UiPath project (extraction), and `uipath-genome` when the Source Map names a framework other than UiPath (build), unless the request already gave it. Each reads this file's § Frameworks and selects the row whose detection matches (extraction) or whose framework the Source Map names (build).
2. **Extraction** (`uipath-planner` `extract`) runs the row's script into a scratch folder outside the genome's folder, reads `<framework>/source-guide.md` in full, and writes the genome and its Source Map. A suspected source defect is checked against the export itself before the genome calls it one: through `raw` for a structured export, in the cited lines for code ([CONTRACT.md § Reading the source directly](CONTRACT.md)). Nothing from the export or the catalogs is written beside the genome.
3. **Build** (`uipath-genome` `build`) re-runs the script at migration preflight into the build's working folder, reads `source-guide.md` § Composite actions and `selectors-guide.md` by technology section together with the skill's selector translation for each technology the source recorded, and migrates UI targets and test data.

A pack cites the skill's rules by their subject in the skill's own words ([CONTRACT.md](CONTRACT.md) rule 4); `<SKILL_DIR>` is the folder of the skill running the command (`uipath-planner` for `check-genome.mjs`), `<PACK_DIR>` this checkout.

## For people

Not for agents (§ Frameworks).

### Before you start

#### Minimum requirements

| Area | Minimum |
|---|---|
| Coding agent | Most coding agents are supported, including Claude Code, Codex, UiPath Autopilot and Cursor. The agent needs access to at least one model below. |
| LLM models | Claude Opus 5.0+ / Fable 5.0+, or OpenAI GPT Sol 6.1+ / Astra 6.0+. If your coding agent or customer LLM model is not on the list, reach out to us. |
| Installed software | Python 3.12+; latest UiPath CLI; latest official UiPath skills; UiPath Studio LTS 26.10.x / STS 200+. Access to the latest stable Activities packages released after June 2026. |
| Platform connection | UiPath CLI access to the customer's UiPath platform environment (Cloud / Automation Suite). |
| User licences | An unattended UiPath Robot licence allocated to the migration user, and a UiPath Plus/Pro user licence assigned to that same user. |
| User access | The migration user must have access to the tenant folders and resources needed for the migration and have a personal workspace folder. |

#### Rights and settings

- **Your rights:** check that you have the rights to use the exports with LLMs for the purpose of the migration, including any third-party content they may contain.
- **Your setup:** confirm that model hosting, data handling and coding agent configuration meet your organization's requirements and respect rights reservations.

### Resources

- [Working with UiPath genomes](https://github.com/UiPath/skills/blob/main/docs/guides/genome/working-with-uipath-genome.md) — what a genome holds, how an automation is extracted into one and rebuilt from it, and who does what.
- `<framework>/docs/source-repositories.md` — public repositories each framework's pack drew on, each with its licence: [automation-anywhere/](automation-anywhere/docs/source-repositories.md), [blue-prism/](blue-prism/docs/source-repositories.md), [playwright/](playwright/docs/source-repositories.md), [selenium/](selenium/docs/source-repositories.md), [workfusion-studio/](workfusion-studio/docs/source-repositories.md).
