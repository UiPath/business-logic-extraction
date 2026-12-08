#!/usr/bin/env python3
"""Inventory a Playwright test suite (TypeScript or JavaScript) - for reading it at genome extraction and for deriving
the migration catalogs at genome execution.

Usage:
  playwright-suite-inventory.py profile <SUITE_DIR> [--out DIR]           # identity, config projects, file inventory, fixture graph, env vars, locator and action vocabulary, evidence
  playwright-suite-inventory.py cards   <SUITE_DIR> [--out DIR] [--scope PATH]  # one compact card per test, fixture and helper function
  playwright-suite-inventory.py dump    <SUITE_DIR> <WHAT>                # one spec file, test title, fixture or function, significant lines in source order
  playwright-suite-inventory.py targets <SUITE_DIR> [--out DIR] [--scope PATH]  # UI target catalog: every locator with its parsed parts, host technology and the actions applied
  playwright-suite-inventory.py data    <SUITE_DIR> [--out DIR] [--scope PATH]  # process inventory (tests, fixtures, functions with call edges) + data sources (projects, env vars, credentials, files)
  playwright-suite-inventory.py check   <SUITE_DIR>                       # renderer completeness self-test: every value every call carries appears in each of its renderings; exit 1 on a miss or a file not parsed

<SUITE_DIR> is the folder holding `playwright.config.ts` (or `.js` / `.mjs`), or any folder inside such a suite - the script
walks up to the config. `--scope` limits cards / targets / data to one spec file (or folder) plus everything it reaches
through fixtures and imports; profile always covers the whole suite.

Which mode runs which command, and where the output goes: playwright/source-guide.md in this repository (command block at
the top); why nothing is written beside the genome: the uipath-planner skill's Source Map contract; execution-time
derivation: the skill's migration preflight.
Writes playwright-profile.txt / playwright-cards.txt / playwright-targets.{json,md} / playwright-process-data.json /
playwright-data-sources.{json,md} into --out (default: current directory); dump prints to stdout.
Never prints a secret: a literal assigned to or compared with a variable, parameter or attribute named like a credential
(CONTRACT's credential-name rule, SENSITIVE), the fallback of such an environment variable and its
value in an env example file, a literal typed into or asserted on a control named like one, a token stored under such a
key (`setItem`), the literal parts of a template or concatenation of these, the password of a URL, a Bearer / Basic value. Every secret is collected once (`Suite._secrets`) and masked in the finished text of every output
(`Suite.scrub`, where `main` writes and prints), so a rendering keeps one out without a masking call of its own.
Environment variable *names* are identity, not secrets, and are kept - the skill's Platform Dependencies rules.

Source object identity: Playwright has no object ids. A test is identified by `<spec path>::<describe chain>::<title>`, a
fixture by `<module path>::<fixture name>`, a function by `<module path>::<function name>`; the script derives a stable
six-digit id from that key (CRC-32 folded into 100000-999999) so Source Map rows carry `Name` (id) and the skill's
check-genome.mjs resolves the step tables' citations against the files `data` writes; the same suite always yields the
same ids.

The parser is regular-expression based over the TypeScript source with bracket matching that skips strings, templates,
regex literals and comments. Argument values are read whole (`parse_value`): nested objects and arrays, templates,
regexes with their flags, negative numbers, `process.env.X ?? 'default'` fallbacks, constants resolved to their values
- an expression it does not understand keeps its full text, nothing is cut; a module-level initialiser is read to the end
of its statement, across lines. It reads no `node_modules` and executes nothing. `check` re-reads every
call's values with an independent tokenizer and fails when a rendering drops one; the renderers were validated against a
TypeScript-compiler parse of browser and Electron suites. A module the parser cannot read fails every command with a
PARSE ERROR naming the file (`profile` and `check` list it, the other commands print it to stderr and exit 1): its
objects and call edges are missing from every output, never dropped in silence.
"""
import argparse
import collections
import functools
import json
import os
import re
import sys
import unicodedata
import zlib

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# A name that says its value is a credential - the rule every pack shares (CONTRACT § What the inventory script must provide): a word that
# says so wherever it sits in the name, a key of a kind, or a short word as the name's last word (`DB_PASS`, `dbPass`,
# `Login_PIN`; not `PASS_RATE`, `Compass`, `Cookie banner`). A value's name whose last word names the credential's kind
# or place, or a message about it (`tokenType`, `passwordField`, `TOKEN_URL`, `credentialname`, `PASSWORD_ERROR`,
# `API_KEY_HEADER`; `AUTH_HEADER` is the credential) holds no credential (SENSITIVE); a control's
# name says what is typed into it, whatever its last word, and its short word may go on with the control's kind (`PIN
# Box`) (SENSITIVE_CONTROL).
WORD_START_IN_NAME = r'(?:(?<![a-z])|(?-i:(?<=[a-z0-9])(?=[A-Z])))'  # `DB_PASS`, `dbPass`, `db2pass`
CREDENTIAL_WORDS = (r'passw|pwd|secret|token|credential|authorization|bearer|passphrase|passcode|kennwort|contrase|senha|wachtwoord'
                    r'|mot[ ._-]?de[ ._-]?passe|auth[ ._-]?header|(?:api|access|admin|auth|client|encryption|license|master|private|shared'
                    rf'|signing|subscription|account|functions)[ ._-]?key|{WORD_START_IN_NAME}(?:2sv|2fa|mfa|t?otp|pin)[ ._-]?(?:code|key|seed)')
SHORT_CREDENTIAL_WORD = r'(?:pass|pw|pin|auth|cookie|mdp)(?:[ ._-]?\d+)?'
LAST_CREDENTIAL_WORD = rf'{WORD_START_IN_NAME}{SHORT_CREDENTIAL_WORD}\s*$'
CONTROL_LAST_WORD = rf'{WORD_START_IN_NAME}{SHORT_CREDENTIAL_WORD}(?:[ ._-]*(?:field|box|input|edit|text|entry|control|ctrl|[a-z]*edit))*\s*$'
NAMING_LAST_WORD = (rf'(?:(?:{WORD_START_IN_NAME}|(?<=password)|(?<=passwd)|(?<=pwd)|(?<=secret)|(?<=token)|(?<=credential)|(?<=key))'
                    r'(?:type|mode|name|field|id|url|uri|path|location|param|parameter|property|format|method|policy|length|expiry'
                    r'|expires|expired|lifetime|source|alias|hint|label|status|state|count|rule|xpath|selector|locator|endpoint|file'
                    r'|folder|prompt|required|enabled|age|error|message|msg)s?\d*'
                    r'|(?:(?<=key)|(?<=token))s?[ ._-]?headers?)\s*$')
SENSITIVE_CONTROL = re.compile(rf'^.*?(?:{CREDENTIAL_WORDS})|^.*{CONTROL_LAST_WORD}', re.I | re.S)
SENSITIVE = re.compile(rf'^(?!.*{NAMING_LAST_WORD})(?:.*?(?:{CREDENTIAL_WORDS})|.*{LAST_CREDENTIAL_WORD})', re.I | re.S)
TYPED_SECRET = re.compile(r'password|secret|token', re.I)  # a typed literal whose own text names a credential is one
# a typed literal: in `fill(selector, value)` the first literal is the selector
TYPED_LITERAL = re.compile(r'\.(?:fill|type|pressSequentially)\(\s*([\'"`])((?:\\.|(?!\1).)+)\1(?!\s*,\s*[\'"`])')


OPERAND = r'[\w$.]+(?:\([^()]*\))?'  # a name, a member or a call whose arguments hold no parentheses
LEADING_OPERANDS = rf'(?:{OPERAND}\s*\+\s*)*'  # what a concatenation holds before its first literal: `process.env.PREFIX + 'tail'`


def quoted(n):
    """A quoted literal, its groups numbered from n: the quote, then the literal. Only a template (`) spans lines."""
    return rf'''(?:(['"])((?:\\.|(?!\{n})[^\n])+)\{n}|(`)((?:\\.|[^`\\])+)`)'''


def literal_after(prefix):
    """`prefix` followed by a quoted literal: the prefix's groups, then the quote and the literal as the last two."""
    return re.compile(prefix + quoted(re.compile(prefix).groups + 1))


def receiver(prefix, locator_vars=frozenset()):
    """The expression a call at the end of `prefix` is made on, without the object it starts from unless that object is
    a locator: `await page.locator('#pw')` -> `locator('#pw')`, `tokenPage.search` -> `search`, `passwordField` as it
    is, `passwordField.locator('input')` whole when `passwordField` is one of `locator_vars`."""
    i, depth = len(prefix), 0
    while i:
        c = prefix[i - 1]
        if c in ')]':
            depth += 1
        elif c in '([':
            if not depth:
                break
            depth -= 1
        elif not depth and not (c.isalnum() or c in '_$.'):
            break
        i -= 1
    chain = prefix[i:]
    root = re.match(r'([A-Za-z_$][\w$]*)\.(?=.)', chain)
    return chain[root.end():] if root and root.group(1) not in locator_vars else chain


def named(m, code):
    return m.group(1)


def property_name(m, code):
    """An object property's name; none for the other side of a ternary (`cond ? a : 'literal'`)."""
    name = m.group(2) or m.group(3)
    return None if SENSITIVE.search(name) and re.search(r'\?\s*[\w$.]*$', code[max(0, m.start() - 200):m.start()]) else name


def statement_start(m, code):
    """Where the statement holding a call starts; a line that starts with `.` continues the one before."""
    start = m.start()
    while True:
        start = max(code.rfind(';', 0, start), code.rfind('\n', 0, start)) + 1
        if not (start and code[start - 1] == '\n' and code[start:m.end()].lstrip().startswith('.')):
            return start
        start -= 1


def control_receiver(m, code):
    """The control a call is made on, read back to the start of the call's statement."""
    return receiver(re.sub(r'\s+(?=\.)', '', code[statement_start(m, code):m.start()]).rstrip(), locator_variables(code))


def statement_root(m, code):
    """The name the statement holding a call starts from: `loginPage` in `await loginPage.getByLabel('x').click()`."""
    root = re.match(r'\s*(?:await\s+)?(?:this\.)?([A-Za-z_$][\w$]*)', code[statement_start(m, code):])
    return root.group(1) if root else None


ASCII_WORD = re.compile(r'[A-Za-z0-9]')


def whole_form(form):
    """The pattern of a secret's form where it stands whole: a letter of another script ends a word of ASCII letters
    (`パスワードは<secret>です`), an escape before it (`\\n`, `\\u000A`) is no part of a word."""
    return ((r'(?:(?<![A-Za-z0-9_])|(?<=\\[nrt])|(?<=\\u[0-9A-Fa-f]{4}))' if ASCII_WORD.match(form[:1]) else '') + re.escape(form)
            + (r'(?![A-Za-z0-9_])' if ASCII_WORD.match(form[-1:]) else ''))


# where a secret literal sits: (pattern whose last group is the literal, the text that names it - none: no site, whether
# that text names a control)
SECRET_SITES = (
    (literal_after(r'([A-Za-z_$][\w$]*)\s*(?::\s*[\w<>\[\]| ]+)?(?:!==?|={1,3})\s*' + LEADING_OPERANDS), named, False),  # a variable, class field or default parameter, typed or not; a comparison
    (literal_after(r'''(?:(['"])([\w$ .-]+)\1|([A-Za-z_$][\w$]*))\s*:\s*''' + LEADING_OPERANDS), property_name, False),  # an object property, its name quoted or not
    (literal_after(r'''process\.env(?:\.|\[\s*['"`])(\w+)(?:['"`]\s*\])?\s*(?:\?\?|\|\|)\s*'''), named, False),  # the fallback of an environment variable
    (literal_after(r'\.(?:fill|type|pressSequentially|toHaveValue)\(\s*'), control_receiver, True),  # typed into or asserted on the control the call locates
    (literal_after(r'''\.(?:fill|type|pressSequentially)\(\s*['"`]([^'"`]+)['"`]\s*,\s*'''), named, True),  # `fill('#password', 'literal')`
    (literal_after(r'''\.setItem\(\s*['"`]([^'"`]+)['"`]\s*,\s*'''), named, False),  # `setItem('token', 'literal')`
)
# a selector that only locates the credential's field (`#password`, `input[name="password"]`): no secret
CREDENTIAL_SELECTOR = re.compile(r'(?:[#.\[]|//|(?:xpath|css|text|role|id|data-[\w-]+)=|[a-z]+\[).*(?:passw|pwd|token|secret|pin|pass)', re.I)
AUTH_SCHEME = re.compile(r'\s*(?:Bearer|Basic|Digest|Token)\s*', re.I)  # a scheme alone: `'Bearer ' + token`
LITERAL_COMPARED = re.compile(r'''(['"`])((?:\\.|(?!\1).)+)\1\s*[!=]==?\s*([A-Za-z_$][\w$.]*)''')  # `'literal' === password`
TEMPLATE_PART = re.compile(r'\$\{[^{}]*\}')  # what splits a template literal into its literal parts
CONCAT_TAIL = re.compile(r'\s*\+\s*(?:' + quoted(1) + '|' + OPERAND + ')')  # `'pre' + PART + 'tail'`
URL_PASSWORD = re.compile(r'''[a-z][a-z0-9+.-]*://[^/\s:@'"`]+:((?:[^@/\s'"`$]|\$(?!\{))+)@''')  # a `$` that starts no `${...}`
# a coded secret mixes letters with a digit, an inner capital or punctuation and is masked wherever it stands whole; a
# plain word (`test`, `admin`) is masked only as a whole quoted literal or a whole source value, so a title, a kind or a
# longer word (`contest`) keeps it
CODED_SECRET = re.compile(r'^(?=.*[^\W\d_])(?=.*(?:\d|[a-z][A-Z]|[^\w\s]))', re.S)
SOURCE_VALUE_KEYS = ('value', 'keys', 'expected', 'default')  # the JSON members that hold a source value as written
COOKIE_VALUE = literal_after(r'\bvalue\s*:\s*')
FOCUS_CALL = re.compile(r'(\.keyboard)?\.(?:click|dblclick|focus|fill|press|tap)\(')  # what decides where `keyboard.type` types
# a Bearer or Basic value; `'Basic plan'` is a word, the value is coded
AUTH_VALUE = re.compile(r'''['"`]\s*(?i:bearer|basic)\s+((?=[^\s'"`$]*(?:\d|[a-z][A-Z]|[._~+/=-]))[^\s'"`$]{4,})['"`]''')
CONFIG_NAMES = ('playwright.config.ts', 'playwright.config.mts', 'playwright.config.js', 'playwright.config.mjs', 'playwright.config.cjs')
SOURCE_EXT = ('.ts', '.mts', '.js', '.mjs', '.cjs', '.tsx', '.jsx')
DATA_EXT = ('.json', '.csv', '.txt', '.xlsx', '.env', '.example', '.yaml', '.yml')
SKIP_DIRS = {'node_modules', 'test-results', 'playwright-report', 'dist', 'out', '.git', 'coverage', '.auth', 'blob-report',
             'output', 'downloads', 'screenshots', 'videos'}  # the last four: what a run writes, never what drives it
URL_WAIT = re.compile(r'(?<![\w$])([A-Za-z_$][\w$.]*)\s*\.\s*waitForURL\(')
EXPECT_CALL = re.compile(r'(?<![\w$.])expect(?:\.soft|\.poll)?\s*\(')
LOCATOR_METHODS = ('locator', 'getByRole', 'getByText', 'getByTestId', 'getByLabel', 'getByPlaceholder', 'getByTitle', 'getByAltText',
                   'waitForSelector', 'frameLocator', '$$', '$')
CHAIN_METHODS = ('first', 'last', 'nth', 'filter', 'locator', 'and', 'or', 'getByRole', 'getByText', 'getByTestId', 'getByLabel',
                 'getByPlaceholder', 'getByTitle', 'getByAltText', 'frameLocator', 'contentFrame')
ACTION_METHODS = ('click', 'dblclick', 'fill', 'type', 'pressSequentially', 'press', 'check', 'uncheck', 'setChecked', 'selectOption',
                  'hover', 'focus', 'blur', 'clear', 'tap', 'dragTo', 'setInputFiles', 'dispatchEvent', 'scrollIntoViewIfNeeded',
                  'waitFor', 'isVisible', 'isHidden', 'isEnabled', 'isDisabled', 'isChecked', 'isEditable', 'count', 'innerText',
                  'textContent', 'inputValue', 'getAttribute', 'allInnerTexts', 'allTextContents', 'evaluate', 'evaluateAll',
                  'boundingBox', 'screenshot', 'highlight', 'all', 'elementHandle', 'selectText')
ACTING = {'click', 'dblclick', 'fill', 'type', 'pressSequentially', 'press', 'check', 'uncheck', 'setChecked', 'selectOption', 'hover',
          'focus', 'clear', 'tap', 'dragTo', 'setInputFiles', 'dispatchEvent', 'selectText'}
READING = {'innerText', 'textContent', 'inputValue', 'getAttribute', 'allInnerTexts', 'allTextContents', 'count', 'boundingBox', 'evaluate', 'evaluateAll', 'all'}
CHECKING = {'waitFor', 'isVisible', 'isHidden', 'isEnabled', 'isDisabled', 'isChecked', 'isEditable', 'waitForSelector'}
EXPECT_MATCHERS = re.compile(r'\.(to\w+|not\.to\w+)\(')
MATCHER_NAME = re.compile(r'^(not\.)?to(Be|Have|Contain|Equal|Match|StrictEqual|Throw|Pass)\w*$')  # Playwright / Jest matchers only - not toLowerCase(), toISOString()
# Classes: page objects (a class holding locators as fields and interactions as methods) and other helpers written as classes
CLASS_HEAD = re.compile(r'^(?P<export>export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+(?P<name>[A-Za-z_$][\w$]*)(?:\s*<[^>]*>)?(?:\s+extends\s+[^{]+?)?(?:\s+implements\s+[^{]+?)?\s*\{', re.M)
MEMBER_MODS = r'(?:(?:public|private|protected|readonly|static|override|async|declare|abstract|accessor)\s+)*'
METHOD_DECL = re.compile(r'^[ \t]*' + MEMBER_MODS + r'(?:(?P<acc>get|set)\s+)?(?P<name>[A-Za-z_$][\w$]*|constructor)\s*(?:<[^>]*>)?\s*\(', re.M)
FIELD_DECL = re.compile(r'^[ \t]*' + MEMBER_MODS + r'(?P<name>[A-Za-z_$][\w$]*)\s*[?!]?\s*(?::\s*(?P<type>[^=;{]+?))?\s*(?:=\s*(?P<init>[^;]*?))?\s*;', re.M | re.S)
THIS_ASSIGN = re.compile(r'this\.(?P<name>[A-Za-z_$][\w$]*)\s*=\s*(?P<expr>[^;]+?);')
NEW_CLASS = re.compile(r'(?:(?:const|let|var)\s+(?P<var>[A-Za-z_$][\w$]*)\s*(?::\s*[^=]+?)?=\s*)?(?:await\s+)?new\s+(?P<cls>[A-Za-z_$][\w$]*)\s*\(')
MEMBER_CALL = re.compile(r'(?<![\w$.])(?P<recv>this|[A-Za-z_$][\w$]*)\s*\.\s*(?P<meth>[A-Za-z_$][\w$]*)\s*\(')
TYPED_PARAM = re.compile(r'([A-Za-z_$][\w$]*)\s*\??\s*:\s*([A-Za-z_$][\w$]*)')
DIALOG = re.compile(r'([A-Za-z_$][\w$]*)\.(on|once)\(\s*[\'"]dialog[\'"]\s*,')
STEP_CALL = re.compile(r'\btest\.step\(\s*([\'"`])((?:(?!\1).)*)\1')
ROUTE_CALL = re.compile(r'\.route\(\s*(?P<pattern>[^,]+),')
FOR_OF_ALL = re.compile(r'for\s*(?:await\s*)?\(\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s+of\s+(?:await\s+)?([A-Za-z_$][\w$.]*)\.all\(\)')
DATA_TABLE = re.compile(r'^(?:export\s+)?const\s+(?P<name>[A-Za-z_$][\w$]*)\s*(?::\s*[^=]+?)?=\s*\[\s*\{', re.M)
FOR_OF_TABLE = re.compile(r'for\s*\(\s*(?:const|let|var)\s+(?:\{[^}]*\}|[A-Za-z_$][\w$]*)\s+of\s+(?P<table>[A-Za-z_$][\w$.]*)\s*\)\s*\{')
PAGE_LIKE = re.compile(r'(^page$|page$|window$|^tab$|frame$)', re.I)
PAGE_METHODS_NO_TARGET = ('goto', 'reload', 'goBack', 'goForward', 'waitForLoadState', 'waitForURL', 'waitForFunction', 'waitForTimeout',
                          'waitForEvent', 'waitForRequest', 'waitForResponse', 'route', 'screenshot', 'evaluate', 'keyboard.press',
                          'keyboard.type', 'mouse.click', 'mouse.move', 'bringToFront', 'close', 'setViewportSize')
BROWSER_ORIGINS = re.compile(r'\b(chromium|firefox|webkit)\.|connectOverCDP|\.newPage\(|\.pages\(\)|BrowserContext|browser\.newContext|chrome', re.I)
ELECTRON_ORIGINS = re.compile(r'_electron\.launch|ElectronApplication|\.firstWindow\(|\.windows\(\)|waitForEvent\(\s*[\'"]window[\'"]')
ENV_REF = re.compile(r'process\.env(?:\.([A-Za-z_][A-Za-z0-9_]*)|\[[\'"]([A-Za-z_][A-Za-z0-9_]*)[\'"]\])')
URL_LITERAL = re.compile(r'[\'"`](https?://[^\s\'"`]+|[a-z][a-z0-9+.-]+://[^\s\'"`]+)[\'"`]')
EXTERNAL_PROCESS = re.compile(r'\b(spawn|execSync|execFileSync|exec|execFile)\(\s*([\'"`][^\'"`]+[\'"`]|[A-Za-z_][\w.]*)')
EVIDENCE = re.compile(r'\.screenshot\(|tracing\.(start|stop)|attachments\.push|testInfo\.attach\(|test\.info\(\)\.attach\(|startScreenRecording|stopScreenRecording|recordVideo|video\s*:')
WAIT_TIMEOUT = re.compile(r'waitForTimeout\(\s*([0-9_]+)|setTimeout\(\s*[A-Za-z_$][\w$]*\s*,\s*([0-9_]+)\s*\)')  # a fixed pause: waitForTimeout(ms), new Promise((r) => setTimeout(r, ms))
IN_PAGE_QUERY = re.compile(r'document\.querySelector(All)?\(\s*([\'"`])((?:(?!\2).)+)\2')
STORE_WRITE = re.compile(r'getState\??\.?\(\)\??\.\s*(set[A-Z]\w*|logout)\??\.?\s*\(|__e2eHostWrites__|localStorage\.(setItem|removeItem)')
BROWSER_NAMES = re.compile(r'^(oidc|chrome|browser|web)', re.I)
ELECTRON_NAMES = re.compile(r'(window|renderer|assistant|electron)', re.I)
STORE_READ = re.compile(r'__stores__|localStorage\.getItem|document\.body|window\.location')
TECH_MARK = {'origin': '', 'name': '~', 'default': '?', 'suite': ''}  # how sure the host technology of a page variable is: assignment, name only, suite default; `suite` = no Electron anywhere, every page is a browser page
SIGNIFICANT = re.compile(r'(\.(' + '|'.join(LOCATOR_METHODS[:-2]) + r')\(|\.\$\$?\(|\.(' + '|'.join(sorted(ACTION_METHODS)) + r')\(|\bexpect\b|\btest\.(skip|fixme|slow|fail|step)\(|'
                         r'\bprocess\.env\b|^\s*(if|else|for|while|do|switch|case|try|catch|finally|return|throw|await use\(|break|continue)\b|'
                         r'\.goto\(|\.reload\(|waitForLoadState|waitForFunction|waitForURL|waitForEvent|waitForTimeout|keyboard\.|mouse\.|'
                         r'Promise\.race|Promise\.all|\.route\(|_electron\.launch|\.launch\(|connectOverCDP|\.close\(|\.quit\(|spawn\(|exec\w*\(|'
                         r'writeFileSync|readFileSync|rmSync|mkdirSync|existsSync|fetch\(|tracing\.|attachments\.push|screenshot\(|console\.(warn|log)|test\.info\(\)|'
                         r'\?\?|\.(find|map|filter|reduce|replace|match|split|join|trim|includes|startsWith|endsWith|padStart|toFixed|sort|reverse)\(|Number\(|parseInt|parseFloat|JSON\.|'
                         r'throw new|\bexpect\.(poll|soft)|toPass\(|\.(on|once)\(\s*[\'"]dialog|\.route\(|addStyleTag|addInitScript|'
                         r'\bawait\s+[A-Za-z_$][\w$.]*\s*\(|'
                         r'\b(?:test|it|testInfo)(?:\.info\(\))?(?:\.describe)?\.(?:skip|fixme|fail|slow|setTimeout|use|configure|attach|outputPath)\(|'
                         r'\.(?:accept|dismiss)\(|\.(?:url|title|windows|firstWindow|context|isClosed|pages|newPage)\(\)|'
                         r'\.(?:nth|first|last|and|or|contentFrame)\(|\.(?:on|once|off)\()')  # a positional refinement names the control; a handler is behaviour
COMMENT_LINE = re.compile(r'^\s*(//|/\*|\*)')
FUNC_DECL = re.compile(r'^(?P<export>export\s+)?(?:default\s+)?(?P<async>async\s+)?function\s*\*?\s*(?P<name>[A-Za-z_$][\w$]*)\s*(?:<[^>]*>)?\s*\(', re.M)
ARROW_DECL = re.compile(r'^(?P<export>export\s+)?(?:const|let|var)\s+(?P<name>[A-Za-z_$][\w$]*)\s*(?::\s*[^=]+?)?=\s*(?P<async>async\s+)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*(?::\s*[^=]+?)?=>', re.M)
CLASS_DECL = re.compile(r'^(?:export\s+)?class\s+([A-Za-z_$][\w$]*)', re.M)
IMPORT = re.compile(r'^import\s+(?:type\s+)?(?P<clause>[^;]*?)\s+from\s+[\'"](?P<mod>[^\'"]+)[\'"];?', re.M | re.S)
EXPORT_FROM = re.compile(r'^export\s+\{([^}]*)\}\s+from\s+[\'"]([^\'"]+)[\'"]', re.M)
TEST_CALL = re.compile(r'(?<![\w.])(?P<alias>[A-Za-z_$][\w$]*)(?:\.(?P<mod>only|skip|fixme|fail|slow|serial))?\s*\(\s*(?P<title>[\'"`])')
DESCRIBE_CALL = re.compile(r'(?<![\w.])(?P<alias>[A-Za-z_$][\w$]*)\.describe(?P<mod>(?:\.(?:only|skip|fixme|serial|parallel))*)\s*\(\s*(?P<title>[\'"`])')
OTHER_RUNNER = re.compile(r'''(?:^import\s+(?:([A-Za-z_$][\w$]*)\s*,?\s*)?(?:\{([^}]*)\})?\s*from|(?:const|let|var)\s+(?:([A-Za-z_$][\w$]*)|\{([^}]*)\})\s*=\s*require\()\s*['"](?:node:test|vitest|mocha|@jest/globals)['"]''', re.M)
DETAILS_ARG = re.compile(r'\s*,\s*(?:(\{)|([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)\s*(?=,))')  # a details object after a title: a literal, or a constant naming one
HOOK_CALL = re.compile(r'(?<![\w.])(?P<alias>[A-Za-z_$][\w$]*)\.(?P<kind>beforeEach|afterEach|beforeAll|afterAll)\s*\(')
CALLBACK = re.compile(r'\s*(?:[\'"`][^\'"`]*[\'"`]\s*,\s*)?(?:async\s+)?(?:function\s*)?\(\s*(?:\{([^}]*)\}(?:\s*:\s*[^=)]*?)?)?\s*(?:,\s*[A-Za-z_$][\w$]*\s*)?\)\s*(?:=>\s*)?\{')
EXTEND_CALL = re.compile(r'(?P<alias>[A-Za-z_$][\w$]*)\.extend\s*(?:<[^{(]*(?:\{[^}]*\}[^{(]*)*>)?\s*\(\s*\{')
FIXTURE_DEF = re.compile(r'^[ \t]*(?P<name>[A-Za-z_$][\w$]*)\s*:\s*(?P<arr>\[)?\s*(?:async\s+)?\(\s*\{(?P<deps>[^}]*)\}\s*(?:,\s*(?P<use>[A-Za-z_$][\w$]*))?(?:,\s*(?P<info>[A-Za-z_$][\w$]*))?\s*\)\s*=>\s*\{', re.M)
CALL_IDENT = re.compile(r'(?<![\w.$])([A-Za-z_$][\w$]*)\s*\(')
NOT_A_CONSTANT = re.compile(r'(?:\{|\[\s*\{|class\b|function\b|async\b|(?:\([^()]*\)|[A-Za-z_$][\w$]*)\s*(?::[^=]+)?=>|require\(|(?:await\s+)?import\()')
BLOCK_BODY = re.compile(r'=>\s*\{|\bfunction\b')  # an initialiser that holds statements: `base.extend({ a: async () => { … } })`, an IIFE
SELECTORS_OBJ = re.compile(r'^export\s+const\s+(?P<name>[A-Z][A-Z0-9_]*|[A-Za-z_$][\w$]*(?:Selectors|SELECTORS|Locators))\s*(?::\s*[^=]+?)?=\s*\{', re.M)
STRING_PROP = re.compile(r'^\s*(?P<key>[A-Za-z_$][\w$]*)\s*:\s*(?P<q>[\'"`])(?P<val>(?:\\.|(?!(?P=q)).)*)(?P=q)\s*,?\s*(?://.*)?$', re.M)
NESTED_PROP = re.compile(r'^\s*(?P<key>[A-Za-z_$][\w$]*)\s*:\s*\{', re.M)
CONST_STRING = re.compile(r'^(?:export\s+)?const\s+(?P<name>[A-Z][A-Z0-9_]*)\s*(?::\s*string)?\s*=\s*(?P<q>[\'"`])(?P<val>(?:\\.|(?!(?P=q)).)*)(?P=q)', re.M)
LAUNCH = re.compile(r'(_electron|chromium|firefox|webkit)\.launch\s*\(', re.M)
GOTO = re.compile(r'(?<![\w$])([A-Za-z_$][\w$.]*)\s*\.\s*goto\(')  # receiver; a page object's own `goto()` with no argument is a method call, not a navigation
KEYBOARD = re.compile(r'([A-Za-z_$][\w$]*)\.keyboard\.(press|type|insertText|down|up)\(')
OPTION_KEY = re.compile(r'(?<![\w$])(name|exact|hasText|hasNotText|has|hasNot|state|timeout|force|level|checked|pressed|selected|expanded|includeHidden)\s*:\s*')
SKIP_CALL = re.compile(r'(?<![\w.])(?:test|it)\.(skip|fixme)\s*\(\s*(?P<cond>[^,)]*)(?:,\s*(?P<q>[\'"`])(?P<reason>(?:(?!(?P=q)).)*)(?P=q))?')
SKIP_HELPER = re.compile(r'(skipLocalOrFailCi|testInfo\.skip|test\.skip)\s*\(([^;]*)\)')


def stable_id(key):
    return 100000 + zlib.crc32(key.encode('utf-8')) % 900000


def other_runner_names(code):
    """The local names a module binds from another test runner (`const test = require('node:test')`, `import { it } from
    'vitest'`): a call through one declares no Playwright test."""
    out = set()
    for m in OTHER_RUNNER.finditer(code):
        out |= {g for g in (m.group(1), m.group(3)) if g}
        for g in (m.group(2), m.group(4)):
            out |= {re.split(r'\s+as\s+|\s*:\s*', item.strip())[-1] for item in (g or '').split(',') if item.strip()}
    return out


def norm(p):
    return p.replace('\\', '/')


def match_brace(text, open_idx, open_ch='{', close_ch='}'):
    """Index just past the bracket that closes the one at open_idx; string, template and regular-expression literals are
    skipped whole (a `/\\/wiki\\//` is not a comment, a `/[(]/` holds no bracket), and so are comments. Returns len(text)
    when unbalanced."""
    depth = 0
    i = open_idx
    n = len(text)
    while i < n:
        c = text[i]
        if c == '/' and i + 1 < n and text[i + 1] not in '/*':
            end = _skip_literal(text, i)
            if end is not None:
                i = end
                continue
        if c in '\'"`':
            q = c
            i += 1
            while i < n and text[i] != q:
                if text[i] == '\\':
                    i += 1
                elif q == '`' and text[i] == '$' and i + 1 < n and text[i + 1] == '{':
                    i = match_brace(text, i + 1, '{', '}') - 1
                i += 1
        elif c == '/' and i + 1 < n and text[i + 1] == '/':
            i = text.find('\n', i)
            if i < 0:
                return n
        elif c == '/' and i + 1 < n and text[i + 1] == '*':
            j = text.find('*/', i + 2)
            i = n if j < 0 else j + 1
        elif c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def is_group(text, open_ch, close_ch):
    """Does the bracket opening `text` close at its last character? `(a) || (b)` is two groups, and a bracket left open
    (`(`, `['a', 'b',`) is none: `match_brace` returns len(text) for an unbalanced bracket too, so a sentinel after the
    text tells the two apart."""
    return text[:1] == open_ch and match_brace(text + ' ', 0, open_ch, close_ch) == len(text)


def _skip_literal(text, i):
    """Index just past the string, template or regular-expression literal starting at i, or None when none starts there.
    A `/` opens a regex only where an operand is expected (after `(`, `,`, `=`, `:`, an operator, or at the start)."""
    n = len(text)
    c = text[i]
    if c in '\'"`':
        j = i + 1
        while j < n and text[j] != c:
            if text[j] == '\\':
                j += 1
            elif c == '`' and text[j] == '$' and j + 1 < n and text[j + 1] == '{':
                j = match_brace(text, j + 1, '{', '}') - 1
            j += 1
        return j + 1
    if c == '/' and i + 1 < n and text[i + 1] not in '/*':
        k = i - 1
        while k >= 0 and text[k] in ' \t\r\n':
            k -= 1
        if k < 0 or text[k] in REGEX_PRECEDER or text[max(0, k - 5):k + 1].endswith(('return', 'typeof')):
            j, in_class = i + 1, False
            while j < n and text[j] != '\n':
                if text[j] == '\\':
                    j += 2
                    continue
                if text[j] == '[':
                    in_class = True
                elif text[j] == ']':
                    in_class = False
                elif text[j] == '/' and not in_class:
                    j += 1
                    while j < n and text[j].isalpha():
                        j += 1
                    return j
                j += 1
    return None


def top_level(text):
    """(index, char) of every character outside brackets, strings, templates and regex literals."""
    depth, i, n = 0, 0, len(text)
    while i < n:
        c = text[i]
        end = _skip_literal(text, i) if c in '\'"`/' else None
        if end is not None:
            i = end
            continue
        if c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
        elif depth == 0:
            yield i, c
        i += 1


def split_args(argtext):
    """Split a call's argument text (or an array / object body) on top-level commas."""
    out, start = [], 0
    for i, c in top_level(argtext):
        if c == ',':
            out.append(argtext[start:i].strip())
            start = i + 1
    tail = argtext[start:].strip()
    if tail:
        out.append(tail)
    return out


def split_top_op(text, ops):
    """(left, operator, right) at the first top-level occurrence of one of `ops` (`??`, `||`), else None."""
    for i, c in top_level(text):
        for op in ops:
            if text.startswith(op, i) and not text.startswith(op + '=', i):
                return text[:i].strip(), op, text[i + len(op):].strip()
    return None


def split_ternary(text):
    """(condition, value when true, value when false) of a top-level `c ? a : b`, else None; `??` and `?.` are no `?`."""
    q, nested, skip = None, 0, False
    for i, c in top_level(text):
        if skip:
            skip = False
        elif c == '?' and text[i + 1:i + 2] in ('?', '.') and not text[i + 2:i + 3].isdigit():
            skip = text[i + 1:i + 2] == '?'
        elif c == '?':
            q, nested = (i, nested) if q is None else (q, nested + 1)
        elif c == ':' and q is not None:
            if not nested:
                return text[:q].strip(), text[q + 1:i].strip(), text[i + 1:].strip()
            nested -= 1
    return None


DEFAULT_TEST_MATCH = '**/*.@(spec|test).?(c|m)[jt]s?(x)'  # a project's testMatch when neither it nor the config sets one
EXTGLOB_CLOSE = {'@': ')', '?': ')?', '+': ')+', '*': ')*'}


@functools.lru_cache(maxsize=None)
def glob_regex(glob):
    """A testMatch / testIgnore glob as Playwright applies it (platform source): `**/` put before it unless it starts
    so, then read as minimatch reads it - `**` any directories, `*` and `?` within one name, `[…]` a class (`[!…]`
    negated), `{a,b}` alternatives, the extglobs `@(…)` `?(…)` `+(…)` `*(…)`; case-insensitive, dot files included,
    a `.` segment literal (minimatch's default optimisation keeps it) -> a regex over the whole forward-slashed path."""
    g = glob if glob.startswith('**/') else '**/' + glob
    out, stack, i = [], [], 0
    while i < len(g):
        c = g[i]
        if g.startswith('**', i) and (i == 0 or g[i - 1] == '/') and g[i + 2:i + 3] in ('', '/'):
            out.append('(?:[^/]*/)*' if g[i + 2:i + 3] == '/' else '.*')
            i += 3
            continue
        if c in EXTGLOB_CLOSE and g[i + 1:i + 2] == '(':
            stack.append(c)
            out.append('(?:')
            i += 2
            continue
        if c == '[' and ']' in g[i + 2:]:
            j = g.index(']', i + 2)
            body = g[i + 1:j]
            out.append('[' + ('^' + body[1:] if body[:1] == '!' else body).replace('\\', '\\\\') + ']')
            i = j + 1
            continue
        if c == '\\' and i + 1 < len(g):
            out.append(re.escape(g[i + 1]))
            i += 2
            continue
        if c == '{':
            stack.append('{')
            out.append('(?:')
        elif stack and c == ('}' if stack[-1] == '{' else ')'):
            k = stack.pop()
            out.append(')' if k == '{' else EXTGLOB_CLOSE[k])
        elif stack and c == (',' if stack[-1] == '{' else '|'):
            out.append('|')
        else:
            out.append('[^/]*' if c == '*' else '[^/]' if c == '?' else re.escape(c))
        i += 1
    return re.compile('^' + ''.join(out) + '$', re.I)


def line_of(text, idx):
    return text.count('\n', 0, idx) + 1


CONTINUES_NEXT = re.compile(r'(?:[=(\[,+\-*/?:.]|&&|\|\||\?\?|=>)\s*$')
CONTINUES_PREV = re.compile(r'^\s*(?:\?\.|\.(?!\.\.)|\?(?!\?)|:|\+|-(?!-)|\*|/(?![/*])|&&|\|\||\?\?|=(?!=))')


def statement_spans(code):
    """For comment-stripped code: line (1-based) -> (first line, last line) of the logical statement it belongs to. A line
    continues the statement above it when it starts inside an open parenthesis, bracket, object literal or template, when
    it starts with a chaining dot or an operator, or when the line above ends with one (`=`, `(`, `,`, `=>`, `?`). Block
    braces (a function, `if` or callback body) start new statements, so a test body is not one statement; the line that
    closes a callback's block inside a call (`}, saved);`, `})).rejects.toThrow(`) continues the statement that opened
    the block, whose remaining arguments it holds. A statement's lines are the ones mapped to its first line: the
    callback's own lines, inside its range, are statements of their own."""
    lines = code.split('\n')
    state = [None] * (len(lines) + 2)  # innermost open bracket at the start of each line: '(', '[', 'o' (object), 'b' (block), 't' (template)
    stack, opened, i, n, line = [], [], 0, len(code), 1
    tails = {}  # line -> the line whose block that line's first character closes, when the block is a callback inside a call
    prev, prev_word, first = '', '', True
    while i < n:
        c = code[i]
        if c == '\n':
            line += 1
            state[line] = stack[-1] if stack else None
            i, first = i + 1, True
            continue
        end = _skip_literal(code, i) if c in '\'"`/' else None
        if end is not None:
            for _ in range(code.count('\n', i, end)):
                line += 1
                state[line] = 't'
            i, prev, prev_word, first = end, '"', '', False
            continue
        if c in '([':
            stack.append(c)
            opened.append(line)
        elif c == '{':
            arrow = prev == '>' and code[max(0, i - 3):i].rstrip().endswith('=>')
            obj = not arrow and (prev in '(,:=[?!&|<' or prev_word in ('return', 'yield', 'await', 'typeof', 'in', 'of'))
            stack.append('o' if obj else 'b')
            opened.append(line)
        elif c in ')]}' and stack:
            if c == '}' and first and stack[-1] == 'b' and len(stack) > 1 and stack[-2] in '([o':
                tails[line] = opened[-1]
            stack.pop()
            opened.pop()
        if not c.isspace():
            first = False
            if c.isalnum() or c in '_$':
                j = i
                while j < n and (code[j].isalnum() or code[j] in '_$'):
                    j += 1
                prev_word, prev, i = code[i:j], 'w', j
                continue
            prev, prev_word = c, ''
        i += 1
    spans, start, last = {}, None, None
    for k, text in enumerate(lines, 1):
        if not text.strip():
            if start is not None and state[k] in ('(', '[', 'o', 't'):
                spans[k] = start
            continue
        joins = start is not None and (state[k] in ('(', '[', 'o', 't') or CONTINUES_PREV.match(text)
                                       or (CONTINUES_NEXT.search(lines[last - 1]) and not re.match(r'\s*(case\b|default\b)', lines[last - 1])))
        if k in tails and tails[k] in spans:
            start, joins = spans[tails[k]], True  # back in the call the callback is an argument of
        if not joins:
            start = k
        spans[k] = start
        last = k
    out = {}
    for k, s0 in spans.items():
        r = out.setdefault(s0, [s0, s0])
        r[1] = max(r[1], k)
    return {k: tuple(out[s0]) for k, s0 in spans.items()}


def unquote(s):
    """A quoted value inside a selector (a CSS attribute value, a `text=` body) -> its text; None when `s` is not
    quoted. A TypeScript string literal is read by `js_string`."""
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in '\'"`':
        body = s[1:-1]
        return body.replace("\\'", "'").replace('\\"', '"').replace('\\u2019', '’').replace('\\\\', '\\')
    return None


JS_ESCAPE = re.compile(r'\\(u\{[0-9a-fA-F]+\}|u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|\r\n|[\s\S])')
JS_ESCAPED = {'n': '\n', 't': '\t', 'r': '\r', 'b': '\b', 'f': '\f', 'v': '\v', '0': '\0', '\n': '', '\r': '', '\r\n': '', '\u2028': '', '\u2029': ''}


def js_text(body):
    """The value of a JavaScript string or template text: every escape decoded (`\\n` a line break, `\\u00A0` a
    non-breaking space, `\\\\` one backslash, `\\'` a quote, any other `\\c` the character c); a backslash before a line
    break continues the line."""
    def one(m):
        e = m.group(1)
        if len(e) > 1 and e[0] in 'ux':
            cp = int(e.strip('u{}') if e[0] == 'u' else e[1:], 16)
            return chr(cp) if cp <= 0x10FFFF else m.group(0)
        return JS_ESCAPED.get(e, e)
    return JS_ESCAPE.sub(one, body)


def js_string(s):
    """A JavaScript string literal, its quotes included -> its value (`js_text`); None when `s` is not one."""
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in '\'"`':
        return js_text(s[1:-1])
    return None


REGEX_PRECEDER = set('(,=:[!&|?{};+-*%<>~^')


def strip_comments(text):
    """Remove // and /* */ comments while preserving line numbers (replaced by spaces). A regular-expression literal
    (`/\\/wiki\\//`, `/search=/`) is copied verbatim so the `//` inside it is not taken for a comment."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == '/' and i + 1 < n and text[i + 1] not in '/*':
            k = i - 1
            while k >= 0 and text[k] in ' \t':
                k -= 1
            prev = text[k] if k >= 0 else '('
            if prev in REGEX_PRECEDER or prev == '\n' or text[max(0, k - 5):k + 1].endswith(('return', 'typeof')):
                j = i + 1
                in_class = False
                while j < n and text[j] != '\n':
                    if text[j] == '\\':
                        j += 2
                        continue
                    if text[j] == '[':
                        in_class = True
                    elif text[j] == ']':
                        in_class = False
                    elif text[j] == '/' and not in_class:
                        break
                    j += 1
                while j + 1 < n and text[j + 1].isalpha():
                    j += 1  # flags
                out.append(text[i:j + 1])
                i = j + 1
                continue
        if c in '\'"`':
            q = c
            j = i + 1
            while j < n and text[j] != q:
                if text[j] == '\\':
                    j += 1
                elif q == '`' and text[j] == '$' and j + 1 < n and text[j + 1] == '{':
                    j = match_brace(text, j + 1, '{', '}') - 1
                j += 1
            out.append(text[i:j + 1])
            i = j + 1
        elif c == '/' and i + 1 < n and text[i + 1] == '/':
            j = text.find('\n', i)
            j = n if j < 0 else j
            out.append(' ' * (j - i))
            i = j
        elif c == '/' and i + 1 < n and text[i + 1] == '*':
            j = text.find('*/', i + 2)
            j = n if j < 0 else j + 2
            out.append(re.sub(r'[^\n]', ' ', text[i:j]))
            i = j
        else:
            out.append(c)
            i += 1
    return ''.join(out)


# ----------------------------------------------------------------------------------------------------------------------
# Selector grammar

PSEUDO_TEXT = {'has-text', 'text', 'text-is', 'text-matches', 'has', 'not', 'is', 'nth-match', 'visible', 'nth', 'first', 'last', 'scope', 'light', 'where', 'has-not'}


def parse_css_compound(comp):
    """One compound selector (`button.primary[aria-label="X"]:has-text("Y")`) -> parts. Escapes (`\\[`) are unescaped."""
    d = {'tag': None, 'id': None, 'classes': [], 'attrs': [], 'pseudos': []}
    i, n = 0, len(comp)
    while i < n:
        c = comp[i]
        if c == '#':
            m = re.match(r'#((?:\\.|[\w-]|\{\{\w+\}\})+)', comp[i:])
            d['id'] = re.sub(r'\\(.)', r'\1', m.group(1)) if m else None
            i += m.end() if m else 1
        elif c == '.':
            m = re.match(r'\.((?:\\.|[\w-]|\{\{\w+\}\})+)', comp[i:])
            if m:
                d['classes'].append(re.sub(r'\\(.)', r'\1', m.group(1)))
                i += m.end()
            else:
                i += 1
        elif c == '[':
            j = match_brace(comp, i, '[', ']')
            inner = comp[i + 1:j - 1]
            m = re.match(r'\s*([\w:-]+)\s*(?:([~|^$*]?=)\s*(.*?))?\s*(?:\s([is]))?\s*$', inner, re.S)
            if m:
                val = m.group(3)
                d['attrs'].append({'name': m.group(1), 'op': m.group(2) or 'present', 'value': (unquote(val) if val and unquote(val) is not None else val), 'flag': m.group(4)})
            else:
                d['attrs'].append({'name': inner, 'op': 'raw', 'value': None})
            i = j
        elif c == ':':
            m = re.match(r'::?([\w-]+)', comp[i:])
            if not m:
                i += 1
                continue
            name = m.group(1)
            i += m.end()
            arg = None
            if i < n and comp[i] == '(':
                j = match_brace(comp, i, '(', ')')
                arg = comp[i + 1:j - 1]
                i = j
            d['pseudos'].append({'name': name, 'arg': arg})
        elif c.isspace():
            i += 1
        else:
            m = re.match(r'(?:[\w-]|\{\{\w+\}\})+|\*', comp[i:])
            if m:
                if d['tag'] is None and not d['id'] and not d['classes'] and not d['attrs']:
                    d['tag'] = m.group(0).upper() if m.group(0) != '*' else '*'
                i += m.end()
            else:
                i += 1
    return d


def split_top(sel, seps):
    """Split a selector on top-level separator characters (outside brackets, parens and quotes)."""
    out, depth, cur, i, n = [], 0, [], 0, len(sel)
    while i < n:
        c = sel[i]
        if c in '\'"':
            j = i + 1
            while j < n and sel[j] != c:
                if sel[j] == '\\':
                    j += 1
                j += 1
            cur.append(sel[i:j + 1])
            i = j + 1
            continue
        if c in '([':
            depth += 1
        elif c in ')]':
            depth -= 1
        if depth == 0 and c in seps:
            out.append((''.join(cur), c))
            cur = []
        else:
            cur.append(c)
        i += 1
    out.append((''.join(cur), None))
    return out


def parse_selector(raw):
    """A Playwright selector string -> {kind, alternatives: [ {chain: [compound...]} ], text, ...}. Understands the
    engine prefixes (`css=`, `xpath=`, `text=`, `role=`, `id=`, `data-testid=`, `internal:`), `>>` chaining, comma lists."""
    s = (raw or '').strip()
    engines = []
    for hop in [h.strip() for h in s.split('>>')]:
        m = re.match(r'^(css|xpath|text|role|id|data-testid|data-test-id|data-test|internal:\w+|nth|visible)\s*=\s*(.*)$', hop, re.S)
        if m:
            eng, body = m.group(1), m.group(2)
        elif hop.startswith('//') or hop.startswith('..') or hop.startswith('xpath'):
            eng, body = 'xpath', hop
        elif re.match(r'^["\'].*["\']$', hop) or (hop.startswith('/') and hop.endswith('/')):
            eng, body = 'text', hop
        else:
            eng, body = 'css', hop
        hop_d = {'engine': eng, 'body': body}
        if eng == 'css':
            alts = []
            for alt, _ in split_top(body, ','):
                chain = []
                for comp, comb in split_top(alt.strip(), ' >+~'):
                    if comp.strip():
                        chain.append(parse_css_compound(comp.strip()))
                    if comb and comb != ' ' and chain:
                        chain[-1]['combinatorAfter'] = comb
                alts.append(chain)
            hop_d['alternatives'] = alts
        elif eng == 'text':
            q = unquote(body)
            hop_d['text'] = q if q is not None else body
            hop_d['exact'] = body.startswith('"') or body.startswith("'")
        engines.append(hop_d)
    return {'raw': s, 'hops': engines, 'kind': 'css' if all(h['engine'] == 'css' for h in engines) else '+'.join(h['engine'] for h in engines)}


def resolve_locator_call(method, args_text, consts):
    """A locator call's method + argument text -> normalized locator dict. `consts` resolves `SELECTORS.x` references."""
    args = split_args(args_text)
    first = args[0] if args else ''
    opts = parse_options(args[1], consts) if len(args) > 1 else {}
    raw = method + '(' + re.sub(r'\s+', ' ', args_text.strip()) + ')'

    def text_value(v, expr_text):
        """A string argument (or a role's name) -> (value, regex, parameters): a literal, a regex, a template with
        {{placeholders}}, a resolved constant, or a run-time value as one {{placeholder}}."""
        if isinstance(v, dict) and 'value' in v and set(v) >= {'expression', 'value'} and not v.get('parameters'):
            v = v['value']  # a constant: SELECTORS.x, ROW_RE
        if isinstance(v, str):
            return v, None, None
        if isinstance(v, dict) and 'regex' in v:
            return None, v['regex'], None
        if isinstance(v, dict) and 'template' in v:
            return v['value'], None, v['parameters']
        if isinstance(v, dict) and 'expression' in v:
            e = v['expression']
            return '{{' + re.sub(r'\W+', '_', e).strip('_') + '}}', None, [e]
        return None, None, None
    if method in ('getByRole',):
        role, _, rparams = text_value(parse_value(first, consts), first)
        name, regex, params = text_value(opts.get('name'), None) if 'name' in opts else (None, None, None)
        d = {'kind': 'role', 'raw': raw, 'role': role, 'options': opts, 'value': name, 'exact': opts.get('exact')}
        if regex:
            d['regex'] = regex  # getByRole('button', { name: /save|submit/i })
        if params or rparams:
            d['parameters'] = (rparams or []) + (params or [])  # getByRole('link', { name: category }) - the name is a run-time value
        return d
    if method in ('getByText', 'getByLabel', 'getByPlaceholder', 'getByTitle', 'getByAltText', 'getByTestId'):
        kind = {'getByText': 'text', 'getByLabel': 'label', 'getByPlaceholder': 'placeholder', 'getByTitle': 'title', 'getByAltText': 'alt', 'getByTestId': 'testid'}[method]
        val, regex, params = text_value(parse_value(first, consts), first)
        return {'kind': kind, 'raw': raw, 'value': val, 'regex': regex,
                'expression': None if (val is not None or regex) else first, 'options': opts, 'exact': opts.get('exact'),
                **({'parameters': params} if isinstance(params, list) else {})}
    # locator / waitForSelector / $ / $$ / frameLocator: a selector string, template or constant reference
    sel, expr = resolve_string(first, consts)
    d = {'kind': 'selector', 'raw': raw, 'selector': sel, 'options': opts}
    if isinstance(expr, list):
        d['parameters'] = expr  # run-time parts of a template selector, as {{name}} placeholders in `selector`
    elif expr:
        d['expression'] = expr
    if method == 'frameLocator':
        d['frame'] = True
    if sel is not None:
        d['parsed'] = parse_selector(sel)
        d['kind'] = d['parsed']['kind']
    return d


LOCATOR_CALL_RX = re.compile(r'(?<![\w$])([A-Za-z_$][\w$.]*?)\s*\.\s*(' + '|'.join(re.escape(m) for m in LOCATOR_METHODS) + r')\(')
LOCATOR_BINDING = re.compile(r'(?:(?:const|let|var)\s+([A-Za-z_$][\w$]*)|this\.([A-Za-z_$][\w$]*))\s*(?::\s*[^=]+?)?=\s*(?:await\s+)?$')


@functools.lru_cache(maxsize=None)
def locator_variables(code):
    """The variables a module binds to a locator: `const passwordField = page.locator('#p')`."""
    return frozenset(b.group(1) for m in LOCATOR_CALL_RX.finditer(code)
                     if (b := LOCATOR_BINDING.search(code, max(0, m.start() - 80), m.start())) and b.group(1))


def read_chain(text, i, consts, spans=None):
    """From index i (just past a locator call's closing parenthesis) read the chained refinements (`.first()`, `.filter({…})`,
    `.locator(…)`) and the action that ends the chain. Returns (chain, action, index past the chain); `spans` collects the
    (open, close) of every chained call's argument list, so a locator written inside `filter({ has: … })` is known to be a descendant."""
    chain, action = [], None
    while True:
        cm = re.match(r'\s*\.\s*([A-Za-z_$][\w$]*)\s*\(', text[i:])
        if not cm:
            break
        meth = cm.group(1)
        c_open = i + cm.end() - 1
        c_close = match_brace(text, c_open, '(', ')')
        c_args = text[c_open + 1:c_close - 1]
        if spans is not None:
            # what a locator written inside this argument list is: a descendant (`filter({ has })`), an operand of `and` /
            # `or` (part of the outer locator's identity), or an argument of the action (`dragTo(target)` - a control)
            spans.append((c_open, c_close, 'combine' if meth in ('and', 'or') else 'argument:' + meth if meth in ACTION_METHODS else 'has'))
        if meth in CHAIN_METHODS and meth not in ACTION_METHODS:
            if meth in LOCATOR_METHODS:
                sub = resolve_locator_call(meth, c_args, consts)
                chain.append({'method': meth, 'locator': sub})
            else:
                chain.append(chain_step(meth, c_args, consts))
            i = c_close
            continue
        if meth in ACTION_METHODS:
            action = {'method': meth, 'rawArgs': c_args}
            i = c_close
            tail = re.match(r'\s*\.\s*(then|catch)\s*\(', text[i:])
            if tail:
                action['tolerated'] = tail.group(1) == 'catch' or '.catch(' in text[i:i + 200]
        break
    return chain, action, i


def chain_step(meth, args_text, consts):
    """A non-locator step of a locator chain -> {method, args (full text), …parsed}: `filter` / `and` / `or` keep their
    options or locator (a regex with its flags, a `has` locator, a text past any length), `nth` its index."""
    step = {'method': meth, 'args': re.sub(r'\s+', ' ', args_text.strip())}
    if meth == 'filter':
        step['options'] = parse_options(args_text, consts)
    elif meth in ('and', 'or'):
        loc = parse_locator_expr(args_text, consts)
        if loc:
            step['locator'] = loc[0]
            step['locatorChain'] = loc[1]
    elif meth == 'nth':
        step['index'] = parse_value(args_text, consts)
    return step


MODIFIER_CALL = re.compile(r'(?<![\w$.])(test|it|testInfo|test\.info\(\))(\.describe)?\.(skip|fixme|fail|slow|setTimeout|use|configure)\s*\(')


def test_modifiers(body, first_line, consts):
    """Run-time test modifiers in a body (or at describe / file level): `test.skip(cond, reason)`, `test.fixme()`,
    `test.fail()`, `test.slow()`, `test.setTimeout(ms)`, `testInfo.skip(true, reason)`, `test.use({...})`,
    `test.describe.configure({ mode, retries, timeout })` -> [{call, args (full text), value, reason, line}]. A
    `test.skip('title', fn)` or `test.skip('title', details, fn)` declaration is a test, not a modifier, and is left to the
    test parser."""
    out = []
    for m in MODIFIER_CALL.finditer(body):
        a_open = m.end() - 1
        a_close = match_brace(body, a_open, '(', ')')
        args = split_args(body[a_open + 1:a_close - 1])
        if 2 <= len(args) <= 3 and unquote(args[0]) is not None and re.match(r'(?:async\s*)?(?:\(|function\b|[A-Za-z_$][\w$]*\s*=>)', args[-1]):
            continue  # test.skip('title', async () => …): a declared test with a modifier
        call = m.group(1) + (m.group(2) or '') + '.' + m.group(3)
        mo = {'call': call, 'args': [re.sub(r'\s+', ' ', a) for a in args], 'line': first_line + body.count('\n', 0, m.start()), 'index': m.start()}
        if args and m.group(3) in ('setTimeout', 'use', 'configure'):
            mo['value'] = parse_value(args[0], consts)
        if len(args) >= 2 and js_string(args[-1]) is not None:
            mo['reason'] = js_string(args[-1])
        out.append(mo)
    return out


def navigation_calls(body, first_line, consts):
    """`x.goto(url, options)` and `x.waitForURL(url | regex | predicate, options)` with their full arguments ->
    [{kind, pageVar, url (the first argument as written), options, line, index}]; a page object's own `goto()` takes
    no argument and is a method call, not a navigation."""
    out = []
    for kind, rx in (('goto', GOTO), ('waitForURL', URL_WAIT)):
        for m in rx.finditer(body):
            a_open = m.end() - 1
            a_close = match_brace(body, a_open, '(', ')')
            args = split_args(body[a_open + 1:a_close - 1])
            if not args:
                continue
            out.append({'kind': kind, 'pageVar': m.group(1), 'url': re.sub(r'\s+', ' ', args[0]),
                        **({'options': parse_options(args[1], consts)} if len(args) > 1 else {}),
                        'line': first_line + body.count('\n', 0, m.start()), 'index': m.start()})
    return sorted(out, key=lambda n: n['index'])


def parse_locator_expr(expr, consts):
    """A locator expression as text (`page.getByTestId('username')`, `this.page.locator('#x').first()`) -> (locator dict,
    chain, page variable) or None when the text holds no locator call."""
    m = LOCATOR_CALL_RX.search(expr)
    if not m:
        return None
    a_open = m.end() - 1
    a_close = match_brace(expr, a_open, '(', ')')
    loc = resolve_locator_call(m.group(2), expr[a_open + 1:a_close - 1], consts)
    chain, _, _ = read_chain(expr, a_close, consts)
    return loc, chain, m.group(1), m.group(2)


def resolve_string(expr, consts):
    """A string literal, a template with `${CONST.ref}` parts, or a constant reference -> (string or None, unresolved expression)."""
    e = expr.strip()
    q = js_string(e)
    if q is not None and not e.startswith('`'):
        return q, None
    if e.startswith('`') and e.endswith('`'):
        params = []

        def sub(ref):
            ref = ref.strip()
            v = consts.get(ref)
            if isinstance(v, str):
                return v
            params.append(ref)
            return '{{' + re.sub(r'\W+', '_', ref).strip('_') + '}}'  # a run-time part -> selector variable placeholder
        pieces = re.split(r'\$\{([^}]*)\}', e[1:-1])  # the template's text and its `${}` parts, alternating
        out = ''.join(sub(p) if k % 2 else js_text(p) for k, p in enumerate(pieces))
        return out, (params or None)
    v = consts.get(e)
    if isinstance(v, str):
        return v, None
    return None, e


NUMBER = re.compile(r'-?(?:0[xX][0-9a-fA-F_]+|(?:\d[\d_]*)?\.?\d[\d_]*(?:[eE][+-]?\d+)?)')
REGEX_LITERAL = re.compile(r'/((?:\\.|\[(?:\\.|[^\]\\])*\]|[^/\\\n\[])+)/([a-z]*)')
TS_WRAPPER = re.compile(r'\s+(?:as|satisfies)\s+[A-Za-z_$][\w$.<>\[\]|&\s\'"]*$')
ENV_EXPR = re.compile(r'process\.env(?:\.([A-Za-z_]\w*)|\[\s*[\'"]([A-Za-z_]\w*)[\'"]\s*\])$')


def number(t):
    t = t.replace('_', '')
    if re.fullmatch(r'-?0[xX][0-9a-fA-F]+', t):
        return int(t, 16)
    v = float(t)
    return int(v) if v.is_integer() and not re.search(r'[.eE]', t) else v


def arith(t, consts):
    """Value of an arithmetic expression over number literals and numeric constants (`5 * 60_000`, `2 * STEP`), or None."""
    if not re.fullmatch(r'[\w$.\s*+\-/%()]+', t) or not re.search(r'[*+\-/%]', t.strip().lstrip('-')):
        return None
    expr = re.sub(r'(?<![\w$.])[A-Za-z_$][\w$.]*', lambda m: repr(consts[m.group(0)]) if isinstance(consts.get(m.group(0)), (int, float)) and not isinstance(consts.get(m.group(0)), bool) else '\0', t)
    if '\0' in expr:
        return None
    expr = re.sub(r'(?<![\w.])(\d[\d_]*(?:\.\d+)?)', lambda m: m.group(1).replace('_', ''), expr)
    import ast
    import operator
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Mod: operator.mod}

    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = ev(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp) and type(n.op) in ops:
            return ops[type(n.op)](ev(n.left), ev(n.right))
        raise ValueError('not arithmetic')
    try:
        v = ev(ast.parse(expr, mode='eval').body)
    except (SyntaxError, ValueError, ArithmeticError):
        return None
    return int(v) if isinstance(v, float) and v.is_integer() else v


def parse_value(text, consts=None):
    """A JavaScript value expression as text -> a value that keeps everything the source wrote:
    strings (unquoted), numbers (negative, `5_000`, arithmetic over constants evaluated), booleans, null, regex literals
    `{'regex': {pattern, flags}}`, templates `{'template': raw, 'value': with {{placeholders}}, 'parameters'}` (or the
    resolved string), arrays and objects at any depth (`...spread` kept as a key), and every other expression as
    `{'expression': raw}` - with `env` for a `process.env` read, `default` for its `??` / `||` fallback and `value`
    for a resolved constant. Nothing is dropped: an expression the parser does not understand keeps its full text."""
    consts = consts or {}
    t = (text or '').strip()
    while True:  # TypeScript wrappers and grouping add nothing to the value
        u = TS_WRAPPER.sub('', t).strip()
        if u.endswith('!') and not u.endswith('!='):
            u = u[:-1].strip()
        if is_group(u, '(', ')') and not re.match(r'\(\s*[^)]*\)\s*=>', u):
            u = u[1:-1].strip()
        if u == t:
            break
        t = u
    if not t:
        return None
    if t[0] in '\'"' and _skip_literal(t, 0) == len(t):
        return js_string(t)
    if t[0] == '`' and _skip_literal(t, 0) == len(t):
        s, params = resolve_string(t, consts)
        return {'template': t, 'value': s, 'parameters': params} if params else s
    m = REGEX_LITERAL.fullmatch(t)
    if m:
        return {'regex': {'pattern': m.group(1), 'flags': m.group(2)}}
    if t in ('true', 'false'):
        return t == 'true'
    if t in ('null', 'undefined'):
        return None
    if NUMBER.fullmatch(t):
        return number(t)
    if is_group(t, '[', ']'):
        return [{'spread': parse_value(item[3:], consts)} if item.startswith('...') else parse_value(item, consts) for item in split_args(t[1:-1])]
    if is_group(t, '{', '}'):
        out = {}
        for item in split_args(t[1:-1]):
            if item.startswith('...'):
                out['...' + item[3:].strip()] = parse_value(item[3:], consts)
                continue
            km = re.match(r'\s*(?:([A-Za-z_$][\w$]*)|([\'"])((?:\\.|(?!\2).)*)\2|(\d+)|\[([^\]]+)\])\s*:', item, re.S)
            if km:
                key = km.group(1) or km.group(3) or km.group(4) or f"[{km.group(5)}]"
                out[key] = parse_value(item[km.end():], consts)
            elif re.fullmatch(r'[A-Za-z_$][\w$]*', item.strip()):
                out[item.strip()] = parse_value(item.strip(), consts)  # shorthand `{ page }`
            else:
                out[item.strip()[:60]] = {'expression': re.sub(r'\s+', ' ', item.strip())}  # a method or getter
        return out
    raw = re.sub(r'\s+', ' ', t)
    fb = split_top_op(t, ('??', '||'))
    if fb:
        left = parse_value(fb[0], consts)
        out = {'expression': raw, 'default': parse_value(fb[2], consts)}
        if isinstance(left, dict) and left.get('env'):
            out['env'] = left['env']
        return out
    em = ENV_EXPR.fullmatch(t)
    if em:
        return {'expression': raw, 'env': em.group(1) or em.group(2)}
    a = arith(t, consts)
    if a is not None:
        return {'expression': raw, 'value': a}
    if re.fullmatch(r'[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*', t) and t in consts:
        return {'expression': raw, 'value': consts[t]}
    return {'expression': raw}


def parse_options(text, consts=None):
    """An options argument (`{ name: 'X', exact: true, timeout: 5_000, position: { x: 1 } }`) -> dict (parse_value); {} when
    the argument is not an object literal. A value that is itself a locator (`has: page.locator('th', { hasText })`) is
    parsed into `{'locator': …, 'chain': …, 'expression': raw}`."""
    if not (text or '').strip().startswith('{'):
        return {}
    v = parse_value(text, consts)
    if not isinstance(v, dict):
        return {}
    for k, val in list(v.items()):
        if isinstance(val, dict) and set(val) == {'expression'} and LOCATOR_CALL_RX.search(val['expression']):
            loc = parse_locator_expr(val['expression'], consts or {})
            if loc:
                v[k] = {'locator': loc[0], 'chain': loc[1], 'expression': val['expression']}
    return v


def config_projects(item, consts=None):
    """The projects one entry of the config's `projects` array holds -> [(project object, spread)]. An object is one
    project (spread None); a spread holds the objects written in its array (`...[{ … }]`) or in the branches of its
    condition (`...(useX ? [{ name: 'a', … }] : [])`), each kept with the spread's expression, whose condition decides
    whether the project exists; a part of a spread the config does not write (`...extraProjects`) is (None, spread)."""
    if not isinstance(item, dict):
        return []
    if set(item) != {'spread'}:
        return [(item, None)]
    spread, v = fmt_value(item), item['spread']
    t = split_ternary(v['expression']) if isinstance(v, dict) and set(v) == {'expression'} else None
    branches = [parse_value(b, consts) for b in t[1:]] if t else [v]
    found = [(p, spread) for b in branches if isinstance(b, list) for i in b for p, _ in config_projects(i, consts)]
    return found + ([(None, spread)] if any(not isinstance(b, list) for b in branches) else [])


# ----------------------------------------------------------------------------------------------------------------------
class Module:
    def __init__(self, suite, abs_path, rel_path):
        self.suite = suite
        self.abs = abs_path
        self.path = rel_path
        with open(abs_path, encoding='utf-8-sig', errors='replace') as fh:
            self.text = fh.read()
        self.code = strip_comments(self.text)
        self.lines = self.text.split('\n')
        self.imports = {}       # local name -> (module rel path or bare specifier, exported name)
        self.test_aliases = set()  # local names bound to a Playwright `test` object
        self.functions = []     # {name, id, line, end, exported, async, body, kind: function|arrow|method, class?}
        self.fixtures = []      # {name, id, line, end, deps, body, scope, auto, timeout, extendsAlias}
        self.tests = []         # {title, fullTitle, describe, id, line, end, deps, body, modifier}
        self.hooks = []         # {kind: beforeEach|afterEach|beforeAll|afterAll, describe, id, line, end, deps, span: (start, end) of the describe block it applies to}
        self.describes = []
        self.consts = {}        # dotted constant reference -> string (from exported selector objects and const strings)
        self.const_objects = {}  # object name -> {dotted key: value}
        self.const_docs = {}    # object name / dotted key -> the doc comment above it (the author's description of the control)
        self.constants = {}     # every module-level value constant: name -> {value, line, doc, env (the variables its text reads)}
        self.classes = []       # {name, id, line, endLine, exported, start, end, fields: {name: {expr, line, type}}, methods: [names], pageParams: [names], doc}
        self.class_fields = {}  # class name -> {field name -> {expr, line, type}} (constructor `this.x = …` and field initialisers)
        self.data_tables = {}   # module-level `const NAME = [ {…}, {…} ]` -> {rows, keys, line}
        self.kind = None
        self._parse_imports()
        self._parse_consts()
        self._parse_classes()
        self._parse_functions()
        self._parse_fixtures()
        self._parse_tests()
        self._parse_data_tables()
        for o in self.tests + self.hooks + self.fixtures + self.functions:
            o['bodyLine'] = line_of(self.code, o['start'])  # the file line `body` offsets count from: a signature can span lines
        self.page_tech = {}     # page-variable name -> 'browser' | 'electron'
        self._classify_pages()

    # ----- parsing -----
    def _parse_imports(self):
        for m in IMPORT.finditer(self.code):
            clause, mod = m.group('clause').strip(), m.group('mod')
            target = self.suite.resolve_module(self.path, mod)
            names = []
            default = re.match(r'^\*\s+as\s+([A-Za-z_$][\w$]*)$', clause)
            if default:
                names.append((default.group(1), '*'))
            else:
                parts = clause
                bm = re.search(r'\{([^}]*)\}', parts)
                if bm:
                    for item in bm.group(1).split(','):
                        item = item.strip()
                        if not item:
                            continue
                        item = re.sub(r'^type\s+', '', item)
                        am = re.match(r'([A-Za-z_$][\w$]*)\s+as\s+([A-Za-z_$][\w$]*)', item)
                        if am:
                            names.append((am.group(2), am.group(1)))
                        else:
                            names.append((item, item))
                    parts = parts[:bm.start()] + parts[bm.end():]
                dm = re.match(r'^\s*([A-Za-z_$][\w$]*)\s*,?', parts)
                if dm:
                    names.append((dm.group(1), 'default'))
            for local, exported in names:
                self.imports[local] = (target, exported)
                if exported in ('test', 'base') or local in ('test', 'base') or (exported.endswith('Test') and mod.find('fixture') >= 0) or (exported == 'test'):
                    self.test_aliases.add(local)
        for m in EXPORT_FROM.finditer(self.code):
            for item in m.group(1).split(','):
                item = item.strip()
                if item:
                    am = re.match(r'([A-Za-z_$][\w$]*)\s+as\s+([A-Za-z_$][\w$]*)', item)
                    local = am.group(2) if am else item
                    self.imports.setdefault(local, (self.suite.resolve_module(self.path, m.group(2)), am.group(1) if am else item))
        if '@playwright/test' in self.text and re.search(r'\{[^}]*\btest\b[^}]*\}\s*from\s*[\'"]@playwright/test', self.code):
            self.test_aliases.add('test')
        for m in re.finditer(r'^export\s+const\s+(test|[A-Za-z_$]\w*Test)\s*=\s*([A-Za-z_$][\w$]*)\.extend', self.code, re.M):
            self.test_aliases.add(m.group(1))

    def _parse_consts(self):
        for m in SELECTORS_OBJ.finditer(self.code):
            name = m.group('name')
            start = m.end() - 1
            end = match_brace(self.code, start, '{', '}')
            docs = {}
            obj = self._parse_object(self.text[start + 1:end - 1], start + 1, docs=docs)
            self.const_objects[name] = obj
            self.const_docs[name] = self._doc_comment(m.start())
            for k, d in docs.items():
                self.const_docs[f"{name}.{k}"] = d
            for k, v in obj.items():
                self.consts[f"{name}.{k}"] = v
        for m in CONST_STRING.finditer(self.code):
            val = js_text(m.group('val'))
            if m.group('q') == '`':  # a template constant built from earlier constants: `${STATUS_ICON}.connected`
                val = re.sub(r'\$\{([^}]*)\}', lambda r: self.consts.get(r.group(1).strip(), r.group(0)) if isinstance(self.consts.get(r.group(1).strip()), str) else r.group(0), val)
            self.consts[m.group('name')] = val
        # every module-level constant whose initialiser is a value, by denylist: code (a function or class, a block of
        # statements), an object literal or a table of records (SELECTOR CONSTANTS and DATA TABLES render those), an import.
        # A value parse_value does not understand keeps its text (`<EVALUATION_MODE ? 180_000 : 30_000>`)
        for m in re.finditer(r'^(?:export\s+)?const\s+([A-Za-z_$][\w$]*)\s*(?::[^=\n]+)?=(?![=>])\s*', self.code, re.M):
            init = self._initialiser(m.end())
            if not init or NOT_A_CONSTANT.match(init) or BLOCK_BODY.search(init):
                continue
            v = parse_value(init, self.consts)
            if v is None:
                v = {'expression': re.sub(r'\s+', ' ', init)}  # `null`, `undefined`: as written
            self.constants[m.group(1)] = {'value': v, 'line': line_of(self.code, m.start()), 'doc': self._doc_comment(m.start()),
                                          'env': sorted({a or b for a, b in ENV_REF.findall(init)})}
        # regex, number and boolean constants (`const ROW_RE = /…/i`, `const AUTH_TIMEOUT = 30_000`, `const SLOW = 2 * 60_000`):
        # an option given through one (`timeout: AUTH_TIMEOUT`) renders with its value
        for m in re.finditer(r'^(?:export\s+)?const\s+([A-Z][A-Z0-9_]*)\s*(?::\s*[\w$<>\[\]|. ]+)?=\s*', self.code, re.M):
            v = parse_value(self._initialiser(m.end()), self.consts)
            if isinstance(v, dict) and set(v) == {'expression', 'value'}:
                v = v['value']
            if isinstance(v, (int, float, bool)) or (isinstance(v, dict) and set(v) == {'regex'}):
                self.consts[m.group(1)] = v

    def _parse_object(self, body, offset, prefix='', docs=None):
        out = {}
        docs = {} if docs is None else docs
        pending = []  # the comment lines above the next key
        i = 0
        while i < len(body):
            nm = NESTED_PROP.match(body, i)
            sm = STRING_PROP.match(body, i)
            if nm and (not sm or nm.start() <= sm.start()):
                if pending:
                    docs[prefix + nm.group('key')] = ' '.join(pending)
                pending = []
                start = nm.end() - 1
                end = match_brace(body, start, '{', '}')
                out.update(self._parse_object(body[start + 1:end - 1], offset + start + 1, prefix + nm.group('key') + '.', docs))
                i = end
                continue
            if sm:
                out[prefix + sm.group('key')] = js_text(sm.group('val'))
                if pending:
                    docs[prefix + sm.group('key')] = ' '.join(pending)
                pending = []
                i = sm.end()
                continue
            nl = body.find('\n', i)
            line = body[i:len(body) if nl < 0 else nl]
            if COMMENT_LINE.match(line):
                t = re.sub(r'^\s*(/\*\*?|\*/|\*|//)\s?', '', line).replace('*/', '').strip()
                if t and not re.fullmatch(r'[=\-*/\s\u2500]*', t):
                    pending.append(t)
            elif line.strip():
                pending = []
            i = len(body) if nl < 0 else nl + 1
        return out

    def _body_span(self, from_idx):
        """From an index at or before the `{` opening a function body: (start_of_brace, end_index). A return-type
        annotation may carry braces of its own (`: Promise<{ chrome: X; context: Y }>`, `: { a: number }`): braces inside
        angle brackets are skipped, and a top-level brace block followed by another `{` was the type, not the body."""
        i, n, angle = from_idx, len(self.code), 0
        while i < n:
            c = self.code[i]
            if c == '<':
                angle += 1
            elif c == '>' and angle and self.code[i - 1] != '=':
                angle -= 1
            elif c == '{' and angle == 0:
                end = match_brace(self.code, i, '{', '}')
                j = end
                while j < n and self.code[j].isspace():
                    j += 1
                if j < n and self.code[j] == '{':
                    i = j
                    continue
                return i, end
            elif c == ';' and angle == 0:
                break  # a declaration without a body (overload signature)
            i += 1
        return from_idx, from_idx

    def _initialiser(self, start):
        """The initialiser that starts at `start`, whole: up to the last line of its statement (`statement_spans`) or
        the first `;` outside brackets and literals before it. A value written over several lines (`process.env.X || (`
        with a ternary on the lines below) is one value, never its first line."""
        ln = line_of(self.code, start)
        last = self.statement_spans().get(ln, (ln, ln))[1]
        end = start
        for _ in range(last - ln + 1):
            nl = self.code.find('\n', end)
            end = len(self.code) if nl < 0 else nl + 1
        text = self.code[start:end]
        stop = next((i for i, c in top_level(text) if c == ';'), len(text))
        return text[:stop].strip()

    def _parse_classes(self):
        """Classes -> their methods as functions named `Class.method` (the constructor included) and their locator-bearing
        fields. A page object keeps its locators in fields (`readonly loginButton = page.getByTestId('login-button')`, or
        `this.loginButton = …` in the constructor) and its interactions in methods; both are read so a method's
        `this.loginButton.click()` resolves to the field's locator and a test's `loginPage.signIn(…)` to the method."""
        for m in CLASS_HEAD.finditer(self.code):
            name = m.group('name')
            b_start = m.end() - 1
            b_end = match_brace(self.code, b_start, '{', '}')
            body = self.code[b_start + 1:b_end - 1]
            base = b_start + 1
            cls = {'name': name, 'id': stable_id(f"{self.path}::{name}"), 'line': line_of(self.code, m.start()), 'endLine': line_of(self.code, b_end),
                   'exported': bool(m.group('export')), 'start': b_start, 'end': b_end, 'fields': {}, 'methods': [], 'pageParams': [], 'doc': self._doc_comment(m.start())}
            i = 0
            while i < len(body):
                mm = METHOD_DECL.match(body, i)
                if mm and not re.match(r'\s*(?:if|for|while|switch|return|await|new)\b', body[i:i + 12]):
                    p_open = base + mm.end() - 1
                    p_close = match_brace(self.code, p_open, '(', ')')
                    mb_start, mb_end = self._body_span(p_close)
                    if mb_end > mb_start:
                        mname = mm.group('name')
                        params = [p.strip() for p in split_args(self.code[p_open + 1:p_close - 1]) if p.strip()]
                        fn = {'name': f"{name}.{mname}", 'short': mname, 'class': name, 'id': stable_id(f"{self.path}::{name}.{mname}"),
                              'line': line_of(self.code, base + mm.start()), 'endLine': line_of(self.code, mb_end), 'exported': cls['exported'],
                              'async': 'async' in mm.group(0), 'kind': 'method', 'start': mb_start, 'end': mb_end, 'doc': self._doc_comment(base + mm.start()),
                              'params': params}
                        self.functions.append(fn)
                        cls['methods'].append(mname)
                        if mname == 'constructor':
                            for p in params:
                                pname = re.sub(r'^(?:(?:public|private|protected|readonly)\s+)*', '', p).split(':')[0].split('=')[0].strip()
                                if PAGE_LIKE.search(pname):
                                    cls['pageParams'].append(pname)
                            for am in THIS_ASSIGN.finditer(self.code[mb_start:mb_end]):
                                prev = cls['fields'].get(am.group('name'))
                                if prev is None or not prev.get('expr'):  # `readonly x: Locator;` declared above, assigned here
                                    cls['fields'][am.group('name')] = {'expr': am.group('expr').strip(), 'line': line_of(self.code, mb_start + am.start()), 'type': (prev or {}).get('type'),
                                                                       'doc': (prev or {}).get('doc') or self._doc_comment(mb_start + am.start())}
                        i = mb_end - base
                        continue
                fm = FIELD_DECL.match(body, i)
                if fm and fm.group('name') not in ('return', 'if', 'for', 'while', 'await', 'const', 'let', 'var'):
                    init = (fm.group('init') or '').strip()
                    cls['fields'].setdefault(fm.group('name'), {'expr': init or None, 'line': line_of(self.code, base + fm.start()), 'type': (fm.group('type') or '').strip() or None,
                                                               'doc': self._doc_comment(base + fm.start() + len(fm.group(0)) - len(fm.group(0).lstrip()))})
                    i = fm.end()
                    continue
                nl = body.find('\n', i)
                i = len(body) if nl < 0 else nl + 1
            self.classes.append(cls)
            self.class_fields[name] = cls['fields']

    def _parse_data_tables(self):
        """Module-level arrays of object literals (`const ACCOUNTS = [{ user: …, message: … }, …]`) - the data tables
        parametrised tests loop over."""
        for m in DATA_TABLE.finditer(self.code):
            start = self.code.rfind('[', m.start(), m.end())
            end = match_brace(self.code, start, '[', ']')
            items = split_args(self.code[start + 1:end - 1])
            rows = [it for it in items if it.strip().startswith('{')]
            values = [mask_record(parse_value(r, self.consts)) for r in rows]  # the rows as written, credential-named keys masked
            keys = list(values[0].keys()) if values and isinstance(values[0], dict) else []
            self.data_tables[m.group('name')] = {'rows': len(rows), 'keys': keys, 'values': values, 'line': line_of(self.code, m.start()), 'endLine': line_of(self.code, end)}

    def _parse_functions(self):
        for rx, kind in ((FUNC_DECL, 'function'), (ARROW_DECL, 'arrow')):
            for m in rx.finditer(self.code):
                if kind == 'arrow' and '.extend' in self.code[m.start():m.end() + 40]:
                    continue
                if any(c['start'] < m.start() < c['end'] for c in self.classes):
                    continue  # a method already read by _parse_classes
                # the body brace: after the parameter list (function) or after `=>` (arrow)
                if kind == 'function':
                    p_open = self.code.find('(', m.end() - 1)
                    p_close = match_brace(self.code, p_open, '(', ')')
                    b_start, b_end = self._body_span(p_close)
                else:
                    arrow = self.code.find('=>', m.start())
                    nxt = self.code[arrow + 2:arrow + 40].lstrip()
                    if not nxt.startswith('{'):
                        continue  # expression-bodied arrow: no statements to read
                    b_start, b_end = self._body_span(arrow + 2)
                name = m.group('name')
                head = self.code[m.start():b_start]
                pm = re.search(r'\(([^)]*)\)', head)
                params = [p.strip() for p in split_args(pm.group(1)) if p.strip()] if pm else []
                # a helper that hands back a locator (`function row(page, name): Locator { return page.locator(…) }`): a call to
                # it is a control where its result is refined, acted on or bound
                rets = re.findall(r'(?<![\w$.])return\s+([^;]+)', self.code[b_start:b_end])
                returns_locator = bool(re.search(r'\)\s*:\s*Locator\b', head)) or (not re.search(r'\)\s*:', head) and bool(rets) and all(
                    re.match(r'\s*(?:this\.)?[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*\s*\.\s*(?:locator|getBy\w+|frameLocator)\s*\(', r) for r in rets))
                self.functions.append({'name': name, 'id': stable_id(f"{self.path}::{name}"), 'line': line_of(self.code, m.start()),
                                       'endLine': line_of(self.code, b_end), 'exported': bool(m.group('export')), 'async': bool(m.group('async')),
                                       'kind': kind, 'start': b_start, 'end': b_end, 'doc': self._doc_comment(m.start()), 'params': params,
                                       'returnsLocator': returns_locator and not m.group('async')})

    def _doc_comment(self, idx):
        """The /** */ or // block immediately above idx (the nearest block only), whole: a second sentence is often the rule
        ("Columns are 1-based.", "Returns the article title as shown in the page heading.")."""
        ln = line_of(self.text, idx) - 1
        lines = []
        i = ln - 1
        while i >= 0 and COMMENT_LINE.match(self.lines[i]):
            raw = self.lines[i]
            lines.insert(0, re.sub(r'^\s*(/\*\*?|\*/|\*|//)\s?', '', raw).rstrip())
            if raw.lstrip().startswith('/*'):
                break  # the block's opening line: an earlier block belongs to something else
            i -= 1
        txt = ' '.join(l for l in lines if l).strip()
        if not txt:
            return None
        return re.sub(r'\s+', ' ', txt.replace('*/', '')).strip() or None

    def _parse_fixtures(self):
        for m in EXTEND_CALL.finditer(self.code):
            start = m.end() - 1
            end = match_brace(self.code, start, '{', '}')
            block = self.code[start:end]
            for fm in FIXTURE_DEF.finditer(block):
                abs_i = start + fm.start()
                b_start = self.code.find('{', start + fm.end() - 1)
                b_end = match_brace(self.code, b_start, '{', '}')
                opts = {}
                if fm.group('arr'):
                    # [fn, { scope: 'worker', auto: true, timeout: 900_000 }]
                    arr_open = start + fm.start('arr')
                    tail = self.code[b_end:match_brace(self.code, arr_open, '[', ']') - 1]
                    opts = parse_options(tail[tail.find('{'):] if '{' in tail else '', self.consts)
                deps = [d.strip().split(':')[0].strip() for d in fm.group('deps').split(',') if d.strip()]
                name = fm.group('name')
                self.fixtures.append({'name': name, 'id': stable_id(f"{self.path}::{name}"), 'line': line_of(self.code, abs_i),
                                      'endLine': line_of(self.code, b_end), 'deps': deps, 'start': b_start, 'end': b_end,
                                      'scope': opts.get('scope', 'test'), 'auto': bool(opts.get('auto')), 'timeout': opts.get('timeout'),
                                      'extendsAlias': m.group('alias'), 'doc': self._doc_comment(abs_i + len(fm.group(0)) - len(fm.group(0).lstrip()))
                                      or self._type_member_doc(name) or self._doc_comment(m.start())})

    def _type_member_doc(self, name):
        """The doc comment on a type member of the same name (`type Fixtures = { /** … */ signedIn: InventoryPage }`)."""
        m = re.search(r'/\*\*((?:(?!\*/).)*)\*/\s*(?:readonly\s+)?' + re.escape(name) + r'\s*\??\s*:', self.text, re.S)
        return re.sub(r'\s+', ' ', re.sub(r'^\s*\*\s?', '', m.group(1), flags=re.M)).strip() or None if m else None

    def _details(self, i):
        """The details argument a test or describe takes between its title and its callback (Playwright 1.42+:
        `test('t', { tag: '@smoke', annotation: {…}, lock: 'x' }, async () => …)`), read from `i`, just past the title:
        (its value as parse_value reads it, the index past it), or (None, i) when the callback follows the title."""
        dm = DETAILS_ARG.match(self.code, i)
        if not dm:
            return None, i
        end = match_brace(self.code, dm.end() - 1, '{', '}') if dm.group(1) else dm.end()
        return parse_value(self.code[dm.start(1) if dm.group(1) else dm.start(2):end], self.consts), end

    def _parse_tests(self):
        aliases = (set(self.test_aliases) | {'test', 'it'}) - other_runner_names(self.code)
        # describe blocks with spans
        spans = []
        for m in DESCRIBE_CALL.finditer(self.code):
            if m.group('alias') not in aliases:
                continue
            q = m.group('title')
            t_end = self.code.find(q, m.end())
            title = self.code[m.end():t_end]
            details, after = self._details(t_end + 1)
            b_start = self.code.find('{', after)
            b_end = match_brace(self.code, b_start, '{', '}')
            mod = m.group('mod').lstrip('.') or None
            spans.append((m.start(), b_end, title, mod, details))
            self.describes.append({'title': title, 'line': line_of(self.code, m.start()), 'modifier': mod})
        for m in TEST_CALL.finditer(self.code):
            if m.group('alias') not in aliases:
                continue
            if self.code[max(0, m.start() - 1):m.start()] == '.':
                continue
            q = m.group('title')
            t_end = self.code.find(q, m.end())
            title = self.code[m.end():t_end]
            details, after = self._details(t_end + 1)
            # callback: async ({ deps }) => {  |  async ({ deps }: Type) => {  |  async () => {  |  function () {
            cb = re.compile(r',\s*(?:async\s+)?\(\s*(?:\{([^}]*)\}(?:\s*:\s*[^=]*?)?)?\s*(?:,\s*[A-Za-z_$][\w$]*\s*)?\)\s*=>\s*\{').match(self.code, after)
            if not cb:
                cb2 = re.compile(r',\s*(?:async\s+)?(?:function\s*)?\(\s*(?:\{([^}]*)\}(?:\s*:\s*[^=]*?)?)?\s*(?:,\s*[A-Za-z_$][\w$]*\s*)?\)\s*\{').match(self.code, after)
                if not cb2:
                    continue
                cb = cb2
            b_start = cb.end() - 1
            b_end = match_brace(self.code, b_start, '{', '}')
            deps = [d.strip().split(':')[0].strip() for d in (cb.group(1) or '').split(',') if d.strip()]
            enclosing = [s for s in spans if s[0] < m.start() < s[1]]
            chain = [s[2] for s in enclosing]
            full = ' > '.join(chain + [title])
            key = f"{self.path}::{'::'.join(chain)}::{title}" if chain else f"{self.path}::{title}"
            # `for (const account of ACCOUNTS) test(`rejects ${account.user}`, …)` - one test generated per row of a data
            # table; a describe generated in such a loop (`test.describe(`refund by ${k.name}`, …)`) generates its tests per row
            templated = '${' in title or any('${' in d for d in chain)
            table = None
            if templated or q == '`':
                for fm in FOR_OF_TABLE.finditer(self.code, 0, m.start()):
                    f_open = self.code.find('{', fm.end() - 1)
                    if fm.end() - 1 <= m.start() < match_brace(self.code, f_open, '{', '}'):
                        table = fm.group('table')
            self.tests.append({'title': title, 'fullTitle': full, 'describe': chain, 'id': stable_id(key), 'key': key, 'line': line_of(self.code, m.start()),
                               'endLine': line_of(self.code, b_end), 'deps': deps, 'start': b_start, 'end': b_end, 'modifier': m.group('mod'),
                               'doc': self._doc_comment(m.start()), 'parametrised': bool(table or templated), 'dataTable': table,
                               'details': details, 'describeDetails': [s[4] for s in enclosing]})
        # hooks: `test.beforeEach(async ({ page }) => { … })` runs before every test of the describe block (or file) that holds it
        for m in HOOK_CALL.finditer(self.code):
            if m.group('alias') not in aliases:
                continue
            cb = CALLBACK.match(self.code, m.end())
            if not cb:
                continue
            b_start = cb.end() - 1
            b_end = match_brace(self.code, b_start, '{', '}')
            deps = [d.strip().split(':')[0].strip() for d in (cb.group(1) or '').split(',') if d.strip()]
            enclosing = [s for s in spans if s[0] < m.start() < s[1]]
            chain = [s[2] for s in enclosing]
            span = (enclosing[-1][0], enclosing[-1][1]) if enclosing else (0, len(self.code))
            key = f"{self.path}::{'::'.join(chain)}::{m.group('kind')}" if chain else f"{self.path}::{m.group('kind')}"
            self.hooks.append({'title': m.group('kind'), 'fullTitle': ' > '.join(chain + [m.group('kind')]), 'kind': m.group('kind'), 'describe': chain,
                               'id': stable_id(key), 'key': key, 'line': line_of(self.code, m.start()), 'endLine': line_of(self.code, b_end), 'deps': deps,
                               'start': b_start, 'end': b_end, 'span': span, 'doc': self._doc_comment(m.start())})
        # modifiers written at describe or file level (`test.describe.configure({ mode: 'serial' })`, `test.use({ locale })`,
        # `test.skip(({ browserName }) => …, reason)`) govern every test of the block that holds them, or of the file
        bodies = [(o['start'], o['end']) for o in self.tests + self.hooks]
        scoped = [mo for mo in test_modifiers(self.code, 1, self.consts) if not any(s <= mo['index'] < e for s, e in bodies)]
        for t in self.tests:
            t['scopeModifiers'] = []
            for mo in scoped:
                enclosing = [s for s in spans if s[0] < mo['index'] < s[1]]
                if not enclosing or enclosing[-1][0] < t['start'] < enclosing[-1][1]:
                    t['scopeModifiers'].append({k: v for k, v in mo.items() if k != 'index'})

    def _classify_pages(self):
        """Which page variables are browser pages (Playwright-driven browser) and which are Electron renderer windows.
        Suite default: electron when any module launches with `_electron`; browser otherwise. A variable assigned from a
        browser-context expression is browser; one assigned from an Electron window expression is electron; function
        parameters inherit from the arguments the module's own call sites pass (one pass)."""
        default = self.suite.default_technology
        tech = {}
        self.assignments = {}  # variable -> the right-hand side of its first assignment (check types a receiver by it)
        for m in re.finditer(r'(?:const|let|var)\s+(?:\{[^}]*\}|([A-Za-z_$][\w$]*))\s*=\s*(?:await\s+)?([^;\n]+)', self.code):
            name, rhs = m.group(1), m.group(2)
            if not name:
                continue
            self.assignments.setdefault(name, rhs.strip())
            if BROWSER_ORIGINS.search(rhs):
                tech[name] = 'browser'
            elif ELECTRON_ORIGINS.search(rhs):
                tech[name] = 'electron'
        # `let window = await electronApp.firstWindow()` / `window = main` reassignments keep the first classification.
        # parameters typed Page: inherit from call sites in this module
        for f in self.functions:
            params = [re.sub(r'^(?:(?:public|private|protected|readonly)\s+)*', '', p).split(':')[0].split('=')[0].strip() for p in f.get('params', [])]
            page_params = [p for p in params if re.search(r'page|window', p, re.I)]
            if not page_params:
                continue
            for cm in re.finditer(r'(?<![\w.$])' + re.escape(f['name']) + r'\s*\(([^;]*?)\)', self.code):
                args = [a.strip() for a in split_args(cm.group(1))]
                for i, p in enumerate(params):
                    if i < len(args) and p in page_params and p not in tech:
                        a = re.sub(r'\W.*$', '', args[i])
                        t = tech.get(a) or ('browser' if BROWSER_NAMES.search(a) else 'electron' if ELECTRON_NAMES.search(a) and default == 'electron' else None)
                        if t:
                            tech[p] = t
        self.page_tech = tech
        self.default_tech = default

    def tech_source(self, var):
        """'origin' when the variable's assignment named the technology, 'name' when only its name does, 'suite' when the
        suite launches no Electron application (every page is then a browser page), else 'default'."""
        var = self.page_name(var)
        if var in self.page_tech:
            return 'origin'
        if not self.suite.has_electron:
            return 'suite'
        if BROWSER_NAMES.search(var) or ELECTRON_NAMES.search(var):
            return 'name'
        return 'default'

    @staticmethod
    def page_name(var):
        """`this.page` -> `page`: a page object's page field is the page its constructor received."""
        return var[5:] if var.startswith('this.') else var

    def class_of_field(self, cls_name):
        return self.class_fields.get(cls_name, {})

    def field_locator(self, cls_name, field, consts):
        """A page-object field's initialiser (`page.getByTestId('username')`, `page.locator('#x').first()`) -> (locator dict,
        chain list, page variable) or None when the field holds no locator."""
        f = self.class_fields.get(cls_name, {}).get(field)
        if not f or not f.get('expr'):
            return None
        return parse_locator_expr(f['expr'], consts)

    # ----- readers -----
    def statement_spans(self):
        if not hasattr(self, '_spans'):
            self._spans = statement_spans(self.code)
        return self._spans

    def body_text(self, start, end):
        return self.code[start:end]

    def owner_at(self, idx):
        """The test, fixture or function whose body contains idx (innermost)."""
        best = None
        for coll, kind in ((self.tests, 'test'), (self.fixtures, 'fixture'), (self.functions, 'function')):
            for o in coll:
                if o['start'] <= idx < o['end'] and (best is None or (o['end'] - o['start']) < (best[0]['end'] - best[0]['start'])):
                    best = (o, kind)
        return best

    def tech_of(self, var):
        var = self.page_name(var)
        if var in self.page_tech:
            return self.page_tech[var]
        if not self.suite.has_electron:
            return 'browser'
        if BROWSER_NAMES.search(var):
            return 'browser'
        if ELECTRON_NAMES.search(var) and self.suite.default_technology == 'electron':
            return 'electron'
        return self.default_tech


# ----------------------------------------------------------------------------------------------------------------------
class Suite:
    def __init__(self, root):
        self.given = os.path.abspath(root)
        self.root = self._find_root(self.given)
        self.config_path = next((os.path.join(self.root, c) for c in CONFIG_NAMES if os.path.isfile(os.path.join(self.root, c))), None)
        self.package = self._json(os.path.join(self.root, 'package.json')) or {}
        self.env_files = []
        self.data_files = []
        self.files = []
        for dp, dns, fns in os.walk(self.root):
            dns[:] = sorted(d for d in dns if d not in SKIP_DIRS and not d.startswith('.git'))
            for f in sorted(fns):
                p = os.path.join(dp, f)
                rel = norm(os.path.relpath(p, self.root))
                if f.lower().endswith(SOURCE_EXT) and not f.endswith('.d.ts'):
                    self.files.append(rel)
                elif f.startswith('.env'):
                    self.env_files.append(rel)
                elif f.lower().endswith(DATA_EXT) and f != 'package.json' and f != 'package-lock.json' and f != 'tsconfig.json':
                    self.data_files.append(rel)
        self.has_electron = any(self._has_electron(f) for f in self.files)
        self.default_technology = 'electron' if self.has_electron else 'browser'
        self.modules, self.parse_errors = {}, []
        for rel in self.files:
            try:
                self.modules[rel] = Module(self, os.path.join(self.root, rel), rel)
            except Exception as e:  # noqa: BLE001 - the other modules still parse; this one fails every command (parse_error_line)
                self.parse_errors.append((rel, f"{type(e).__name__}: {e}"))
        self.config = self._parse_config()
        for mod in self.modules.values():
            mod.kind = self._classify(mod)
        self.consts = {}
        for mod in self.modules.values():
            self.consts.update(mod.consts)
        found = self._secrets()
        self.secrets = set(filter(CODED_SECRET.search, found))
        self.processes = self._processes()
        self.by_id = {p['id']: p for p in self.processes}
        found |= self._argument_secrets()
        self.secrets |= set(filter(CODED_SECRET.search, found))
        self.plain_secrets = found - self.secrets
        self.plain_literal = re.compile(r'''(['"`])(?:''' + '|'.join(map(re.escape, sorted(self.plain_secrets, key=len, reverse=True))) + r')\1') \
            if self.plain_secrets else None
        self.secret_forms = [(form, re.compile(whole_form(form))) for sec in sorted(self.secrets, key=len, reverse=True)
                             for form in sorted({sec, visible(sec), json.dumps(sec, ensure_ascii=False)[1:-1]}, key=len, reverse=True)]  # `\` escaped first

    # ----- discovery -----
    @staticmethod
    def _find_root(start):
        d = start if os.path.isdir(start) else os.path.dirname(start)
        while True:
            if any(os.path.isfile(os.path.join(d, c)) for c in CONFIG_NAMES):
                return d
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
        # no config above: look one level down
        for dp, dns, fns in os.walk(start):
            dns[:] = [x for x in dns if x not in SKIP_DIRS]
            if any(c in fns for c in CONFIG_NAMES):
                return dp
            if dp[len(start):].count(os.sep) > 2:
                dns[:] = []
        sys.exit(f"{start}: no playwright.config.* found here, above or up to two levels below - not a Playwright suite")

    def _has_electron(self, rel):
        try:
            with open(os.path.join(self.root, rel), encoding='utf-8-sig', errors='replace') as fh:
                return '_electron' in fh.read()
        except OSError:
            return False

    @staticmethod
    def _json(p):
        try:
            with open(p, encoding='utf-8-sig') as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    def resolve_module(self, from_rel, spec):
        if not spec.startswith('.'):
            for alias, target in (self.package.get('_aliases') or {}).items():
                pass
            return spec  # bare specifier (package)
        base = os.path.normpath(os.path.join(os.path.dirname(from_rel), spec))
        base = norm(base)
        for cand in (base, base + '.ts', base + '.mts', base + '.js', base + '.mjs', base + '/index.ts', base + '/index.js', re.sub(r'\.js$', '.ts', base)):
            if cand in self.files:
                return cand
        return base

    def _parse_config(self):
        """The config object read whole (parse_value): top-level keys from the top level only - a `timeout` inside `expect`
        or a project is never the test timeout - with `expect`, `use`, every project (its `use` included) and the reporters."""
        cfg = {'projects': [], 'timeout': None, 'retries': None, 'workers': None, 'reporters': [], 'use': {}, 'testDir': None, 'raw': None, 'object': {}}
        if not self.config_path:
            return cfg
        mod = self.modules.get(norm(os.path.relpath(self.config_path, self.root)))
        code = mod.code if mod else strip_comments(open(self.config_path, encoding='utf-8-sig', errors='replace').read())
        cfg['raw'] = norm(os.path.relpath(self.config_path, self.root))
        consts = dict(mod.consts) if mod else {}
        m = (re.search(r'defineConfig\s*(?:<[^>]*>)?\s*\(\s*\{', code) or re.search(r'(?:export\s+default|module\.exports\s*=)\s*\{', code)
             or re.search(r'(?:const|let|var)\s+config\s*(?::[^=]+)?=\s*\{', code))
        obj = parse_value(code[m.end() - 1:match_brace(code, m.end() - 1, '{', '}')], consts) if m else {}
        obj = obj if isinstance(obj, dict) else {}
        cfg['object'] = obj
        for k in ('timeout', 'retries', 'workers', 'testDir', 'fullyParallel', 'forbidOnly', 'globalTimeout', 'expect', 'outputDir', 'grep', 'maxFailures', 'repeatEach'):
            if k in obj:
                cfg[k] = obj[k]
        cfg['use'] = obj.get('use') if isinstance(obj.get('use'), dict) else {}
        for item in obj.get('projects') or []:
            for p, spread in config_projects(item, consts):
                proj = {'name': None, 'testDir': None, 'testMatch': None, 'testIgnore': None, 'timeout': None, 'retries': None, 'dependencies': [], 'fullyParallel': None, 'use': None}
                proj.update(p or {})
                deps = proj.get('dependencies')
                proj['dependencies'] = deps if isinstance(deps, list) else ([] if deps is None else [deps])
                if spread:
                    proj['spread'] = spread  # the spread it is written in: its condition decides whether the project exists
                if p is None:
                    proj['_built'] = True  # the spread builds its projects at run time: which files they select is not read
                cfg['projects'].append(proj)
        rep = obj.get('reporter')
        reps = rep if isinstance(rep, list) else [rep] if rep else []
        cfg['reporters'] = [r[0] if isinstance(r, list) and r else r for r in reps if isinstance(r, (str, list))]
        cfg['reporterFiles'] = {r[0]: r[1]['outputFile'] for r in reps if isinstance(r, list) and len(r) > 1 and isinstance(r[1], dict) and 'outputFile' in r[1]}
        cfg['reporterOptions'] = {r[0]: r[1] for r in reps if isinstance(r, list) and len(r) > 1 and isinstance(r[1], dict)}
        # constants the config computes from the environment (IS_MERGED_RUN = !!process.env.X)
        cfg['envSwitches'] = sorted({n1 or n2 for n1, n2 in ENV_REF.findall(code)})
        return cfg

    def _classify(self, mod):
        rel = mod.path
        if self.config_path and rel == norm(os.path.relpath(self.config_path, self.root)):
            return 'config'
        if re.search(r'\.setup\.[cm]?[jt]s$', rel):
            return 'setup'
        if mod.fixtures:
            return 'fixture'
        if mod.classes and not mod.tests and not re.search(r'\.(spec|test)\.[cm]?[jt]sx?$', rel) and any(
                c['pageParams'] or any(f.get('expr') and LOCATOR_CALL_RX.search(f['expr']) for f in c['fields'].values()) for c in mod.classes):
            return 'page-object'  # a spec file whose tests another runner declares keeps its kind
        if mod.tests:
            # a spec under a project whose name says unit and that never touches a page
            for p in self.config['projects']:
                td = norm(os.path.normpath(p['testDir'] or '.')).strip('./') if p['testDir'] else None
                if td and rel.startswith(td + '/') and p['name'] and 'unit' in p['name'].lower():
                    return 'unit'
            if re.search(r'\.(spec|test)\.[cm]?[jt]sx?$', rel):
                return 'spec'
            return 'spec'
        if re.search(r'\.(spec|test)\.[cm]?[jt]sx?$', rel):
            return 'spec'
        return 'helper'

    def project_label(self, p):
        """A project's name as Playwright gives it: its own `name`, else the config's top-level `name`, else '' (platform
        source); a spread that builds its projects at run time is named by its expression."""
        if p.get('_built'):
            return p['spread']
        name = p['name'] if p['name'] is not None else (self.config.get('object') or {}).get('name', '')
        return name if isinstance(name, str) else fmt_value(name)

    def spec_path(self, rel):
        """A file's path below the config's top-level testDir, resolved as Playwright resolves it - relative to the config
        file's folder, that folder when testDir is unset; None when testDir is an expression the script does not read."""
        base = os.path.dirname(self.config_path) if self.config_path else self.root
        td = self.config.get('testDir')
        if isinstance(td, dict):
            jm = re.fullmatch(r'(?:path\.)?(?:join|resolve)\(\s*__dirname\s*((?:,\s*([\'"])[^\'"]*\2\s*)*)\)', td.get('expression') or '')
            if not jm:
                return None
            td = os.path.join(*[js_string(s) for s in split_args(jm.group(1).lstrip(' ,'))]) if jm.group(1).strip() else ''
        try:
            return norm(os.path.relpath(os.path.join(self.root, rel), os.path.normpath(os.path.join(base, td or ''))))
        except ValueError:  # another drive
            return None

    def projects_of(self, rel):
        """Config projects that select this file, as Playwright selects them (platform source): the file lies under the
        project's testDir (its own, else the config's, else the config file's folder) and matches its testMatch but not
        its testIgnore (each the project's own, else the config's; by default DEFAULT_TEST_MATCH and none). A pattern is
        matched against the file's absolute path: a regex as the platform writes the path and, on Windows, with forward
        slashes too; a glob as `glob_regex` reads it. A pattern given as an expression the script does not read matches
        nothing, and a spread that builds its projects at run time selects no file the script can name."""
        path = os.path.normpath(os.path.join(self.root, rel))
        slashed = path.replace(os.sep, '/')

        def matches(pat):
            if isinstance(pat, list):
                return any(matches(q) for q in pat)
            if isinstance(pat, dict) and set(pat) == {'regex'}:
                rx = re.compile(pat['regex']['pattern'], sum(f for k, f in (('i', re.I), ('m', re.M), ('s', re.S)) if k in pat['regex']['flags']))
                return bool(rx.search(path) or rx.search(slashed))
            return isinstance(pat, str) and bool(pat) and glob_regex(pat).match(slashed) is not None
        top = self.config.get('object') or {}
        base = os.path.dirname(self.config_path) if self.config_path else self.root
        out = []
        for p in self.config['projects']:
            if p.get('_built'):
                continue
            td = next((v for v in (p['testDir'], self.config.get('testDir')) if isinstance(v, str)), '')
            if not path.startswith(os.path.join(os.path.normpath(os.path.join(base, td)), '')):
                continue
            tm, ti = (next((v for v in (p[k], top.get(k)) if v is not None), d) for k, d in (('testMatch', DEFAULT_TEST_MATCH), ('testIgnore', [])))
            if matches(tm) and not matches(ti):
                out.append(self.project_label(p))
        return out

    # ----- secrets -----
    def _secrets(self):
        """Secret literals, each as the source writes it (a dump line) and as its value (every other rendering)."""
        out = set()
        take = lambda v: out.update(secret_parts(v))  # noqa: E731
        for mod in self.modules.values():
            for site, name, control in SECRET_SITES:
                for m in site.finditer(mod.code):
                    if (SENSITIVE_CONTROL if control else SENSITIVE).search(name(m, mod.code) or ''):
                        parts = [m.group(m.lastindex)]
                        whole = not mod.code[:m.start(m.lastindex - 1)].rstrip().endswith('+')
                        at = m.end()
                        while tail := CONCAT_TAIL.match(mod.code, at):  # the other literals of a concatenation
                            parts.append(tail.group(tail.lastindex) if tail.lastindex else None)
                            at = tail.end()
                        for part in filter(None, parts):
                            take(part)
                        if len(parts) > 1 and whole and all(parts):  # every operand a literal: the joined value too
                            take(''.join(parts))
            for m in TYPED_LITERAL.finditer(mod.code):
                if TYPED_SECRET.search(m.group(2)):
                    take(m.group(2))
            for m in LITERAL_COMPARED.finditer(mod.code):
                if SENSITIVE.search(m.group(3)):
                    take(m.group(2))
            for rx in (URL_PASSWORD, AUTH_VALUE):
                out.update(form for m in rx.finditer(mod.code) if len(m.group(1)) > 3 for form in (m.group(1), js_text(m.group(1))))
            for c in re.finditer(r'\.addCookies\(', mod.code):
                for m in COOKIE_VALUE.finditer(mod.code, c.end(), match_brace(mod.code, c.end() - 1, '(', ')')):
                    take(m.group(m.lastindex))
            focus = [(f, statement_root(f, mod.code)) for f in FOCUS_CALL.finditer(mod.code)]
            pages = {'page'} | {k.group(1) for k in KEYBOARD.finditer(mod.code)} | {b.group(1) for b in PAGE_BINDING.finditer(mod.code)}
            for k in KEYBOARD.finditer(mod.code):
                lit = re.match(r'\s*([\'"`])((?:\\.|(?!\1).)+)\1', mod.code[k.end():])
                # each page keeps its own focus: a focus call on another page is no part of where this one types
                prev = next((f for f, root in reversed(focus) if f.start() < k.start() and (root == k.group(1) or root not in pages)), None)
                if k.group(2) in ('type', 'insertText') and lit and prev and not prev.group(1) and 'async' not in mod.code[prev.end():k.start()] \
                        and SENSITIVE_CONTROL.search(control_receiver(prev, mod.code)):
                    take(lit.group(2))
        for rel in self.env_files:
            try:
                for line in open(os.path.join(self.root, rel), encoding='utf-8-sig', errors='replace'):
                    m = re.match(r'\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$', line)
                    if m and SENSITIVE.search(m.group(1)) and len(m.group(2).strip().strip('\'"')) > 3:
                        out.add(m.group(2).strip().strip('\'"'))
            except OSError:
                pass
        for rel in self.data_files:
            if rel.lower().endswith('.json'):
                for v in credential_values(self._json(os.path.join(self.root, rel))):
                    out.update(secret_parts(v, decoded=True))
        return out

    def _argument_secrets(self):
        """The literals passed to a function's credential-named parameter: `login(page, 'alice', 'Pass-4101')`."""
        out = set()
        for proc in self.processes:
            names = [n for n in param_names(proc['_obj'].get('params', [])) if re.fullmatch(r'[A-Za-z_$][\w$]*', n) and SENSITIVE.search(n)]
            if names:
                mod, o = proc['_mod'], proc['_obj']
                for vals in (self.values_of(proc, mod.code[o['start']:o['end']], names, None, as_written=True) or {}).values():
                    for v in vals:
                        if lit := re.fullmatch(r'([\'"`])((?:\\.|(?!\1).)+)\1', v['value'].strip()):
                            out |= secret_parts(lit.group(2))
        return out

    def safe(self, name, s):
        if not isinstance(s, str):
            return s
        if name and SENSITIVE.search(name) and not s.startswith(('$', 'process.env', 'creds.', 'credentials.')):
            return '***'
        for sec in self.secrets:
            for form in (sec, visible(sec)):  # a rendered value writes the characters a reader cannot see as \uXXXX
                if form in s:
                    s = s.replace(form, '***')
        return s

    def scrub(self, text):
        """The finished text of an output with every collected secret masked, in each form a rendering writes it: its
        value, its `visible` form and its JSON string. A secret is masked where it stands whole: matched inside a longer
        word, a short one would rewrite that word; an escape before it (`\\n`, `\\u000A`) is no part of a word. `main` passes everything it writes or prints through here."""
        for form, rx in self.secret_forms:
            if form in text:
                text = rx.sub('***', text)
        return self.plain_literal.sub(r'\1***\1', text) if self.plain_literal else text

    def scrub_strings(self, v, key=None):
        """A JSON output's object with every string value scrubbed: its keys, numbers, booleans and nulls are no
        source text, and the serialized JSON stays valid whatever a secret spells. A plain-word secret is masked where it
        is a member's whole value as the source writes it (an action's `value`), never as a kind or a name."""
        if isinstance(v, dict):
            return {k: self.scrub_strings(i, k) for k, i in v.items()}
        if isinstance(v, (list, tuple)):
            return [self.scrub_strings(i, key) for i in v]
        if isinstance(v, str):
            return '***' if key in SOURCE_VALUE_KEYS and v in self.plain_secrets else self.scrub(v)
        return v

    def safe_value(self, v):
        """A parsed value with every string in it masked as `safe` masks a text."""
        if isinstance(v, dict):
            return {k: self.safe_value(x) for k, x in v.items()}
        if isinstance(v, list):
            return [self.safe_value(x) for x in v]
        return self.safe('', v)

    # ----- processes and edges -----
    def _processes(self):
        procs = []
        for mod in self.modules.values():
            for t in mod.tests:
                projects = self.projects_of(mod.path)
                procs.append({'id': t['id'], 'name': t['title'], 'kind': 'test', 'file': mod.path, 'line': t['line'], 'endLine': t['endLine'],
                              'describe': t['describe'], 'fullTitle': t['fullTitle'], 'projects': projects, 'recordset': projects[0] if projects else None,
                              'modifier': t['modifier'], 'deps': t['deps'], 'fileKind': mod.kind, '_mod': mod, '_obj': t})
            for h in mod.hooks:
                procs.append({'id': h['id'], 'name': h['fullTitle'], 'kind': 'hook', 'hook': h['kind'], 'file': mod.path, 'line': h['line'], 'endLine': h['endLine'],
                              'describe': h['describe'], 'fullTitle': h['fullTitle'], 'recordset': None, 'deps': h['deps'], 'fileKind': mod.kind, '_mod': mod, '_obj': h})
            for f in mod.fixtures:
                procs.append({'id': f['id'], 'name': f['name'], 'kind': 'fixture', 'file': mod.path, 'line': f['line'], 'endLine': f['endLine'],
                              'scope': f['scope'], 'auto': f['auto'], 'timeout': f['timeout'], 'recordset': None, 'deps': f['deps'], 'fileKind': mod.kind, '_mod': mod, '_obj': f})
            for fn in mod.functions:
                procs.append({'id': fn['id'], 'name': fn['name'], 'kind': 'function', 'file': mod.path, 'line': fn['line'], 'endLine': fn['endLine'],
                              'exported': fn['exported'], 'recordset': None, 'deps': [], 'fileKind': mod.kind, '_mod': mod, '_obj': fn,
                              **({'class': fn['class'], 'method': fn['short']} if fn['kind'] == 'method' else {})})
        fixtures_by_name = collections.defaultdict(list)
        for p in procs:
            if p['kind'] == 'fixture':
                fixtures_by_name[p['name']].append(p)
        funcs_by_key = {(p['file'], p['name']): p for p in procs if p['kind'] == 'function'}
        self.processes = procs  # receivers() and _pick_fixture() read it while the edges are built
        # which page object a fixture provides: `new LoginPage(page)` in its body, else the fixture it hands on with `use(dep)`
        for p in procs:
            if p['kind'] == 'fixture':
                nm = NEW_CLASS.search(p['_mod'].code[p['_obj']['start']:p['_obj']['end']])
                p['provides'] = self.resolve_class(p['_mod'], nm.group('cls')) if nm else None
        for _ in range(3):
            for p in procs:
                if p['kind'] == 'fixture' and not p.get('provides'):
                    um = re.search(r'\buse\(\s*([A-Za-z_$][\w$]*)\s*\)', p['_mod'].code[p['_obj']['start']:p['_obj']['end']])
                    if um and um.group(1) in p['deps']:
                        src = self._pick_fixture(fixtures_by_name.get(um.group(1), []), p['_mod'])
                        if src and src.get('provides'):
                            p['provides'] = src['provides']
        for p in procs:
            mod, o = p['_mod'], p['_obj']
            body = mod.code[o['start']:o['end']]
            calls = []
            seen = set()
            # hooks of the enclosing describe blocks (and of the file) run around every test inside them
            if p['kind'] == 'test':
                for h in mod.hooks:
                    if h['span'][0] <= o['start'] < h['span'][1]:
                        hp = next(q for q in procs if q['kind'] == 'hook' and q['id'] == h['id'])
                        seen.add(hp['id'])
                        calls.append({'calleeId': hp['id'], 'callee': hp['name'], 'kind': 'hook', 'hook': h['kind'], 'recordset': None, 'line': o['line']})
            # auto fixtures of the test's fixture chain run for every test that uses that `test` object
            if p['kind'] == 'test':
                chain = set(self._test_chain(mod))
                for f in procs:
                    if f['kind'] == 'fixture' and f.get('auto') and f['file'] in chain and f['id'] not in seen:
                        seen.add(f['id'])
                        calls.append({'calleeId': f['id'], 'callee': f['name'], 'kind': 'auto-fixture', 'recordset': None, 'line': o['line']})
            # fixture dependencies (destructured)
            for d in p['deps']:
                if d in ('use', 'testInfo'):
                    continue
                cands = fixtures_by_name.get(d, [])
                target = self._pick_fixture(cands, mod)
                if target:
                    if target['id'] not in seen:
                        seen.add(target['id'])
                        calls.append({'calleeId': target['id'], 'callee': target['name'], 'kind': 'fixture', 'recordset': None, 'line': o['line']})
                elif d not in ('page', 'context', 'browser', 'browserName', 'request', 'playwright', 'baseURL', 'headless', 'channel', 'viewport'):
                    calls.append({'calleeId': None, 'callee': d, 'kind': 'fixture', 'recordset': None, 'line': o['line'], 'unresolved': True})
            # function calls in body order
            for m in CALL_IDENT.finditer(body):
                name = m.group(1)
                if name in ('if', 'for', 'while', 'switch', 'catch', 'return', 'await', 'function', 'async', 'expect', 'require', 'import', 'new', 'typeof', 'console'):
                    continue
                target = None
                if (mod.path, name) in funcs_by_key and funcs_by_key[(mod.path, name)]['id'] != p['id']:
                    target = funcs_by_key[(mod.path, name)]
                elif name in mod.imports:
                    tmod, exported = mod.imports[name]
                    key = (tmod, exported if exported != 'default' else name)
                    target = funcs_by_key.get(key)
                if target and target['id'] not in seen:
                    seen.add(target['id'])
                    calls.append({'calleeId': target['id'], 'callee': target['name'], 'kind': 'call', 'recordset': None, 'line': o['bodyLine'] + body.count('\n', 0, m.start()), 'lines': [o['bodyLine'] + body.count('\n', 0, m.start())]})
                elif target:  # a second call site of the same callee: one edge, every line kept (`chooseFromSelect` for the state, then for the city)
                    edge = next(c for c in calls if c['calleeId'] == target['id'])
                    edge.setdefault('lines', [edge['line']]).append(o['bodyLine'] + body.count('\n', 0, m.start()))
            # a function passed by name (`.map(money)`, a callback) is used as much as one that is called
            visible = {name: funcs_by_key[(mod.path, name)] for (path, name) in funcs_by_key if path == mod.path}
            for local, (tmod, exported) in mod.imports.items():
                t = funcs_by_key.get((tmod, exported if exported != 'default' else local))
                if t:
                    visible[local] = t
            for name, target in visible.items():
                if target['id'] != p['id'] and target['id'] not in seen and re.search(r'(?<![\w$.])' + re.escape(name) + r'(?![\w$]|\s*\()', body):
                    seen.add(target['id'])
                    calls.append({'calleeId': target['id'], 'callee': target['name'], 'kind': 'call', 'recordset': None,
                                  'line': o['bodyLine'] + body.count('\n', 0, re.search(r'(?<![\w$.])' + re.escape(name) + r'(?![\w$]|\s*\()', body).start()), 'reference': True})
            # a fixture that constructs a page object runs its constructor, where the page object's locators are declared
            if p['kind'] == 'fixture' and p.get('provides') and NEW_CLASS.search(body):
                ctor = funcs_by_key.get((p['provides'][0], f"{p['provides'][1]}.constructor"))
                if ctor and ctor['id'] not in seen:
                    seen.add(ctor['id'])
                    calls.append({'calleeId': ctor['id'], 'callee': ctor['name'], 'kind': 'call', 'recordset': None, 'line': o['bodyLine'] + body.count('\n', 0, NEW_CLASS.search(body).start())})
            # member calls on page objects: `this.signIn(…)` inside the class, `loginPage.signIn(…)` from a test or fixture
            receivers = self.receivers(p)
            if receivers:
                for m in MEMBER_CALL.finditer(body):
                    recv, meth = m.group('recv'), m.group('meth')
                    if recv not in receivers:
                        continue
                    tmod, cls = receivers[recv]
                    target = funcs_by_key.get((tmod, f"{cls}.{meth}"))
                    if target and target['id'] != p['id'] and target['id'] not in seen:
                        seen.add(target['id'])
                        calls.append({'calleeId': target['id'], 'callee': target['name'], 'kind': 'call', 'recordset': None, 'line': o['bodyLine'] + body.count('\n', 0, m.start()), 'lines': [o['bodyLine'] + body.count('\n', 0, m.start())]})
                    elif target and target['id'] != p['id']:
                        edge = next(c for c in calls if c['calleeId'] == target['id'])
                        edge.setdefault('lines', [edge['line']]).append(o['bodyLine'] + body.count('\n', 0, m.start()))
            calls.sort(key=lambda c: (c['kind'] != 'hook', c['kind'] != 'auto-fixture', c['kind'] != 'fixture', c['line']))
            p['calls'] = calls
        return procs

    def _pick_fixture(self, cands, mod):
        if not cands:
            return None
        if len(cands) == 1:
            return cands[0]
        # prefer the fixture reachable through the module's `test` import chain
        chain = self._test_chain(mod)
        for c in cands:
            if c['file'] in chain:
                return c
        return cands[0]

    def _test_chain(self, mod, seen=None):
        seen = seen or set()
        out = [mod.path]
        for local in mod.test_aliases:
            if local in mod.imports:
                tmod, _ = mod.imports[local]
                if tmod in self.modules and tmod not in seen:
                    seen.add(tmod)
                    out += self._test_chain(self.modules[tmod], seen)
        return out

    # ----- scope -----
    def scope_ids(self, scope_path):
        """Ids of the processes a scope (spec file or folder) reaches: its tests and everything they call, transitively."""
        if not scope_path:
            return None
        sp = norm(os.path.relpath(os.path.abspath(scope_path), self.root)) if os.path.isabs(scope_path) or os.path.exists(scope_path) else norm(scope_path)
        roots = [p for p in self.processes if p['kind'] == 'test' and (p['file'] == sp or p['file'].startswith(sp.rstrip('/') + '/'))]
        if not roots:
            roots = [p for p in self.processes if p['file'] == sp or p['file'].startswith(sp.rstrip('/') + '/')]
        ids = set()
        frontier = [p['id'] for p in roots]
        while frontier:
            i = frontier.pop()
            if i in ids:
                continue
            ids.add(i)
            for c in self.by_id[i]['calls']:
                if c['calleeId']:
                    frontier.append(c['calleeId'])
        return ids

    # ----- locators and actions -----
    def locators(self, proc):
        """Every locator expression inside a process body, with the actions applied to it (inline chain, through a bound
        variable, or through a page object's field), the page variable it hangs on and the host technology."""
        mod, o = proc['_mod'], proc['_obj']
        body = mod.code[o['start']:o['end']]
        consts = dict(self.consts)
        consts.update(mod.consts)
        out = []
        bound = {}      # variable -> locator index
        arg_spans = []  # (open, close) of every locator call's argument list: a locator inside another's `filter({ has })` is a descendant, not a control
        receivers = self.receivers(proc)  # `this` and page-object variables -> (module path, class name)
        line_at = lambda idx: o['bodyLine'] + body.count('\n', 0, idx)  # noqa: E731

        def add_action(idx, act):
            out[idx]['actions'].append(act)

        def expect_after(i):
            """`expect(<locator>)` closes at i: read the matcher that follows."""
            em = re.match(r'\s*\)\s*(\.not)?\s*\.\s*(to\w+)\s*\(', body[i:])
            if not em:
                return None, i
            c_open = i + em.end() - 1
            c_close = match_brace(body, c_open, '(', ')')
            return {'method': 'expect', 'matcher': ('not.' if em.group(1) else '') + em.group(2),
                    'args': self.safe('', re.sub(r'\s+', ' ', body[c_open + 1:c_close - 1].strip()))}, c_close

        found = [(m, None) for m in LOCATOR_CALL_RX.finditer(body)]
        helpers = self.locator_helpers(mod)
        if helpers:  # the locator a helper hands back, where the call's result is refined, acted on or bound
            for hm in re.finditer(r'(?<![\w$.])(' + '|'.join(re.escape(h) for h in helpers) + r')\s*\(', body):
                h_close = match_brace(body, hm.end() - 1, '(', ')')
                nxt = re.match(r'\s*\.\s*([A-Za-z_$][\w$]*)\s*\(', body[h_close:])
                if (nxt and nxt.group(1) in CHAIN_METHODS + ACTION_METHODS) or \
                        re.search(r'(?:const|let|var)\s+[A-Za-z_$][\w$]*\s*(?::\s*[^=]+?)?=\s*$', body[max(0, hm.start() - 80):hm.start()]):
                    found.append((hm, hm.group(1)))
            found.sort(key=lambda f: f[0].start())
        for m, helper in found:
            a_open = m.end() - 1
            a_close = match_brace(body, a_open, '(', ')')
            if helper:
                args = split_args(body[a_open + 1:a_close - 1])
                var = args[0] if args and re.fullmatch(r'(?:this\.)?[A-Za-z_$][\w$]*', args[0]) else ''  # the page it is handed
                method, call = helper, re.sub(r'\s+', ' ', body[m.start():a_close])
                loc = {'kind': 'helper', 'raw': call, 'expression': call, 'helper': helper}
            else:
                var, method = m.group(1), m.group(2)
                if var.endswith('.keyboard') or var in ('expect', 'test'):
                    continue
                loc = resolve_locator_call(method, body[a_open + 1:a_close - 1], consts)
            inside = [k for s, e, k in arg_spans if s < m.start() < e]
            in_filter = bool(inside) and inside[-1] == 'has'
            arg_spans.append((a_open, a_close, 'argument:' + method if helper else 'has'))
            chain, action, i = read_chain(body, a_close, consts, arg_spans)
            if action:
                action = {'method': action['method'], 'args': self._action_args(action['method'], action['rawArgs']), 'line': line_at(m.start()),
                          **({'tolerated': True} if action.get('tolerated') else {})}
            # waitForSelector and $ / $$ are themselves the action (a wait for a state, a presence query)
            if action is None and method in ('waitForSelector', '$', '$$'):
                action = {'method': 'waitFor' if method == 'waitForSelector' else 'query', 'args': dict(loc.get('options') or {}), 'line': line_at(m.start())}
                if method == 'waitForSelector' and 'state' not in action['args']:
                    action['args']['state'] = 'visible'
                if re.match(r'\s*\.\s*catch\s*\(', body[i:]):
                    action['tolerated'] = True
            left = body[max(0, m.start() - 80):m.start()]
            # `expect(page.locator(...)).toHaveText(...)` - the matcher is the action on an inline locator
            if action is None and re.search(r'expect(?:\.soft)?\(\s*$', left):
                ex, _ = expect_after(i)
                if ex:
                    action = {**ex, 'line': line_at(m.start())}
            # locator bound to a variable or a page-object field? `const x = page.locator(...)`, `this.x = page.locator(...)`
            bm = LOCATOR_BINDING.search(left)
            bound_name = (bm.group(1) or 'this.' + bm.group(2)) if bm else None
            # `this.items.getByRole(...)` inside a page object, `cartPage.items.getByTestId(...)` from a test: a locator chained from a field
            parts = var.split('.')
            recv, fname = (parts[0], parts[1]) if len(parts) == 2 else (None, None)
            field = None
            if recv in receivers and fname in self.class_fields_of(receivers[recv]):
                base = self.field_entry(receivers[recv], fname, consts)
                if base:
                    field = f"{receivers[recv][1]}.{fname}"
                    chain = base[1] + [{'method': method, 'locator': loc}] + chain
                    loc, var = base[0], base[2]
            page_var = 'this.' + var.split('.')[1] if var.startswith('this.') and var.count('.') >= 1 else var.split('.')[0]
            src = mod.tech_source(page_var)
            entry = {'method': method, 'locator': loc, 'chain': chain, 'pageVar': Module.page_name(page_var), 'technology': mod.tech_of(page_var),
                     'technologySource': src, 'technologyInferred': src not in ('origin', 'suite'), 'line': line_at(m.start()), '_span': (m.start(), i),
                     'actions': [action] if action else [], 'boundTo': bound_name, 'file': mod.path,
                     'owner': proc['name'], 'ownerId': proc['id'], 'ownerKind': proc['kind']}
            if field:
                entry['field'] = field
            if in_filter:
                entry['inFilter'] = True  # `filter({ has: page.locator(...) })` - describes a descendant of the outer control
            elif inside and inside[-1] == 'combine':
                entry['inFilter'] = True
                entry['operandOf'] = 'and/or'  # `a.and(b)`, `a.or(b)` - b qualifies or alternates a, rendered in a's chain
            elif inside and inside[-1].startswith('argument:'):
                entry['argumentOf'] = inside[-1].split(':', 1)[1]  # `dragTo(page.locator('#dst'))` - the drop target is a control
                entry['actions'].append({'method': 'targetOf', 'function': entry['argumentOf'], 'line': entry['line']})
            if var in bound:
                parent = out[bound[var]]
                entry['chainedFrom'] = parent['line']
                entry['_parent'] = bound[var]
                entry['technology'] = parent['technology']
            out.append(entry)
            if bound_name:
                bound[bound_name] = len(out) - 1
        # `for (const card of await cards.all())` - card is one match of cards
        aliases = {}
        for fm in FOR_OF_ALL.finditer(body):
            if fm.group(2) in bound:
                aliases[fm.group(1)] = bound[fm.group(2)]
        for e in out:
            if e['pageVar'] in aliases and 'chainedFrom' not in e:
                e['chainedFrom'] = out[aliases[e['pageVar']]]['line']
                e['_parent'] = aliases[e['pageVar']]
                e['technology'] = out[aliases[e['pageVar']]]['technology']
        # page-object fields acted on through `this.field` (inside the class) or `loginPage.field` (from a test): one entry per field per process
        field_refs = {}
        for recv, target in receivers.items():
            fields = mod.suite.class_fields_of(target)
            if not fields:
                continue
            for fm in re.finditer(r'(?<![\w$.])' + re.escape(recv) + r'\s*\.\s*([A-Za-z_$][\w$]*)\b(?!\s*\()', body):
                fname = fm.group(1)
                key = recv + '.' + fname
                if fname not in fields or key in bound or key in field_refs:
                    continue
                if re.match(r'\s*\.\s*(' + '|'.join(re.escape(x) for x in LOCATOR_METHODS[:-2]) + r')\s*\(', body[fm.end():]):
                    continue  # `this.items.getByTestId(...)` was read above as a locator chained from the field
                base = mod.suite.field_entry(target, fname, consts)
                if not base:
                    continue
                loc, chain, pvar, meth = base
                # `const row = this.items.filter({ hasText: productName })` - a refinement of the field, bound to a local the next lines act on
                more, action, _ = read_chain(body, fm.end(), consts, arg_spans)
                left = body[max(0, fm.start() - 80):fm.start()]
                bm = re.search(r'(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::\s*[^=]+?)?=\s*(?:await\s+)?$', left)
                acts = []
                if action:
                    acts.append({'method': action['method'], 'args': self._action_args(action['method'], action['rawArgs']), 'line': line_at(fm.start()),
                                 **({'tolerated': True} if action.get('tolerated') else {})})
                src = mod.tech_source(pvar)
                out.append({'method': meth, 'locator': loc, 'chain': chain + more, 'pageVar': Module.page_name(pvar), 'technology': mod.tech_of(pvar),
                            'technologySource': src, 'technologyInferred': src not in ('origin', 'suite'), 'line': line_at(fm.start()),
                            'actions': acts, 'boundTo': bm.group(1) if (bm and more) else key, 'file': mod.path, 'owner': proc['name'], 'ownerId': proc['id'], 'ownerKind': proc['kind'],
                            'field': f"{target[1]}.{fname}", 'fieldFile': target[0]})
                if bm and more:
                    bound[bm.group(1)] = len(out) - 1  # `row.getByRole(...)` further down chains from this refinement
                    for e in out:  # entries already read from `row.` (they came first in the main pass) chain from it too
                        if e['pageVar'] == bm.group(1) and 'chainedFrom' not in e:
                            e['chainedFrom'] = out[-1]['line']
                            e['_parent'] = len(out) - 1
                else:
                    field_refs[key] = len(out) - 1
        bound.update(field_refs)
        # `for (const row of await rows.all())`, `for (const row of await modal.locator('tbody tr').all())`: the loop variable is
        # each match of that locator in turn - its actions are the locator's, at position `each`
        loop_alias = {}
        for fm in re.finditer(r'for\s*(?:await\s*)?\(\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s+of\s+(?:await\s+)?', body):
            am = re.compile(r'\.\s*all\s*\(\s*\)\s*\)').search(body, fm.end(), body.find('{', fm.end()) if body.find('{', fm.end()) > 0 else len(body))
            if not am:
                continue
            src_expr = body[fm.end():am.start()].strip()
            if src_expr in bound:
                loop_alias[fm.group(1)] = bound[src_expr]
            else:
                hit = [k for k, e in enumerate(out) if fm.end() <= e.get('_span', (-1, -1))[0] < am.start()]
                if hit:
                    loop_alias[fm.group(1)] = hit[0]
        for e in out:
            if e['pageVar'] in loop_alias and 'chainedFrom' not in e:
                e['chainedFrom'] = out[loop_alias[e['pageVar']]]['line']
                e['_parent'] = loop_alias[e['pageVar']]
                e['technology'] = out[loop_alias[e['pageVar']]]['technology']

        def positions_at(j):
            """Positions read from index j (`.first()`, `.nth(i)`, `.last()` in a row) -> (list of 'nth(i)' texts, index past them)."""
            pos = []
            while True:
                pm = re.match(r'\s*\.\s*(first|last|nth)\s*\(', body[j:])
                if not pm:
                    return pos, j
                p_open = j + pm.end() - 1
                p_close = match_brace(body, p_open, '(', ')')
                pos.append(pm.group(1) + '(' + re.sub(r'\s+', ' ', body[p_open + 1:p_close - 1].strip()) + ')')
                j = p_close

        action_rx = re.compile(r'\s*\.\s*(' + '|'.join(sorted(ACTION_METHODS)) + r')\s*\(')
        # actions through bound variables: `x.click()`, `boxes.nth(1).setChecked(true)`, `await expect(x).toBeVisible()`, `x.waitFor(...)`,
        # the loop variable of a `for … of x.all()`, a variable bound to a position of one (`const second = rows.nth(1)`: its
        # actions are the locator's, at that position), and helper calls receiving x
        at_position = []
        for pm in re.finditer(r'(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:await\s+)?([A-Za-z_$][\w$.]*)\s*((?:\.\s*(?:first|last|nth)\s*\([^()]*\)\s*)+)(?=[;\n])', body):
            if pm.group(2) in bound and pm.group(1) not in bound:
                at_position.append((pm.group(1), bound[pm.group(2)], [re.sub(r'\s+', ' ', q) for q in re.findall(r'(?:first|last|nth)\s*\([^()]*\)', pm.group(3))]))
        for var, idx, pre in ([(v, i, []) for v, i in bound.items()] + [(v, i, [f'each({v})']) for v, i in loop_alias.items()]
                              + at_position):
            each = bool(pre)
            vr = re.escape(var)
            for vm in re.finditer(r'(?<![\w$.])' + vr + r'(?![\w$])', body):
                pos, j = positions_at(vm.end())
                am = action_rx.match(body, j)
                if not am:
                    continue
                c_open = am.end() - 1
                c_close = match_brace(body, c_open, '(', ')')
                act = {'method': am.group(1), 'args': self._action_args(am.group(1), body[c_open + 1:c_close - 1]), 'line': line_at(vm.start())}
                if pos or pre:
                    act['position'] = pre + pos
                if re.match(r'\s*\.\s*catch\s*\(', body[c_close:]) or re.match(r'\s*\.\s*then\s*\([^)]*\)\s*\.\s*catch', body[c_close:]):
                    act['tolerated'] = True
                add_action(idx, act)
            for em in re.finditer(r'expect(?:\.soft)?\(\s*' + vr + r'(?![\w$])', body):
                pos, j = positions_at(em.end())
                tm = re.compile(r'\s*(?:,[^)]*)?\)\s*(\.not)?\s*\.\s*(to\w+)\s*\(').match(body, j)
                if not tm:
                    continue
                c_open = tm.end() - 1
                c_close = match_brace(body, c_open, '(', ')')
                act = {'method': 'expect', 'matcher': ('not.' if tm.group(1) else '') + tm.group(2),
                       'args': self.safe('', re.sub(r'\s+', ' ', body[c_open + 1:c_close - 1].strip())), 'line': line_at(em.start())}
                if 'expect.soft' in body[em.start():em.start() + 12]:
                    act['kind'] = 'soft'
                if pos or pre:
                    act['position'] = pre + pos
                add_action(idx, act)
            if '.' in var or each:
                continue  # a page-object field is not passed around by name
            for hm in re.finditer(r'(?<![\w.$])([A-Za-z_$][\w$]*)\s*\(([^;]*?\b' + vr + r'\b[^;]*?)\)', body):
                if hm.group(1) not in ('expect', 'if', 'while', 'for', 'switch', 'catch', 'return', 'await', 'async', 'Promise', 'console', 'race', 'all', 'Number', 'String')                         and hm.group(1) not in ACTION_METHODS:
                    add_action(idx, {'method': 'passedTo', 'function': hm.group(1), 'line': line_at(hm.start())})
        # one action once: a field reached both through its reference and through the bound-variable scan is read twice
        for e in out:
            seen, acts = set(), []
            for a in sorted(e['actions'], key=lambda a: a['line']):
                k = json.dumps({kk: a.get(kk) for kk in ('method', 'matcher', 'line', 'position', 'args', 'function')}, sort_keys=True, default=str)
                if k not in seen:
                    seen.add(k)
                    acts.append(a)
            e['actions'] = acts
        # the locator a chained one hangs on (`row.getByRole(…)`, `picker.locator(…)`, `card.locator(…)` of a loop): its scope
        def parent_of(k, depth=0):
            e = out[k]
            pk = e.get('_parent')
            if pk is None or pk == k or depth > 5:
                return None
            pe = out[pk]
            return {'locator': pe['locator'], 'chain': pe['chain'], 'line': pe['line'], **({'field': pe['field']} if pe.get('field') else {}),
                    **({'parent': parent_of(pk, depth + 1)} if parent_of(pk, depth + 1) else {})}
        for k, e in enumerate(out):
            par = parent_of(k)
            if par:
                e['parent'] = par
        # a locator assigned to `this.x` in a constructor is the page object's field x - the same control its methods act on
        is_ctor = proc['kind'] == 'function' and proc.get('method') == 'constructor'
        for e in out:
            if is_ctor and not e.get('field') and (e.get('boundTo') or '').startswith('this.'):
                e['field'] = f"{proc['class']}.{e['boundTo'][5:]}"
            if e.get('field') and not e.get('fieldDoc'):
                d = self.field_doc(*e['field'].split('.', 1))
                if d:
                    e['fieldDoc'] = d
            pv = self.parameter_values(proc, body, e)
            if pv:
                e['parameterValues'] = pv
        for e in out:
            e.pop('_span', None)
            e.pop('_parent', None)
        return out

    def locator_helpers(self, mod):
        """The functions a module calls by name that hand back a locator, its own and the ones it imports -> {local name: function}."""
        out = {f['name']: f for f in mod.functions if f.get('returnsLocator') and f['kind'] != 'method'}
        for local, (tmod, exported) in mod.imports.items():
            name = exported if exported != 'default' else local
            f = next((g for g in self.modules[tmod].functions if g['name'] == name and g.get('returnsLocator') and g['kind'] != 'method'), None) \
                if tmod in self.modules else None
            if f:
                out[local] = f
        return out

    def field_doc(self, cls, fname):
        for m in self.modules.values():
            f = m.class_fields.get(cls, {}).get(fname)
            if f and f.get('doc'):
                return f['doc']
        return None

    def visible_constants(self, mod):
        """Module-level constants a module can name: its own and the ones it imports -> {local name: constant}."""
        out = dict(mod.constants)
        for local, (tmod, exported) in mod.imports.items():
            if tmod in self.modules and exported in self.modules[tmod].constants:
                out[local] = self.modules[tmod].constants[exported]
        return out

    def parameter_values(self, proc, body, e):
        """The values a run-time part of a locator (`getByTestId(testId)`, `td:nth-child(${column})`) takes."""
        params = list(e['locator'].get('parameters') or [])
        for c in e['chain']:  # `.side_categories` >> getByRole('link', { name: category }): a chained locator's parts too
            params += [q for q in (c.get('locator') or {}).get('parameters') or [] if q not in params]
        return self.values_of(proc, body, params, (e.get('_span') or (None,))[0])

    def checkpoint_values(self, proc, cp):
        """The values the names in an assertion's expected text take when they are parameters of the function holding it
        (`toHaveText(category)` in `openCategory(page, category)`)."""
        mod, o = proc['_mod'], proc['_obj']
        names = re.findall(r'(?<![\w$.])([A-Za-z_$][\w$]*)(?![\w$(])', re.sub(r'([\'"`]).*?\1', '', cp['expected']))
        return self.values_of(proc, mod.code[o['start']:o['end']], list(dict.fromkeys(names)), None)

    def values_of(self, proc, body, params, pos, as_written=False):
        """For each name: the arguments at the call sites of the local function (holding `pos`) or of the function / method
        that receives it as a parameter, each as written and resolved (`'subtotal-label'`, `<DUE_COLUMN>=4`) ->
        {name: [{value, at}]} or None."""
        out = {}

        def args_at(code, open_idx):
            return split_args(code[open_idx + 1:match_brace(code, open_idx, '(', ')') - 1])

        def resolved(arg, m):
            consts = dict(self.consts)
            consts.update({k: c['value'] for k, c in self.visible_constants(m).items()})
            return fmt_value(parse_value(arg, consts))
        for pn in params:
            if not re.fullmatch(r'[A-Za-z_$][\w$]*', pn):
                continue
            vals = []
            for lm in re.finditer(r'(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\(([^)]*)\)\s*(?::[^=]+?)?=>\s*', body):
                b_end = match_brace(body, lm.end(), '{', '}') if body[lm.end():lm.end() + 1] == '{' else len(body)
                names = [re.split(r'[?:=]', a)[0].strip() for a in split_args(lm.group(2))]
                if pos is not None and lm.end() <= pos < b_end and pn in names:
                    for cm in re.finditer(r'(?<![\w$.])' + re.escape(lm.group(1)) + r'\s*\(', body):
                        a = args_at(body, cm.end() - 1)
                        if names.index(pn) < len(a):
                            vals.append({'value': a[names.index(pn)] if as_written else resolved(a[names.index(pn)], proc['_mod']),
                                         'at': f"{proc['file']}:{proc['_obj']['bodyLine'] + body.count(chr(10), 0, cm.start())}"})
            names = param_names(proc['_obj'].get('params', []))
            if not vals and pn in names:
                short = proc['name'].split('.')[-1]
                for q in self.processes:
                    for c in q['calls']:
                        if c['calleeId'] != proc['id']:
                            continue
                        code = q['_mod'].code
                        called = [short] + [a for a, (t, e) in q['_mod'].imports.items() if t == proc['_mod'].path and e == short and a != short]
                        starts = [0] + [k + 1 for k, ch in enumerate(code) if ch == chr(10)]
                        for ln in sorted(set(c.get('lines', [c['line']]))):  # every call site on the line: `all([f(a), f(b)])` is two
                            if ln - 1 >= len(starts):
                                continue
                            for cm in re.compile(r'(?<![\w$])(?:' + '|'.join(map(re.escape, called)) + r')\s*\(').finditer(code, starts[ln - 1], starts[ln] if ln < len(starts) else len(code)):
                                a = args_at(code, cm.end() - 1)
                                if names.index(pn) < len(a):
                                    vals.append({'value': a[names.index(pn)] if as_written else resolved(a[names.index(pn)], q['_mod']), 'at': f"{q['file']}:{ln}"})
            if vals:
                out[pn] = vals
        return out or None

    def receivers(self, proc):
        """Names inside a process body that hold a page object: `this` in a method, fixtures that provide one, `const x = new X(…)`,
        and parameters typed with a class. -> {name: (module path, class name)}."""
        mod, o = proc['_mod'], proc['_obj']
        body = mod.code[o['start']:o['end']]
        out = {}
        if proc['kind'] == 'function' and o.get('class'):
            out['this'] = (mod.path, o['class'])
        for d in proc.get('deps', []):
            f = self._pick_fixture([p for p in self.processes if p['kind'] == 'fixture' and p['name'] == d], mod)
            if f and f.get('provides'):
                out[d] = f['provides']
        for nm in NEW_CLASS.finditer(body):
            if nm.group('var'):
                target = self.resolve_class(mod, nm.group('cls'))
                if target:
                    out[nm.group('var')] = target
        for p in o.get('params', []):
            tm = TYPED_PARAM.search(p)
            if tm:
                target = self.resolve_class(mod, tm.group(2))
                if target:
                    out[tm.group(1)] = target
        for am in re.finditer(r'(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*:\s*([A-Za-z_$][\w$]*)\s*=', body):
            target = self.resolve_class(mod, am.group(2))
            if target:
                out.setdefault(am.group(1), target)
        return out

    def resolve_class(self, mod, name):
        """A class name used in a module -> (module path, class name), through the module's own classes or its imports."""
        if any(c['name'] == name for c in mod.classes):
            return (mod.path, name)
        if name in mod.imports:
            tmod, exported = mod.imports[name]
            if tmod in self.modules:
                cname = exported if exported not in ('default', '*') else name
                if any(c['name'] == cname for c in self.modules[tmod].classes):
                    return (tmod, cname)
        return None

    def const_doc(self, dotted):
        for m in self.modules.values():
            if m.const_docs.get(dotted):
                return m.const_docs[dotted]
        return None

    def class_fields_of(self, target):
        return self.modules[target[0]].class_fields.get(target[1], {}) if target and target[0] in self.modules else {}

    def field_entry(self, target, field, consts):
        return self.modules[target[0]].field_locator(target[1], field, consts) if target and target[0] in self.modules else None

    def _action_args(self, meth, args):
        """An action's argument text -> {value, options, expression?, by?} for the typing and choosing actions, the parsed
        options object for the others, {'raw': full text} otherwise. Nothing is cut; constants in options resolve."""
        a = args.strip()
        consts = self.consts
        if meth in ('fill', 'type', 'pressSequentially', 'press', 'dispatchEvent', 'selectOption', 'setChecked'):
            parts = split_args(a)
            val = parts[0] if parts else ''
            q = js_string(val)
            if q is not None and val.startswith('`') and '${' in val:
                q = None  # a template with run-time parts: an expression, rendered as written
            shown = q if q is not None else re.sub(r'\s+', ' ', val)
            if TYPED_SECRET.search(val):
                shown = '***' if q is not None else val  # an expression like `creds.password` stays visible, a literal never
            out = {'value': self.safe(meth, shown), 'options': parse_options(parts[1], consts) if len(parts) > 1 else {}}
            if q is None and val:
                out['expression'] = True  # `fill(user)`: a parameter or variable, not the typed text - rendered as <user>
            if meth == 'selectOption' and val.startswith('{'):
                # `selectOption({ label: 'Option 2' })` / `{ value: '2' }` / `{ index: 1 }` - which property of the option matches
                opt = parse_options(val, consts)
                by = next((k for k in ('label', 'value', 'index') if k in opt), None)
                if by:
                    v = opt[by]
                    out['value'] = v if not isinstance(v, dict) else v.get('expression', fmt_value(v))
                    out['expression'] = isinstance(v, dict)
                    out['by'] = by
            elif meth == 'selectOption' and val.startswith('['):
                out['value'] = [js_string(p) if js_string(p) is not None else p for p in split_args(val[1:-1])]
                out.pop('expression', None)
                out['by'] = 'value or label'
            elif meth == 'selectOption' and val:
                out['by'] = 'value or label'  # a string matches an option's value or its label
            return out
        if meth in ('waitFor', 'isVisible', 'isHidden', 'click', 'dblclick', 'hover', 'check', 'uncheck', 'screenshot', 'tap', 'focus', 'clear',
                    'innerText', 'textContent', 'inputValue', 'count', 'isChecked', 'isEnabled', 'isDisabled', 'isEditable') and (not a or a.startswith('{')):
            return parse_options(a, consts) if a else {}
        return {'raw': re.sub(r'\s+', ' ', a)} if a else {}

    def in_page_queries(self, proc):
        mod, o = proc['_mod'], proc['_obj']
        body = mod.code[o['start']:o['end']]
        out = []
        for m in IN_PAGE_QUERY.finditer(body):
            out.append({'selector': m.group(3), 'all': bool(m.group(1)), 'line': o['bodyLine'] + body.count('\n', 0, m.start()),
                        'parsed': parse_selector(m.group(3))})
        return out

    def checkpoints(self, proc):
        """Every `expect(...)` / `expect.soft(...)` / `expect.poll(...)` in a process body: line, subject, matcher, expected value
        and matcher options in full (secrets masked). The Source Map's Checkpoints row is built from these."""
        mod, o = proc['_mod'], proc['_obj']
        body = mod.code[o['start']:o['end']]
        out = []
        for m in EXPECT_CALL.finditer(body):
            s_open = m.end() - 1
            s_close = match_brace(body, s_open, '(', ')')
            subject = re.sub(r'\s+', ' ', body[s_open + 1:s_close - 1].strip())
            # `.not`, `.rejects`, `.resolves` before the matcher: `expect(call()).rejects.toThrow('…')` asserts the call fails
            mm = re.match(r'((?:\s*\.\s*(?:not|rejects|resolves))*)\s*\.\s*(to\w+)\s*\(', body[s_close:])
            if not mm:
                continue
            matcher, a_open = ''.join(f"{w}." for w in re.findall(r'\w+', mm.group(1))) + mm.group(2), s_close + mm.end() - 1
            a_close = match_brace(body, a_open, '(', ')')
            expected = re.sub(r'\s+', ' ', body[a_open + 1:a_close - 1].strip())
            kind = 'soft' if '.soft' in m.group(0) else 'poll' if '.poll' in m.group(0) else None
            out.append({'line': o['bodyLine'] + body.count('\n', 0, m.start()), 'soft': kind == 'soft', 'subject': self.safe('', subject),
                        'matcher': matcher, 'expected': self.safe('', expected), **({'kind': kind} if kind else {})})
        return out

    def keyboard(self, proc):
        mod, o = proc['_mod'], proc['_obj']
        body = mod.code[o['start']:o['end']]
        out = []
        for m in KEYBOARD.finditer(body):
            a_open = m.end() - 1
            a_close = match_brace(body, a_open, '(', ')')
            args = split_args(body[a_open + 1:a_close - 1])
            keys = args[0] if args else ''
            out.append({'pageVar': m.group(1), 'method': m.group(2), 'keys': js_string(keys) if js_string(keys) is not None else keys,
                        **({'options': parse_options(args[1], self.consts)} if len(args) > 1 else {}),
                        'line': o['bodyLine'] + body.count('\n', 0, m.start()), 'technology': mod.tech_of(m.group(1)), 'technologySource': mod.tech_source(m.group(1))})
        return out

    def facts(self, proc):
        """Cheap per-process counts and lists the cards and profile print."""
        mod, o = proc['_mod'], proc['_obj']
        body = mod.code[o['start']:o['end']]
        env = {n1 or n2 for n1, n2 in ENV_REF.findall(body)}
        # a module-level constant read in the body (`TERM`, `QUICK = process.env.X === 'true'`) brings the environment
        # variables its initialiser reads with it, whatever the value's shape
        consts_used = {name: c for name, c in self.visible_constants(mod).items() if re.search(r'(?<![\w$.])' + re.escape(name) + r'(?![\w$])', body)}
        env |= {e for c in consts_used.values() for e in c.get('env', ())}
        env = sorted(env)
        # a timer inside Promise.race([...]) bounds a wait ("at most 10 s"); only a timer outside one is a pause
        races = [(m.end() - 1, match_brace(body, m.end() - 1, '(', ')')) for m in re.finditer(r'Promise\.race\s*\(', body)]
        pauses = [int((m.group(1) or m.group(2)).replace('_', '')) for m in WAIT_TIMEOUT.finditer(body) if not any(a <= m.start() < e for a, e in races)]
        waits = sum(pauses)
        modifiers = test_modifiers(body, o['bodyLine'], self.consts)
        navs = navigation_calls(body, o['bodyLine'], self.consts)
        dialogs = []
        for dm in DIALOG.finditer(body):
            h_start = dm.end()
            h_end = body.find('\n', h_start)
            handler = body[h_start:body.find('\n', body.find('\n', h_end + 1) + 1) if h_end > 0 else len(body)]  # the handler's first lines
            am = re.search(r'\.accept\(\s*([^)]*)\)', handler)
            dialogs.append({'line': o['bodyLine'] + body.count('\n', 0, dm.start()), 'pageVar': dm.group(1), 'once': dm.group(2) == 'once',
                            'action': 'accept' if am else 'dismiss' if '.dismiss(' in handler else 'handler',
                            'text': (js_string(am.group(1)) if am and am.group(1).strip() else None)})
        f = {'envVars': env, 'sensitiveEnv': [e for e in env if SENSITIVE.search(e)],
             'ifs': len(re.findall(r'(?<![\w$])if\s*\(', body)), 'loops': len(re.findall(r'(?<![\w$])(for|while)\s*\(', body)),
             'doWhiles': len(re.findall(r'(?<![\w$])do\s*\{', body)),  # the loop tests after its body: at least one pass
             'settles': [re.sub(r'\s+', ' ', m.group(1).strip()) or 'load' for m in re.finditer(r'\.waitForLoadState\(([^)]*)\)', body)],
             'tries': len(re.findall(r'(?<![\w$])try\s*\{', body)), 'catches': len(re.findall(r'(?<![\w$])catch\s*[({]', body)),
             'races': len(re.findall(r'Promise\.race\(', body)), 'toleratedFailures': len(re.findall(r'\.catch\(\s*\(\)\s*=>', body)),
             'expects': [m.group(1) for m in EXPECT_MATCHERS.finditer(body) if MATCHER_NAME.match(m.group(1)) and 'expect' in body[max(0, m.start() - 200):m.start()]],
             'skips': [{'call': mo['call'], 'condition': mo['args'][0] if mo['args'] else None, 'reason': mo.get('reason')} for mo in modifiers if mo['call'].endswith(('.skip', '.fixme'))]
                      + [{'helper': m.group(1), 'args': re.sub(r'\s+', ' ', m.group(2).strip())} for m in SKIP_HELPER.finditer(body) if m.group(1) not in ('test.skip', 'testInfo.skip')],
             'modifiers': modifiers,
             'steps': [m.group(2) for m in STEP_CALL.finditer(body)],
             'dialogs': dialogs,
             'routes': [{'pattern': re.sub(r'\s+', ' ', m.group('pattern').strip()), 'action': ('abort' if '.abort(' in body[m.end():m.end() + 200] else 'fulfill' if '.fulfill(' in body[m.end():m.end() + 300] else 'continue')}
                        for m in ROUTE_CALL.finditer(body)],
             'fixedWaitsMs': waits, 'fixedWaits': len(pauses),
             'evaluates': len(re.findall(r'\.evaluate(?:All)?\(', body)), 'storeWrites': len(STORE_WRITE.findall(body)),
             'storeReads': len(STORE_READ.findall(body)) - len(STORE_WRITE.findall(body)),
             'styleInjections': len(re.findall(r'\.addStyleTag\(|\.addScriptTag\(|\.addInitScript\(', body)),
             'injections': [re.sub(r'\s+', ' ', body[im.end():match_brace(body, im.end() - 1, '(', ')') - 1].strip())
                            for im in re.finditer(r'\.(?:addStyleTag|addScriptTag|addInitScript)\s*\(', body)],
             'constants': {name: fmt_value(c['value']) for name, c in consts_used.items()},
             'evidence': sorted({m.group(0).strip('( :') for m in EVIDENCE.finditer(body)}),
             'externalProcesses': [self.safe('', (js_string(m.group(2)) or m.group(2))) for m in EXTERNAL_PROCESS.finditer(body)],
             'urls': sorted({self.safe('', u) for u in URL_LITERAL.findall(body)}),
             'gotos': [n['url'] + (f", {fmt_value(n['options'])}" if n.get('options') else '') for n in navs if n['kind'] == 'goto'],
             'urlWaits': [n['url'] + (f", {fmt_value(n['options'])}" if n.get('options') else '') for n in navs if n['kind'] == 'waitForURL'],
             'launches': [m.group(1) for m in LAUNCH.finditer(body)],
             'reloads': len(re.findall(r'\.reload\(', body)), 'fileWrites': len(re.findall(r'writeFileSync\(', body)), 'fileReads': len(re.findall(r'readFileSync\(', body)),
             'throws': len(re.findall(r'(?<![\w$])throw\s+', body)), 'fetches': len(re.findall(r'(?<![\w$])fetch\(', body)),
             'lines': o['endLine'] - o['line'] + 1}
        return f


# ----------------------------------------------------------------------------------------------------------------------
# The text renderings (profile, cards, dump, the .md catalogs) print a value as it reads. Python's repr and JSON escape
# it - a selector `[data-test="x"]` reads `[data-test=\"x\"]`, a path `C:\A` reads `C:\\A` - and a reader copies the
# escaped form. The JSON outputs keep JSON's escapes: a JSON reader decodes them.
INVISIBLE = re.compile(r'[^\x20-\x7e]')
INVISIBLE_OR_ESCAPE = re.compile(r'[^\x20-\x7e]|\\(?=u[0-9A-Fa-f]{4})')


def visible(s, source=False):
    """`s` with every character a reader cannot see - line breaks, tabs, format characters, spaces other than U+0020 -
    written as \\uXXXX: each is part of the value, and a line break printed as it is would split the rendering's line.
    A backslash before `u` and four hex digits is written \\u005C, so that every \\uXXXX shown is one character -
    except in text the source writes (`source`: a template), whose \\uXXXX is TypeScript's own escape of that character."""
    return (INVISIBLE if source else INVISIBLE_OR_ESCAPE).sub(
        lambda m: f"\\u{ord(m.group()):04X}" if m.group() == '\\' or unicodedata.category(m.group())[0] in 'CZ' else m.group(), s)


def lit(s):
    """A string value in the renderings' double quotes, `visible`, nothing escaped."""
    return f'"{visible(s)}"'


def text_json(v):
    """A structure in JSON's layout with every string as `lit` writes it: a JSON object printed in a text view."""
    if isinstance(v, str):
        return lit(v)
    if isinstance(v, dict):
        return '{' + ', '.join(f"{lit(str(k))}: {text_json(x)}" for k, x in v.items()) + '}'
    if isinstance(v, (list, tuple)):
        return '[' + ', '.join(text_json(x) for x in v) + ']'
    return json.dumps(v)


def text_repr(v, nested=False):
    """What an f-string prints for `v`, nothing escaped: a string as it is; a list, tuple or dict in Python's layout
    with each string in the quotes repr chooses; `visible` throughout."""
    if isinstance(v, str):
        q = ('"' if "'" in v and '"' not in v else "'") if nested else ''
        return q + visible(v) + q
    if isinstance(v, dict):
        return '{' + ', '.join(f"{text_repr(k, True)}: {text_repr(x, True)}" for k, x in v.items()) + '}'
    if isinstance(v, list):
        return '[' + ', '.join(text_repr(x, True) for x in v) + ']'
    if isinstance(v, tuple):
        return '(' + ', '.join(text_repr(x, True) for x in v) + (',' if len(v) == 1 else '') + ')'
    return repr(v)


def fmt_value(v):
    """A parsed value (parse_value) as compact source-like text, nothing omitted: "text", /pattern/flags, 5000, true,
    [..], {key: value}, <expression> (with =value for a resolved constant), a nested locator in its own rendering."""
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if v is None:
        return 'null'
    if isinstance(v, (int, float)):
        return json.dumps(v)
    if isinstance(v, str):
        return lit(v)
    if isinstance(v, list):
        return '[' + ', '.join(fmt_value(i) for i in v) + ']'
    if isinstance(v, dict):
        if set(v) == {'regex'}:
            r = v['regex']
            return f"/{r['pattern']}/{r.get('flags', '')}" if isinstance(r, dict) else str(r)
        if 'locator' in v and isinstance(v['locator'], dict):
            return fmt_locator({'locator': v['locator'], 'chain': v.get('chain') or []}, None)
        if 'template' in v:
            return visible(v['template'], source=True)
        if 'spread' in v and len(v) == 1:
            return '...' + fmt_value(v['spread'])
        if 'expression' in v:
            return f"<{v['expression']}>" + (f"={fmt_value(v['value'])}" if 'value' in v else '')
        return '{' + ', '.join(f"{k}: {fmt_value(x)}" for k, x in v.items()) + '}'
    return str(v)


def fmt_modifiers(mods):
    return '[' + '; '.join(f"L{m['line']} {m['call']}({', '.join(m['args'])})" for m in mods) + ']'


def fmt_details(t, x):
    """The details objects that govern a test (`{ tag, annotation, lock }`): each enclosing describe's, outermost
    first, then the test's own - '' when the source writes none."""
    parts = [f"`{d}` {fmt_value(v)}" for d, v in zip(t['describe'], t.get('describeDetails') or []) if v is not None]
    parts += [f"test {fmt_value(t['details'])}"] if t.get('details') is not None else []
    return f" details=[{x.safe('', '; '.join(parts))}]" if parts else ''


def parse_error_line(rel, err):
    """What every command says about a module the parser could not read: its objects are in no rendering."""
    return (f"PARSE ERROR {rel}: {err} — not parsed: its tests, fixtures, functions and constants, and every call edge to them, "
            f"are missing from every rendering; read the file directly and report it for the pack")


def param_names(params):
    """A function's parameter names as declared: `private readonly page: Page` -> `page`, `user = 'a'` -> `user`."""
    return [re.split(r'[?:=]', re.sub(r'^(?:(?:public|private|protected|readonly)\s+)*', '', a))[0].strip() for a in params]


def secret_parts(v, decoded=False):
    """A collected literal's secret forms: its literal parts (a template's `Tpl-${env}-Pass9921` cut at `${...}`) as
    written and as their value, and each coded line of a part over several lines (a rendering prints the lines apart or
    joined by a space); a part of 3 characters or fewer, an auth scheme alone or a selector of the credential's field
    holds none. A decoded value (a data file's string) is taken as it is: it holds no `${...}` and no escape."""
    return {form for chunk in ([v] if decoded else TEMPLATE_PART.split(v))
            for part in {chunk, *(line.strip() for line in chunk.splitlines() if '\n' in chunk and CODED_SECRET.search(line))}
            if len(part) > 3 and not AUTH_SCHEME.fullmatch(part) and not CREDENTIAL_SELECTOR.match(part)
            for form in ((part,) if decoded else (part, js_text(part)))}


def credential_values(v, key=''):
    """The strings under a credential-named key anywhere in a parsed data file."""
    if isinstance(v, dict):
        return [s for k, x in v.items() for s in credential_values(x, k)]
    if isinstance(v, list):
        return [s for x in v for s in credential_values(x, key)]
    return [v] if isinstance(v, str) and key and SENSITIVE.search(key) else []


def mask_record(v, key=''):
    """A data record with the values of credential-named keys masked (an expression - a reference to a variable or an
    environment read - stays visible: it names where the secret comes from, not the secret)."""
    if isinstance(v, dict) and not ('expression' in v and set(v) <= {'expression', 'env', 'default', 'value'}):
        return {k: mask_record(x, k) for k, x in v.items()}
    if isinstance(v, list):
        return [mask_record(x, key) for x in v]
    if key and SENSITIVE.search(key) and not isinstance(v, dict) and v not in (None, ''):
        return '***'
    return v


def fmt_locator(e, x):
    loc = e['locator']
    if loc['kind'] == 'role':
        s = f"role={loc['role']}"
        if loc.get('value') is not None:
            s += f" name={lit(loc['value'])}"
        elif loc.get('regex'):
            s += f" name={fmt_value({'regex': loc['regex']})}"
    elif loc.get('kind') in ('text', 'label', 'placeholder', 'title', 'alt', 'testid'):
        v = loc.get('value')
        s = f"{loc['kind']}=" + (lit(v) if v is not None else (fmt_value({'regex': loc['regex']}) if loc.get('regex') else str(loc.get('expression'))))
    elif loc.get('kind') == 'helper':
        s = f"<{loc['expression']}>"  # the locator the helper hands back: the helper's own card shows how it finds the control
    else:
        s = lit(loc['selector']) if loc.get('selector') is not None else f"EXPR {loc.get('expression')}"
        if loc.get('frame'):
            s = 'frame ' + s
    if loc.get('exact') is not None and loc['kind'] != 'selector':
        s += ' exact' if loc['exact'] is True else f" exact={fmt_value(loc['exact'])}"
    extra = {k: v for k, v in (loc.get('options') or {}).items() if k not in ('name', 'exact')}
    if extra:
        s += ' ' + fmt_value(extra)
    if loc.get('parameters'):
        pv = e.get('parameterValues') or {}
        s += ' parameters=[' + ', '.join(pn + (' in ' + ' | '.join(dict.fromkeys(v['value'] for v in pv[pn])) if pn in pv else '') for pn in loc['parameters']) + ']'
    if e.get('parent'):
        s = fmt_locator(e['parent'], x) + ' >> ' + s
    for c in e.get('chain', []):
        if c.get('method') in LOCATOR_METHODS and 'locator' in c:
            s += f" >> {c['method']}({fmt_locator({'locator': c['locator'], 'chain': [], 'parameterValues': e.get('parameterValues')}, x)})"
        elif 'locator' in c:
            s += f".{c['method']}({fmt_locator({'locator': c['locator'], 'chain': c.get('locatorChain') or []}, x)})"
        elif c.get('options'):
            s += f".{c['method']}({fmt_value(c['options'])})"
        elif 'index' in c:
            s += f".{c['method']}({fmt_value(c['index'])})"
        else:
            s += f".{c['method']}({c.get('args', '')})"
    return s


def fmt_action(a, x):
    pos = ''.join(f".{p}" for p in a.get('position') or [])
    pos = (pos[1:] + '.') if pos else ''
    if a['method'] == 'expect':
        return f"{pos}expect.{a['matcher']}({a.get('args', '')})" + (f" [{a['kind']}]" if a.get('kind') else '')
    if a['method'] == 'passedTo':
        return f"-> {a['function']}()"
    if a['method'] == 'targetOf':
        return f"target of {a['function']}()"
    args = a.get('args') or {}
    if 'value' in args:
        v = args['value']
        shown = '<' + str(v) + '>' if args.get('expression') else fmt_value(v)
        opts = args.get('options') or {}
        s = f"{pos}{a['method']}({shown}" + (f", {fmt_value(opts)}" if opts else '') + ')'
    elif 'raw' in args:
        s = f"{pos}{a['method']}({args['raw']})"
    elif args:
        s = f"{pos}{a['method']}({fmt_value(args)})"
    else:
        s = f"{pos}{a['method']}()"
    if isinstance(args, dict) and args.get('by'):
        s += f" by {args['by']}"
    if a.get('tolerated'):
        s += ' [failure tolerated]'
    return s


def profile(x: Suite):
    L = []
    pr = L.append
    pk = x.package
    pr(f"## SUITE {x.root}")
    pr(f"package={pk.get('name')} version={pk.get('version')} description={text_json(pk.get('description'))}")
    deps = {**(pk.get('dependencies') or {}), **(pk.get('devDependencies') or {})}
    pr(f"@playwright/test={deps.get('@playwright/test')} electron={deps.get('electron')} other deps={sorted(k for k in deps if k not in ('@playwright/test', 'electron'))}")
    pr(f"config={x.config['raw']} default technology={x.default_technology} ({'the suite launches an Electron application' if x.default_technology == 'electron' else 'pages run in a Playwright-driven browser'})")
    pr(f"source files={len(x.files)} env files={text_repr(x.env_files)} data files={len(x.data_files)}")
    if pk.get('scripts'):
        pr(f"package scripts (entry points; `--grep @tag` / `--project` select tests): {text_json(pk['scripts'])}")
    pr("\n## CONFIG")
    c = x.config
    top = c.get('object') or {}
    pr(f"  testDir={fmt_value(c.get('testDir'))} timeout={fmt_value(c.get('timeout'))} (per test; Playwright default 30000) retries={fmt_value(c.get('retries'))} "
       f"workers={fmt_value(c.get('workers'))} fullyParallel={fmt_value(c.get('fullyParallel'))} reporter={fmt_value(top.get('reporter'))}")
    pr(f"  expect={fmt_value(top.get('expect'))} (assertion defaults; expect.timeout default 5000)")
    pr(f"  use={fmt_value(c['use'])} (actionTimeout / navigationTimeout default 0 = bounded only by the test timeout)")
    rest = {k: v for k, v in top.items() if k not in ('testDir', 'timeout', 'retries', 'workers', 'fullyParallel', 'reporter', 'expect', 'use', 'projects')}
    if rest:
        pr(f"  other settings: {fmt_value(rest)}")
    pr(f"  environment switches read by the config: {c.get('envSwitches')}")
    pr("  projects (every setting the project states, `use` included; unset = the top-level value; then the files it selects):")
    for p in c['projects']:
        stated = {k: v for k, v in p.items() if v is not None and v != [] and not k.startswith('_')}
        if p.get('_built'):
            pr(f"    {' '.join(f'{k}={v}' for k, v in stated.items())} | files not read: the spread builds its projects at run time")
            continue
        files = [f for f in x.files if x.project_label(p) in x.projects_of(f)]
        pr(f"    {' '.join(f'{k}={v if k == 'spread' else fmt_value(v)}' for k, v in stated.items())} | files {len(files)}: {text_repr(files)}")
    pr("\n## FILES (kind: path - tests / fixtures / functions / classes / lines)")
    for kind in ('config', 'setup', 'fixture', 'page-object', 'helper', 'spec', 'unit'):
        for rel in x.files:
            m = x.modules.get(rel)
            if m and m.kind == kind:
                pr(f"  {kind}: {rel} - tests={len(m.tests)} fixtures={len(m.fixtures)} functions={len(m.functions)} classes={len(m.classes)} lines={len(m.lines)}")
    for rel, err in x.parse_errors:
        pr(f"  {parse_error_line(rel, err)}")
    pr(f"  data: {text_repr(x.data_files)}")
    pr("\n## TESTS (spec: describe > title (id) [projects] {modifier}; `parametrised by TABLE` = one test per row of that data table)")
    for p in x.processes:
        if p['kind'] == 'test':
            t = p['_obj']
            pr(f"  {p['file']}: `{p['fullTitle']}` ({p['id']}) {text_repr(p['projects'])}{' ' + p['modifier'] if p['modifier'] else ''}"
               + fmt_details(t, x) + (f" parametrised by {t.get('dataTable') or 'a template title'}" if t.get('parametrised') else '')
               + (f" governed by {fmt_modifiers(t['scopeModifiers'])}" if t.get('scopeModifiers') else ''))
    pr("\n## HOOKS (spec: describe > beforeEach|afterEach|beforeAll|afterAll (id) <- depends on) - run around every test of their describe block; a test's card lists its hooks first")
    for p in x.processes:
        if p['kind'] == 'hook':
            pr(f"  {p['file']}: `{p['fullTitle']}` ({p['id']}) <- {p['deps']}")
    pr("\n## FIXTURES (module: name (id) scope auto timeout <- depends on; provides = the page object the fixture hands to the test)")
    for p in x.processes:
        if p['kind'] == 'fixture':
            pr(f"  {p['file']}: `{p['name']}` ({p['id']}) scope={p['scope']} auto={p['auto']} timeout={text_repr(p['timeout'])} <- {p['deps']}"
               + (f" provides {p['provides'][1]} ({p['provides'][0]})" if p.get('provides') else ''))
    pr("\n## PAGE OBJECTS (class (id) in module: fields holding a locator, methods; a test reaches the page through a fixture that provides the class)")
    for m in x.modules.values():
        for c in m.classes:
            loc_fields = {k: v['expr'] for k, v in c['fields'].items() if v.get('expr') and LOCATOR_CALL_RX.search(v['expr'])}
            pr(f"  `{c['name']}` ({c['id']}) {m.path}:{c['line']}-{c['endLine']}" + (f" - {c['doc']}" if c.get('doc') else ''))
            pr(f"    page parameters: {c['pageParams']} methods: {c['methods']}")
            for k, v in loc_fields.items():
                doc = c['fields'][k].get('doc')
                pr(f"    field {k} = {x.safe('', re.sub(r'\s+', ' ', v))}" + (f" — {doc}" if doc else ''))  # a locator named `password` recognises the field; it holds no secret
            other = [k for k in c['fields'] if k not in loc_fields]
            if other:
                pr(f"    other fields: {other}")
    pr("\n## DATA TABLES (module-level arrays of records the specs loop over, and JSON data files imported by a spec or helper)")
    for m in x.modules.values():
        for name, t in m.data_tables.items():
            users = [p['fullTitle'] for p in x.processes if p['kind'] == 'test' and p['_obj'].get('dataTable') == name]
            pr(f"  {m.path}:{t['line']} `{name}`: {t['rows']} rows, keys={text_repr(t['keys'])}" + (f" -> tests generated per row: {text_repr(users)}" if users else ''))
            for r in t.get('values') or []:
                pr(f"    {fmt_value(r)}")
    for rel in x.data_files:
        if rel.lower().endswith('.json'):
            d = x._json(os.path.join(x.root, rel))
            shape = f"{len(d)} rows, keys={text_repr(sorted(d[0].keys()) if d and isinstance(d[0], dict) else '?')}" if isinstance(d, list) else f"1 record, keys={text_repr(sorted(d.keys()))}" if isinstance(d, dict) else 'unreadable'
            importers = sorted({mm.path for mm in x.modules.values() if any(x.resolve_module(mm.path, im.group('mod')) == rel for im in IMPORT.finditer(mm.code))})
            pr(f"  {rel}: {shape}" + (f" imported by {text_repr(importers)}" if importers else ' (not imported by any module)'))
            if d is not None:
                pr(f"    {fmt_value(mask_record(d))}")
    pr("\n## FIXTURE CHAIN per spec (which fixture modules a spec's `test` comes from)")
    for m in x.modules.values():
        if m.kind in ('spec', 'setup'):
            pr(f"  {m.path}: {' -> '.join(x._test_chain(m)[1:]) or '@playwright/test'}")
    pr("\n## CALL GRAPH (caller (id) -> callee (id) [kind]) - fixtures by destructuring, functions by call; UNRESOLVED = not in the suite")
    for p in x.processes:
        for cll in p['calls']:
            pr(f"  `{p['name']}` ({p['id']}) -> " + (f"`{cll['callee']}` ({cll['calleeId']}) [{cll['kind']}]" if cll['calleeId'] else f"UNRESOLVED `{cll['callee']}` [{cll['kind']}]")
               + (f" x{len(cll['lines'])} (lines {cll['lines']})" if len(cll.get('lines', [])) > 1 else ''))
    called = {cll['calleeId'] for p in x.processes for cll in p['calls'] if cll['calleeId']}
    pr(f"\n## ROOTS (tests, never called): {text_repr([f'`{p['name']}` ({p['id']})' for p in x.processes if p['kind'] == 'test'])}")
    pr(f"## SHARED (fixtures and functions called from more than one process): "
       f"{text_repr(sorted({f'`{x.by_id[i]['name']}` ({i})' for i in called if sum(1 for p in x.processes for c in p['calls'] if c['calleeId'] == i) > 1}))}")
    pr(f"## UNREFERENCED FUNCTIONS (defined, never called inside the suite - entry points, exports for other packages, or dead code): "
       f"{text_repr([f'`{p['name']}` ({p['id']}) in {p['file']}' for p in x.processes if p['kind'] == 'function' and p['id'] not in called and p['fileKind'] not in ('config',)])}")
    pr("\n## ENVIRONMENT VARIABLES (name: files; sensitive = credential material, value never printed)")
    env = collections.defaultdict(set)
    for m in x.modules.values():
        for n1, n2 in ENV_REF.findall(m.code):
            env[n1 or n2].add(m.path)
    for name in sorted(env):
        pr(f"  {name}{' [sensitive]' if SENSITIVE.search(name) else ''}: {text_repr(sorted(env[name]))}")
    for rel in x.env_files:
        pr(f"  env file {rel}:")
        try:
            for line in open(os.path.join(x.root, rel), encoding='utf-8-sig', errors='replace'):
                m = re.match(r'\s*#?\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$', line)
                if m:
                    pr(f"    {m.group(1)}={'***' if SENSITIVE.search(m.group(1)) else m.group(2).strip()}{' (commented out)' if line.lstrip().startswith('#') else ''}")
        except OSError:
            pass
    pr("\n## SELECTOR CONSTANTS (exported selector objects: dotted key = selector — the author's doc comment on it)")
    for m in x.modules.values():
        for obj, kv in m.const_objects.items():
            pr(f"  {m.path} {obj}: {len(kv)} entries" + (f" — {m.const_docs[obj]}" if m.const_docs.get(obj) else ''))
            for k, v in kv.items():
                doc = m.const_docs.get(f"{obj}.{k}")
                pr(f"    {obj}.{k} = {lit(v)}" + (f" — {doc}" if doc else ''))
    pr("\n## CONSTANTS (module-level values: path:line name = value — doc comment; a test reads the value through the name)")
    for m in x.modules.values():
        for name, c in m.constants.items():
            pr(f"  {m.path}:{c['line']} {name} = {x.safe(name, fmt_value(c['value']))}" + (f" — {c['doc']}" if c.get('doc') else ''))
    pr("\n## LOCATOR VOCABULARY (method / kind / technology: uses) and ACTIONS (method: uses)")
    lv, av = collections.Counter(), collections.Counter()
    for p in x.processes:
        for e in x.locators(p):
            lv[(e['method'], e['locator'].get('kind'), e['technology'])] += 1
            for c in e['chain']:
                if c.get('method') in LOCATOR_METHODS and 'locator' in c:
                    lv[(c['method'], c['locator'].get('kind'), e['technology'])] += 1
            for a in e['actions']:
                av[a['method'] if a['method'] != 'expect' else f"expect.{a['matcher']}"] += 1
    for (meth, kind, tech), n in sorted(lv.items(), key=lambda kv: -kv[1]):
        pr(f"  {meth} / {kind} / {tech}: {n}")
    for meth, n in sorted(av.items(), key=lambda kv: -kv[1]):
        pr(f"  action {meth}: {n}")
    pr("\n## IN-PAGE DOM ACCESS (document.querySelector inside evaluate - reads and writes UiPath cannot make; per process)")
    for p in x.processes:
        q = x.in_page_queries(p)
        f = x.facts(p)
        if q or f['evaluates']:
            pr(f"  `{p['name']}` ({p['id']}): evaluate={f['evaluates']} storeWrites={f['storeWrites']} storeReads={f['storeReads']} querySelector={text_repr([s['selector'] for s in q])}")
    pr("\n## EVIDENCE, WAITS, EXTERNAL PROCESSES per process (enabled code)")
    u = x.config['use'] or {}
    pr(f"  config policy (blanket, applies to every test): screenshot={text_repr(u.get('screenshot', 'not set (off)'))} trace={text_repr(u.get('trace', 'not set (off)'))} "
       f"video={text_repr(u.get('video', 'not set (off)'))} reporters={text_repr(x.config['reporters'])}"
       + (' - no per-step capture anywhere below' if not any(x.facts(p)['evidence'] for p in x.processes) else ''))
    for p in x.processes:
        f = x.facts(p)
        if f['evidence'] or f['fixedWaits'] or f['externalProcesses'] or f['launches']:
            pr(f"  `{p['name']}` ({p['id']}): evidence={f['evidence']} fixedWaits={f['fixedWaits']} (~{f['fixedWaitsMs'] / 1000:.0f}s) externalProcesses={text_repr(f['externalProcesses'])} launches={f['launches']} reloads={f['reloads']}")
    pr("\n## URLS AND SCHEMES (literal)")
    urls = collections.defaultdict(set)
    for m in x.modules.values():
        for u in URL_LITERAL.findall(m.code):
            urls[x.safe('', u)].add(m.path)
    for u in sorted(urls):
        pr(f"  {u}: {text_repr(sorted(urls[u]))}")
    pr("\n## CONTROL FLOW per process (ifs / loops / try / catch / races / tolerated failures / throws / skips)")
    for p in x.processes:
        f = x.facts(p)
        if f['ifs'] or f['loops'] or f['tries'] or f['skips']:
            pr(f"  `{p['name']}` ({p['id']}) [{p['kind']}]: if={f['ifs']} loops={f['loops']} try={f['tries']} catch={f['catches']} race={f['races']} tolerated={f['toleratedFailures']} throw={f['throws']} skips={text_repr(f['skips'])}")
    return '\n'.join(L)


def cards(x: Suite, scope=None):
    L = []
    pr = L.append
    callers = collections.defaultdict(set)
    for p in x.processes:
        for c in p['calls']:
            if c['calleeId']:
                callers[c['calleeId']].add(p['name'])
    for p in x.processes:
        if scope is not None and p['id'] not in scope:
            continue
        f = x.facts(p)
        head = f"### `{p['name']}` ({p['id']}) [{p['kind']}] {p['file']}:{p['line']}-{p['endLine']}"
        if p['kind'] == 'test':
            head += f" describe={text_repr(p['describe'])} projects={text_repr(p['projects'])}" + (f" modifier={p['modifier']}" if p['modifier'] else '') + fmt_details(p['_obj'], x)
            hooks = [c for c in p['calls'] if c['kind'] == 'hook']
            if hooks:
                head += f" hooks={text_repr([f'`{c['callee']}` ({c['calleeId']})' for c in hooks])}"
        if p['kind'] == 'hook':
            head += f" describe={text_repr(p['describe'])} - runs {'before' if p['hook'].startswith('before') else 'after'} {'each test' if p['hook'].endswith('Each') else 'all tests'} of the block"
        if p['kind'] == 'test' and p['_obj'].get('parametrised'):
            head += f" parametrised by {p['_obj'].get('dataTable') or 'a template title'}"
        if p['kind'] == 'test' and p['_obj'].get('scopeModifiers'):
            head += f" governed by {fmt_modifiers(p['_obj']['scopeModifiers'])}"
        if p['kind'] == 'fixture':
            head += f" scope={p['scope']} auto={p['auto']}" + (f" timeout={text_repr(p['timeout'])}" if p['timeout'] else '') + (f" provides={p['provides'][1]}" if p.get('provides') else '')
        if p['kind'] == 'function':
            head += ' exported' if p.get('exported') else ' module-private'
            if p.get('class'):
                head += f" method of {p['class']}"
        pr(head)
        if p['_obj'].get('doc'):
            pr(f"  description: {p['_obj']['doc']}")
        if p['deps']:
            pr(f"  uses fixtures: {p['deps']}")
        if p.get('method') == 'constructor':
            fields = p['_mod'].class_fields.get(p['class'], {})
            pr(f"  fields: {text_repr([f'{k} = {x.safe('' if LOCATOR_CALL_RX.search(v['expr']) else k, re.sub(r'\s+', ' ', v['expr']))}' for k, v in fields.items() if v.get('expr')])}")
        cl = sorted(callers.get(p['id'], []))
        pr(f"  callers ({len(cl)}): {text_repr(cl)}")
        pr(f"  calls (in order, @ every call site): {[(f'`{c['callee']}` ({c['calleeId']})' if c['calleeId'] else f'UNRESOLVED `{c['callee']}`') + ' @L' + ','.join(str(l) for l in c.get('lines', [c['line']])) for c in p['calls'] if c['kind'] == 'call']}")
        if f['steps']:
            pr(f"  steps: {text_repr(f['steps'])}")
        locs = x.locators(p)
        if locs:
            pr(f"  locators ({len(locs)}):")
            for e in locs:
                pr(f"    L{e['line']} [{e['technology']}{TECH_MARK[e['technologySource']]}] {e['pageVar']}.{e['method']} {fmt_locator(e, x)}"
                   + (f" as {e['boundTo']}" if e['boundTo'] else '') + (f" (field {e['field']})" if e.get('field') else '')
                   + ((' (operand of the and / or of the locator above, not a control of its own)' if e.get('operandOf') else ' (descendant filter of the locator above, not a control)') if e.get('inFilter') else '')
                   + (f" -> {', '.join(fmt_action(a, x) for a in e['actions'])}" if e['actions'] else ' -> (no action read)'))
        kb = x.keyboard(p)
        if kb:
            pr(f"  keyboard: {text_repr([f'L{k['line']} {k['method']}({k['keys']})' for k in kb])}")
        if f['dialogs']:
            pr(f"  browser dialogs: {text_repr([f'L{d['line']} {d['action']}' + (f'("{d['text']}")' if d.get('text') else '') + (' once' if d['once'] else ' every') for d in f['dialogs']])}")
        if f['routes'] or f['styleInjections']:
            pr(f"  harness plumbing: routes={text_repr(f['routes'])} styleOrScriptInjections={f['styleInjections']} {text_repr(f['injections'])} (network interception and injected CSS/JS have no UiPath counterpart)")
        q = x.in_page_queries(p)
        if q or f['evaluates']:
            pr(f"  in-page: evaluate={f['evaluates']} storeWrites={f['storeWrites']} querySelector={text_repr([s['selector'] for s in q])}")
        if f['envVars']:
            pr(f"  env: {f['envVars']}" + (f" sensitive={f['sensitiveEnv']}" if f['sensitiveEnv'] else ''))
        if f['constants']:
            pr(f"  constants: {', '.join(f'{k} = {v}' for k, v in f['constants'].items())}")
        if f['expects']:
            pr(f"  assertions: {collections.Counter(f['expects']).most_common()}")
        cps = x.checkpoints(p)
        if cps:
            pr(f"  checkpoints ({len(cps)}):")
            for c in cps:
                cv = x.checkpoint_values(p, c)
                pr(f"    L{c['line']} expect{'.' + c['kind'] if c.get('kind') else ''}({c['subject']}).{c['matcher']}({c['expected']})"
                   + ''.join(f" [{n} in {' | '.join(dict.fromkeys(v['value'] for v in vs))}]" for n, vs in (cv or {}).items()))
        if f['modifiers']:
            pr(f"  modifiers: {fmt_modifiers(f['modifiers'])}")
        if f['skips']:
            pr(f"  skips: {text_repr(f['skips'])}")
        pr(f"  control flow: if={f['ifs']} loops={f['loops']}" + (f" (do-while={f['doWhiles']}: tested after the body)" if f['doWhiles'] else '')
           + f" try={f['tries']} catch={f['catches']} race={f['races']} tolerated={f['toleratedFailures']} throw={f['throws']} reloads={f['reloads']}"
           + (f" settle waits={text_repr(f['settles'])}" if f['settles'] else ''))
        extras = []
        if f['launches']:
            extras.append(f"launches={f['launches']}")
        if f['gotos']:
            extras.append('goto=[' + '; '.join(f['gotos']) + ']')
        if f['urlWaits']:
            extras.append('waitForURL=[' + '; '.join(f['urlWaits']) + '] (the page-arrived verification)')
        if f['externalProcesses']:
            extras.append(f"external={text_repr(f['externalProcesses'])}")
        if f['fileWrites'] or f['fileReads']:
            extras.append(f"fileWrites={f['fileWrites']} fileReads={f['fileReads']}")
        if f['fetches']:
            extras.append(f"fetch={f['fetches']}")
        if f['urls']:
            extras.append(f"urls={text_repr(f['urls'])}")
        if extras:
            pr('  ' + ' '.join(extras))
        pr(f"  evidence: {f['evidence']} fixedWaits={f['fixedWaits']} (~{f['fixedWaitsMs'] / 1000:.0f}s)")
        pr('')
    return '\n'.join(L)


def dump(x: Suite, what):
    """One spec (every test in it), one test by title, one fixture or one function by name - significant lines only."""
    targets = []
    rel = norm(what)
    for p in x.processes:
        if p['file'] == rel or p['file'].endswith('/' + rel) or p['name'] == what or p.get('fullTitle') == what or str(p['id']) == what:
            targets.append(p)
    if not targets:
        return f"nothing named {what!r}; specs: {text_repr([m.path for m in x.modules.values() if m.kind in ('spec', 'setup')])}; fixtures: {[p['name'] for p in x.processes if p['kind'] == 'fixture']}"
    if any(p['file'] == rel or p['file'].endswith('/' + rel) for p in targets):
        targets = [p for p in targets if p['kind'] == 'test' and (p['file'] == rel or p['file'].endswith('/' + rel))] or targets
    L = []
    if len(targets) > 1 and not any(p['file'] == rel or p['file'].endswith('/' + rel) for p in targets):
        # names repeat (a fixture in two modules, a title under two describe blocks): every copy follows under its own
        # id - never one copy for the name - and the Source Map cites the id of the one a step was built from
        L.append(f"# {what!r} names {len(targets)} source objects: {', '.join(f'{p['id']} {p['file']}:{p['line']}' for p in targets)} - "
                 f"each follows under its id; dump by id to read one")
    # a call to anything the suite defines (a helper, a page-object method, a fixture-provided object) is significant even without `await`
    suite_names = sorted({p['name'].split('.')[-1] for p in x.processes if p['kind'] in ('function', 'fixture')} - {'constructor'}, key=len, reverse=True)
    suite_call = re.compile(r'(?<![\w$])(' + '|'.join(re.escape(n) for n in suite_names) + r')\s*\(') if suite_names else None
    for p in targets:
        mod, o = p['_mod'], p['_obj']
        L.append(f"# `{p['name']}` ({p['id']}) [{p['kind']}] {p['file']}:{p['line']}-{p['endLine']}" + (f" describe={text_repr(p['describe'])}" if p['kind'] in ('test', 'hook') else '')
                 + (f" projects={text_repr(p['projects'])}" + fmt_details(o, x) if p['kind'] == 'test' else '') + (f" deps={p['deps']}" if p['deps'] else ''))
        if o.get('doc'):
            L.append(f"DESCRIPTION: {o['doc']}")
        # a significant line prints with its whole statement: the option object, template or chained `.first()` on the
        # lines around it is part of the same call (`statement_spans`)
        spans = mod.statement_spans()
        shown = set()
        for ln in range(p['line'], p['endLine'] + 1):
            raw = mod.lines[ln - 1] if ln - 1 < len(mod.lines) else ''
            if not COMMENT_LINE.match(raw) and (SIGNIFICANT.search(raw) or (suite_call and suite_call.search(raw))):
                a, b = spans.get(ln, (ln, ln))
                shown.update(k for k in range(max(a, p['line']), min(b, p['endLine']) + 1) if spans.get(k, (k, k))[0] == a)
        for ln in range(p['line'], p['endLine'] + 1):
            raw = mod.lines[ln - 1] if ln - 1 < len(mod.lines) else ''
            if COMMENT_LINE.match(raw):
                t = re.sub(r'^\s*(/\*\*?|\*/|\*|//)\s?', '', raw).rstrip()
                if t and not re.fullmatch(r'[=\-*/\s]*', t) and 'eslint-disable' not in t:
                    L.append(f"{ln:>5} {' ' * (len(raw) - len(raw.lstrip()))}# {x.safe('', t)}")
                continue
            if ln in shown and raw.strip():
                L.append(f"{ln:>5} {x.safe('', raw.rstrip())}")
        L.append('')
    return '\n'.join(L)


def targets(x: Suite, scope=None):
    cat = collections.OrderedDict()
    keyboard, launches, navigations, in_page, dialogs, filters = [], [], [], [], [], []
    for p in x.processes:
        if scope is not None and p['id'] not in scope:
            continue
        for e in x.locators(p):
            loc = e['locator']
            if e.get('inFilter'):
                filters.append({'locator': loc, 'owner': e['owner'], 'file': e['file'], 'line': e['line'], **({'operandOf': e['operandOf']} if e.get('operandOf') else {})})
                continue  # a descendant named inside filter({ has }) - part of the outer control's identity, not a control
            key = (e['technology'], json.dumps({k: loc.get(k) for k in ('kind', 'selector', 'role', 'value', 'regex', 'expression')}, sort_keys=True, ensure_ascii=False),
                   json.dumps([c.get('method') + ':' + json.dumps(c.get('locator', {}).get('selector') or c.get('locator', {}).get('value') or c.get('args', ''), ensure_ascii=False) for c in e['chain']]),
                   fmt_locator(e['parent'], x) if e.get('parent') else '', (e.get('field') or '').split('.')[0])
            ent = cat.setdefault(key, {'technology': e['technology'], 'technologySource': e['technologySource'], 'technologyInferred': e['technologyInferred'], 'locator': loc, 'chain': e['chain'],
                                       'constant': next((k for k, v in x.consts.items() if isinstance(v, str) and v == loc.get('selector')), None),
                                       'field': e.get('field'), **({'parent': e['parent']} if e.get('parent') else {}),
                                       **({'fieldDoc': e['fieldDoc']} if e.get('fieldDoc') else {}),
                                       'constants': [{'name': k, 'value': x.consts[k], **({'doc': x.const_doc(k)} if x.const_doc(k) else {})}
                                                     for k in x.consts if isinstance(x.consts[k], str) and re.search(r'(?<![\w$.])' + re.escape(k) + r'(?![\w$])', loc.get('raw') or '')],
                                       'uses': [], 'actions': []})
            for pn, vals in (e.get('parameterValues') or {}).items():
                known = ent.setdefault('parameterValues', {}).setdefault(pn, [])
                known.extend(v for v in vals if v not in known)
            if e.get('field') and not ent.get('field'):
                ent['field'] = e['field']
            ent['uses'].append({'owner': e['owner'], 'ownerId': e['ownerId'], 'ownerKind': e['ownerKind'], 'file': e['file'], 'line': e['line'], 'pageVar': e['pageVar'], 'method': e['method']})
            for a in e['actions']:
                ent['actions'].append({**a, 'owner': e['owner'], 'file': e['file']})
        for k in x.keyboard(p):
            keyboard.append({**k, 'owner': p['name'], 'ownerId': p['id'], 'file': p['file']})
        for d in x.facts(p)['dialogs']:
            dialogs.append({**d, 'owner': p['name'], 'ownerId': p['id'], 'file': p['file'], 'technology': p['_mod'].tech_of(d['pageVar'])})
        for q in x.in_page_queries(p):
            in_page.append({**q, 'owner': p['name'], 'ownerId': p['id'], 'file': p['file'], 'technology': p['_mod'].default_tech})
        mod, o = p['_mod'], p['_obj']
        body = mod.code[o['start']:o['end']]
        for m in LAUNCH.finditer(body):
            a_open = m.end() - 1
            a_close = match_brace(body, a_open, '(', ')')
            args = body[a_open + 1:a_close - 1]
            opts = {}
            # options passed as a variable (`launch(launchOptions)`): read them off that variable's assignment in the same body
            source = args
            vm = re.fullmatch(r'\s*([A-Za-z_$][\w$]*)\s*', args)
            if vm:
                am = re.search(r'(?:const|let|var)\s+' + re.escape(vm.group(1)) + r'\s*=\s*', body)
                if am:
                    source = body[am.end():body.find(';\n', am.end()) if body.find(';\n', am.end()) > 0 else len(body)]
                    opts['optionsVariable'] = vm.group(1)
            for k in ('executablePath', 'args', 'timeout', 'headless', 'channel', 'cwd'):
                found = []
                for km in re.finditer(r'(?<![\w$])' + k + r'\s*:\s*', source):
                    rest = source[km.end():]
                    if rest.startswith('['):
                        found.append(re.sub(r'\s+', ' ', rest[:match_brace(rest, 0, '[', ']')]))
                    else:
                        vm2 = re.match(r'[^,\n}]+', rest)
                        if vm2:
                            found.append(vm2.group(0).strip())
                if found:
                    opts[k] = found[0] if len(set(found)) == 1 else found  # several values = one per launch variant (a ternary)
            envs, spreads = [], []
            for envm in re.finditer(r'(?<![\w$])env\s*:\s*\{', source):
                ee = match_brace(source, envm.end() - 1, '{', '}')
                envs += [f"{kk}={x.safe(kk, vv.strip())}" for kk, vv in re.findall(r'(?<![\w$.])([A-Z][A-Z0-9_]+)\s*:\s*([^,\n}]+)', source[envm.end():ee])]
                spreads += re.findall(r'\.\.\.([A-Za-z_$][\w$.]*)', source[envm.end():ee])
            if envs or spreads:
                opts['env'] = sorted(set(envs))
                opts['envSpread'] = sorted(set(spreads))
            launches.append({'launcher': m.group(1), 'options': opts, 'owner': p['name'], 'ownerId': p['id'], 'file': p['file'], 'line': o['bodyLine'] + body.count('\n', 0, m.start())})
        for n in navigation_calls(body, o['bodyLine'], x.consts):
            navigations.append({'kind': n['kind'], 'url': x.safe('', n['url']), **({'options': n['options']} if n.get('options') else {}),
                                'pageVar': Module.page_name(n['pageVar']), 'owner': p['name'], 'ownerId': p['id'], 'file': p['file'], 'line': n['line']})
        for cm in re.finditer(r'connectOverCDP\(\s*([^)]*)\)', body):
            launches.append({'launcher': 'connectOverCDP', 'options': {'endpoint': cm.group(1).strip()}, 'owner': p['name'], 'ownerId': p['id'], 'file': p['file'], 'line': o['bodyLine'] + body.count('\n', 0, cm.start())})
    entries = list(cat.values())
    for e in entries:
        e['actions'].sort(key=lambda a: (a['file'], a['line']))
        e['actionKinds'] = sorted({('act' if a['method'] in ACTING else 'read' if a['method'] in READING else 'check' if a['method'] in CHECKING or a['method'] == 'expect' else a['method']) for a in e['actions']})
    base = (x.config.get('use') or {}).get('baseURL')
    doc = {'suite': x.root, 'package': x.package.get('name'), 'defaultTechnology': x.default_technology,
           'baseURL': base if not isinstance(base, dict) else (base.get('default') or base.get('expression')),
           'baseURLSource': base if isinstance(base, dict) else None,
           'testIdAttribute': (x.config.get('use') or {}).get('testIdAttribute', 'data-testid'),
           'note': 'Derived from the suite source by playwright-suite-inventory.py targets; regenerate, never edit. technology: electron = a renderer window of an '
                   'Electron application (UI Automation at run time); browser = a page in a Playwright-driven browser (browser driver). technologySource: origin = the page '
                   'variable was assigned from a launch, window or browser-context expression; suite = the suite launches no Electron application, so every page is a '
                   'browser page; name = only the variable name says which; default = the suite default. In the markdown a trailing ~ marks name, ? marks default. '
                   'field = the page-object field (Class.field) that holds the locator; the field name is the author\'s name for the control.',
           'launches': launches, 'navigations': navigations, 'controls': entries, 'keyboard': keyboard, 'dialogs': dialogs, 'filterDescendants': filters, 'inPageQueries': in_page}
    kinds = collections.Counter(e['locator'].get('kind') for e in entries)
    techs = collections.Counter(e['technology'] for e in entries)
    md = ["# Playwright UI target catalog\n",
          f"{len(entries)} distinct locators ({', '.join(f'{k} ({v})' for k, v in techs.most_common())}), kinds: {', '.join(f'{k} ({v})' for k, v in kinds.most_common())}; "
          f"{len(keyboard)} keyboard commands, {len(dialogs)} browser dialog handlers, {len(in_page)} in-page DOM queries, {len(launches)} launches, {len(navigations)} navigations; "
          f"test-id attribute `{doc['testIdAttribute']}`" + (f", base URL {text_repr(doc['baseURL'])}" if doc['baseURL'] else '') + ".\n"]
    md.append("\n## Launches and navigations\n")
    for l in launches:
        md.append(f"- {l['file']}:{l['line']} `{l['owner']}` ({l['ownerId']}) {l['launcher']} {text_json(l['options'])}")
    for n in navigations:
        md.append(f"- {n['file']}:{n['line']} `{n['owner']}` ({n['ownerId']}) {n['pageVar']}.{n['kind']} {n['url']}" + (f", {fmt_value(n['options'])}" if n.get('options') else '') + (' (page-arrived verification)' if n['kind'] == 'waitForURL' else ''))
    md.append("\n## Controls (technology / kind / selector — actions — uses)\n")
    for e in sorted(entries, key=lambda e: (e['technology'], e['locator'].get('kind') or '', str(e['locator'].get('selector') or e['locator'].get('value')))):
        loc = e['locator']
        sel = fmt_locator({'locator': loc, 'chain': e['chain'], 'parent': e.get('parent'), 'parameterValues': e.get('parameterValues')}, x)
        acts = collections.Counter(a['method'] if a['method'] != 'expect' else f"expect.{a['matcher']}" for a in e['actions'])
        md.append(f"- [{e['technology']}{TECH_MARK[e['technologySource']]}] {loc.get('kind')} {sel}"
                  + (f" (const {e['constant']})" if e['constant'] and not any(c['name'] == e['constant'] and c.get('doc') for c in e.get('constants') or []) else '')
                  + (f" (field {e['field']}" + (f": {e['fieldDoc']}" if e.get('fieldDoc') else '') + ')' if e.get('field') else '')
                  + ''.join(f" (const {c['name']}: {c['doc']})" for c in e.get('constants') or [] if c.get('doc'))
                  + f" — actions {dict(acts) or '(none read)'} — used by {text_repr(sorted({u['owner'] for u in e['uses']}))} at {text_repr([f'{u['file']}:{u['line']}' for u in e['uses']])}")
        seq = []
        for a in e['actions']:  # in source order: a type-and-confirm contract is `fill("x") → press("Enter")`, never an alphabetical set
            if isinstance(a.get('args'), dict) and a['args'].get('value'):
                v = '<' + str(a['args']['value']) + '>' if a['args'].get('expression') else text_json(a['args']['value'])  # <x> = a variable, "x" = typed text
                item = f"{a['method']}({v}" + (f" by {a['args']['by']}" if a['args'].get('by') else '') + ')'
                seq.append(item)
        if seq:
            md.append(f"  values (in action order): {' → '.join(seq)}")
    if keyboard:
        md.append("\n## Keyboard (keys sent to the focused element of a page)\n")
        for k in keyboard:
            md.append(f"- {k['file']}:{k['line']} `{k['owner']}` [{k['technology']}] {k['pageVar']}.keyboard.{k['method']}({lit(k['keys'])}" + (f", {fmt_value(k['options'])}" if k.get('options') else '') + ')')
    if dialogs:
        md.append("\n## Browser dialogs (native alert / confirm / prompt handled by the harness; the click that triggers each is the control above it in source order)\n")
        for d in dialogs:
            md.append(f"- {d['file']}:{d['line']} `{d['owner']}` [{d['technology']}] {d['action']}" + (f" with text {lit(d['text'])}" if d.get('text') else '') + (' (next dialog only)' if d['once'] else ' (every dialog)'))
    if filters:
        md.append("\n## Descendant filters (locators named inside filter({ has }) - they qualify the outer control, they are not controls)\n")
        for fd in filters:
            md.append(f"- {fd['file']}:{fd['line']} `{fd['owner']}` {fmt_locator({'locator': fd['locator'], 'chain': []}, x)}")
    if in_page:
        md.append("\n## In-page DOM queries (inside evaluate - diagnostics and state pokes, not UI targets)\n")
        for q in in_page:
            md.append(f"- {q['file']}:{q['line']} `{q['owner']}` querySelector{'All' if q['all'] else ''}({lit(q['selector'])})")
    return doc, '\n'.join(md)


def data(x: Suite, scope=None):
    pd = []
    for p in x.processes:
        if scope is not None and p['id'] not in scope:
            continue
        f = x.facts(p)
        entry = {'id': p['id'], 'name': p['name'], 'kind': p['kind'], 'file': p['file'], 'line': p['line'], 'endLine': p['endLine'],
                 'recordset': p.get('recordset'), 'calls': [{'calleeId': c['calleeId'], 'callee': c['callee'], 'kind': c['kind'], 'recordset': None, 'line': c['line'], **({'unresolved': True} if c.get('unresolved') else {})} for c in p['calls']],
                 'envVars': f['envVars'], 'sensitiveEnv': f['sensitiveEnv'], 'skips': f['skips'], 'modifiers': [{k: v for k, v in mo.items() if k != 'index'} for mo in f['modifiers']],
                 'assertions': collections.Counter(f['expects']).most_common(),
                 'steps': f['steps'], 'dialogs': f['dialogs'], 'routes': f['routes'], 'checkpoints': x.checkpoints(p), 'urlWaits': f['urlWaits'],
                 'evidence': f['evidence'], 'fixedWaitsMs': f['fixedWaitsMs'], 'externalProcesses': f['externalProcesses']}
        if p['kind'] == 'test':
            t = p['_obj']
            entry.update({'specPath': x.spec_path(p['file']), 'fullTitle': p['fullTitle'], 'describe': p['describe'], 'projects': p['projects'], 'modifier': p['modifier'],
                          'scopeModifiers': t.get('scopeModifiers') or [], 'parametrised': t.get('parametrised', False), 'dataTable': t.get('dataTable'),
                          **({'details': x.safe_value(t['details'])} if t.get('details') is not None else {}),
                          **({'describeDetails': x.safe_value(t['describeDetails'])} if any(d is not None for d in t.get('describeDetails') or []) else {})})
        if p['kind'] == 'fixture':
            entry.update({'scope': p['scope'], 'auto': p['auto'], 'timeout': p['timeout'], 'deps': p['deps'], 'provides': p['provides'][1] if p.get('provides') else None})
        if p['kind'] == 'hook':
            entry.update({'hook': p['hook'], 'describe': p['describe'], 'deps': p['deps']})
        if p['kind'] == 'function':
            entry.update({'exported': p.get('exported'), **({'class': p['class'], 'method': p['method']} if p.get('class') else {})})
        pd.append(entry)
    # data sources: what drives a run outside the UI
    src = collections.OrderedDict()

    DRIVING = {'project', 'data-file', 'data-table', 'env-var', 'env-file', 'credential', 'settings-file'}  # what a run reads; the rest is what it touches or writes

    def add(kind, name, used_by, **extra):
        key = f"{kind}|{name}"
        s = src.setdefault(key, {'id': stable_id(key), 'name': name, 'kind': kind, 'drives': kind in DRIVING, 'usedBy': [], **extra})
        if used_by and used_by not in s['usedBy']:
            s['usedBy'].append(used_by)
        return s
    for p in x.config['projects']:
        label = x.project_label(p)
        add('project', label, x.config['raw'], testDir=p['testDir'], testMatch=p['testMatch'], testIgnore=p['testIgnore'], timeout=p['timeout'],
            retries=p['retries'], dependencies=p['dependencies'], files=None if p.get('_built') else [f for f in x.files if label in x.projects_of(f)],
            **({'spread': p['spread']} if p.get('spread') else {}))
    env_default = {}
    env_fallbacks = collections.defaultdict(list)  # every `process.env.X ?? d` / `|| d`: `??` applies when X is unset, `||` also when it is empty
    for m in x.modules.values():
        for em in re.finditer(r'process\.env(?:\.([A-Za-z_]\w*)|\[[\'"]([A-Za-z_]\w*)[\'"]\])\s*(\?\?|\|\|)\s*([\'"`][^\'"`]*[\'"`]|[\w.]+(?:\([^)\n]*\))?)', m.code):
            name = em.group(1) or em.group(2)
            if not SENSITIVE.search(name):
                d = js_string(em.group(4)) if js_string(em.group(4)) is not None else em.group(4)
                env_default.setdefault(name, d)
                env_fallbacks[name].append({'default': d, 'when': 'unset' if em.group(3) == '??' else 'unset or empty', 'at': f"{m.path}:{line_of(m.code, em.start())}"})
        for em in re.finditer(r'process\.env(?:\.([A-Za-z_]\w*)|\[[\'"]([A-Za-z_]\w*)[\'"]\])\s*===?\s*([\'"`][^\'"`]*[\'"`])', m.code):
            name = em.group(1) or em.group(2)
            env_default.setdefault(name, {'comparedTo': js_string(em.group(3))})
    for p in pd:
        for e in p['envVars']:
            s = add('env-var', e, f"{p['name']}:{p['file']}", sensitive=bool(SENSITIVE.search(e)))
            if e in env_default and 'default' not in s:
                s['default'] = env_default[e]
                s['fallbacks'] = env_fallbacks.get(e, [])
    for e in x.config.get('envSwitches') or []:  # variables the config itself reads (base URL, CI switch, build paths)
        s = add('env-var', e, x.config['raw'], sensitive=bool(SENSITIVE.search(e)))
        if e in env_default and 'default' not in s:
            s['default'] = env_default[e]
    for m in x.modules.values():  # module-level constants (`const TERM = process.env.LOOKUP_TERM ?? '…'`) sit outside every process body
        bodies = [(o['start'], o['end']) for o in m.tests + m.hooks + m.fixtures + m.functions]
        for em in ENV_REF.finditer(m.code):
            if any(a <= em.start() < b for a, b in bodies):
                continue  # read inside a process: listed with that process above
            e = em.group(1) or em.group(2)
            s = add('env-var', e, f"module:{m.path}:{line_of(m.code, em.start())}", sensitive=bool(SENSITIVE.search(e)))
            if e in env_default and 'default' not in s:
                s['default'] = env_default[e]
                s['fallbacks'] = env_fallbacks.get(e, [])
    for rel in x.env_files:
        keys = []
        # `.env.example` documents the variables with placeholders; a real `.env` carries a machine's own values (never defaults)
        example = bool(re.search(r'\.(example|sample|template|dist)$', rel, re.I))
        label = 'example' if example else 'value'  
        try:
            for line in open(os.path.join(x.root, rel), encoding='utf-8-sig', errors='replace'):
                m = re.match(r'\s*(#\s*)?(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$', line)
                if m:
                    keys.append({'name': m.group(2), label: '***' if SENSITIVE.search(m.group(2)) else m.group(3).strip(), 'commentedOut': bool(m.group(1))})
        except OSError:
            pass
        add('env-file', rel, x.config['raw'], keys=keys, inExport=True, **({} if example else {'localValues': True}))
    # credentials: user-name / password variable pairs read side by side
    pairs = collections.defaultdict(set)
    for m in x.modules.values():
        names = {n1 or n2 for n1, n2 in ENV_REF.findall(m.code)}
        for n in names:
            if re.search(r'user(name)?|login|email', n, re.I) and not SENSITIVE.search(n):
                stem = re.sub(r'_?(USER(NAME)?|LOGIN|EMAIL)$', '', n, flags=re.I)
                pw = next((c for c in names if c.startswith(stem) and re.search(r'PASS|PWD|SECRET|TOKEN', c, re.I)), None)
                if pw:
                    pairs[(n, pw)].add(m.path)
    for (u, pw), files in sorted(pairs.items()):
        s = add('credential', f"{u} / {pw}", None, account=u, secret=pw, note='one credential asset per account; the value never appears in the suite')
        s['usedBy'] = sorted(files)
    # a user-name variable with no secret of its own stem is still an account: the secret it is typed with is read at its call sites
    paired = {u for u, _ in pairs}
    for m in x.modules.values():
        for n in sorted({n1 or n2 for n1, n2 in ENV_REF.findall(m.code)}):
            if re.search(r'user(name)?|login|email', n, re.I) and not SENSITIVE.search(n) and n not in paired:
                s = add('credential', n, m.path, account=n, secret=None,
                        note='an account with no secret variable of its own name; read the call sites for the secret it is typed with - one credential asset per account')
    for m in x.modules.values():
        for fm in re.finditer(r'(writeFileSync|readFileSync|rmSync|mkdirSync|copyFileSync)\(\s*([^,)]+)', m.code):
            expr = fm.group(2).strip()
            for _ in range(3):  # `writeFileSync(file, …)` with `const file = path.join(dir, name)`: name the source by the path expression, not the local
                am = re.search(r'(?:const|let|var)\s+' + re.escape(expr) + r'\s*(?::\s*[^=]+?)?=\s*([^;\n]+)', m.code) if re.fullmatch(r'[A-Za-z_$][\w$]*', expr) else None
                if not am:
                    break
                expr = am.group(1).strip()
            kind = 'folder-create' if fm.group(1) == 'mkdirSync' else 'file-write' if fm.group(1) in ('writeFileSync', 'copyFileSync') else 'file-read' if fm.group(1) == 'readFileSync' else 'file-delete'
            if re.search(r'token|auth|storage', expr, re.I):
                add('storage-state', expr, m.path, note='persisted session tokens - a credential artifact, never copied into a genome or a data file')
            elif re.search(r'settings|config|prefs', expr, re.I):
                add('settings-file', expr, m.path, operation=kind)
            elif re.search(r'\.(png|jpe?g|mp4|webm|zip|log|har)\b', expr, re.I) or re.search(r'outputPath|logsDir|videoPath|tracePath|screenshotPath|attachments', expr):
                add('evidence-file', expr, m.path, operation=kind)
            elif kind == 'file-write' and fm.group(1) == 'writeFileSync':
                add('output-file', expr, m.path, operation=kind, note='a file the run writes: the deliverable when it is built from values read off the page, evidence when it is a capture')
            elif kind == 'folder-create':
                add('folder', expr, m.path, operation=kind)
            else:
                add('file', expr, m.path, operation=kind)
        for im in IMPORT.finditer(m.code):
            if re.search(r'\.(json|csv)[\'"]?$', im.group('mod')):
                rel = x.resolve_module(m.path, im.group('mod'))
                s = add('data-file', rel, m.path, inExport=rel in x.data_files)
                if rel in x.data_files and rel.lower().endswith('.json') and 'rows' not in s:
                    d = x._json(os.path.join(x.root, rel))
                    if isinstance(d, list):
                        s.update(rows=len(d), keys=sorted(d[0].keys()) if d and isinstance(d[0], dict) else [], values=mask_record(d))
                    elif isinstance(d, dict):
                        s.update(rows=1, keys=sorted(d.keys()), values=[mask_record(d)])
        for name, t in m.data_tables.items():
            tests = [p['fullTitle'] for p in x.processes if p['kind'] == 'test' and p['_obj'].get('dataTable') == name and (scope is None or p['id'] in scope)]
            if tests or scope is None:
                add('data-table', f"{m.path}::{name}", m.path, rows=t['rows'], keys=t['keys'], values=t['values'], line=t['line'], generatesTests=tests,
                    note=('an in-code array of records; the tests listed run once per row - one data-driven test case with this table' if tests
                          else 'an in-code array of records a test body loops over (the items of one scenario, e.g. the products of one order) - a list the case iterates, not a generator of cases'))
        for um in URL_LITERAL.findall(m.code):
            add('url', x.safe('', um), m.path)
        for em in EXTERNAL_PROCESS.finditer(m.code):
            add('external-process', x.safe('', (js_string(em.group(2)) or em.group(2))), m.path)
        for pm in re.finditer(r'fetch\(\s*([^,)]+)', m.code):
            add('http-call', x.safe('', pm.group(1).strip()), m.path)
    rs = list(src.values())
    md = ["# Playwright data sources (secrets redacted)\n", f"{len(rs)} sources. Kinds: {dict(collections.Counter(s['kind'] for s in rs))}\n",
          "What drives a run: the config project (timeouts, dependencies, which files), environment variables (with their code defaults), env example files, "
          "persisted storage state, settings files the fixtures pre-seed, the URLs and processes the code reaches, and the only genuine data rows a suite carries - "
          "JSON / CSV data files it imports (`data-file`, with row count and keys) and in-code arrays of records that generate one test per row (`data-table`).\n"]
    for kind in sorted({s['kind'] for s in rs}):
        md.append(f"\n## {kind}\n")
        for s in rs:
            if s['kind'] != kind:
                continue
            extra = {k: v for k, v in s.items() if k not in ('id', 'name', 'kind', 'usedBy')}
            md.append(f"- ({s['id']}) `{s['name']}` — used by {', '.join(str(u) for u in s['usedBy'])}"
                      + (f" — {text_json(extra)}" if extra else ''))
    return pd, rs, '\n'.join(md)


# ----------------------------------------------------------------------------------------------------------------------
# check: renderer completeness self-test

PW_NAMES = set(LOCATOR_METHODS[:-2]) | set(CHAIN_METHODS) | set(ACTION_METHODS) | {
    'goto', 'waitForURL', 'waitForLoadState', 'waitForTimeout', 'waitForEvent', 'route', 'accept', 'dismiss', 'addStyleTag', 'addInitScript',
    'on', 'once', 'off'}
PW_CALL = re.compile(r'\.\s*(' + '|'.join(sorted(PW_NAMES, key=len, reverse=True)) + r')\s*\(')
KEYWORDS = {'true', 'false', 'null', 'undefined', 'async', 'await', 'new', 'as', 'const', 'let', 'var', 'typeof', 'function', 'return', 'of', 'in',
            'instanceof', 'void', 'this', 'satisfies'}


def value_tokens(text):
    """The values an argument list carries, independently of any renderer: string literals, template parts and the
    expressions inside `${}`, regex literals with their flags, numbers (with their sign), booleans, object keys and the
    identifiers used as values - each as (kind, value, the source text that writes it). Function bodies passed as
    callbacks are code, not values, and are skipped."""
    out, i, n = [], 0, len(text)
    last = '('
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
            continue
        end = _skip_literal(text, i) if c in '\'"`/' else None
        if end is not None:
            src = text[i:end]
            if c == '/':
                m = REGEX_LITERAL.fullmatch(src)
                out.append(('regex', (m.group(1), m.group(2)) if m else (src, ''), src))
            elif c == '`':
                body = src[1:-1]
                for part in re.split(r'\$\{[^}]*\}', body):
                    if part.strip():
                        out.append(('str', js_text(part), part))
                for expr in re.findall(r'\$\{([^}]*)\}', body):
                    out.extend(value_tokens(expr))
            else:
                out.append(('str', js_string(src), src))
            i, last = end, 'v'
            continue
        nm = NUMBER.match(text, i)
        if (c.isdigit() or (c == '-' and last in '(,:[=?' and i + 1 < n and text[i + 1].isdigit())) and nm and nm.end() > i:
            out.append(('num', number(nm.group(0)), nm.group(0)))
            i, last = nm.end(), 'v'
            continue
        if c.isalpha() or c in '_$':
            m = re.compile(r'[A-Za-z_$][\w$]*(?:\s*\??\.\s*[A-Za-z_$][\w$]*)*').match(text, i)
            word, j = re.sub(r'\s+', '', m.group(0)), m.end()
            rest = text[j:].lstrip()
            if rest.startswith('=>') or (word == 'async' and re.match(r'\s*(\(|[A-Za-z_$])', text[j:])):
                i = skip_function(text, i)
                last = 'v'
                continue
            if word == 'function':
                i = skip_function(text, i)
                continue
            if rest.startswith(':') and not rest.startswith('::') and last in '{,':
                out.append(('key', word, word))
            elif word in ('true', 'false'):
                out.append(('bool', word == 'true', word))
            elif word not in KEYWORDS and not rest.startswith('('):
                out.append(('ident', word, word))
            i, last = j, 'v'
            continue
        if c == '(':
            close = match_brace(text, i, '(', ')')
            if re.match(r'\s*(?::[^=>{;]+)?=>', text[close:]):  # an arrow, a return type before it or not: `(x): x is string =>`
                i = skip_function(text, i)
                last = 'v'
                continue
        last = c
        i += 1
    return out


def skip_function(text, i):
    """Index past an arrow function or function expression starting at i (its parameters and body)."""
    j = i
    m = re.compile(r'(?:async\s+)?(?:function\s*[\w$]*\s*)?').match(text, j)
    j = m.end()
    if j < len(text) and text[j] == '(':
        j = match_brace(text, j, '(', ')')
    else:
        m = re.compile(r'[A-Za-z_$][\w$]*').match(text, j)
        j = m.end() if m else j
    m = re.compile(r'\s*(?::\s*[^=>{]+)?\s*(=>)?\s*').match(text, j)
    j = m.end()
    if j < len(text) and text[j] == '{':
        return match_brace(text, j, '{', '}')
    for k, ch in top_level(text[j:]):
        if ch == ',':
            return j + k
    return len(text)


# check's own copy of what a value constant is - shared with no renderer, so a renderer that drops one is caught
CONST_HEAD = re.compile(r'^(?:export\s+)?const\s+([A-Za-z_$][\w$]*)\s*(?::[^=\n]+)?=(?![=>])\s*', re.M)
OBJECT_OR_CODE_START = re.compile(r'\{|\[\s*\{|(?:class|function|async)\b|require\(|(?:await\s+)?import\(|(?:\([^()]*\)|[A-Za-z_$][\w$]*)\s*(?::[^=]+)?=>')
HOLDS_STATEMENTS = re.compile(r'=>\s*\{|\bfunction\b')


def declared_constants(code):
    """check's own reading of the module-level constants: (name, line, initialiser) for every `const` at the start of
    a line whose initialiser is a value - not code (a function, a class, an initialiser holding a block of
    statements), an object literal or a table of records (SELECTOR CONSTANTS and DATA TABLES render those), or an
    import. The initialiser ends at the first `;` outside brackets and literals, or before the first line outside them
    that starts unindented with a word: a continuation line is indented or starts with an operator or a closing bracket."""
    out = []
    for m in CONST_HEAD.finditer(code):
        rest, end = code[m.end():], None
        for i, c in top_level(rest):
            if c == ';' or (c == '\n' and re.match(r'[A-Za-z_$@]', rest[i + 1:i + 2])):
                end = i
                break
        init = rest[:end].strip()
        if init and not OBJECT_OR_CODE_START.match(init) and not HOLDS_STATEMENTS.search(init):
            out.append((m.group(1), line_of(code, m.start()), init))
    return out


# check's own reading of the tests a module declares - shared with no renderer, so a test the parser drops is caught
DECLARING_CALL = re.compile(r'(?<![\w$.])([A-Za-z_$][\w$]*)((?:\s*\.\s*[A-Za-z_$][\w$]*)*)\s*\(')


def call_arguments(code, open_idx):
    """The arguments of the call whose parenthesis opens at open_idx -> [(source text, index where it starts)]."""
    base = open_idx + 1
    inner, args, s = code[base:match_brace(code, open_idx, '(', ')') - 1], [], 0
    for i, c in [*top_level(inner), (len(inner), ',')]:
        if c == ',':
            t = inner[s:i]
            if t.strip():
                args.append((t.strip(), base + s + len(t) - len(t.lstrip())))
            s = i + 1
    return args


def opens_function(text):
    """Does the text start a function - `async (…) => …`, `x => …`, `function (…) { … }`?"""
    i = re.match(r'(?:async\b\s*)?', text).end()
    if text[i:i + 1] == '(':
        return re.match(r'\s*(?::[^=>{]+)?=>', text[match_brace(text, i, '(', ')'):]) is not None
    return re.match(r'function\b|[A-Za-z_$][\w$]*\s*=>', text[i:]) is not None


def test_names(mod, extended):
    """The names a module declares tests through: `test` and `it`, and what it imports as `test` or as one of the test
    objects the suite's modules export (`extended`) - not a name it binds from another test runner."""
    names = {'test', 'it'}
    for im in re.finditer(r'^import\s+(?:type\s+)?(?:[A-Za-z_$][\w$]*\s*,\s*)?\{([^}]*)\}\s*from', mod.code, re.M):
        for item in im.group(1).split(','):
            parts = re.split(r'\s+as\s+', re.sub(r'^type\s+', '', item.strip()))
            if parts[0] in extended | {'test'}:
                names.add(parts[-1])
    return names - other_runner_names(mod.code)


def declared_tests(code, names):
    """Every test the module declares: a call of a test name, bare or through `only` / `skip` / `fixme` / `fail` /
    `slow`, whose first argument is a title literal and whose last is a function, with at most one argument between
    them, the details -> [{line, title (as written between its quotes), chain (the titled describe blocks around it,
    outermost first), details: [the source text of each details argument that governs it, the describes' first]}]."""
    scan, describes, decls = code_only(code), [], []
    for m in DECLARING_CALL.finditer(scan):
        if m.group(1) not in names:
            continue
        mods = re.sub(r'\s+', '', m.group(2)).split('.')[1:]
        args = call_arguments(code, m.end() - 1)
        title = args[0][0] if args else ''
        if not 2 <= len(args) <= 3 or not opens_function(args[-1][0]) or not (title[:1] in '\'"`' and _skip_literal(title, 0) == len(title)):
            continue
        details = args[1][0] if len(args) == 3 else None
        if mods[:1] == ['describe'] and set(mods[1:]) <= {'only', 'skip', 'fixme', 'serial', 'parallel'}:
            describes.append((args[-1][1], args[-1][1] + len(args[-1][0]), title[1:-1], details))
        elif len(mods) <= 1 and set(mods) <= {'only', 'skip', 'fixme', 'fail', 'slow'}:
            decls.append((m.start(), title[1:-1], details))
    out = []
    for start, title, details in decls:
        around = [d for d in describes if d[0] < start < d[1]]
        out.append({'line': line_of(code, start), 'title': title, 'chain': [d[2] for d in around],
                    'details': [d[3] for d in around if d[3]] + ([details] if details else [])})
    return out


def token_present(tok, blob, consts, kv_key=None, as_json=False):
    """Is the value in the rendering? On a text surface only as the text renderings write it: a string as it reads
    (invisible characters as \\uXXXX) or as the source writes it (a dump line, a checkpoint's source text), a regex as
    the source writes it. A JSON surface (`as_json`) also accepts JSON's escapes. A value a text rendering shows only
    escaped is a miss: the reader copies the escapes."""
    kind, v, src = tok
    if kind == 'str':
        if v == '':
            return "''" in blob or '""' in blob
        forms = {visible(v), src, re.sub(r'\s+', ' ', src)}
        if as_json:  # JSON escapes the value, and the source text of an expression it holds as written
            forms |= {v, json.dumps(v, ensure_ascii=False)[1:-1], re.sub(r'\s+', ' ', v), json.dumps(src, ensure_ascii=False)[1:-1]}
        return any(f in blob for f in forms)
    if kind == 'regex':
        written = f"/{v[0]}/{v[1]}"
        if written in blob or (not v[1] and v[0] in blob):
            return True
        return as_json and (json.dumps(written, ensure_ascii=False)[1:-1] in blob or (
            (v[0] in blob or json.dumps(v[0], ensure_ascii=False)[1:-1] in blob) and (not v[1] or re.search(r'"flags":\s*"' + v[1] + '"', blob) is not None)))
    if kind == 'num':
        cands = {src, src.replace('_', ''), json.dumps(v)}
        return any(re.search(r'(?<![\w.])' + re.escape(c) + r'(?![\w])', blob) for c in cands if c)
    if kind == 'bool':
        return src in blob or (v and bool(kv_key) and re.search(r'(?<![\w$])' + re.escape(kv_key) + r'(?![\w$])', blob) is not None)
    if kind in ('key', 'ident'):
        if re.search(r'(?<![\w$])' + re.escape(v) + r'(?![\w$])', blob) or '{{' + re.sub(r'\W+', '_', v).strip('_') + '}}' in blob:
            return True
        cv = consts.get(v)
        if cv is None or isinstance(cv, bool):
            return False
        if isinstance(cv, dict) and 'regex' in cv:
            cv = f"/{cv['regex']['pattern']}/{cv['regex'].get('flags', '')}"
        if not isinstance(cv, str):
            return str(cv) in blob or json.dumps(cv) in blob
        forms = {visible(cv)} | ({cv, json.dumps(cv, ensure_ascii=False)[1:-1]} if as_json else set())
        return any(c in blob for c in forms)
    return True


# ----------------------------------------------------------------------------------------------------------------------
# Schema coverage. The renderers know a vocabulary of Playwright calls; a member a new Playwright version adds, or one
# no suite has exercised yet, would be skipped in silence by the curated renderings. Every member the suite calls on
# an object the script can type - a page, a locator, the keyboard and mouse, the test and testInfo objects, an
# Electron application, a browser context, a dialog - must therefore be documented in the pack's schema.md, with what
# it does and which rendering shows it.
SCHEMA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, 'schema.md')
PW_TYPES = {'Page': 'Page', 'Frame': 'Page', 'Locator': 'Locator', 'FrameLocator': 'FrameLocator', 'BrowserContext': 'BrowserContext',
            'Browser': 'Browser', 'ElectronApplication': 'ElectronApplication', 'TestInfo': 'TestInfo', 'APIRequestContext': 'APIRequestContext',
            'Dialog': 'Dialog', 'Keyboard': 'Keyboard', 'Mouse': 'Mouse'}
PW_BUILTIN = {'page': 'Page', 'context': 'BrowserContext', 'browser': 'Browser', 'request': 'APIRequestContext', 'testInfo': 'TestInfo'}
RETURNS_LOCATOR = (set(LOCATOR_METHODS[:-2]) - {'waitForSelector'}) | set(CHAIN_METHODS)  # waitForSelector resolves to an element handle
TYPED_NAME = re.compile(r'([A-Za-z_$][\w$]*)\s*\??\s*:\s*(' + '|'.join(PW_TYPES) + r')\b(?!\s*[.<])')
CHAIN_CALL = re.compile(r'\s*\.\s*([A-Za-z_$][\w$]*)\s*\(')
PAGE_RESULT = re.compile(r'\.(?:newPage|firstWindow)\s*\(|\.waitForEvent\(\s*[\'"](?:window|page|popup)[\'"]|\.(?:pages|windows)\(\)\s*(?:\[|\.\s*(?:find|at)\s*\()')
PAGE_BINDING = re.compile(r'(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=;\n]+)?=[^;\n]*?(?:' + PAGE_RESULT.pattern + ')')  # `const other = await context.newPage()`
PAGE_LIST = re.compile(r'\.(?:pages|windows)\(\)$')
OTHER_RESULTS = ((re.compile(r'\.launchPersistentContext\s*\(|\.newContext\s*\(|\.context\(\)$'), 'BrowserContext'),
                 (re.compile(r'\b(?:chromium|firefox|webkit)\.launch\s*\(|\.connectOverCDP\s*\('), 'Browser'))


def assigned_type(rhs, page_lists):
    """The Playwright type an assignment's right-hand side returns, or None: a page (`newPage`, `firstWindow`, a window
    or page event, one element of a page list - `windows()[0]`, `pages.find(…)`), a browser context, a browser. A list
    of pages and a launcher's handle (`launchChrome(…)`) are none: their members are not Playwright's."""
    lm = re.match(r'([A-Za-z_$][\w$]*)\s*(?:\[|\.\s*(?:find|at)\s*\()', rhs)
    if PAGE_RESULT.search(rhs) or (lm and lm.group(1) in page_lists):
        return 'Page'
    return next((t for rx, t in OTHER_RESULTS if rx.search(rhs)), None)


def code_only(text):
    """`text` with every string literal's characters and every template's text blanked (a template's `${…}` parts stay
    code), positions kept: a member named inside a string (`'electronApp.getPath(userData)'`) is no call."""
    out, i, n = list(text), 0, len(text)
    while i < n:
        c = text[i]
        if c == '/' and _skip_literal(text, i) is not None:
            i = _skip_literal(text, i)  # a regular expression is skipped whole: a quote inside one opens no string
        elif c in '\'"':
            end = _skip_literal(text, i)
            out[i + 1:end - 1] = [ch if ch == '\n' else ' ' for ch in text[i + 1:end - 1]]
            i = end
        elif c == '`':
            j = i + 1
            while j < n and text[j] != '`':
                if text[j] == '\\':
                    out[j:j + 2] = '  '
                    j += 2
                elif text.startswith('${', j):
                    j = match_brace(text, j + 1, '{', '}')
                else:
                    out[j] = text[j] if text[j] == '\n' else ' '
                    j += 1
            i = j + 1
        else:
            i += 1
    return ''.join(out)


def _chain_after(body, i):
    """The method names of the `.m(...)` calls that follow index i."""
    names = []
    while True:
        cm = CHAIN_CALL.match(body, i)
        if not cm:
            return names
        names.append(cm.group(1))
        i = match_brace(body, cm.end() - 1, '(', ')')


def member_calls(x, p):
    """(Type.member, line) for every call on a Playwright object in a process body: the member's receiver typed by a
    built-in fixture's name (`request` only when the process destructures that fixture - a handler's `request` is a
    network request), a declared type (a parameter, a fixture's type in `test.extend<{...}>`), what its assignment
    returns (`assigned_type`), a page the process's locators hang on (a locator, when they chain from it), an
    assignment whose chain ends in a locator, or the locator a helper hands back; each method chained on a locator is
    that locator's member; `test.*` calls are members of Test. Text inside string literals is not read."""
    mod, o = p['_mod'], p['_obj']
    body = mod.code[o['start']:o['end']]
    scan = code_only(body)
    recv = {k: t for k, t in PW_BUILTIN.items() if k != 'request' or 'request' in p.get('deps', [])}
    lists = {v for v, rhs in mod.assignments.items() if PAGE_LIST.search(rhs)}
    for v, rhs in mod.assignments.items():
        t = assigned_type(rhs, lists)
        if t:
            recv.setdefault(v, t)
    for v in mod.page_tech:  # a parameter handed a page at the module's call sites
        if v not in mod.assignments:
            recv.setdefault(v, 'Page')
    locs = x.locators(p)
    for e in locs:
        if e.get('pageVar'):
            recv.setdefault(e['pageVar'].split('.')[0], 'Locator' if e.get('chainedFrom') else 'Page')
    for e in locs:
        if e['locator'].get('kind') == 'helper' and e.get('boundTo'):
            recv[e['boundTo']] = 'Locator'
    for tm in TYPED_NAME.finditer(mod.code):
        recv[tm.group(1)] = PW_TYPES[tm.group(2)]
    for bm in re.finditer(r'(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:await\s+)?([A-Za-z_$][\w$.]*)\s*\.\s*([A-Za-z_$][\w$]*)\s*\(', body):
        root = bm.group(2).split('.')[0]
        if '_electron' in bm.group(2) and bm.group(3) == 'launch':
            recv[bm.group(1)] = 'ElectronApplication'
        elif root in recv and recv[root] in ('Page', 'Locator', 'FrameLocator'):
            chain = [bm.group(3)] + _chain_after(body, match_brace(body, bm.end() - 1, '(', ')'))
            if chain[-1] in RETURNS_LOCATOR:  # `page.locator(x).innerText()` is a string, not a locator
                recv[bm.group(1)] = 'Locator'
    for fm in FOR_OF_ALL.finditer(body):
        recv[fm.group(1)] = 'Locator'
    for name, target in x.receivers(p).items():  # a page object's locator fields: `this.userName`, `loginPage.userName`
        for f, spec in x.class_fields_of(target).items():
            if LOCATOR_CALL_RX.search(spec.get('expr') or ''):
                recv[f"{name}.{f}"] = 'Locator'
    line_at = lambda idx: o['bodyLine'] + body.count('\n', 0, idx)  # noqa: E731
    rx = re.compile(r'(?<![\w$.])(' + '|'.join(re.escape(r) for r in sorted(recv, key=len, reverse=True)) + r')((?:\s*\.\s*(?:keyboard|mouse))?)\s*\.\s*([A-Za-z_$][\w$]*)\s*\(')
    for mm in rx.finditer(scan):
        kind = re.sub(r'\W', '', mm.group(2)).capitalize() or recv[mm.group(1)]
        yield f"{kind}.{mm.group(3)}", line_at(mm.start())
        if kind in ('Page', 'Locator', 'FrameLocator') and mm.group(3) in RETURNS_LOCATOR:
            i = match_brace(body, mm.end() - 1, '(', ')')
            while True:
                cm = CHAIN_CALL.match(body, i)
                if not cm:
                    break
                yield f"Locator.{cm.group(1)}", line_at(i)
                if cm.group(1) not in RETURNS_LOCATOR:
                    break
                i = match_brace(body, cm.end() - 1, '(', ')')
    for tm in re.finditer(r'(?<![\w$.])test((?:\s*\.\s*[A-Za-z_$][\w$]*)+)\s*\(', scan):
        yield 'Test' + re.sub(r'\s+', '', tm.group(1)), line_at(tm.start())


def schema_rows(path=SCHEMA_FILE):
    """The documented members as [(pattern, status)], in table order, from every table row of schema.md whose first
    cell holds backticked names."""
    try:
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
    except OSError:
        return None
    rows = []
    for line in text.splitlines():
        cells = [c.strip() for c in re.split(r'(?<!\\)\|', line.strip())[1:-1]]
        if len(cells) >= 3 and cells[0].startswith('`'):
            rows += [(pat, cells[-1].split(' ')[0]) for pat in re.findall(r'`([^`]+)`', cells[0])]
    return rows


def schema_status(rows, name):
    """The status of the first row whose pattern matches - only `*` is special."""
    for pat, status in rows:
        if re.fullmatch('.*'.join(re.escape(part) for part in pat.split('*')), name):
            return status
    return None


def check(x: Suite):
    """Completeness self-test of the renderers: every value a call carries - a string, a template part, a regex with its
    flags, a number, a boolean, an option key, a constant or variable used as a value, an option nested at any depth -
    must appear in that call's rendering on every surface that renders the call: the `dump` lines of its statement, the
    `cards` line and `targets` entry of its locator, the checkpoint of its assertion, the modifiers of a test, the CONFIG
    section for the config object (each value next to its own key), the CONSTANTS section for every module-level
    value constant (its own line, whole) and the data-table rows; and every test a module declares must be in the
    process inventory, the profile, its card and its dump, under its describe chain, with the values of the details
    objects that govern it - the tests read by check's own scanner, not the test parser. The values are read by a
    tokenizer of the argument text that shares nothing with the renderers. A text surface must show each value as the
    text renderings write it, never escaped; the JSON surfaces (the targets catalog, the data sources) may escape it as
    JSON does. A miss is a rendering defect: a reading of that value taken from the rendering is suspect. A module the
    parser could not read is a finding of its own. Returns the report text and the count of misses and such modules."""
    misses = collections.defaultdict(list)
    total = collections.Counter()
    consts = x.consts

    def test(surface, where, what, tokens, blob, kv=False):
        for k, tok in enumerate(tokens):
            if tok[0] in ('str', 'ident') and (any(sec and sec in str(tok[1]) for sec in x.secrets) or str(tok[1]) in x.plain_secrets):
                continue  # a secret is masked, by design
            total[surface] += 1
            key = tokens[k - 1][1] if k and tokens[k - 1][0] == 'key' else None  # `exact: true` renders as the flag ` exact`
            if not token_present(tok, blob, consts, key, as_json=surface in ('targets', 'data')):
                misses[(surface, what, tok[0])].append(f"{where} {text_repr(tok[2][:60], True)}")

    suite_names = sorted({p['name'].split('.')[-1] for p in x.processes if p['kind'] in ('function', 'fixture')} - {'constructor'}, key=len, reverse=True)
    suite_call = re.compile(r'(?<![\w$.])(' + '|'.join(re.escape(nm) for nm in suite_names) + r')\s*\(') if suite_names else None
    # the catalog as written: every item of playwright-targets.json at the lines it names
    doc, _ = targets(x)
    target_items = collections.defaultdict(list)
    for e in doc['controls']:
        head = json.dumps({k: e.get(k) for k in ('locator', 'chain', 'constant', 'field')}, ensure_ascii=False, default=str)
        for u in e['uses']:
            target_items[(u['file'], u['line'])].append(head + json.dumps(u, ensure_ascii=False, default=str))
        for a in e['actions']:
            target_items[(a['file'], a['line'])].append(head + json.dumps(a, ensure_ascii=False, default=str))
    for key in ('keyboard', 'dialogs', 'navigations', 'filterDescendants'):
        for it in doc.get(key) or []:
            target_items[(it['file'], it['line'])].append(json.dumps(it, ensure_ascii=False, default=str))
    heads = {}  # test id -> the head lines of its card and of its dump
    for p in x.processes:
        mod, o = p['_mod'], p['_obj']
        body = mod.code[o['start']:o['end']]
        base_ln = mod.code.count('\n', 0, o['start']) + 1  # the body's true first line, counted here: a signature can span lines
        dumped, card = dump(x, str(p['id'])), cards(x, {p['id']})
        printed = {int(m.group(1)): m.group(2) for m in re.finditer(r'^\s*(\d+) (.*)$', dumped, re.M)}
        heads[p['id']] = (card.split('\n', 1)[0], next((ln for ln in dumped.split('\n') if ln.startswith('# `')), ''))
        spans = mod.statement_spans()
        # the card as written: a locator line belongs to the lines of its locator and of every action on it; a line naming
        # `L<n>` to that line; the process-level lines (navigations, modifiers, skips, steps) to the whole process
        card_lines, card_proc, locs, li, in_locs = collections.defaultdict(list), [], x.locators(p), 0, False
        for line in card.split('\n')[1:]:
            if re.match(r'^  locators \(\d+\):', line):
                in_locs = True
                continue
            if in_locs and re.match(r'^    L\d+ ', line) and li < len(locs):
                for n in {locs[li]['line']} | {a['line'] for a in locs[li]['actions']}:
                    card_lines[n].append(line)
                li += 1
                continue
            in_locs = False
            nums = [int(n) for n in re.findall(r'\bL(\d+)\b', line)]
            for n in nums:
                card_lines[n].append(line)
            if not nums:
                card_proc.append(line)
        calls = []
        for m in PW_CALL.finditer(body):
            if body[max(0, m.start() - 7):m.start()] != 'Promise':  # `Promise.all([...])`: no locator's member
                calls.append(('call:' + m.group(1), m.start(), m.end() - 1))
        for m in EXPECT_CALL.finditer(body):
            s_close = match_brace(body, m.end() - 1, '(', ')')
            calls.append(('expect-subject', m.start(), m.end() - 1))
            mm = re.match(r'(?:\s*\.\s*(?:not|rejects|resolves))*\s*\.\s*(to\w+)\s*\(', body[s_close:])
            if mm:
                calls.append(('expect:' + mm.group(1), m.start(), s_close + mm.end() - 1))
        for m in MODIFIER_CALL.finditer(body):
            calls.append(('modifier:' + m.group(3), m.start(), m.end() - 1))
        if suite_call:
            for m in suite_call.finditer(body):
                calls.append(('suite-call', m.start(), m.end() - 1))
        for kind, start, a_open in calls:
            a_close = match_brace(body, a_open, '(', ')')
            tokens = value_tokens(body[a_open + 1:a_close - 1])
            if not tokens:
                continue
            ln = base_ln + body.count('\n', 0, start)
            ln_open = base_ln + body.count('\n', 0, a_open)
            where = f"{p['file']}:{ln}"
            lo, hi = spans.get(ln_open, (ln_open, ln_open))
            lo = min(lo, ln)
            test('dump', where, kind, tokens, '\n'.join(printed.get(k, '') for k in range(lo, hi + 1)))
            if kind.startswith(('call:goto', 'call:waitForURL', 'modifier:')):
                test('cards', where, kind, tokens, '\n'.join(card_proc + card_lines.get(ln, [])))
                continue
            if kind == 'suite-call' or kind.startswith(('call:waitForLoadState', 'call:waitForTimeout', 'call:route', 'call:add', 'call:waitForEvent', 'call:on', 'call:off')):
                continue
            # a locator call, a refinement, an action, an assertion: rendered on the card and in the catalog when the
            # statement holds a locator the inventory read. A locator call and an assertion are always there, at the
            # statement's true lines: a card or a catalog entry that names other lines is a miss, not a skip
            rng = range(lo, hi + 1)
            located = kind[5:] in LOCATOR_METHODS or kind.startswith('expect:')
            cblob = '\n'.join(sum((card_lines.get(k, []) for k in rng), []))
            if cblob:
                test('cards', where, kind, tokens, cblob)
            elif located:
                total['cards'] += 1
                misses[('cards', kind, 'line')].append(f"{where} has no card line")
            tblob = '\n'.join(sum((target_items.get((p['file'], k), []) for k in rng), []))
            if tblob and not kind.startswith('expect'):
                test('targets', where, kind, tokens, tblob)
            elif located and not kind.startswith('expect'):
                total['targets'] += 1
                misses[('targets', kind, 'line')].append(f"{where} has no catalog entry")
    # module level: the config object (each value next to its key) and the data tables' rows
    profile_text = profile(x)
    config_text = profile_text.split('## CONFIG', 1)[1].split('\n## ', 1)[0] if '## CONFIG' in profile_text else ''
    if x.config.get('raw') and x.modules.get(x.config['raw']):
        code = x.modules[x.config['raw']].code
        m = re.search(r'defineConfig\s*(?:<[^>]*>)?\s*\(\s*\{', code) or re.search(r'(?:export\s+default|module\.exports\s*=)\s*\{', code)
        if m:
            obj = code[m.end() - 1:match_brace(code, m.end() - 1, '{', '}')]
            toks = value_tokens(obj[1:-1])
            for k, t in enumerate(toks):
                if t[0] == 'key':
                    continue
                key = toks[k - 1][1] if k and toks[k - 1][0] == 'key' and t[0] in ('str', 'num', 'bool', 'regex') else None
                total['profile'] += 1
                sep = r'''['"]?\s*[=:]\s*[<\[{("'/]{0,3}'''
                read = {visible(t[1])} if isinstance(t[1], str) else {str(t[1]), json.dumps(t[1])}  # a string as it reads, never escaped
                ok = token_present(t, config_text, consts) if key is None else any(
                    re.search(r'(?<![\w$])' + re.escape(key) + sep + re.escape(c), config_text)
                    for c in {t[2], t[2].replace('_', '')} | read)
                if not ok:
                    misses[('profile', 'config' + (f' {key}' if key else ''), t[0])].append(f"{x.config['raw']} {text_repr(t[2][:60], True)}")
    # every module-level value constant has its own CONSTANTS line, with every value of its initialiser on it: a
    # constant cut short or dropped is a miss. A credential-named one is masked whole.
    const_lines = profile_text.split('## CONSTANTS', 1)[1].split('\n## ', 1)[0].split('\n') if '## CONSTANTS' in profile_text else []
    for mod in x.modules.values():
        for name, ln, init in declared_constants(mod.code):
            toks = value_tokens(init)
            where, head = f"{mod.path}:{ln}", f"  {mod.path}:{ln} {name} = "
            line = next((cl for cl in const_lines if cl.startswith(head)), None)
            if line is None:
                total['profile'] += 1
                misses[('profile', 'constants', 'constant')].append(f"{where} {name}")
            elif not SENSITIVE.search(name):
                test('profile', where, 'constants', toks, line)
    inventory, sources, _ = data(x)
    sources_text = json.dumps(sources, ensure_ascii=False, default=str)
    # every test the source declares - read by check's own scanner, never by the test parser - is in the process
    # inventory, the profile, its card and its dump, under its describe chain, with every value of the details objects
    # that govern it
    tests_at = collections.defaultdict(list)
    for e in inventory:
        if e['kind'] == 'test':
            tests_at[(e['file'], e['line'])].append(e)
    test_lines = profile_text.split('## TESTS', 1)[1].split('\n## ', 1)[0].split('\n') if '## TESTS' in profile_text else []
    extended = {m.group(1) for md in x.modules.values()  # `export const test = base.extend(…)`: a test object of the suite
                for m in re.finditer(r'^export\s+const\s+([A-Za-z_$][\w$]*)\s*=\s*[A-Za-z_$][\w$]*\s*\.\s*extend\b', md.code, re.M)}
    for mod in x.modules.values():
        for d in declared_tests(mod.code, test_names(mod, extended)):
            where, full = f"{mod.path}:{d['line']}", ' > '.join(d['chain'] + [d['title']])
            e = next((c for c in tests_at.get((mod.path, d['line']), []) if c['name'] == d['title']), None)
            total['data'] += 1
            if e is None:
                misses[('data', 'test', 'missing')].append(f"{where} {text_repr(d['title'][:60], True)}")
                continue
            if e['describe'] != d['chain']:
                misses[('data', 'test', 'describe chain')].append(f"{where} {text_repr(full[:60], True)}")
            pline = next((ln for ln in test_lines if ln.startswith(f"  {mod.path}: `") and f"` ({e['id']}) " in ln), '')
            card_head, dump_head = heads.get(e['id'], ('', ''))
            chain = f"describe={text_repr(d['chain'])}"
            for surface, blob, shown in (('profile', pline, f"`{full}` ({e['id']})"), ('cards', card_head, chain), ('dump', dump_head, chain)):
                total[surface] += 1
                if not blob:
                    misses[(surface, 'test', 'missing')].append(f"{where} {text_repr(d['title'][:60], True)}")
                elif shown not in blob:
                    misses[(surface, 'test', 'describe chain')].append(f"{where} {text_repr(full[:60], True)}")
            toks = [t for det in d['details'] for t in value_tokens(det)]
            for surface, blob in (('data', json.dumps(e, ensure_ascii=False, default=str)), ('profile', pline), ('cards', card_head), ('dump', dump_head)):
                test(surface, where, 'test details', toks, blob)
    for mod in x.modules.values():
        for name, t in mod.data_tables.items():
            m = re.search(r'^(?:export\s+)?const\s+' + re.escape(name) + r'\b[^=]*=\s*\[', mod.code, re.M)
            if m:
                arr = mod.code[m.end() - 1:match_brace(mod.code, m.end() - 1, '[', ']')]
                test('data', f"{mod.path}:{t['line']}", f"data-table {name}", value_tokens(arr[1:-1]), sources_text)
    # schema coverage: every member called on a Playwright object is documented in schema.md
    rows = schema_rows()
    if rows is None:
        misses[('schema', 'schema.md', 'file')].append(f"{SCHEMA_FILE} not found")
    else:
        for p in x.processes:
            for name, ln in member_calls(x, p):
                total['schema'] += 1
                if schema_status(rows, name) is None:
                    misses[('schema', 'undocumented member', name)].append(f"{p['file']}:{ln}")
        for mod in x.modules.values():  # module-level test API: describe blocks, hooks, describe- and file-level modifiers
            for tm in re.finditer(r'(?<![\w$.])test((?:\s*\.\s*[A-Za-z_$][\w$]*)+)\s*\(', code_only(mod.code)):
                name = 'Test' + re.sub(r'\s+', '', tm.group(1))
                total['schema'] += 1
                if schema_status(rows, name) is None:
                    misses[('schema', 'undocumented member', name)].append(f"{mod.path}:{mod.code.count(chr(10), 0, tm.start()) + 1}")
    n_miss = sum(len(v) for v in misses.values())
    L = [f"# Renderer completeness check — {len(x.processes)} processes, " + ', '.join(f"{s} {total[s]}" for s in ('dump', 'cards', 'targets', 'data', 'profile', 'schema'))
         + f" values checked, {n_miss} not rendered" + (f", {len(x.parse_errors)} source files not parsed" if x.parse_errors else ''), '']
    L += [f"- {parse_error_line(rel, err)}" for rel, err in x.parse_errors]
    for (surface, what, kind), items in sorted(misses.items(), key=lambda kv: -len(kv[1])):
        L.append(f"- {surface} {what} ({kind}): {len(items)} — e.g. {'; '.join(items[:3])}")
    return '\n'.join(L), n_miss + len(x.parse_errors)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=['profile', 'cards', 'dump', 'targets', 'data', 'check'])
    ap.add_argument('suite_dir')
    ap.add_argument('what', nargs='?', help='dump: a spec path (relative to the suite), an id, or a test title, fixture or function name (a repeated name prints every copy under its id)')
    ap.add_argument('--out', help='profile/cards/targets/data: the scratch or build working folder the files are written to (required - never beside the genome)')
    ap.add_argument('--scope', help='cards/targets/data: a spec file or folder; only it and what it reaches through fixtures and imports are listed')
    a = ap.parse_args()
    if a.command not in ('dump', 'check') and not a.out:
        ap.error(f'{a.command} requires --out <DIR>: a scratch folder at extraction, the build\'s migration/source folder at execution - never the genome\'s folder')
    x = Suite(a.suite_dir)
    scope = x.scope_ids(a.scope) if a.scope else None
    if a.command == 'check':
        text, n = check(x)
        print(x.scrub(text))
        return 1 if n else 0
    for rel, err in x.parse_errors:  # the output below lacks this module's objects: the command says so and exits 1
        print(x.scrub(parse_error_line(rel, err)), file=sys.stderr)
    failed = 1 if x.parse_errors else 0
    if a.command == 'dump':
        if not a.what:
            ap.error('dump requires WHAT (spec path, test title, fixture or function name)')
        print(x.scrub(dump(x, a.what)))
        return failed
    os.makedirs(a.out, exist_ok=True)

    def W(name, content):
        """Write a text output scrubbed, or a JSON output's object with its strings scrubbed."""
        p = os.path.normpath(os.path.join(a.out, name))
        text = x.scrub(content) if isinstance(content, str) else json.dumps(x.scrub_strings(content), indent=1, ensure_ascii=False)
        with open(p, 'w', encoding='utf-8') as fh:
            fh.write(text)
        print(x.scrub(f"written {p}"))
    if a.command == 'targets':
        doc, md = targets(x, scope)
        W('playwright-targets.json', doc)
        W('playwright-targets.md', md)
        return failed
    if a.command == 'data':
        pd, rs, md = data(x, scope)
        W('playwright-process-data.json', pd)
        W('playwright-data-sources.json', rs)
        W('playwright-data-sources.md', md)
        return failed
    text = profile(x) if a.command == 'profile' else cards(x, scope)
    W(f'playwright-{a.command}.txt', text)
    return failed


if __name__ == '__main__':
    sys.exit(main())
