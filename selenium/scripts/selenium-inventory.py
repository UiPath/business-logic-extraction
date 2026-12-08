#!/usr/bin/env python3
"""Inventory a Selenium source - a Java WebDriver test project (Maven or Gradle; JUnit 4, JUnit 5 or TestNG; page
objects holding `By` fields or PageFactory-annotated `WebElement` fields) or Selenium IDE recordings (`.side`
projects) - for reading it at genome extraction and for deriving the migration catalogs at genome execution.

Usage:
  selenium-inventory.py profile <SOURCE> --out DIR [--scope PATH]   # identity, run configuration, files, tests, hooks, page objects, data, HTTP calls, database, logging configuration, waits, vocabulary, entry points (main, commands, scheduled jobs) with their arguments, exit codes and files, schedules, call graph
  selenium-inventory.py cards   <SOURCE> --out DIR [--scope PATH]   # one compact card per test, hook, method and recorded test
  selenium-inventory.py dump    <SOURCE> <WHAT>                     # one class, method (`Class.method`), recorded test or id: its lines (Java) or its commands (IDE), masked
  selenium-inventory.py raw     <SOURCE> <TEST> [--command N ...] [--find TEXT] | --suite NAME | --project FILE   # a recording's JSON as the file holds it (IDE only)
  selenium-inventory.py targets <SOURCE> --out DIR [--scope PATH]   # UI target catalog: every locator with its parsed parts and the actions applied to it
  selenium-inventory.py data    <SOURCE> --out DIR [--scope PATH]   # process inventory with call edges + data sources, for the Source Map check
  selenium-inventory.py check   <SOURCE>                            # renderer completeness self-test + schema coverage; exit 1 on a miss or a file not parsed

<SOURCE> is a Java project folder (the one holding `pom.xml`, `build.gradle` or `build.gradle.kts` - or any folder inside
it: the script walks up to it), a `.side` file, or a folder of `.side` files; a project folder holding `.side` files is
read both ways. `--scope` limits cards, targets and data to a test class (file, folder or class name), a recording
(`.side` file or test name) or a feature file (file or folder, with every glue method) plus everything its tests reach;
profile always covers the whole source.

Which mode runs which command, and where the output goes: selenium/source-guide.md in this repository (command block at
the top); why nothing is written beside the genome: the uipath-planner skill's Source Map contract; execution-time
derivation: the skill's migration preflight.
Writes selenium-profile.txt / selenium-cards.txt / selenium-targets.{json,md} / selenium-process-data.json /
selenium-data-sources.{json,md} into --out; dump, raw and check print to stdout.

Source object identity: Java has no object ids and method names repeat across classes (`setUp`, `open`, `login` in every
page). A method is identified by `<file>::<Class>.<method>(<parameter types>)`, a class by `<file>::<Class>`; a recorded
test by `<file>::<test id>` (the recording's UUID - test names repeat across recordings), a suite by
`<file>::suite::<suite id>`. The script derives a stable six-digit id from that key (CRC-32 folded into 100000-999999) so
Source Map rows carry `Name` (id) and the skill's check-genome.mjs resolves the step tables' citations.

Secrets: never prints a literal assigned to a variable, field, parameter, property or configuration key whose name
contains password/pwd/secret/token/credential, a literal typed into a control whose locator or field names one, a
recorded `type` value aimed at such a control, a header, cookie or parameter value whose name is a credential, an authentication secret, a JDBC
password, a picocli option or `args[i]` default of a credential, nor a credential embedded in a connection string or URL; every place the
literal reappears (a comment, a data row, a script) is masked as well. Action and mode words (`true`, `chrome`,
`visible`) are never secrets.

The Java parser is a tokenizer with bracket matching (strings, text blocks, chars, comments skipped); it executes
nothing and reads no dependency jar. A recording is read with the JSON parser. `check` re-reads every literal of every
method and every value of every recorded command with independent regular expressions and fails when a rendering drops
one, and every HTTP call and SQL statement of a method on its card, in the profile and in the data sources, every parameter annotation, logging
setting, response check, JSON-mapped class and unread properties key in its place, and every dumped line's code outside its literals and comments;
it also fails on a Selenium, REST Assured,
`java.net.http`, `java.sql`, test-framework or assertion-library member, an annotation attribute, a TestNG suite
path, a recording key path, a recorded command or a locator strategy that selenium/schema.md does not document. A file
the script cannot parse fails every command with exit 1 and a PARSE ERROR naming the file (listed in `profile` and
`check`, printed to stderr by the other commands): what it holds is missing from every output, never dropped in silence.

What `check` requires of each rendering, and where:

- It reads every literal of every method body (strings, text blocks, chars, numbers, booleans) and requires each in the method's `dump` as written and on its card as its value.
- It requires every field initialiser and every annotation's literals on the class card, and every test and hook annotation's literals in the profile.
- It finds every declared test with a scanner of its own and requires it in the process inventory, and every scenario of a feature file
  in the process inventory and every Examples cell in the data sources; a feature file in another Gherkin language is a finding.
- It splits every `@CsvSource` and `@ValueSource` record itself and requires each cell in the data sources, and every `By.*(…)` and `@FindBy` value in the target catalog.
- It requires every TestNG suite-file attribute, properties key and value, data-file cell and JSON value in the profile, and every value of every recorded command — name, target, value, comment, flags, recorded alternatives — in that test's `dump`, its card, the command's `raw` output and, for a recorded element command, the target catalog.
- It requires every REST Assured verb call's path, every URL literal of `java.net.http` and `HttpURLConnection`, every header, cookie and parameter name and every status literal in the `http:` group of the method's card, in profile § HTTP and in the data sources, and every SQL literal (each piece of a concatenation) in the `sql:` group, in profile § DATABASE and in the data sources, and every table, column and seed value of every `*.sql` script in profile § DATABASE and the data sources.
- Further requirements:
  - Every parameter annotation's literals in the signature on the card and, for a test or a hook, in its profile line.
  - The condition of each `if` branch that sets a request header, cookie or parameter without making the call, and the media types of each REST Assured content type, in the `http:` group.
  - Each `then()` check in the card's `checkpoints:`.
  - The literals of every condition (`if`, `else if`, `while`, `do-while`, a `for` condition, a ternary's, a `switch` selector) in the card's `conditions:` group, and each `catch` there with the calls of its try block.
  - A lambda over a collection on the `control:` line and the locator it builds once per element, on its method's card and in the catalog.
  - The HTTP call of each project method on the card of every method that calls it, a parameter that feeds a request value printed `{{name}}` with the values its callers pass, and each expected status with the method that checks it in profile § HTTP.
  - The duration each wait or timeout comes to in the profile.
  - A test's display name on its card's heading and in the process inventory.
  - A data file a method opens by a literal path, and a file a test downloads and reads, in the data sources and as the test's `recordset`.
  - `json-mapped` on each class that JSON is mapped to or from, its accessors reached.
  - Every attribute and text of every logging configuration in profile § EVIDENCE.
  - The mark of each properties key no literal names.
  - The `*** (= …)` reference of each masked data cell equal to a credential key's value.
  - Each number, boolean and `null` of an `Arguments.of(…)` row unquoted.
  - The empty value of a recorded wait or loop limit as `value=""` on the command's line in the dump and on the card.
  - Every method id of a card in the process inventory.
  - Each `main` method, picocli command, Spring `@Scheduled` method and Quartz job as an `entry-point` in the process inventory.
  - Each picocli `@Option`, `@Parameters` and `@Command` string literal in profile § ENTRY POINTS and on the card of the command's entry point, and each `args[i]` read with the literal it falls back to in § ENTRY POINTS.
  - Each `System.exit`, `Runtime.exit` and `Runtime.halt` with its line and code on its method's card, and in § ENTRY POINTS when an entry point reaches it.
  - The exit codes picocli returns itself (`@Command` `exitCodeOn…`, as set or by default) on the command's card and in § ENTRY POINTS; a `main` that only launches a command named on that command, not an entry of its own; no exit of a command that another entry only runs among that entry's exits.
  - Each try-with-resources of a project resource that has a `close()` as a `close` edge in § CALL GRAPH.
  - A schedule's period given as `TimeUnit.<unit>.to<unit>(<option>)` and a first run computed from the clock and a time option worked out in § SCHEDULES; a wait or a loop bound read through a project getter from a properties key in § WAITS AND TIMEOUTS and on the card's `conditions:`.
  - Each lambda that decides (a predicate, a comparator) in the card's `conditions:` group, and the condition each run configuration call sits under in § RUN CONFIGURATION.
  - Each file an earlier run left, marked in § FILES and kept out of the data; the file a log4j 2 appender writes, with the property the code sets and each place the code removes the appender, in the data sources.
  - Each duration and unit of `scheduleAtFixedRate`, `scheduleWithFixedDelay` and `schedule`, each Quartz cron literal and each `@Scheduled` member in § SCHEDULES.
  - Each path literal of a file a call writes in the data sources and on its card, each sheet name `createSheet` gives, and each path literal of a file read in the data sources.
  - The code of every dumped line outside its literals and comments as written.
"""
import argparse
import collections
import contextlib
import csv
import io
import json
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zlib

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA_FILE = os.path.normpath(os.path.join(HERE, os.pardir, 'schema.md'))
SENSITIVE = re.compile(r'passw|pwd|secret|token|credential|api[_-]?key', re.I)
SECRET_IN_TEXT = [re.compile(p, re.I) for p in (
    r'(\b(?:password|passwd|pwd)\s*[=:]\s*)([^;&\s"\',}]+)',
    r'(\b(?:client_secret|secret|token|apikey|api_key)\s*[=:]\s*)([^;&\s"\',}]+)',
    r'''(["']?\b(?:password|passwd|pwd|secret|token)\w*["']?\s*[:=]\s*)(["'])((?:\\.|(?!\2).)*)(\2)''',
    r'(://[^:/@\s"\']+:)([^@/\s"\']+)(@)',
    r'(\b(?:AccountKey|SharedAccessKey|accessKey|access_key)\s*[=:]\s*)([^;&\s"\']+)',
    r'(AKIA)([0-9A-Z]{16})',
    r'(ghp_|github_pat_|xox[bp]-)([A-Za-z0-9_\-]{10,})')]
MODE_WORD = re.compile(r'^(true|false|yes|no|on|off|none|null|\d+(\.\d+)?|chrome|firefox|edge|safari|headless|visible|hidden)$', re.I)
PLACEHOLDER = re.compile(r'^(?:\$?\{[^{}\s]*\}|<[^<>\s]*>|%[\w.]+%)$')  # a token a provider or a template resolves later: no credential
NON_ASCII = re.compile(r'[^\t\n\r\x20-\x7e]')
NON_PRINTING = re.compile(r'[^\x20-\x7e]|\\(?=u[0-9A-Fa-f]{4})')  # a value's tabs and line breaks too, and a backslash that would read as \uXXXX
SKIP_DIRS = {'.git', '.idea', '.vscode', '.settings', '.gradle', 'node_modules', 'test-output', 'allure-results', 'allure-report',
             'surefire-reports', '.mvn'}
BUILD_DIRS = {'target', 'build', 'out', 'bin'}  # build output - a Java package of that name under src/ is code
CONTROL = ('if', 'else', 'for', 'while', 'do', 'switch', 'case', 'default', 'try', 'catch', 'finally', 'throw', 'return', 'break', 'continue')
JAVA_KEYWORDS = set(CONTROL) | {'new', 'class', 'interface', 'enum', 'extends', 'implements', 'public', 'private', 'protected', 'static',
                                'final', 'abstract', 'synchronized', 'native', 'transient', 'volatile', 'strictfp', 'default', 'this',
                                'super', 'import', 'package', 'instanceof', 'void', 'throws', 'assert', 'var', 'record', 'yield'}
CONTEXTUAL = {'record', 'var', 'yield'}  # keywords only in their own position: a local may be named so
MODIFIERS = {'public', 'private', 'protected', 'static', 'final', 'abstract', 'synchronized', 'native', 'transient', 'volatile',
             'strictfp', 'default', 'sealed', 'non-sealed'}


class JavaLit(str):
    """a number, a boolean or `null` a Java expression gives a data row, as written: a text rendering prints it
    without quotes, the data sources as the JSON number, boolean or null it is"""

    def typed(self):
        t = str(self)
        if t in ('true', 'false'):
            return t == 'true'
        if t == 'null':
            return None
        n = t.replace('_', '')
        try:
            return int(n.rstrip('lL'), 0) if re.fullmatch(r'-?(?:0[xXbB][0-9a-fA-F]+|\d+)[lL]?', n) else float(n.rstrip('fFdD'))
        except ValueError:
            return t


def java_cell(v):
    """a value of a Java data row as a cell: a number, a boolean or null typed, a string as it is, anything else as its text"""
    if v is None:
        return None
    if 'num' in v or 'bool' in v:
        return JavaLit(value_plain(v))
    if 'expr' in v and v['expr'] == 'null':
        return JavaLit('null')
    return value_plain(v) if 'expr' not in v else value_text(v)


def stable_id(key):
    return 100000 + zlib.crc32(key.encode('utf-8')) % 900000


def skipped_dir(parent, d):
    """a folder the inventory never walks: VCS and IDE metadata, run output, build output outside `src/` - by its
    place, never by its name alone, so that a package `…/build/` under src/ stays code"""
    rel = '/' + parent.replace('\\', '/').strip('/') + '/'
    return d in SKIP_DIRS or (d in BUILD_DIRS and '/src/' not in rel)


def visible(s, value=False):
    """a text with every character a reader cannot see - format and control characters, spaces other than U+0020 -
    written as \\uXXXX: an invisible literal read as an empty one changes a rule. A value (`value`: a literal, an
    attribute, a cell) has its tabs and line breaks written so too - printed as they are, they read as spaces or split
    the rendering's line - and a backslash before `u` and four hex digits written \\u005C, so that every \\uXXXX shown
    in a value is one character; a source line keeps its own, and its \\uXXXX is Java's escape"""
    if not s:
        return s
    return (NON_PRINTING if value else NON_ASCII).sub(
        lambda m: f"\\u{ord(m.group()):04X}" if m.group() == '\\' or unicodedata.category(m.group())[0] in 'CZ' else m.group(), s)


def quoted(v, shape='python'):
    """a value as a text rendering writes it: a string in quotes as written, `visible` as a value - never repr- or
    JSON-escaped, since a reader copies what the rendering shows; a list, tuple or mapping member by member; anything
    else as Python or JSON writes it"""
    js = shape == 'json'
    if isinstance(v, JavaLit):
        return str(v)
    if isinstance(v, str):
        q = '"' if js or ("'" in v and '"' not in v) else "'"
        return f"{q}{visible(v, True)}{q}"
    if isinstance(v, dict):
        return '{' + ', '.join(f"{quoted(k, shape)}: {quoted(w, shape)}" for k, w in v.items()) + '}'
    if isinstance(v, (list, tuple)):
        return '[' + ', '.join(quoted(w, shape) for w in v) + ']'
    return json.dumps(v) if js else repr(v)


def mask_text(s):
    """a text with every credential-shaped part replaced - `password=…` pairs, a script's or a JSON object's password
    member, a URL's user:password"""
    if not s or not isinstance(s, str):
        return s
    for rx in SECRET_IN_TEXT:
        if rx.groups == 4:
            s = rx.sub(lambda m: m.group(1) + m.group(2) + ('***' if m.group(3) else '') + m.group(4), s)
        else:
            s = rx.sub(lambda m: m.group(1) + '***' + (m.group(3) if m.lastindex and m.lastindex >= 3 else ''), s)
    return s


# ------------------------------------------------------------------------------------------------ tokenizer

TOKEN = re.compile(r'''
  (?P<tb>"""(?:\\.|[^\\])*?""")
 |(?P<str>"(?:\\.|[^"\\\n])*")
 |(?P<chr>'(?:\\.|[^'\\\n])+')
 |(?P<lc>//[^\n]*)
 |(?P<bc>/\*.*?\*/)
 |(?P<num>0[xX][0-9a-fA-F_]+[lL]?|(?:\d[\d_]*\.?[\d_]*(?:[eE][+-]?\d+)?|\.\d[\d_]*(?:[eE][+-]?\d+)?)[fFdDlL]?)
 |(?P<id>[A-Za-z_$][\w$]*)
 |(?P<op>::|->|\+\+|--|&&|\|\||[=!<>]=|<<=|<<|[{}()\[\];,.@?:=+\-*/%&|^!~<>])
 |(?P<ws>\s+)
''', re.X | re.S)


class Tok:
    __slots__ = ('kind', 'text', 'start', 'end', 'line')

    def __init__(self, kind, text, start, end, line):
        self.kind, self.text, self.start, self.end, self.line = kind, text, start, end, line

    def __repr__(self):
        return f"{self.kind}:{self.text}@{self.line}"


def tokenize(code):
    toks, comments, pos, line = [], [], 0, 1
    while pos < len(code):
        m = TOKEN.match(code, pos)
        if not m:
            toks.append(Tok('op', code[pos], pos, pos + 1, line))
            line += code[pos] == '\n'
            pos += 1
            continue
        kind, text = m.lastgroup, m.group()
        if kind in ('lc', 'bc'):
            comments.append(Tok(kind, text, m.start(), m.end(), line))
        elif kind != 'ws':
            toks.append(Tok(kind, text, m.start(), m.end(), line))
        line += text.count('\n')
        pos = m.end()
    return toks, comments


def one_line(code):
    """a code span as a card or the profile quotes it: on one line, as written otherwise - whitespace that breaks a
    line reads as one space, a line comment ends in ` ⏎ `, a block comment's line breaks read as spaces and a text
    block's are written \\u000A, Java's own escape of one"""
    if '\n' not in code:
        return code
    toks, comments = tokenize(code)
    out, pos = [], 0
    for t in sorted(toks + comments, key=lambda t: t.start):
        gap = code[pos:t.start]
        out.append(' ' if '\n' in gap else gap)
        if t.kind == 'lc':
            out.append(t.text.rstrip() + ' ⏎')
        elif t.kind == 'bc':
            out.append(re.sub(r'\s*\n\s*', ' ', t.text))
        elif t.kind == 'tb':
            out.append(t.text.replace('\n', '\\u000A'))
        else:
            out.append(t.text)
        pos = t.end
    tail = code[pos:]
    return ''.join(out) + (' ' if '\n' in tail else tail)


def signed_number(T, i):
    """a number literal with the unary minus Java lexes as a separate operator (`-1`, `? 1 : -1`, `return -1`); a binary
    minus (`x - 1`) leaves the literal unsigned"""
    t = T[i]
    if i < 1 or T[i - 1].kind != 'op' or T[i - 1].text != '-':
        return t.text
    before = T[i - 2] if i >= 2 else None
    if before is None or (before.kind == 'op' and before.text not in (')', ']', '++', '--')) \
            or (before.kind == 'id' and before.text in CONTROL):
        return '-' + t.text
    return t.text


def text_block(body):
    """a text block's content as Java reads it: the opening line break dropped, the common indentation of its lines
    (the closing delimiter's line included) stripped, trailing spaces of each line removed"""
    lines = body.split('\n')
    if lines and not lines[0].strip():
        lines = lines[1:]
    ind = [len(ln) - len(ln.lstrip(' \t')) for ln in lines if ln.strip()] + ([len(lines[-1])] if lines and not lines[-1].strip() else [])
    cut = min(ind) if ind else 0
    return '\n'.join(ln[cut:].rstrip(' \t') for ln in lines)


def unquote(t):
    if t.kind == 'str':
        s = t.text[1:-1]
    elif t.kind == 'tb':
        s = text_block(t.text[3:-3])
    elif t.kind == 'chr':
        s = t.text[1:-1]
    else:
        return t.text
    return re.sub(r'\\(u+[0-9a-fA-F]{4}|[0-3][0-7]{0,2}|[4-7][0-7]?|.)', lambda m: decode_escape(m.group(1)), s, flags=re.S)


def decode_escape(e):
    if e[0] == 'u':
        return chr(int(e.lstrip('u'), 16))
    if e[0] in '01234567':
        return chr(int(e, 8))
    return {'n': '\n', 't': '\t', 'r': '\r', '"': '"', "'": "'", '\\': '\\', 'b': '\b', 'f': '\f', 's': ' ', '\n': ''}.get(e, '\\' + e)


def match(toks, i, open_, close):
    """index of the token closing toks[i] (an opening bracket)"""
    depth = 0
    for j in range(i, len(toks)):
        if toks[j].kind == 'op':
            if toks[j].text == open_:
                depth += 1
            elif toks[j].text == close:
                depth -= 1
                if depth == 0:
                    return j
    return len(toks) - 1


def split_args(toks, i_open, i_close, angle=False):
    """argument token ranges of a call whose parentheses are at i_open .. i_close; `angle` also nests generic brackets
    (a parameter list: `Map<String, File> x`)"""
    args, depth, start = [], 0, i_open + 1
    opens, closes = ('([{<', ')]}>') if angle else ('([{', ')]}')
    for j in range(i_open + 1, i_close):
        t = toks[j]
        if t.kind == 'op' and t.text in opens:
            depth += 1
        elif t.kind == 'op' and t.text in closes:
            depth -= 1
        elif t.kind == 'op' and t.text == ',' and depth == 0:
            args.append((start, j))
            start = j + 1
    if start < i_close:
        args.append((start, i_close))
    return args


# ------------------------------------------------------------------------------------------------ Java model

class Method:
    def __init__(self, cls, name, params, ret, mods, annotations, line, end_line, body, kind):
        self.cls, self.name, self.params, self.ret, self.mods = cls, name, params, ret, mods
        self.annotations, self.line, self.end_line, self.body, self.kind = annotations, line, end_line, body, kind  # body: (i_open, i_close) token range or None
        self.key = f"{cls.file}::{cls.qname}.{name}({','.join(p[0] for p in params)})"
        self.id = stable_id(self.key)
        self.facts, self.edges, self.role, self.javadoc = None, [], 'method', ''
        self.entry = None  # {kind, via} of an entry point: a main method, a command, a scheduled job

    @property
    def label(self):
        return f"{self.cls.qname}.{self.name}"


class JClass:
    def __init__(self, jfile, name, kind, outer, extends, implements, mods, annotations, line, end_line):
        self.jfile, self.file, self.name, self.kind, self.outer = jfile, jfile.rel, name, kind, outer
        self.extends, self.implements, self.mods, self.annotations = extends, implements, mods, annotations
        self.line, self.end_line = line, end_line
        self.qname = f"{outer.qname}.{name}" if outer else name
        self.key = f"{self.file}::{self.qname}"
        self.id = stable_id(self.key)
        self.methods, self.fields, self.enum_constants, self.inner = [], [], [], []
        self.json = []  # (method, line, how) that map JSON to or from this class
        self.role, self.javadoc = 'class', ''


class Field:
    def __init__(self, cls, name, type_, mods, init, line, annotations):
        self.cls, self.name, self.type, self.mods, self.init, self.line, self.annotations = cls, name, type_, mods, init, line, annotations  # init: (i, j) token range or None
        self.javadoc = ''


class JavaFile:
    def __init__(self, root, rel):
        self.rel = rel
        with open(os.path.join(root, rel), encoding='utf-8', errors='replace') as fh:
            self.code = fh.read().replace('\r\n', '\n')
        self.lines = self.code.split('\n')
        self.toks, self.comments = tokenize(self.code)
        end_line = len(self.lines)
        self.toks += [Tok('op', x, len(self.code), len(self.code), end_line) for x in ';};};}']  # sentinels: a scan past the end stops
        self.package, self.imports, self.classes = '', [], []
        self._parse()

    def text(self, i, j):
        return self.code[self.toks[i].start:self.toks[j - 1].end] if j > i else ''

    def javadoc_before(self, pos):
        """the `/** … */` comment that ends right before source offset `pos` (annotations between them allowed), its
        text with the comment markers and each line's leading `*` dropped, on one line"""
        best = None
        for c in self.comments:
            if c.kind == 'bc' and c.text.startswith('/**') and c.end <= pos:
                gap = self.code[c.end:pos]
                if re.fullmatch(r'(\s|@[\w.]+(\([^;{}]*?\))?)*', gap, re.S):
                    best = c
        if not best:
            return ''
        body = best.text[3:-2]
        return ' '.join(ln.strip().lstrip('*').strip() for ln in body.split('\n') if ln.strip().lstrip('*').strip())

    def _annotations(self, i):
        ann = []
        while i < len(self.toks) and self.toks[i].text == '@' and i + 1 < len(self.toks) and self.toks[i + 1].text != 'interface':
            j = i + 2
            while j + 1 < len(self.toks) and self.toks[j].text == '.':
                j += 2
            name = self.toks[i + 1].text if j == i + 2 else self.text(i + 1, j)
            args, rng, line = '', None, self.toks[i].line
            if j < len(self.toks) and self.toks[j].text == '(':
                k = match(self.toks, j, '(', ')')
                args, rng = self.text(j + 1, k), (j, k)
                j = k + 1
            ann.append(Ann(name, args, rng, line, self))
            i = j
        return ann, i

    def _parse(self):
        T, i = self.toks, 0
        while i < len(T):
            t = T[i]
            if t.text == 'package':
                j = i + 1
                while T[j].text != ';':
                    j += 1
                self.package = self.text(i + 1, j)
                i = j + 1
                continue
            if t.text == 'import':
                j = i + 1
                while T[j].text != ';':
                    j += 1
                self.imports.append(self.text(i + 1, j).replace(' ', ''))
                i = j + 1
                continue
            i = self._type_decl(i, None)

    def _type_decl(self, i, outer):
        """parse a type declaration starting at i (annotations, modifiers included); returns the index after it"""
        T = self.toks
        start_tok = i
        ann, i = self._annotations(i)
        mods = []
        while i < len(T) and T[i].text in MODIFIERS:
            mods.append(T[i].text)
            i += 1
        if i >= len(T):
            return i
        kind = T[i].text
        if kind == '@' and i + 1 < len(T) and T[i + 1].text == 'interface':
            kind, i = '@interface', i + 1
        if kind not in ('class', 'interface', 'enum', '@interface', 'record'):
            return i + 1
        name, line = T[i + 1].text, T[i].line
        j = i + 2
        extends, implements, cur = [], [], None
        while j < len(T) and T[j].text != '{':
            if T[j].text == '(' and kind == 'record':
                j = match(T, j, '(', ')')
            elif T[j].text == '<':
                depth = 0
                while j < len(T):
                    depth += T[j].text == '<'
                    depth -= T[j].text == '>'
                    if depth <= 0:
                        break
                    j += 1
            elif T[j].text in ('extends', 'implements', 'permits'):
                cur = extends if T[j].text == 'extends' else implements if T[j].text == 'implements' else []
            elif T[j].kind == 'id' and cur is not None:
                k = j
                while k + 2 < len(T) and T[k + 1].text == '.':
                    k += 2
                cur.append(self.text(j, k + 1))
                j = k
            j += 1
        end = match(T, j, '{', '}')
        cls = JClass(self, name, kind, outer, extends, implements, mods, ann, line, T[end].line)
        cls.decl_line = T[start_tok].line  # its first annotation's line, where dump starts
        cls.javadoc = self.javadoc_before(T[start_tok].start)
        (outer.inner if outer else self.classes).append(cls)
        self._body(cls, j + 1, end)
        return end + 1

    def _params(self, j, k):
        T, params = self.toks, []
        for a, b in split_args(T, j, k, angle=True):
            q, clean, anns = a, [], []
            while q < b:
                if T[q].text == '@' and q + 1 < b and T[q + 1].text != 'interface':  # a parameter annotation, with its arguments
                    found, q = self._annotations(q)
                    anns += found
                    continue
                if T[q].text != 'final':
                    clean.append(T[q])
                q += 1
            if clean:
                params.append(Param((''.join(t.text for t in clean[:-1]), clean[-1].text), anns))
        return params

    def _body(self, cls, i, end):
        T = self.toks
        if cls.kind == 'enum':  # enum constants up to the first ';' at depth 0 (or the end)
            while i < end and T[i].text != ';':
                if T[i].kind == 'id':
                    line, name = T[i].line, T[i].text
                    args, j = None, i + 1
                    if j < end and T[j].text == '(':
                        k = match(T, j, '(', ')')
                        args, j = (j + 1, k), k + 1
                    if j < end and T[j].text == '{':
                        j = match(T, j, '{', '}') + 1
                    cls.enum_constants.append((name, args, line))
                    i = j
                    continue
                i += 1
            i += 1
        while i < end:
            if T[i].text == ';':
                i += 1
                continue
            start = i
            ann, i = self._annotations(i)
            mods = []
            while i < end and T[i].text in MODIFIERS:
                mods.append(T[i].text)
                i += 1
            if i >= end:
                break
            if T[i].text in ('class', 'interface', 'enum', 'record') or (T[i].text == '@' and T[i + 1].text == 'interface'):
                i = self._type_decl(start, cls)
                continue
            if T[i].text == '{':  # initializer block
                k = match(T, i, '{', '}')
                cls.methods.append(Method(cls, '<init-block>', [], '', mods, ann, T[i].line, T[k].line, (i, k), 'initializer'))
                i = k + 1
                continue
            if T[i].text == '<':  # a generic method's type parameters
                depth = 0
                while i < end:
                    depth += T[i].text == '<'
                    depth -= T[i].text == '>'
                    i += 1
                    if depth <= 0:
                        break
            j, depth_angle = i, 0
            while j < end:
                tx = T[j].text
                if tx == '<':
                    depth_angle += 1
                elif tx == '>':
                    depth_angle -= 1
                elif depth_angle <= 0 and tx in ('(', '=', ';', '{'):
                    break
                j += 1
            if j >= end:
                break
            if T[j].text == '(':  # method or constructor
                name = T[j - 1].text
                ret = self.text(i, j - 1)
                k = match(T, j, '(', ')')
                params = self._params(j, k)
                q = k + 1
                while q < end and T[q].text not in ('{', ';'):
                    q += 1
                kind = 'constructor' if name == cls.name and not ret.strip() else 'method'
                if q < end and T[q].text == '{':
                    b = match(T, q, '{', '}')
                    m = Method(cls, name, params, ret, mods, ann, T[j - 1].line, T[b].line, (q, b), kind)
                    i = b + 1
                else:
                    m = Method(cls, name, params, ret, mods, ann, T[j - 1].line, T[q].line if q < end else T[j].line, None, kind)
                    i = q + 1
                m.decl_line = T[start].line
                m.javadoc = self.javadoc_before(T[start].start)
                cls.methods.append(m)
                continue
            ftype = self.text(i, j - 1)
            q = j - 1
            first = True
            while q < end:
                name, nline = T[q].text, T[q].line
                q += 1
                init = None
                if q < end and T[q].text == '=':
                    a, depth = q + 1, 0
                    q += 1
                    while q < end:
                        tx = T[q].text
                        if tx in '([{':
                            depth += 1
                        elif tx in ')]}':
                            depth -= 1
                        elif depth == 0 and tx in (',', ';'):
                            break
                        q += 1
                    init = (a, q)
                fl = Field(cls, name, ftype, mods, init, nline, ann)
                if first:
                    fl.javadoc = self.javadoc_before(T[start].start)
                    first = False
                cls.fields.append(fl)
                if q < end and T[q].text == ',':
                    q += 1
                    continue
                break
            i = q + 1


class Param(tuple):
    """a parameter as (type, name) with the annotations written on it in `anns`"""

    def __new__(cls, pair, anns=()):
        self = super().__new__(cls, pair)
        self.anns = list(anns)
        return self


class Ann:
    """an annotation as written: its name, its argument text and token range, its line; `values()` reads its members
    (`value` for a single unnamed one) into Python values where they are literals"""
    __slots__ = ('name', 'args', 'rng', 'line', 'jf')

    def __init__(self, name, args, rng, line, jf):
        self.name, self.args, self.rng, self.line, self.jf = name, args, rng, line, jf

    @property
    def simple(self):
        return self.name.split('.')[-1]

    def members(self):
        """[(member name, (i, j) token range of its value)] - `value` for an unnamed member"""
        if not self.rng:
            return []
        T, (a, b) = self.jf.toks, self.rng
        out = []
        for x, y in split_args(T, a, b):
            if y - x >= 3 and T[x].kind == 'id' and T[x + 1].text == '=':
                out.append((T[x].text, (x + 2, y)))
            else:
                out.append(('value', (x, y)))
        return out

    def text(self):
        return f"@{self.name}" + (f"({self.args})" if self.rng else '')


# ------------------------------------------------------------------------------------------------ values

def strip_parens(T, a, b):
    while b - a >= 2 and T[a].text == '(' and match(T, a, '(', ')') == b - 1:
        a, b = a + 1, b - 1
    return a, b


def top_split(T, a, b, sep):
    """token ranges of a..b split at `sep` operators outside brackets"""
    out, depth, start = [], 0, a
    for j in range(a, b):
        tx = T[j].text
        if T[j].kind == 'op':
            if tx in '([{':
                depth += 1
            elif tx in ')]}':
                depth -= 1
            elif tx == sep and depth == 0:
                out.append((start, j))
                start = j + 1
    out.append((start, b))
    return out


FORMAT_SPEC = re.compile(r'%(?:\d+\$)?[-#+ 0,(<]*\d*(?:\.\d+)?([a-zA-Z%])')


def value_text(v):
    """a value as a card, a catalog or the profile prints it: a string in double quotes as written; a template in
    double quotes with its `{{part}}` placeholders; a list member by member; an expression as `<expression>`"""
    if v is None:
        return ''
    if 'str' in v:
        return quoted(v['str'], 'json')
    if 'template' in v:
        return quoted(v['template'], 'json')
    if 'list' in v:
        return '[' + ', '.join(value_text(w) for w in v['list']) + ']'
    if 'num' in v:
        return v['num']
    if 'bool' in v:
        return v['bool']
    return '<' + one_line(v.get('expr', '')) + '>' + (f" (sends {quoted(v['sends'], 'json')})" if v.get('sends') else '')


def value_plain(v):
    """a value's text without quotes: the string, the template, or the expression"""
    if v is None:
        return None
    for k in ('str', 'template', 'num', 'bool', 'expr'):
        if k in v:
            return v[k]
    if 'list' in v:
        return ', '.join(value_plain(w) or '' for w in v['list'])
    return None


# ------------------------------------------------------------------------------------------------ resource files

def parse_xml(data):
    """an XML document parsed, refused when its DOCTYPE carries an internal subset: an entity declaration can expand
    without bound. A DOCTYPE naming an external DTD only (`<!DOCTYPE suite SYSTEM "https://testng.org/testng-1.0.dtd">`,
    every TestNG suite file) is read; the parser never fetches it"""
    text = data.decode('utf-8', 'replace') if isinstance(data, bytes) else data
    m = re.search(r'<!DOCTYPE[^>\[]*\[', text)
    if m:
        raise ET.ParseError('carries a DOCTYPE internal subset - refused')
    return ET.fromstring(data)


def local(tag):
    return tag.split('}', 1)[-1] if isinstance(tag, str) else str(tag)


GHERKIN_KINDS = {'Feature': 'feature', 'Business Need': 'feature', 'Ability': 'feature', 'Rule': 'rule', 'Background': 'background',
                 'Scenario Outline': 'outline', 'Scenario Template': 'outline', 'Scenario': 'scenario', 'Example': 'scenario',
                 'Examples': 'examples', 'Scenarios': 'examples'}
GHERKIN_HEADER = re.compile(r'^\s*(' + '|'.join(re.escape(k) for k in sorted(GHERKIN_KINDS, key=len, reverse=True)) + r'):(.*)$')
GHERKIN_LANGUAGE = re.compile(r'^\s*#\s*language\s*:\s*(\S+)\s*$')


def gherkin_cells(row):
    """the cells of a Gherkin table row, trimmed, `\\|` `\\\\` `\\n` unescaped (platform source); text after the last `|` is dropped"""
    cells, cur, i, body = [], None, 0, row.strip()
    while i < len(body):
        ch = body[i]
        if ch == '\\' and i + 1 < len(body) and body[i + 1] in '|\\n':
            cur = (cur or '') + ('\n' if body[i + 1] == 'n' else body[i + 1])
            i += 2
            continue
        if ch == '|':
            if cur is not None:
                cells.append(cur.strip())
            cur = ''
        elif cur is not None:
            cur += ch
        i += 1
    return cells


def read_feature(text, rel):
    """a feature file's scenarios with their tags and Examples tables, and its step data tables, by the English keywords; a file whose
    `# language:` header names another Gherkin language keeps its language and no scenarios"""
    f = {'file': rel, 'name': None, 'line': None, 'language': 'en', 'tags': [], 'scenarios': [], 'tables': []}
    tags, rule, sc, ex, table, doc = [], None, None, None, None, None
    for n, line in enumerate(text.splitlines(), 1):
        st = line.strip()
        if doc:
            doc = None if st.startswith(doc) else doc
            continue
        if st.startswith(('"""', '```')):
            doc, table = st[:3], None
            continue
        if not st:
            continue
        if st.startswith('#'):
            mm = GHERKIN_LANGUAGE.match(st)
            if mm and f['line'] is None:
                f['language'] = mm.group(1)
            continue
        if f['language'] != 'en':
            return f
        if st.startswith('|'):
            if ex is not None:
                if ex['header'] is None:
                    ex['header'], ex['headerLine'] = gherkin_cells(st), n
                else:
                    ex['rows'].append(gherkin_cells(st))
            elif sc is not None or table is not None:
                if table is None:
                    table = {'line': n, 'rows': []}
                    f['tables'].append(table)
                table['rows'].append(gherkin_cells(st))
            continue
        table = None
        if st.startswith('@'):
            tags += [t for t in st.split(' #')[0].split() if t.startswith('@')]
            continue
        mm = GHERKIN_HEADER.match(line)
        if not mm:
            ex = None if ex is not None and ex['header'] is not None else ex  # a step after an Examples table belongs to no table
            continue
        kind, name = GHERKIN_KINDS[mm.group(1)], mm.group(2).strip()
        if kind == 'feature':
            f.update(name=name, line=n, tags=tags)
        elif kind == 'rule':
            rule, sc, ex = {'name': name, 'line': n, 'tags': tags}, None, None
        elif kind == 'background':
            sc, ex = {'background': True}, None
        elif kind in ('scenario', 'outline'):
            sc, ex = {'name': name, 'line': n, 'outline': kind == 'outline', 'rule': rule, 'ownTags': tags, 'examples': []}, None
            f['scenarios'].append(sc)
        elif kind == 'examples' and sc is not None and 'examples' in sc:
            ex = {'name': name, 'line': n, 'tags': tags, 'header': None, 'headerLine': None, 'rows': []}
            sc['examples'].append(ex)
        tags = []
    return f


def read_properties(text):
    """[(line, key, value)] of a Java properties file: `key=value`, `key: value`, `key value`; `#` / `!` comments;
    a backslash at the end of a line continues it; escapes decoded"""
    out, lines, i = [], text.split('\n'), 0
    while i < len(lines):
        ln, start = lines[i].lstrip(), i + 1
        i += 1
        if not ln or ln[0] in '#!':
            continue
        while re.search(r'(?<!\\)(\\\\)*\\$', ln) and i < len(lines):
            ln = ln[:-1] + lines[i].lstrip()
            i += 1
        m = re.match(r'((?:\\.|[^=:\s\\])*)\s*[=:\s]\s*(.*)$', ln, re.S)
        key, val = (m.group(1), m.group(2)) if m else (ln, '')
        dec = lambda s: re.sub(r'\\(u[0-9a-fA-F]{4}|.)', lambda e: chr(int(e.group(1)[1:], 16)) if e.group(1)[0] == 'u' and len(e.group(1)) == 5
                               else {'t': '\t', 'n': '\n', 'r': '\r', 'f': '\f'}.get(e.group(1), e.group(1)), s)
        out.append((start, dec(key), dec(val)))
    return out


def read_xlsx(path):
    """{sheet name: [[cell text, …], …]} of an .xlsx workbook, read from its XML parts with the standard library
    (shared strings, inline strings, numbers as written); None when the file is no workbook"""
    import zipfile
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        return None
    ns = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    try:
        shared = []
        if 'xl/sharedStrings.xml' in z.namelist():
            for si in parse_xml(z.read('xl/sharedStrings.xml')).iter(ns + 'si'):
                shared.append(''.join(t.text or '' for t in si.iter(ns + 't')))
        wb = parse_xml(z.read('xl/workbook.xml'))
        rels = parse_xml(z.read('xl/_rels/workbook.xml.rels'))
        target = {r.get('Id'): r.get('Target') for r in rels}
        out = {}
        for sh in wb.iter(ns + 'sheet'):
            rid = sh.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')
            part = 'xl/' + target.get(rid, '').lstrip('/').replace('xl/', '', 1)
            if part not in z.namelist():
                continue
            rows = []
            for row in parse_xml(z.read(part)).iter(ns + 'row'):
                cells = {}
                for c in row.iter(ns + 'c'):
                    col = re.match(r'[A-Z]+', c.get('r', 'A'))
                    idx = 0
                    for ch in col.group() if col else 'A':
                        idx = idx * 26 + ord(ch) - 64
                    v = c.find(ns + 'v')
                    if c.get('t') == 's' and v is not None:
                        txt = shared[int(v.text)]
                    elif c.get('t') == 'inlineStr':
                        txt = ''.join(t.text or '' for t in c.iter(ns + 't'))
                    else:
                        txt = v.text if v is not None and v.text is not None else ''
                    cells[idx - 1] = txt
                rows.append([cells.get(k, '') for k in range(max(cells) + 1)] if cells else [])
            out[sh.get('name')] = rows
        return out
    except (KeyError, ET.ParseError, ValueError, IndexError):
        return None


def pom_info(root, rel):
    """identity, properties, dependencies and test-plugin configuration of a pom.xml"""
    with open(os.path.join(root, rel), 'rb') as fh:
        el = parse_xml(fh.read())
    ns = el.tag.split('}')[0] + '}' if el.tag.startswith('{') else ''
    g = lambda e, p: (e.findtext(ns + p) or '').strip() if e is not None else ''
    props = {local(p.tag): (p.text or '').strip() for p in (el.find(ns + 'properties') if el.find(ns + 'properties') is not None else [])}
    parent = el.find(ns + 'parent')

    def resolve(v):
        return re.sub(r'\$\{([^}]+)\}', lambda m: props.get(m.group(1), m.group(0)), v or '')
    deps = []
    for scope_el in [el.find(ns + 'dependencies'), *[dm.find(ns + 'dependencies') for dm in el.iter(ns + 'dependencyManagement')]]:
        for d in (scope_el if scope_el is not None else []):
            if local(d.tag) == 'dependency':
                deps.append({'groupId': g(d, 'groupId'), 'artifactId': g(d, 'artifactId'), 'version': resolve(g(d, 'version')),
                             'scope': g(d, 'scope')})
    plugins = []
    for p in el.iter(ns + 'plugin'):
        aid = g(p, 'artifactId')
        if aid in ('maven-surefire-plugin', 'maven-failsafe-plugin'):
            conf = p.find(ns + 'configuration')
            items = []
            for c in (conf.iter() if conf is not None else []):
                if c is conf or len(c):
                    continue
                items.append((local(c.tag), resolve((c.text or '').strip())))
            plugins.append({'artifactId': aid, 'version': resolve(g(p, 'version')), 'configuration': items})
    modules = [(m.text or '').strip() for m in el.iter(ns + 'module')]
    return {'file': rel, 'groupId': g(el, 'groupId') or g(parent, 'groupId'), 'artifactId': g(el, 'artifactId'), 'version': g(el, 'version') or g(parent, 'version'),
            'name': g(el, 'name'), 'description': g(el, 'description'), 'packaging': g(el, 'packaging'), 'properties': props,
            'dependencies': deps, 'plugins': plugins, 'modules': modules}


GRADLE_DEP = re.compile(r'''\b(implementation|testImplementation|api|compileOnly|runtimeOnly|testRuntimeOnly|compile|testCompile|androidTestImplementation)\s*\(?\s*(['"])([^'"]+)\2''')


def gradle_info(root, rel):
    with open(os.path.join(root, rel), encoding='utf-8', errors='replace') as fh:
        text = fh.read()
    deps = []
    for m in GRADLE_DEP.finditer(text):
        parts = m.group(3).split(':')
        deps.append({'groupId': parts[0], 'artifactId': parts[1] if len(parts) > 1 else '', 'version': parts[2] if len(parts) > 2 else '', 'scope': m.group(1)})
    runner = 'TestNG' if re.search(r'useTestNG\s*\(', text) else 'JUnit Platform' if re.search(r'useJUnitPlatform\s*\(', text) else ''
    props = [(m.group(1), m.group(2)) for m in re.finditer(r'''systemProperty\s*\(?\s*['"]([^'"]+)['"]\s*,\s*([^\n)]+)''', text)]
    return {'file': rel, 'dependencies': deps, 'runner': runner, 'systemProperties': props,
            'suites': re.findall(r'''suites\s*\(?\s*['"]([^'"]+)['"]''', text)}


class TestNGSuite:
    """a TestNG suite file: every element in document order with its attributes and its path from the root"""

    def __init__(self, root, rel):
        self.rel = rel
        with open(os.path.join(root, rel), 'rb') as fh:
            raw = fh.read()
        self.root_el = parse_xml(raw)
        text = raw.decode('utf-8', 'replace')
        self.elements = []  # (path, element, line)
        lines = iter_element_lines(text)

        def walk(e, path):
            p = f"{path}.{local(e.tag)}" if path else local(e.tag)
            self.elements.append((p, e, next(lines, 0)))
            for c in e:
                walk(c, p)
        walk(self.root_el, '')
        self.name = self.root_el.get('name', '')

    def tests(self):
        """[(test name, parameters, classes, methods include/exclude, groups include/exclude, packages)] per <test>"""
        out = []
        suite_params = {p.get('name'): p.get('value') for p in self.root_el.findall('parameter')}
        for t in self.root_el.iter('test'):
            params = dict(suite_params)
            params.update({p.get('name'): p.get('value') for p in t.findall('parameter')})
            classes = []
            for c in t.iter('class'):
                inc = [m.get('name') for m in c.iter('include')]
                exc = [m.get('name') for m in c.iter('exclude')]
                classes.append((c.get('name'), inc, exc))
            gi = [r.get('name') for g in t.iter('groups') for run in g.iter('run') for r in run.iter('include')]
            ge = [r.get('name') for g in t.iter('groups') for run in g.iter('run') for r in run.iter('exclude')]
            pk = [p.get('name') for p in t.iter('package')]
            out.append({'name': t.get('name', ''), 'parameters': params, 'classes': classes, 'groupsInclude': gi, 'groupsExclude': ge,
                        'packages': pk, 'attributes': dict(t.attrib)})
        return out


def iter_element_lines(text):
    """the line of each element's start tag in document order (comments, CDATA and declarations skipped)"""
    clean = re.sub(r'<!--.*?-->|<!\[CDATA\[.*?\]\]>|<\?.*?\?>|<!DOCTYPE[^>]*>', lambda m: re.sub(r'[^\n]', ' ', m.group()), text, flags=re.S)
    for m in re.finditer(r'<([A-Za-z_][\w.:-]*)', clean):
        yield clean.count('\n', 0, m.start()) + 1


# ------------------------------------------------------------------------------------------------ suite

LOGGING_FILE = re.compile(r'(?:log4j2?|logback|logging)[\w.-]*\.(?:xml|properties)$', re.I)  # a logging configuration by its name: the framework's own default names and their variants

SOURCE_KINDS = (('java', ('.java',)), ('side', ('.side',)), ('properties', ('.properties',)), ('csv', ('.csv',)), ('json', ('.json',)),
                ('xlsx', ('.xlsx',)), ('sql', ('.sql',)), ('yaml', ('.yaml', '.yml')), ('feature', ('.feature',)), ('xml', ('.xml',)), ('kotlin', ('.kt',)),
                ('groovy', ('.groovy',)))


def file_kind(rel):
    base = os.path.basename(rel)
    if base in ('pom.xml',):
        return 'pom'
    if base in ('build.gradle', 'build.gradle.kts', 'settings.gradle', 'settings.gradle.kts'):
        return 'gradle'
    if base.startswith('.env'):
        return 'env'
    low = base.lower()
    for kind, exts in SOURCE_KINDS:
        if low.endswith(exts):
            return kind
    return 'other'


class Suite:
    def __init__(self, path):
        self.input = os.path.abspath(path)
        self.errors = []  # (rel, message, what is lost)
        if os.path.isfile(self.input):
            if not self.input.lower().endswith('.side'):
                raise SystemExit(f"{path}: a source is a project folder, a .side file or a folder of .side files")
            self.root, self.files = os.path.dirname(self.input), [os.path.basename(self.input)]
        else:
            self.root = self._find_root(self.input)
            self.files = []
            for dp, dns, fns in os.walk(self.root):
                dns[:] = sorted(d for d in dns if not skipped_dir(os.path.relpath(dp, self.root), d))
                for f in sorted(fns):
                    self.files.append(os.path.relpath(os.path.join(dp, f), self.root).replace('\\', '/'))
        self.kinds = collections.defaultdict(list)
        for f in self.files:
            self.kinds[file_kind(f)].append(f)
        self.poms, self.gradles, self.testng, self.props, self.tables, self.jsons = [], [], [], [], [], []
        self.logging = []  # (file, framework, root element) of each XML logging configuration
        for f in self.kinds['pom']:
            self._guard(f, 'its dependencies and test-plugin configuration', lambda f=f: self.poms.append(pom_info(self.root, f)))
        for f in self.kinds['gradle']:
            if os.path.basename(f).startswith('build'):
                self._guard(f, 'its dependencies', lambda f=f: self.gradles.append(gradle_info(self.root, f)))
        for f in self.kinds['xml']:
            self._xml(f)
        for f in self.kinds['properties']:
            self._guard(f, 'its keys', lambda f=f: self.props.append((f, read_properties(self.read(f)))))
        for f in self.kinds['csv']:
            self._guard(f, 'its rows', lambda f=f: self.tables.append({'file': f, 'kind': 'csv', 'sheets': {'': list(csv.reader(io.StringIO(self.read(f))))}}))
        for f in self.kinds['xlsx']:
            book = read_xlsx(os.path.join(self.root, f))
            if book is None:
                self.errors.append((f, 'not a readable workbook', 'its rows'))
            else:
                self.tables.append({'file': f, 'kind': 'xlsx', 'sheets': book})
        for f in self.kinds['json']:
            self._guard(f, 'its values', lambda f=f: self.jsons.append((f, json.loads(self.read(f) or 'null'))))
        self.env_files = [(f, [k for _, k, _ in read_properties(self.read(f))]) for f in self.kinds['env']]
        self.features = []
        for f in self.kinds['feature']:
            self._guard(f, 'its scenarios and Examples tables', lambda f=f: self.features.append(read_feature(self.read(f), f)))
        self.jfiles = []
        for f in self.kinds['java']:
            try:
                self.jfiles.append(JavaFile(self.root, f))
            except (RecursionError, IndexError, ValueError) as e:
                self.errors.append((f, f"{type(e).__name__}: {e}", 'its classes, methods and call edges'))
        self.classes = []

        def flat(c):
            self.classes.append(c)
            for i in c.inner:
                flat(i)
        for jf in self.jfiles:
            for c in jf.classes:
                flat(c)
        self.by_name = collections.defaultdict(list)
        for c in self.classes:
            self.by_name[c.name].append(c)
        self.methods = [m for c in self.classes for m in c.methods]
        self.sides = []
        for f in self.kinds['side']:
            try:
                self.sides.append(SideProject(self, f))
            except (ValueError, KeyError, TypeError, AttributeError) as e:
                self.errors.append((f, f"{type(e).__name__}: {e}", 'its tests, suites and commands'))
        self.schema = schema_rows()
        self.secrets = set()
        self.mask_spans, self.config_secrets = {}, None
        for m in self.methods:
            m.facts = java_facts(self, m)
        classify(self)
        analyse_targets(self)
        build_edges(self)
        self._java_secrets_pass1()
        self._java_secrets_pass2()
        self._java_secrets_calls()
        self._java_secrets_options()
        self.rest_defaults = rest_defaults(self)
        for s in self.sides:
            s.collect_secrets()
        self.secrets = {s for s in self.secrets if isinstance(s, str) and len(s) >= 3 and not MODE_WORD.match(s) and not PLACEHOLDER.match(s)}
        self.run_output = run_outputs(self)
        self.tables = [t for t in self.tables if t['file'] not in self.run_output]
        self.jsons = [(f, doc) for f, doc in self.jsons if f not in self.run_output]

    # ---------------------------------------------------------------- loading

    @staticmethod
    def _find_root(start):
        has = lambda d: any(os.path.exists(os.path.join(d, n)) for n in ('pom.xml', 'build.gradle', 'build.gradle.kts'))
        sides, javas = False, False
        for dp, dns, fns in os.walk(start):
            dns[:] = [d for d in dns if not skipped_dir(os.path.relpath(dp, start), d)]
            sides = sides or any(f.lower().endswith('.side') for f in fns)
            javas = javas or any(f.endswith('.java') for f in fns)
        if sides and not javas:
            return start  # a folder of recordings: read as it is, never as part of the project above it
        d = start
        while True:
            if has(d):
                return d
            up = os.path.dirname(d)
            if up == d:
                return start
            d = up

    def read(self, rel):
        with open(os.path.join(self.root, rel), encoding='utf-8-sig', errors='replace') as fh:
            return fh.read().replace('\r\n', '\n')

    def _guard(self, rel, lost, fn):
        try:
            fn()
        except (ET.ParseError, ValueError, csv.Error, UnicodeDecodeError, KeyError) as e:
            self.errors.append((rel, f"{type(e).__name__}: {e}", lost))

    def _xml(self, rel):
        try:
            with open(os.path.join(self.root, rel), 'rb') as fh:
                head = fh.read(4096).decode('utf-8', 'replace')
        except OSError:
            return
        if re.search(r'<suite\b', head) and (re.search(r'testng', head, re.I) or re.search(r'<test\b|<classes\b|<suite-files\b', head) or 'testng' in rel.lower()):
            self._guard(rel, 'its tests, parameters and groups', lambda: self.testng.append(TestNGSuite(self.root, rel)))
        elif LOGGING_FILE.match(os.path.basename(rel)) and re.search(r'<(?:\w+:)?[Cc]onfiguration\b', head):
            def read():
                with open(os.path.join(self.root, rel), 'rb') as fh:
                    root = parse_xml(fh.read())
                base = os.path.basename(rel).lower()
                self.logging.append((rel, 'log4j2' if local(root.tag) == 'Configuration' else 'logback' if base.startswith('logback') else 'log4j', root))
            self._guard(rel, 'its appenders, loggers and levels', read)

    # ---------------------------------------------------------------- identity

    def dependencies(self):
        return [d for p in self.poms + self.gradles for d in p['dependencies']]

    def dep_version(self, group, artifact_rx):
        for d in self.dependencies():
            if d['groupId'] == group and re.fullmatch(artifact_rx, d['artifactId']):
                return d['version'] or '(managed)'
        return None

    def runners(self):
        imports = {i for jf in self.jfiles for i in jf.imports}
        out = []
        if any(i.startswith('org.junit.jupiter') for i in imports):
            out.append('JUnit 5')
        if any(i.startswith('org.junit.') and not i.startswith('org.junit.jupiter') and not i.startswith('org.junit.platform') for i in imports):
            out.append('JUnit 4')
        if any(i.startswith('org.testng') for i in imports):
            out.append('TestNG')
        if any(i.startswith('io.cucumber') or i.startswith('cucumber.api') for i in imports):
            out.append('Cucumber')
        return out

    # ---------------------------------------------------------------- secrets

    def _java_secrets_pass1(self):
        """literals a sensitive name holds: fields, properties, suite parameters, data-file columns, `.env` values"""
        for c in self.classes:
            T = c.jfile.toks
            for fl in c.fields:
                if fl.init and SENSITIVE.search(fl.name) and not is_locator_field(fl):
                    a, b = fl.init
                    for t in T[a:b]:
                        if t.kind in ('str', 'tb', 'chr'):
                            self.secrets.add(unquote(t))
        for _, kv in self.props:
            for _, k, v in kv:
                if SENSITIVE.search(k) and v:
                    self.secrets.add(v)
        for p in self.poms:  # a test plugin's system properties and the build's own properties
            for k, v in list(p['properties'].items()) + [kv for pl in p['plugins'] for kv in pl['configuration']]:
                if SENSITIVE.search(k) and v:
                    self.secrets.add(v)
        for g in self.gradles:
            for k, v in g['systemProperties']:
                if SENSITIVE.search(k):
                    self.secrets.update(mm.group(1) for mm in re.finditer(r'''['"]([^'"]+)['"]''', v))
        for s in self.testng:
            for _, e, _ in s.elements:
                if local(e.tag) == 'parameter' and SENSITIVE.search(e.get('name', '')) and e.get('value'):
                    self.secrets.add(e.get('value'))
        for _, _, root in self.logging:  # an appender's credential: an attribute or an element named for one
            for e in root.iter():
                self.secrets.update(v for k, v in e.attrib.items() if v and SENSITIVE.search(local(k)))
                if SENSITIVE.search(local(e.tag)) and (e.text or '').strip():
                    self.secrets.add(e.text.strip())
        for t in self.tables:
            for rows in t['sheets'].values():
                if rows:
                    cols = [i for i, h in enumerate(rows[0]) if SENSITIVE.search(h or '')]
                    for r in rows[1:]:
                        for i in cols:
                            if i < len(r) and r[i]:
                                self.secrets.add(r[i])
        for _, doc in self.jsons:
            for path, v in json_leaves(doc):
                if isinstance(v, str) and v and SENSITIVE.search(path.split('.')[-1].split('[')[0]):
                    self.secrets.add(v)
        for ft in self.features:  # a feature file's Examples column, data-table column or key-value row that names a credential
            tables = [[e['header'] or []] + e['rows'] for s in ft['scenarios'] for e in s['examples']] + [t['rows'] for t in ft['tables']]
            for rows in tables:
                cols = [i for i, h in enumerate(rows[0] if rows else []) if SENSITIVE.search(h)]
                for r in rows[1:]:
                    self.secrets.update(r[i] for i in cols if i < len(r) and r[i])
                self.secrets.update(r[1] for r in rows if len(r) == 2 and r[1] and SENSITIVE.search(r[0]))
        for f in self.kinds['env']:
            for _, k, v in read_properties(self.read(f)):
                if v and (SENSITIVE.search(k) or not f.endswith(('.example', '.sample', '.template'))):
                    self.secrets.add(v)  # a real .env's values are never shown; an example's credential placeholders neither

    def _java_secrets_pass2(self):
        """literals a method hands to a sensitive name: a local, an assignment, a project method's sensitive parameter,
        a key/value call, a `sendKeys` into a control whose locator or field names a credential, a data row bound to a
        test's sensitive parameter"""
        for m in self.methods:
            f = m.facts
            for name, val in f['assigned_literals']:
                if SENSITIVE.search(name):
                    self.secrets.add(val)
            for _, kind, val in f['literals']:  # a credential member inside a script or JSON a literal holds
                if kind in ('str', 'tb'):
                    self.secrets.update(mm.group(3) for mm in SECRET_IN_TEXT[2].finditer(val) if mm.group(3))
            for c in f['calls']:
                lits = [(i, v) for i, v in enumerate(c['arg_values']) if v and 'str' in v]
                if not lits:
                    continue
                if c['name'] == 'sendKeys' and SENSITIVE.search(c['recv']):
                    self.secrets.update(v['str'] for _, v in lits)
                if c['name'] in ('put', 'setProperty', 'addArguments', 'setCapability') and len(c['arg_values']) == 2 and c['arg_values'][0] \
                        and 'str' in c['arg_values'][0] and SENSITIVE.search(c['arg_values'][0]['str']) and c['arg_values'][1] and 'str' in c['arg_values'][1]:
                    self.secrets.add(c['arg_values'][1]['str'])
                for tgt in resolve_call(self, m, c):
                    for i, v in lits:
                        if i < len(tgt.params) and SENSITIVE.search(tgt.params[i][1]):
                            self.secrets.add(v['str'])
        sensitive_occ = lambda o: bool(SENSITIVE.search(f"{value_plain(o['value']) or ''} {o['field'] or ''}"))
        for occ in self.occs:  # a literal typed into a control whose locator or field names a credential
            if sensitive_occ(occ):
                for act in occ['actions']:
                    if act['action'] in ('sendKeys', 'actions.sendKeys'):
                        self.secrets.update(v['str'] for v in act.get('args', []) if v and 'str' in v)
        for m in self.methods:  # a literal handed to a helper together with such a control: type(passwordField, "…")
            for c in m.facts['calls']:
                lits = [v['str'] for v in c['arg_values'] if v and 'str' in v]
                if lits and len(c['arg_toks']) > 1:
                    refs = [r for p, q in c['arg_toks'] for r in self.resolver.loc(m, p, q, c['line']) + self.resolver.elem(m, p, q, c['line'])]
                    if any(r.get('occ') and sensitive_occ(r['occ']) for r in refs):
                        self.secrets.update(lits)
        sensitive = {(m.key, p[1]) for m in self.methods for p in m.params if SENSITIVE.search(p[1])}
        for m in self.methods:  # a parameter typed into a credential control: type(passwordField, pass), passwordField.sendKeys(pass)
            for c in m.facts['calls']:
                refs = [r for p, q in c['arg_toks'] for r in self.resolver.loc(m, p, q, c['line']) + self.resolver.elem(m, p, q, c['line'])]
                if c['name'] == 'sendKeys' and c['recv_toks']:
                    refs += self.resolver.elem(m, *c['recv_toks'], c['line'])
                if any(r.get('occ') and sensitive_occ(r['occ']) for r in refs):
                    sensitive.update((m.key, a.strip()) for a in c['args'] if any(p[1] == a.strip() for p in m.params))
        for _ in range(4):  # a parameter handed unchanged to a credential parameter is a credential: submit(user, pass) -> password
            for m in self.methods:
                for c in m.facts['calls']:
                    for tgt in resolve_call(self, m, c):
                        for i, arg in enumerate(c['args']):
                            if i < len(tgt.params) and (tgt.key, tgt.params[i][1]) in sensitive and any(p[1] == arg.strip() for p in m.params):
                                sensitive.add((m.key, arg.strip()))
        for m in self.methods:  # a literal a call hands to a credential parameter, by name or by flow: submit(user, "bad-password")
            for c in m.facts['calls']:
                for tgt in resolve_call(self, m, c):
                    for i, v in enumerate(c['arg_values']):
                        if v and 'str' in v and i < len(tgt.params) and (tgt.key, tgt.params[i][1]) in sensitive:
                            self.secrets.add(v['str'])
        for m in self.methods:
            for src in data_sources_of(self, m):
                for row in src.get('rows', []):
                    for i, cell in enumerate(row):
                        col = (src.get('columns') or [])[i] if i < len(src.get('columns') or []) else ''
                        if (SENSITIVE.search(col or '') or (m.key, col) in sensitive) and isinstance(cell, str) and cell:
                            self.secrets.add(cell)

    def _java_secrets_calls(self):
        """literals an HTTP or JDBC call hands to a credential: a header, cookie or parameter whose name is one, the secret of
        an authentication, a JDBC password"""
        for m in self.methods:
            for c in m.facts['calls']:
                nm, vals = c['name'], c['arg_values']
                lit = lambda k: vals[k]['str'] if k < len(vals) and vals[k] and 'str' in vals[k] else None
                if nm in ('header', 'setHeader', 'addHeader', 'cookie', 'queryParam', 'formParam', 'param', 'pathParam', 'setRequestProperty', 'addRequestProperty') and len(vals) >= 2:
                    if lit(0) and lit(1) and SECRET_NAME.search(lit(0)):
                        self.secrets.add(lit(1))
                elif nm in ('headers', 'cookies', 'queryParams', 'formParams', 'params', 'pathParams') and len(vals) % 2 == 0:
                    for k in range(0, len(vals), 2):
                        if lit(k) and lit(k + 1) and SECRET_NAME.search(lit(k)):
                            self.secrets.add(lit(k + 1))
                elif nm in AUTH_NAMES and re.search(r'auth\s*\(|preemptive', c['recv']):
                    self.secrets.update(lit(k) for k in range(1 if nm in ('basic', 'digest', 'ntlm', 'form') else 0, len(vals)) if lit(k))
                elif nm == 'getConnection' and len(vals) >= 3 and lit(2):
                    self.secrets.add(lit(2))
                elif nm in ('setPassword', 'setPasswd') and lit(0):
                    self.secrets.add(lit(0))

    def _java_secrets_options(self):
        """literals a picocli option or parameter named for a credential defaults to (its `defaultValue`, its `fallbackValue`, its
        field's initialiser), and what an `args[i]` read falls back to when a credential is assigned from it"""
        def strings(v):
            return [w['str'] for w in v['list'] if w and 'str' in w] if v and 'list' in v else [v['str']] if v and 'str' in v else []
        for c in self.classes:
            for owner in c.fields + c.methods:
                for a in owner.annotations:
                    if a.simple not in PICOCLI_OWNERS or not ann_fqn(c.jfile, a.name).startswith('picocli.'):
                        continue
                    if SENSITIVE.search(' '.join(strings(ann_member(self, c, a, 'names')) + [owner.name])):
                        for key in ('defaultValue', 'fallbackValue'):
                            self.secrets.update(strings(ann_member(self, c, a, key)))
                        if isinstance(owner, Field) and owner.init:
                            self.secrets.update(unquote(t) for t in c.jfile.toks[owner.init[0]:owner.init[1]] if t.kind in ('str', 'tb', 'chr'))
        for m in self.entries:
            if m.entry['kind'] == 'main':
                for r in args_reads(self, m):
                    if not r.get('whole') and r['var'] and SENSITIVE.search(r['var']):
                        jf = r['m'].cls.jfile
                        self.secrets.update(unquote(t) for t in jf.toks[r['stmt'][0]:r['stmt'][1]] if t.kind in ('str', 'tb', 'chr'))
                        self.secrets.update(strings(r['default']))

    def mask(self, text):
        """`text` with its credential shapes and secret literals masked; a list, tuple or mapping member by member"""
        if isinstance(text, dict):
            return {self.mask(k): self.mask(v) for k, v in text.items()}
        if isinstance(text, (list, tuple)):
            return type(text)(self.mask(v) for v in text)
        if not isinstance(text, str) or isinstance(text, JavaLit):
            return text
        text = mask_text(text)
        for sec in sorted(self.secrets, key=len, reverse=True):
            if sec in text:
                text = text.replace(sec, '***')
        return text

    def safe(self, text):
        """`text` `mask`ed, then `visible`: text a rendering prints as it is (a source line, code, a name)"""
        if isinstance(text, (dict, list, tuple)):
            return type(text)(self.safe(v) for v in text) if not isinstance(text, dict) else {self.safe(k): self.safe(v) for k, v in text.items()}
        if not isinstance(text, str):
            return text
        return visible(self.mask(text))

    def mask_row(self, row):
        """a data row masked cell by cell; a cell masked whole that equals the value of a credential key of a properties
        file says which one - never the value"""
        if self.config_secrets is None:
            self.config_secrets = collections.defaultdict(list)
            for f, kv in self.props:
                for _, k, v in kv:
                    if v and SENSITIVE.search(k):
                        self.config_secrets[v].append(f"{f} {k}")
        out = []
        for c in row:
            m = self.mask(c)
            if isinstance(c, str) and not isinstance(c, JavaLit) and m == '***' and c in self.config_secrets:
                m = f"*** (= {', '.join(self.config_secrets[c])})"
            out.append(m)
        return out

    def source_line(self, jf, n):
        """line `n` of a source file as a dump prints it: the text of its string literals and comments masked, the code
        between them as written - `this.password = password;` names a field, it holds no secret - and the initialiser of a
        locator field as written, a locator's value being no secret whatever the field is named (`PASSWORD = By.id("password")`)"""
        if jf.rel not in self.mask_spans:
            exempt = [(jf.toks[fl.init[0]].start, jf.toks[fl.init[1] - 1].end) for c in self.classes if c.jfile is jf for fl in c.fields if fl.init and is_locator_field(fl)]
            lits = [(t.start, t.end) for t in jf.toks if t.kind in ('str', 'tb', 'chr')] + [(c.start, c.end) for c in jf.comments]
            self.mask_spans[jf.rel] = [(a, b) for a, b in sorted(lits) if not any(ea <= a and b <= eb for ea, eb in exempt)]
        start = sum(len(ln) + 1 for ln in jf.lines[:n - 1])
        line = jf.lines[n - 1]
        out, pos = [], 0
        for a, b in self.mask_spans[jf.rel]:
            a, b = max(a - start, 0), min(b - start, len(line))
            if a < b and a >= pos:
                out += [visible(line[pos:a]), self.safe(line[a:b])]
                pos = b
        return ''.join(out) + visible(line[pos:])

    def code_text(self, jf, a, b):
        """the source of tokens a..b on one line, as a card quotes it: each string, char and text block literal masked, a
        comment too, the code between them as written"""
        if b <= a:
            return ''
        out, pos = [], jf.toks[a].start
        for t in jf.toks[a:b]:
            gap = jf.code[pos:t.start]
            out.append(self.mask(gap) if '/' in gap else gap)
            out.append(self.mask(t.text) if t.kind in ('str', 'tb', 'chr') else t.text)
            pos = t.end
        return visible(one_line(''.join(out)))

    def vtext(self, v):
        """a value as a rendering prints it, masked"""
        return value_text(self.mask_value(v))

    def mask_value(self, v):
        if v is None:
            return None
        if 'list' in v:
            return {**v, 'list': [self.mask_value(w) for w in v['list']]}
        return {k: (self.mask(w) if k in ('str', 'template', 'expr') else w) for k, w in v.items()}


def is_locator_field(fl):
    """a field holding a locator or an element: its name says what it finds, its literal is the locator's value"""
    return bool(re.match(r'(By|WebElement|List<WebElement>|ByChained|ByAll)$', fl.type.replace(' ', ''))
                or any(a.simple in ('FindBy', 'FindBys', 'FindAll') for a in fl.annotations))


def json_leaves(value, path=''):
    """(path, scalar) of every leaf of a JSON value: `a.b` for a member, `a[0]` for a list element"""
    if isinstance(value, dict) and value:
        return [x for k, v in value.items() for x in json_leaves(v, f"{path}.{k}" if path else k)]
    if isinstance(value, list) and value:
        return [x for i, v in enumerate(value) for x in json_leaves(v, f"{path}[{i}]")]
    return [(path, value)]


# ------------------------------------------------------------------------------------------------ Java facts

ASSERT_STATIC = {'assertEquals', 'assertNotEquals', 'assertTrue', 'assertFalse', 'assertNull', 'assertNotNull', 'assertSame', 'assertNotSame',
                 'assertThrows', 'assertDoesNotThrow', 'assertAll', 'assertArrayEquals', 'assertIterableEquals', 'assertLinesMatch',
                 'assertTimeout', 'assertTimeoutPreemptively', 'assertInstanceOf', 'assertThat', 'assertEqualsNoOrder', 'assertNotEqualsDeep',
                 'assertEqualsDeep', 'fail', 'expectThrows', 'assertListContains', 'assertListNotContains', 'assertListContainsObject',
                 'assertListNotContainsObject', 'assertContains'}
ASSUME = {'assumeTrue', 'assumeFalse', 'assumingThat', 'assumeThat', 'abort'}
LOG_RECV = re.compile(r'^(?:System\.(?:out|err)|(?:\w+\.)?(?:log|logger|LOG|LOGGER|Log|Logger|log4j|slf4j)|getLogger\(.*\)|Reporter)$')
LIST_LAMBDAS = ('forEach', 'map', 'filter', 'anyMatch', 'allMatch', 'noneMatch', 'mapToDouble', 'mapToInt', 'mapToLong', 'peek', 'flatMap', 'removeIf')
LOG_NAMES = {'println', 'print', 'printf', 'info', 'debug', 'warn', 'warning', 'error', 'trace', 'fine', 'finer', 'finest', 'severe', 'log', 'fatal'}


def java_facts(x, m):
    """what a method does, read from its body tokens: calls (receiver, arguments, values), constructions, literals,
    locals, assertions, logs, waits, throws, catches, control flow, method references"""
    jf, T = m.cls.jfile, m.cls.jfile.toks
    f = {'calls': [], 'news': [], 'literals': [], 'control': collections.Counter(), 'control_lines': [], 'locals': {}, 'local_inits': collections.defaultdict(list),
         'assigned_literals': [], 'method_refs': [], 'catches': [], 'throws': [], 'returns': [], 'sleeps': [], 'logs': [], 'asserts': [], 'casts': []}
    m.facts = f
    for p in m.params:
        f['locals'][p[1]] = p[0]
    if not m.body:
        return f
    a, b = m.body
    for i in range(a + 1, b):  # locals first: a call's argument value reads them
        t = T[i]
        nxt = T[i + 1]
        if t.kind == 'id' and nxt.kind == 'id' and nxt.text not in JAVA_KEYWORDS - CONTEXTUAL and t.text not in JAVA_KEYWORDS - {'var'} \
                and T[i + 2].text in ('=', ';', ':', ',', ')') and T[i - 1].text not in ('.', 'new'):
            f['locals'][nxt.text] = t.text
        if t.text == '>' and nxt.kind == 'id' and T[i + 2].text in ('=', ';', ':'):  # a generic local: List<WebElement> rows =
            k, depth = i, 0
            while k > a:
                depth += T[k].text == '>'
                depth -= T[k].text == '<'
                if depth == 0:
                    break
                k -= 1
            if T[k - 1].kind == 'id':
                f['locals'][nxt.text] = jf.text(k - 1, i + 1).replace(' ', '')
        if t.kind == 'id' and nxt.text == '=' and T[i - 1].text != '.' and t.text not in JAVA_KEYWORDS:
            e, depth = i + 2, 0
            while e < b:
                tx = T[e].text
                if tx in '([{':
                    depth += 1
                elif tx in ')]}':
                    if depth == 0:
                        break
                    depth -= 1
                elif depth == 0 and tx in (';', ','):
                    break
                e += 1
            f['local_inits'][t.text].append((t.line, (i + 2, e)))
            if e == i + 3 and T[i + 2].kind in ('str', 'tb'):
                f['assigned_literals'].append((t.text, unquote(T[i + 2])))
        if t.kind == 'id' and nxt.text == '->' and T[i - 1].text == '(' and T[i - 2].text in ('until',):
            f['locals'][t.text] = 'WebDriver'  # wait.until(d -> d.findElement(…)): the condition receives the driver
        elif t.kind == 'id' and nxt.text == '->' and T[i - 1].text in ('(', ',') and T[i - 2].text in LIST_LAMBDAS and T[i - 3].text == '.':
            # a lambda over a list's elements: rows.forEach(r -> …), rows.stream().map(e -> e.getText())
            rs = receiver_start(T, i - 2, a)
            if rs is not None:
                re_ = i - 3
                if T[re_ - 1].text == ')' and T[re_ - 2].text == '(' and T[re_ - 3].text == 'stream' and T[re_ - 4].text == '.':
                    re_ -= 4
                f['local_inits'][t.text].append((t.line, (rs, re_)))
                f.setdefault('foreach', set()).add(t.text)
                f['locals'].setdefault(t.text, 'var')
        if t.text == 'for' and nxt.text == '(':
            k = match(T, i + 1, '(', ')')
            colon = next((q for q in range(i + 2, k) if T[q].text == ':' and T[q - 1].kind == 'id'), None)
            if colon:
                f['local_inits'][T[colon - 1].text].append((t.line, (colon + 1, k)))
                f['locals'].setdefault(T[colon - 1].text, T[colon - 2].text)
                f.setdefault('foreach', set()).add(T[colon - 1].text)
    for i in range(a + 1, b):
        t = T[i]
        if t.kind in ('str', 'tb', 'chr', 'num'):
            f['literals'].append((t.line, t.kind, unquote(t) if t.kind != 'num' else signed_number(T, i)))
        elif t.kind == 'id' and t.text in ('true', 'false'):
            f['literals'].append((t.line, 'bool', t.text))
        if t.kind == 'id' and t.text in CONTROL:
            f['control'][t.text] += 1
            f['control_lines'].append((t.line, t.text))
        if t.text == '::' and T[i + 1].kind == 'id':
            f['method_refs'].append((t.line, T[i - 1].text, T[i + 1].text, i))
        if t.text == 'catch' and T[i + 1].text == '(':
            k = match(T, i + 1, '(', ')')
            f['catches'].append((t.line, one_line(jf.text(i + 2, k))))
        if t.text in ('return', 'throw') and T[i - 1].text != '.':
            k, depth = i + 1, 0
            while k < b:
                depth += T[k].text in '([{'
                depth -= T[k].text in ')]}'
                if T[k].text == ';' and depth <= 0:
                    break
                k += 1
            f['returns' if t.text == 'return' else 'throws'].append((t.line, one_line(jf.text(i + 1, k)), (i + 1, k)))
        if t.text == '(' and T[i + 1].kind == 'id' and T[i + 2].text == ')' and T[i + 3].kind in ('id', 'op') and T[i + 3].text not in (';', ')', ',', '.', '+', '-', '?', ':', '=', '&&', '||') \
                and T[i + 1].text[:1].isupper():
            f['casts'].append((t.line, T[i + 1].text, i))
        if t.text == 'new' and T[i + 1].kind == 'id':
            k = i + 1
            while T[k + 1].text == '.' and T[k + 2].kind == 'id':
                k += 2
            typ = jf.text(i + 1, k + 1)
            j = k + 1
            if T[j].text == '<':
                depth = 0
                while j < b:
                    depth += T[j].text == '<'
                    depth -= T[j].text == '>'
                    j += 1
                    if depth <= 0:
                        break
            if T[j].text == '(':
                e = match(T, j, '(', ')')
                args = split_args(T, j, e)
                f['news'].append({'line': t.line, 'type': typ, 'args': [one_line(jf.text(p, q)) for p, q in args], 'arg_toks': args, 'i': i, 'end': e,
                                  'arg_values': [evaluate(x, m, p, q, t.line) for p, q in args]})
        if t.text in ('super', 'this') and T[i + 1].text == '(' and T[i - 1].text != '.':  # constructor chaining
            e = match(T, i + 1, '(', ')')
            typ = (m.cls.extends[0] if m.cls.extends else '') if t.text == 'super' else m.cls.name
            f['news'].append({'line': t.line, 'type': typ, 'args': [one_line(jf.text(p, q)) for p, q in split_args(T, i + 1, e)],
                              'arg_toks': split_args(T, i + 1, e), 'i': i, 'end': e, 'chain': t.text, 'arg_values': []})
        if t.kind == 'id' and T[i + 1].text == '(' and t.text not in JAVA_KEYWORDS and T[i - 1].text != 'new' \
                and not (T[i - 1].kind == 'id' and T[i - 1].text not in JAVA_KEYWORDS) and T[i - 1].text != '@':
            e = match(T, i + 1, '(', ')')
            recv = receiver_start(T, i, a)
            if recv is not None and T[recv].text == 'new' and all(T[q].kind == 'id' or T[q].text == '.' for q in range(recv + 1, i)):
                continue  # a nested type's construction: new Cookie.Builder(…)
            args = split_args(T, i + 1, e)
            call = {'line': t.line, 'recv': one_line(jf.text(recv, i - 1)) if recv is not None else '', 'recv_toks': (recv, i - 1) if recv is not None else None,
                    'name': t.text, 'args': [one_line(jf.text(p, q)) for p, q in args], 'arg_toks': args, 'i': i, 'end': e,
                    'arg_values': [evaluate(x, m, p, q, t.line) for p, q in args]}
            f['calls'].append(call)
            if t.text == 'sleep' and call['recv'] in ('Thread', 'TimeUnit.SECONDS', 'TimeUnit.MILLISECONDS', 'Uninterruptibles') or t.text == 'sleepUninterruptibly':
                f['sleeps'].append((t.line, call['recv'], call['args']))
            if t.text in LOG_NAMES and LOG_RECV.match(call['recv']):
                f['logs'].append((t.line, call['recv'], t.text, call['args']))
            if (t.text in ASSERT_STATIC or t.text.startswith('assert')) and (not call['recv'] or call['recv'] in ('Assert', 'Assertions', 'AssertJUnit', 'Assume', 'Assumptions')
                                                                             or re.search(r'soft|assert', call['recv'], re.I)):
                f['asserts'].append(call)
            elif t.text in ASSUME and (not call['recv'] or call['recv'] in ('Assumptions', 'Assume')):
                f['asserts'].append(call)
    return f


def receiver_start(T, i, a):
    """start token index of the receiver expression of the call at i (`x.y().z(` -> index of x), or None when unqualified"""
    if i - 1 <= a or T[i - 1].text != '.':
        return None
    k = i - 2
    while k > a:
        tx = T[k].text
        if tx in (')', ']'):
            k = back_match(T, k, a)
            if k - 1 > a and (T[k - 1].kind == 'id' or T[k - 1].text in ('>',)):
                k -= 1
                if T[k].text == '>':  # a generic construction: new ArrayList<>()
                    depth = 0
                    while k > a:
                        depth += T[k].text == '>'
                        depth -= T[k].text == '<'
                        if depth == 0:
                            break
                        k -= 1
                    k -= 1
                if k - 1 > a and T[k - 1].text == 'new':
                    k -= 1
                    return k
                if k - 1 > a and T[k - 1].text == '.':
                    k -= 2
                    continue
                return k
            if T[k - 1].text == '.':
                k -= 2
                continue
            return k
        if T[k].kind in ('id', 'str', 'tb') or tx in ('this', 'super'):
            if k - 1 > a and T[k - 1].text == '.':
                k -= 2
                continue
            if k - 1 > a and T[k - 1].text == 'new':
                return k - 1
            return k
        return k + 1
    return k


def back_match(T, k, a):
    """index of the bracket opening the one at k, scanning back"""
    close = T[k].text
    open_ = {')': '(', ']': '[', '}': '{'}[close]
    depth = 0
    while k > a:
        if T[k].text == close:
            depth += 1
        elif T[k].text == open_:
            depth -= 1
            if depth == 0:
                return k
        k -= 1
    return k


def evaluate(x, m, a, b, line, depth=0, cls=None):
    """the value of an expression's tokens a..b in method m (or a field initialiser of `cls`): a string, a number or a
    boolean literal; a constant's value; a concatenation or a `String.format` as a template whose run-time parts are
    `{{part}}`; an array or a list of values; else the expression's text"""
    cls = cls or m.cls
    T = cls.jfile.toks
    a, b = strip_parens(T, a, b)
    if b <= a or depth > 8:
        return None
    if b - a == 1:
        t = T[a]
        if t.kind in ('str', 'tb', 'chr'):
            return {'str': unquote(t)}
        if t.kind == 'num':
            return {'num': t.text}
        if t.text in ('true', 'false'):
            return {'bool': t.text}
    if b - a == 2 and T[a].text == '-' and T[a + 1].kind == 'num':
        return {'num': '-' + T[a + 1].text}
    text = cls.jfile.text(a, b)
    if T[a].text == '(' and T[a + 1].kind == 'id' and T[a + 2].text == ')' and a + 3 < b:  # a cast: (String) x
        return evaluate(x, m, a + 3, b, line, depth + 1, cls)
    parts = top_split(T, a, b, '+')
    if len(parts) > 1 and all(q > p for p, q in parts):
        vals = [evaluate(x, m, p, q, line, depth + 1, cls) for p, q in parts]
        if any(v and ('str' in v or 'template' in v) for v in vals):
            out, params, literal = [], [], True
            for (p, q), v in zip(parts, vals):
                if v and 'str' in v:
                    out.append(v['str'])
                elif v and 'num' in v:
                    out.append(v['num'])
                elif v and 'template' in v:
                    out.append(v['template'])
                    params += v['parameters']
                    literal = False
                else:
                    name = re.sub(r'\s+', '', cls.jfile.text(p, q))
                    out.append('{{' + name + '}}')
                    params.append(name)
                    literal = False
            return {'str': ''.join(out)} if literal else {'template': ''.join(out), 'parameters': params}
    if all(t.kind == 'id' or t.text == '.' for t in T[a:b]) and T[a].kind == 'id':
        v = resolve_name(x, m, text, line, depth, cls)
        if v is not None:
            return v
        return {'expr': text}
    if T[b - 1].text == ')' and b - a > 3 and ((T[a].text == 'String' and T[a + 1].text == '.' and T[a + 2].text == 'format' and T[a + 3].text == '(')
                                               or (T[a].text == 'format' and T[a + 1].text == '(')):
        o = a + 3 if T[a].text == 'String' else a + 1
        if match(T, o, '(', ')') == b - 1:
            args = split_args(T, o, b - 1)
            if args:
                fmt = evaluate(x, m, args[0][0], args[0][1], line, depth + 1, cls)
                if fmt and 'str' in fmt:
                    rest = [(p, q, evaluate(x, m, p, q, line, depth + 1, cls)) for p, q in args[1:]]
                    return format_template(cls, fmt['str'], rest)
    if T[b - 1].text == ')' and b - a > 4:
        fm = next((q for q in range(a, b - 2) if T[q].text == '.' and T[q + 1].text == 'formatted' and T[q + 2].text == '('), None)
        if fm is not None and match(T, fm + 2, '(', ')') == b - 1:  # "pattern".formatted(a, b)
            fmt = evaluate(x, m, a, fm, line, depth + 1, cls)
            if fmt and 'str' in fmt:
                rest = [(p, q, evaluate(x, m, p, q, line, depth + 1, cls)) for p, q in split_args(T, fm + 2, b - 1)]
                return format_template(cls, fmt['str'], rest)
    if T[a].text == '{' and T[b - 1].text == '}':
        return {'list': [evaluate(x, m, p, q, line, depth + 1, cls) or {'expr': cls.jfile.text(p, q)} for p, q in split_args(T, a, b - 1)]}
    if T[a].text == 'new' and T[b - 1].text == '}':
        o = next((q for q in range(a, b) if T[q].text == '{'), None)
        if o is not None:
            return {'list': [evaluate(x, m, p, q, line, depth + 1, cls) or {'expr': cls.jfile.text(p, q)} for p, q in split_args(T, o, b - 1)]}
    lm = re.match(r'(?:Arrays\s*\.\s*asList|List\s*\.\s*of|Set\s*\.\s*of|Stream\s*\.\s*of)\s*\(', text)
    if lm and T[b - 1].text == ')':
        o = next(q for q in range(a, b) if T[q].text == '(')
        return {'list': [evaluate(x, m, p, q, line, depth + 1, cls) or {'expr': cls.jfile.text(p, q)} for p, q in split_args(T, o, b - 1)]}
    return {'expr': text}


def format_template(cls, fmt, rest):
    """a `String.format` pattern as a template: each conversion takes its argument's literal value or `{{argument}}`"""
    out, params, n, literal, pos = [], [], 0, True, 0
    for mm in FORMAT_SPEC.finditer(fmt):
        out.append(fmt[pos:mm.start()])
        pos = mm.end()
        if mm.group(1) == '%':
            out.append('%')
            continue
        if mm.group(1) == 'n':
            out.append('\n')
            continue
        explicit = re.match(r'%(\d+)\$', mm.group())
        k = int(explicit.group(1)) - 1 if explicit else n
        n += 0 if explicit else 1
        if k < len(rest):
            p, q, v = rest[k]
            if v and ('str' in v or 'num' in v):
                out.append(v.get('str', v.get('num')))
            else:
                name = re.sub(r'\s+', '', cls.jfile.text(p, q))
                out.append('{{' + name + '}}')
                params.append(name)
                literal = False
        else:
            out.append(mm.group())
    out.append(fmt[pos:])
    return {'str': ''.join(out)} if literal else {'template': ''.join(out), 'parameters': params}


def resolve_name(x, m, name, line, depth, cls):
    """the value a name holds: a local's latest literal assignment before `line`, a field's initialiser in the class,
    its outer classes or superclasses, another class's constant (`Locators.LOGIN`); None for a parameter, a run-time
    value or an expression"""
    parts = name.split('.')
    if parts[0] == 'this':
        parts = parts[1:]
        if not parts:
            return None
    if len(parts) == 1:
        nm = parts[0]
        if m and m.facts and m.cls is cls:
            if any(p[1] == nm for p in m.params) and not m.facts['local_inits'].get(nm):
                return None
            inits = [r for ln, r in m.facts['local_inits'].get(nm, []) if ln <= line]
            if inits and nm not in m.facts.get('foreach', ()):
                p, q = inits[-1]
                v = evaluate(x, m, p, q, line, depth + 1, cls)
                return v if v and 'expr' not in v else None
            if nm in m.facts['locals']:
                return None
        for c in class_scope(x, cls):
            for fl in c.fields:
                if fl.name == nm and fl.init:
                    v = evaluate(x, None, fl.init[0], fl.init[1], fl.line, depth + 1, c)
                    return v if v and 'expr' not in v else None
        return None
    owner, nm = '.'.join(parts[:-1]), parts[-1]
    for c in x.by_name.get(owner.split('.')[-1], []):
        for fl in c.fields:
            if fl.name == nm and fl.init:
                v = evaluate(x, None, fl.init[0], fl.init[1], fl.line, depth + 1, c)
                return v if v and 'expr' not in v else None
    return None


def class_scope(x, cls):
    """a class, its outer classes and its project superclasses: where a simple name resolves"""
    out, seen, c = [], set(), cls
    while c and c.key not in seen:
        seen.add(c.key)
        out.append(c)
        out += [h for h in x_hierarchy(x, c)[1:] if h.key not in seen]
        c = c.outer
    return out


def x_hierarchy(x, cls):
    out, c, seen = [], cls, set()
    while c and c.key not in seen:
        seen.add(c.key)
        out.append(c)
        sup = c.extends[0].split('<')[0].split('.')[-1] if c.extends else None
        nxt = x.by_name.get(sup, []) if sup else []
        c = nxt[0] if nxt else None
    return out


# ------------------------------------------------------------------------------------------------ roles

TEST_ANN = ('Test', 'ParameterizedTest', 'RepeatedTest', 'TestFactory', 'TestTemplate')
HOOK_ANN = {'BeforeEach': 'before each test', 'AfterEach': 'after each test', 'BeforeAll': 'once before the class', 'AfterAll': 'once after the class',
            'Before': 'before each test', 'After': 'after each test', 'BeforeClass': 'once before the class', 'AfterClass': 'once after the class',
            'BeforeMethod': 'before each test method', 'AfterMethod': 'after each test method', 'BeforeTest': 'once before the <test> block',
            'AfterTest': 'once after the <test> block', 'BeforeSuite': 'once before the suite', 'AfterSuite': 'once after the suite',
            'BeforeGroups': 'once before the groups', 'AfterGroups': 'once after the groups'}
HOOK_BEFORE = {'BeforeEach', 'BeforeAll', 'Before', 'BeforeClass', 'BeforeMethod', 'BeforeTest', 'BeforeSuite', 'BeforeGroups'}
VOCAB_PACKAGES = ('org.openqa.selenium', 'org.junit', 'org.testng', 'org.assertj', 'org.hamcrest', 'io.github.bonigarcia', 'io.restassured', 'java.net.http',
                  'java.sql', 'javax.sql', 'picocli', 'org.apache.poi', 'org.apache.commons.csv', 'io.cucumber')
VOCAB_CLASSES = ('java.net.HttpURLConnection', 'java.net.URL', 'java.net.URI', 'java.nio.file.Files', 'java.io.FileWriter', 'java.io.FileOutputStream',
                 'java.io.PrintWriter', 'java.io.BufferedWriter', 'java.io.OutputStreamWriter', 'java.util.concurrent.Executors',
                 'java.util.concurrent.ExecutorService', 'java.util.concurrent.ScheduledExecutorService', 'java.util.concurrent.ScheduledFuture',
                 'java.util.concurrent.Future', 'java.util.concurrent.TimeUnit', 'java.util.concurrent.ScheduledThreadPoolExecutor',
                 'java.util.concurrent.ThreadPoolExecutor')  # single classes of a package the project's code otherwise owns
LANG_VOCAB = {'System', 'Runtime', 'Thread'}  # java.lang classes the source names without an import


def in_vocab(fq):
    return fq.startswith(VOCAB_PACKAGES) or any(fq == c or fq.startswith(c + '.') for c in VOCAB_CLASSES)
LISTENER_TYPES = {'ITestListener', 'ISuiteListener', 'IInvokedMethodListener', 'IRetryAnalyzer', 'IReporter', 'IAnnotationTransformer', 'IHookable',
                  'IConfigurationListener', 'IExecutionListener', 'TestWatcher', 'BeforeEachCallback', 'AfterEachCallback', 'BeforeAllCallback',
                  'AfterAllCallback', 'BeforeTestExecutionCallback', 'AfterTestExecutionCallback', 'TestExecutionExceptionHandler',
                  'ParameterResolver', 'InvocationInterceptor', 'TestRule', 'TestWatchman', 'RunListener', 'Extension', 'WebDriverListener',
                  'WebDriverEventListener'}
DRIVER_CLASSES = {'ChromeDriver', 'FirefoxDriver', 'EdgeDriver', 'SafariDriver', 'InternetExplorerDriver', 'RemoteWebDriver', 'ChromiumDriver', 'OperaDriver'}


CUCUMBER_JAVA = {'Before', 'After', 'BeforeStep', 'AfterStep', 'BeforeAll', 'AfterAll', 'ParameterType', 'DataTableType', 'DocStringType',
                 'DefaultParameterTransformer', 'DefaultDataTableEntryTransformer', 'DefaultDataTableCellTransformer', 'Transpose', 'Scenario',
                 'Status', 'PendingException', 'StepDefinitionAnnotation', 'StepDefinitionAnnotations'}
CUCUMBER_EN = {'Given', 'When', 'Then', 'And', 'But'}
NOT_STEP_KEYWORDS = CUCUMBER_JAVA | set(TEST_ANN) | set(HOOK_ANN) | {'Override', 'Deprecated', 'SuppressWarnings', 'SafeVarargs', 'FunctionalInterface', 'DataProvider',
                                                            'FindBy', 'FindBys', 'FindAll'}  # names another wildcard import supplies
CUCUMBER_LANG = re.compile(r'io\.cucumber\.java\.[a-z_]+')


def cucumber_wildcard(wild, head, annotation):
    """the Cucumber package a wildcard import supplies `head` from: `io.cucumber.java` holds the hooks and type registrations, each
    `io.cucumber.java.<lang>` only the step keywords of one Gherkin language, so an annotation the first does not hold comes from the one
    language package imported (Java rejects a simple name two wildcard imports both supply)"""
    if head in CUCUMBER_JAVA and 'io.cucumber.java' in wild:
        return 'io.cucumber.java'
    langs = [w for w in wild if CUCUMBER_LANG.fullmatch(w)]
    if annotation and len(langs) == 1 and (head in CUCUMBER_EN if langs[0] == 'io.cucumber.java.en' else head not in NOT_STEP_KEYWORDS):
        return langs[0]
    return None


def ann_fqn(jf, name, annotation=True):
    """the fully qualified name of an annotation (or, `annotation=False`, a type) as `jf` imports it, `?.Name` when no import names it"""
    if '.' in name and name.split('.')[0][:1].islower():
        return name
    head = name.split('.')[0]
    for imp in jf.imports:
        if not imp.startswith('static') and imp.endswith('.' + head):
            return imp + name[len(head):]
    wild = [imp[:-2] for imp in jf.imports if imp.endswith('.*') and not imp.startswith('static')]
    for w in wild:
        if f"{w}.{head}" in VOCAB_CLASSES:
            return w + '.' + name
    cuke = cucumber_wildcard(wild, head, annotation)
    if cuke:
        return cuke + '.' + name
    vocab = [w for w in wild if w.startswith(VOCAB_PACKAGES)]
    if len(vocab) == 1:
        return vocab[0] + '.' + name
    if jf.package and any(c.name == head for c in getattr(jf, 'classes', [])):
        return jf.package + '.' + name
    return '?.' + name


def framework_of(jf, ann):
    fq = ann_fqn(jf, ann.name)
    if fq.startswith('org.junit.jupiter'):
        return 'JUnit 5'
    if fq.startswith('org.junit.'):
        return 'JUnit 4'
    if fq.startswith('org.testng'):
        return 'TestNG'
    imports = ' '.join(jf.imports)
    return 'TestNG' if 'org.testng' in imports else 'JUnit 5' if 'org.junit.jupiter' in imports else 'JUnit 4' if 'org.junit' in imports else '?'


def glue_ann(jf, ann):
    """a Cucumber glue annotation: a step keyword of any Gherkin language (`io.cucumber.java.<lang>`), a hook, a type registration"""
    return ann_fqn(jf, ann.name).startswith('io.cucumber.java.')


def lambda_glue(c):
    """the `io.cucumber.java8` interfaces a class implements (`En`, one per Gherkin language, `LambdaGlue`): its constructor registers
    lambda steps and hooks, run by the runner as annotated glue is"""
    wild = 'io.cucumber.java8.*' in c.jfile.imports
    return [t for t in c.implements if ann_fqn(c.jfile, t.split('<')[0], annotation=False).startswith('io.cucumber.java8.')
            or (wild and ann_fqn(c.jfile, t.split('<')[0], annotation=False).startswith('?.'))]


def glue_label(x, m):
    """what makes a call-graph root glue: its annotation, the lambda interfaces its class implements, the per-scenario construction"""
    if m.glue_ann:
        return ann_text(x, m.glue_ann)
    if m.glue_lambda:
        return f"lambda steps and hooks (implements {', '.join(m.glue_lambda)})"
    return 'constructor (a new instance for each scenario)'


def cucumber_runner(c):
    """a class the runner starts the scenarios from: TestNG's base class, JUnit 4's runner, a JUnit Platform suite of the Cucumber engine"""
    types = [t.split('<')[0].split('.')[-1] for t in c.extends]
    return 'AbstractTestNGCucumberTests' in types or any(a.simple == 'CucumberOptions' or (a.simple == 'RunWith' and 'Cucumber' in a.text())
                                                         or (a.simple == 'IncludeEngines' and 'cucumber' in a.text()) for a in c.annotations)


def vocab_ann(jf, ann):
    fq = ann_fqn(jf, ann.name)
    return in_vocab(fq) or (fq.startswith('?.') and ann.simple in TEST_ANN + tuple(HOOK_ANN) + ('DataProvider', 'FindBy', 'FindBys', 'FindAll'))


def ann_member(x, m_or_cls, ann, key):
    """a member of an annotation as a value, None when absent"""
    for k, (p, q) in ann.members():
        if k == key:
            cls = m_or_cls.cls if isinstance(m_or_cls, Method) else m_or_cls
            return evaluate(x, None, p, q, ann.line, 0, cls)
    return None


def classify(x):
    """roles of classes and methods: tests (and the runner that declares them), hooks, data providers, page objects
    and their bases, driver factories, listeners"""
    pf_classes = set()
    for m in x.methods:
        for c in m.facts['calls']:
            if c['name'] == 'initElements' and c['recv'] in ('PageFactory', ''):
                if len(c['args']) > 1 and c['args'][1].strip() == 'this':
                    pf_classes.add(m.cls.key)
                elif len(c['args']) > 1:
                    tgt = re.sub(r'\.class$|^new\s+|\(.*$', '', c['args'][1].strip())
                    pf_classes.update(k.key for k in x.by_name.get(tgt.split('.')[-1], []))
    x.pagefactory = set()
    for c in x.classes:
        if any(h.key in pf_classes for h in x_hierarchy(x, c)):
            x.pagefactory.add(c.key)
    x.tests, x.hooks, x.providers = [], [], []
    for c in x.classes:
        cls_test = next((a for a in c.annotations if a.simple == 'Test' and vocab_ann(c.jfile, a)), None)
        lam = lambda_glue(c)
        for m in c.methods:
            anns = [a for a in m.annotations if vocab_ann(c.jfile, a)]
            g = next((a for a in anns if glue_ann(c.jfile, a)), None)
            t = next((a for a in anns if a.simple in TEST_ANN), None)
            h = next((a for a in anns if a.simple in HOOK_ANN), None)
            if g:
                m.role, m.glue_ann = 'glue', g  # the Cucumber runner calls it from the feature files: never a JUnit hook of the same name
            elif lam and m.kind == 'constructor':
                m.role, m.glue_ann, m.glue_lambda = 'glue', None, lam
            elif t:
                m.role, m.test_ann, m.runner = 'test', t, framework_of(c.jfile, t)
            elif h:
                m.role, m.hook_ann = 'hook', h
            elif any(a.simple == 'DataProvider' for a in anns):
                m.role = 'data-provider'
            elif cls_test and m.kind == 'method' and 'public' in m.mods and 'static' not in m.mods and m.body:
                m.role, m.test_ann, m.runner = 'test', cls_test, 'TestNG'  # a TestNG class-level @Test makes every public method a test
            elif m.kind == 'constructor':
                m.role = 'constructor'
        if any(m.role == 'glue' and m.glue_ann for m in c.methods):  # the runner builds a glue class anew for each scenario
            for m in c.methods:
                if m.kind == 'constructor':
                    m.role, m.glue_ann, m.glue_lambda = 'glue', None, None
    for m in x.methods:
        if m.role == 'test':
            x.tests.append(m)
            for a in m.annotations:
                if a.simple == 'MethodSource':
                    v = ann_member(x, m, a, 'value')
                    names = [w.get('str') for w in v['list']] if v and 'list' in v else [v.get('str')] if v and 'str' in v else [m.name]
                    for nm in names:
                        for p in x.methods:
                            if p.cls is m.cls and p.name == (nm or '').split('#')[-1].split('(')[0]:
                                p.role = 'data-provider'
        elif m.role == 'hook':
            x.hooks.append(m)
    x.providers = [m for m in x.methods if m.role == 'data-provider']
    x.glue = [m for m in x.methods if m.role == 'glue']
    find_entries(x)
    entry_classes = {m.cls.key for m in x.entries}
    test_classes = {m.cls.key for m in x.tests}
    for c in x.classes:
        types = [t.split('<')[0].split('.')[-1] for t in c.extends + c.implements]
        locs = [fl for fl in c.fields if re.match(r'(By|WebElement|List\s*<\s*WebElement\s*>)$', fl.type.replace(' ', '')) or any(a.simple in ('FindBy', 'FindBys', 'FindAll') for a in fl.annotations)]
        has_driver = any(re.search(r'\bWebDriver\b', fl.type) for h in x_hierarchy(x, c) for fl in h.fields) or \
            any(re.search(r'\bWebDriver\b', p[0]) for m in c.methods if m.kind == 'constructor' for p in m.params)
        if c.key in test_classes:
            c.role = 'test class'
        elif cucumber_runner(c):
            c.role = 'cucumber runner'
        elif any(m.role == 'glue' for m in c.methods):
            c.role = 'glue'
        elif any(t in LISTENER_TYPES for t in types):
            c.role = 'listener'
        elif c.key in entry_classes:
            c.role = 'scheduled job' if all(m.entry['kind'] in ('scheduled', 'job') for m in x.entries if m.cls is c) else 'entry point'
        elif locs and (has_driver or c.key in x.pagefactory):
            c.role = 'page object'
        elif any(n['type'] in DRIVER_CLASSES or n['type'].endswith(('ChromeOptions', 'FirefoxOptions', 'EdgeOptions')) for m in c.methods for n in m.facts['news']):
            c.role = 'driver factory'
        elif has_driver or locs:
            c.role = 'page object' if locs else 'support'
        elif c.kind == 'enum':
            c.role = 'enum'
        else:
            c.role = 'support'
    for c in x.classes:  # a base its page objects or test classes extend
        subs = [d for d in x.classes if d is not c and c in x_hierarchy(x, d)[1:]]
        if subs and c.role in ('support', 'page object') and any(d.role == 'page object' for d in subs) and not any(fl for fl in c.fields if fl.annotations and any(a.simple.startswith('Find') for a in fl.annotations)):
            c.role = 'page base' if c.role == 'support' else c.role
        if subs and any(d.role == 'test class' for d in subs) and c.role in ('support', 'test class'):
            c.role = 'test base' if c.key not in test_classes else 'test class'
    for m in x.methods:
        if m.role == 'method':
            m.role = {'page object': 'page method', 'page base': 'page method', 'listener': 'listener', 'driver factory': 'driver set-up'}.get(m.cls.role, 'helper')


# ------------------------------------------------------------------------------------------------ receiver types

RETURNS = {
    'WebDriver': {'findElement': 'WebElement', 'findElements': 'List<WebElement>', 'switchTo': 'TargetLocator', 'navigate': 'Navigation', 'manage': 'Options'},
    'RemoteWebDriver': {'findElement': 'WebElement', 'findElements': 'List<WebElement>', 'switchTo': 'TargetLocator', 'navigate': 'Navigation', 'manage': 'Options'},
    'ChromeDriver': {'findElement': 'WebElement', 'findElements': 'List<WebElement>', 'switchTo': 'TargetLocator', 'navigate': 'Navigation', 'manage': 'Options'},
    'WebElement': {'findElement': 'WebElement', 'findElements': 'List<WebElement>', 'getShadowRoot': 'SearchContext'},
    'SearchContext': {'findElement': 'WebElement', 'findElements': 'List<WebElement>'},
    'TargetLocator': {'frame': 'WebDriver', 'parentFrame': 'WebDriver', 'defaultContent': 'WebDriver', 'window': 'WebDriver', 'newWindow': 'WebDriver',
                      'alert': 'Alert', 'activeElement': 'WebElement'},
    'Options': {'timeouts': 'Timeouts', 'window': 'Window', 'logs': 'Logs'},
    'Timeouts': {'implicitlyWait': 'Timeouts', 'pageLoadTimeout': 'Timeouts', 'scriptTimeout': 'Timeouts', 'setScriptTimeout': 'Timeouts'},
    'Select': {'getFirstSelectedOption': 'WebElement', 'getWrappedElement': 'WebElement', 'getOptions': 'List<WebElement>', 'getAllSelectedOptions': 'List<WebElement>'},
    'RelativeLocator': {'with': 'RelativeBy'},
    'ExpectedConditions': {},
    'Actions': {'build': 'Action'},
    'WebDriverManager': {'chromedriver': 'WebDriverManager', 'firefoxdriver': 'WebDriverManager', 'edgedriver': 'WebDriverManager', 'getInstance': 'WebDriverManager'},
    'ChromeOptions': {}, 'FirefoxOptions': {}, 'EdgeOptions': {},
    'Assertions': {'assertThat': 'AbstractAssert', 'assertThatThrownBy': 'AbstractAssert', 'assertThatCode': 'AbstractAssert'},
    'SoftAssertions': {'assertThat': 'AbstractAssert'},
    'Cookie.Builder': {'build': 'Cookie'},
    'RestAssured': {'given': 'RequestSpecification', 'with': 'RequestSpecification', 'when': 'RequestSpecification', 'expect': 'ResponseSpecification',
                    **{v: 'Response' for v in ('get', 'post', 'put', 'patch', 'delete', 'head', 'options', 'request')}},
    'RequestSpecification': {**{n: 'RequestSpecification' for n in (
        'baseUri', 'basePath', 'port', 'header', 'headers', 'cookie', 'cookies', 'contentType', 'accept', 'body', 'queryParam', 'queryParams', 'pathParam',
        'pathParams', 'formParam', 'formParams', 'param', 'params', 'multiPart', 'filter', 'config', 'relaxedHTTPSValidation', 'urlEncodingEnabled', 'redirects',
        'proxy', 'spec', 'specification', 'and', 'with', 'given', 'when', 'noFilters')},
        'auth': 'AuthenticationSpecification', 'log': 'RequestLogSpecification', 'expect': 'ResponseSpecification',
        **{v: 'Response' for v in ('get', 'post', 'put', 'patch', 'delete', 'head', 'options', 'trace', 'request')}},
    'AuthenticationSpecification': {'preemptive': 'PreemptiveAuthSpec', **{n: 'RequestSpecification' for n in ('basic', 'digest', 'ntlm', 'form', 'oauth', 'oauth2', 'certificate', 'none')}},
    'PreemptiveAuthSpec': {n: 'RequestSpecification' for n in ('basic', 'oauth', 'oauth2')},
    'RequestLogSpecification': {n: 'RequestSpecification' for n in ('all', 'body', 'headers', 'cookies', 'params', 'parameters', 'method', 'uri', 'ifValidationFails')},
    'ResponseSpecification': {**{n: 'ResponseSpecification' for n in ('statusCode', 'statusLine', 'body', 'header', 'headers', 'cookie', 'contentType', 'time', 'and')},
                              'when': 'RequestSpecification', 'given': 'RequestSpecification'},
    'Response': {'then': 'ValidatableResponse', 'andReturn': 'Response', 'thenReturn': 'Response'},
    'ValidatableResponse': {**{n: 'ValidatableResponse' for n in ('statusCode', 'statusLine', 'body', 'header', 'headers', 'cookie', 'cookies', 'contentType', 'time',
                                                                  'assertThat', 'and', 'using', 'spec', 'rootPath')},
                            'extract': 'ExtractableResponse', 'log': 'ValidatableResponseLogSpec'},
    'ValidatableResponseLogSpec': {n: 'ValidatableResponse' for n in ('all', 'body', 'headers', 'cookies', 'status', 'ifError', 'ifStatusCodeIsEqualTo', 'ifValidationFails')},
    'ExtractableResponse': {'response': 'Response'},
    'RestAssuredConfig': {'config': 'RestAssuredConfig', 'httpClient': 'RestAssuredConfig', 'sslConfig': 'RestAssuredConfig', 'redirect': 'RestAssuredConfig'},
    'HttpClientConfig': {'httpClientConfig': 'HttpClientConfig', 'setParam': 'HttpClientConfig'},
    'HttpClient': {'newBuilder': 'HttpClient.Builder', 'newHttpClient': 'HttpClient', 'send': 'HttpResponse'},
    'HttpClient.Builder': {'build': 'HttpClient'},
    'HttpRequest': {'newBuilder': 'HttpRequest.Builder'},
    'HttpRequest.Builder': {'build': 'HttpRequest'},
    'HttpResponse': {'headers': 'HttpHeaders', 'request': 'HttpRequest'},
    'URL': {'openConnection': 'HttpURLConnection'},
    'URI': {'create': 'URI', 'toURL': 'URL'},
    'DriverManager': {'getConnection': 'Connection'},
    'DataSource': {'getConnection': 'Connection'},
    'Connection': {'prepareStatement': 'PreparedStatement', 'prepareCall': 'CallableStatement', 'createStatement': 'Statement', 'getMetaData': 'DatabaseMetaData',
                   'setSavepoint': 'Savepoint'},
    'Statement': {'executeQuery': 'ResultSet', 'getGeneratedKeys': 'ResultSet', 'getResultSet': 'ResultSet', 'getConnection': 'Connection'},
    'PreparedStatement': {'executeQuery': 'ResultSet', 'getGeneratedKeys': 'ResultSet', 'getResultSet': 'ResultSet', 'getConnection': 'Connection'},
    'CallableStatement': {'executeQuery': 'ResultSet', 'getGeneratedKeys': 'ResultSet', 'getResultSet': 'ResultSet', 'getConnection': 'Connection'},
    'ResultSet': {'getStatement': 'Statement', 'getMetaData': 'ResultSetMetaData'},
    'Executors': {**{n: 'ScheduledExecutorService' for n in ('newScheduledThreadPool', 'newSingleThreadScheduledExecutor')},
                  **{n: 'ExecutorService' for n in ('newFixedThreadPool', 'newCachedThreadPool', 'newSingleThreadExecutor', 'newWorkStealingPool',
                                                    'newVirtualThreadPerTaskExecutor', 'newThreadPerTaskExecutor')}},
    'ExecutorService': {'submit': 'Future'},
    'ScheduledExecutorService': {'submit': 'Future', 'schedule': 'ScheduledFuture', 'scheduleAtFixedRate': 'ScheduledFuture', 'scheduleWithFixedDelay': 'ScheduledFuture'},
    'Runtime': {'getRuntime': 'Runtime'},
    'Files': {'newBufferedWriter': 'BufferedWriter'},
    'Workbook': {'createSheet': 'Sheet', 'createCellStyle': 'CellStyle', 'createFont': 'Font', 'getSheet': 'Sheet', 'getSheetAt': 'Sheet', 'createDataFormat': 'DataFormat'},
    'XSSFWorkbook': {'createSheet': 'XSSFSheet', 'createCellStyle': 'CellStyle', 'createFont': 'Font', 'getSheet': 'XSSFSheet', 'getSheetAt': 'XSSFSheet', 'createDataFormat': 'DataFormat'},
    'HSSFWorkbook': {'createSheet': 'HSSFSheet', 'createCellStyle': 'CellStyle', 'createFont': 'Font', 'getSheet': 'HSSFSheet', 'getSheetAt': 'HSSFSheet', 'createDataFormat': 'DataFormat'},
    'SXSSFWorkbook': {'createSheet': 'SXSSFSheet', 'createCellStyle': 'CellStyle', 'createFont': 'Font', 'getSheet': 'SXSSFSheet', 'getSheetAt': 'SXSSFSheet', 'createDataFormat': 'DataFormat'},
    'Sheet': {'createRow': 'Row', 'getRow': 'Row'}, 'XSSFSheet': {'createRow': 'XSSFRow', 'getRow': 'XSSFRow'}, 'HSSFSheet': {'createRow': 'HSSFRow', 'getRow': 'HSSFRow'},
    'SXSSFSheet': {'createRow': 'SXSSFRow', 'getRow': 'SXSSFRow'},
    'Row': {'createCell': 'Cell', 'getCell': 'Cell'}, 'XSSFRow': {'createCell': 'XSSFCell', 'getCell': 'XSSFCell'}, 'HSSFRow': {'createCell': 'HSSFCell', 'getCell': 'HSSFCell'},
    'SXSSFRow': {'createCell': 'SXSSFCell', 'getCell': 'SXSSFCell'},
    'Cell': {}, 'XSSFCell': {}, 'HSSFCell': {}, 'SXSSFCell': {}, 'CellStyle': {}, 'Font': {}, 'DataFormat': {},
}
NESTED_TYPES = {('HttpResponse', 'BodyHandlers'): 'HttpResponse.BodyHandlers', ('HttpRequest', 'BodyPublishers'): 'HttpRequest.BodyPublishers',
                ('HttpResponse', 'BodySubscribers'): 'HttpResponse.BodySubscribers'}
TYPE_ALIAS = {'BodyHandlers': 'HttpResponse.BodyHandlers', 'BodyPublishers': 'HttpRequest.BodyPublishers', 'BodySubscribers': 'HttpResponse.BodySubscribers'}
SELF_RETURNING = {'HttpClient.Builder', 'HttpRequest.Builder', 'Actions', 'RelativeBy', 'FluentWait', 'WebDriverWait', 'AbstractAssert', 'WebDriverManager', 'ChromeOptions', 'FirefoxOptions',
                  'EdgeOptions', 'SafariOptions', 'Timeouts', 'Cookie.Builder'}
KNOWN_VOCAB = {'TargetLocator', 'Navigation', 'Options', 'Timeouts', 'Window', 'Alert', 'SearchContext', 'RelativeBy', 'Action', 'Logs',
               'AbstractAssert', 'ExpectedCondition', 'WebElement', 'WebDriver', 'By', 'Cookie'}
EC_RETURNS_ELEMENT = {'visibilityOfElementLocated', 'visibilityOf', 'elementToBeClickable', 'presenceOfElementLocated', 'presenceOfNestedElementLocatedBy'}


def type_name(t):
    return (t or '').replace(' ', '').split('<')[0].split('.')[-1].rstrip('[]')


def vtype(t, alias=True):
    """a type as a member label names it: generics dropped, a nested type with its outer type (`Cookie.Builder`), a nested
    type imported by its own name with its outer type as well (`BodyHandlers`)"""
    base = (t or '').replace(' ', '').split('<')[0].rstrip('[]')
    parts = base.split('.')
    caps = [p for p in parts if p[:1].isupper()]
    label = '.'.join(caps) if caps else base
    return TYPE_ALIAS.get(label, label) if alias else label


def type_fqn(m, typ):
    """the fully qualified name of a simple type name as seen from m's file, `?.Name` when no import names it"""
    head = typ.split('.')[0]
    if head in KNOWN_VOCAB or head in RETURNS:
        imp = next((i for i in m.cls.jfile.imports if i.endswith('.' + head) and not i.startswith('static')), None)
        return imp or 'org.openqa.selenium.?.' + typ
    return ann_fqn(m.cls.jfile, typ, annotation=False)


def static_owner(x, m, name):
    """the class a statically imported method comes from: an import naming it, or the one wildcard static import whose
    class documents it (schema.md), or the only wildcard"""
    imps = [i[len('static'):] for i in m.cls.jfile.imports if i.startswith('static')]
    for i in imps:
        if i.endswith('.' + name):
            return i.rsplit('.', 2)[-2], i.rsplit('.', 1)[0]
    wild = [i[:-2] for i in imps if i.endswith('.*')]
    for w in wild:
        if schema_status(x.schema, f"{w.split('.')[-1]}.{name}"):
            return w.split('.')[-1], w
    if len(wild) == 1:
        return wild[0].split('.')[-1], wild[0]
    return None, None


def field_of(x, cls, name):
    for c in class_scope(x, cls):
        for fl in c.fields:
            if fl.name == name:
                return fl
    return None


def method_named(x, cls, name, nargs=None):
    """the methods of that name in the class, its outer classes and its superclasses: the nearest class holding one of the
    arity asked, else the nearest holding any (overloads of a superclass are not hidden by one of another arity)"""
    fallback = []
    for c in class_scope(x, cls):
        hit = [mm for mm in c.methods if mm.name == name and (nargs is None or len(mm.params) == nargs)]
        if hit:
            return hit
        if not fallback:
            fallback = [mm for mm in c.methods if mm.name == name]
    return fallback if nargs is not None else []


def expr_type(x, m, a, b, line, depth=0):
    """the static type of an expression's tokens a..b in m, as far as the source declares it: a local, a parameter, a
    field, a construction, a cast, a project method's return type, a vocabulary type's known return, a static class"""
    T = m.cls.jfile.toks
    a, b = strip_parens(T, a, b)
    if b <= a or depth > 12:
        return None
    if T[a].text == '(' and T[a + 1].kind == 'id':  # a cast: ((JavascriptExecutor) driver)
        k = match(T, a, '(', ')')
        if k + 1 <= b and all(t.kind == 'id' or t.text in ('.', '<', '>', ',') for t in T[a + 1:k]):
            if k + 1 == b:
                return None
            return m.cls.jfile.text(a + 1, k).replace(' ', '')
    if b - a == 1 and T[a].kind in ('str', 'tb'):
        return 'String'
    if T[a].text == 'new' and T[a + 1].kind == 'id':
        k = a + 1
        while T[k + 1].text == '.' and T[k + 2].kind == 'id':
            k += 2
        j = k + 1
        if T[j].text == '<':
            depth_ = 0
            while j < b:
                depth_ += T[j].text == '<'
                depth_ -= T[j].text == '>'
                j += 1
                if depth_ <= 0:
                    break
        if T[j].text == '(' and match(T, j, '(', ')') == b - 1:
            return m.cls.jfile.text(a + 1, k + 1)
    # the last link of a chain: `.name(...)` or `.name`
    end = b - 1
    if T[end].text == ')':
        o = back_match(T, end, a - 1)
        nm = o - 1
        if nm >= a and T[nm].kind == 'id':
            if nm - 1 >= a and T[nm - 1].text == '.':
                rt = expr_type(x, m, a, nm - 1, line, depth + 1)
                return member_return(x, m, rt, T[nm].text, (o, end), line)
            if nm == a:  # unqualified call
                own = method_named(x, m.cls, T[nm].text, len(split_args(T, o, end)))
                if own:
                    return own[0].ret.strip() or None
                owner, _ = static_owner(x, m, T[nm].text)
                if owner:
                    return member_return(x, m, owner, T[nm].text, (o, end), line)
        return None
    if T[end].kind == 'id':
        if end - 1 >= a and T[end - 1].text == '.':
            rt = expr_type(x, m, a, end - 1, line, depth + 1)
            if rt is None:
                if all(t.kind == 'id' or t.text == '.' for t in T[a:end - 1]):
                    owner = m.cls.jfile.text(a, end - 1)
                    if owner[:1].isupper():
                        return type_name(owner)  # an enum constant (Keys.ENTER, How.XPATH) is of its enum's type
                return None
            if (vtype(rt), T[end].text) in NESTED_TYPES:
                return NESTED_TYPES[(vtype(rt), T[end].text)]
            fl = None
            for c in x.by_name.get(type_name(rt), []):
                fl = field_of(x, c, T[end].text)
                if fl:
                    return fl.type
            if T[end].text[:1].isupper() and type_name(rt) in x.by_name:
                return T[end].text
            return None
        nm = T[end].text
        if nm == 'this':
            return m.cls.name
        if nm in m.facts['locals']:
            t = m.facts['locals'][nm]
            if t == 'var':
                inits = [r for ln, r in m.facts['local_inits'].get(nm, []) if ln <= line]
                if inits:
                    return expr_type(x, m, inits[-1][0], inits[-1][1], line, depth + 1)
                return None
            if nm in m.facts.get('foreach', ()) and t == 'var':
                return None
            return t
        fl = field_of(x, m.cls, nm)
        if fl:
            return fl.type
        if nm[:1].isupper():
            return nm  # a class used statically
    return None


def member_return(x, m, rt, name, args, line):
    """the type a call `name` on a receiver of type `rt` returns"""
    if not rt:
        return None
    full = vtype(rt)
    if full in RETURNS and name in RETURNS[full]:
        return RETURNS[full][name]
    if full in SELF_RETURNING and '.' in full:
        return full
    tn = type_name(rt)
    if tn in x.by_name:
        for c in x.by_name[tn]:
            hit = method_named(x, c, name)
            if hit:
                return hit[0].ret.strip() or None
        return None
    if tn in ('ThreadLocal', 'Optional', 'AtomicReference', 'Supplier') and name in ('get', 'orElseThrow', 'orElse'):
        inner = re.search(r'<\s*([\w.]+)', rt.replace(' ', ''))
        return inner.group(1) if inner else None
    if tn in ('List', 'ArrayList') and name == 'get':
        inner = re.search(r'<\s*([\w.]+)', rt.replace(' ', ''))
        return inner.group(1) if inner else None
    if tn in ('WebDriverWait', 'FluentWait', 'Wait') and name == 'until':
        T = m.cls.jfile.toks
        o, e = args
        inner = split_args(T, o, e)
        cond = m.cls.jfile.text(*inner[0]) if inner else ''
        cm = re.search(r'(\w+)\s*\(', cond)
        if cm and cm.group(1) in EC_RETURNS_ELEMENT:
            return 'WebElement'
        if cm and cm.group(1) == 'alertIsPresent':
            return 'Alert'
        if cm and cm.group(1) in ('frameToBeAvailableAndSwitchToIt',):
            return 'WebDriver'
        if cm and cm.group(1) in ('visibilityOfAllElementsLocatedBy', 'presenceOfAllElementsLocatedBy', 'visibilityOfAllElements', 'numberOfElementsToBeMoreThan'):
            return 'List<WebElement>'
        return None
    if tn in RETURNS and name in RETURNS[tn]:
        return RETURNS[tn][name]
    if tn in SELF_RETURNING and name not in ('perform', 'until', 'setup', 'create', 'getResult'):
        return tn
    if tn == 'WebDriverManager' and name == 'create':
        return 'WebDriver'
    return None


def member_calls(x, m):
    """(`Type.member`, line) of every call on a receiver the script can type as a vocabulary type (Selenium, JUnit,
    TestNG, AssertJ, Hamcrest, WebDriverManager), and `Type.<new>` of every construction of one. Core JDK and the
    project's own classes are plain code, read in the dump"""
    out = []
    T = m.cls.jfile.toks
    own = set(x.by_name)
    for c in m.facts['calls']:
        if c['recv_toks']:
            rt = expr_type(x, m, c['recv_toks'][0], c['recv_toks'][1], c['line'])
        else:
            if method_named(x, m.cls, c['name']):
                continue
            rt, _ = static_owner(x, m, c['name'])
        tn, label = type_name(rt), vtype(rt)
        if not tn or tn in own or not tn[:1].isupper():
            continue
        fq = type_fqn(m, vtype(rt, False).split('.')[0]) if tn not in KNOWN_VOCAB else 'org.openqa.selenium.' + tn
        if c['recv_toks'] is None and rt:
            _, fq_owner = static_owner(x, m, c['name'])
            fq = fq_owner or fq
        if in_vocab(fq) or tn in KNOWN_VOCAB or (tn in LANG_VOCAB and fq.startswith('?.'))                 or ((tn in RETURNS or label in RETURNS or tn in SELF_RETURNING or label in SELF_RETURNING) and (fq.startswith('?.') or '.?.' in fq)):
            out.append((f"{label}.{c['name']}", c['line']))
    for n in m.facts['news']:
        tn, label = type_name(n['type']), vtype(n['type'])
        if tn in own or n.get('chain'):
            continue
        fq = type_fqn(m, vtype(n['type'], False).split('.')[0])
        if in_vocab(fq) or tn in DRIVER_CLASSES or (tn in LANG_VOCAB and fq.startswith('?.')):
            out.append((f"{label}.<new>", n['line']))
    return out


def resolve_call(x, m, c):
    """the project methods a call can reach"""
    nargs = len(c['args'])
    recv = c['recv'].strip()
    if not recv or recv in ('this', 'super'):
        scope = m.cls if recv != 'super' else (x.by_name.get(type_name(m.cls.extends[0]), [None])[0] if m.cls.extends else None)
        out = method_named(x, scope, c['name'], nargs) if scope else []
    else:
        rt = expr_type(x, m, c['recv_toks'][0], c['recv_toks'][1], c['line']) if c['recv_toks'] else None
        out = []
        for cls in x.by_name.get(type_name(rt), []) if rt else []:
            out += method_named(x, cls, c['name'], nargs)
    if len(out) > 1:  # overloads: the ones whose parameter types the arguments' declared types match
        types = [type_name(expr_type(x, m, p, q, c['line'])) for p, q in c['arg_toks']]
        fit = [k for k in out if len(k.params) == nargs and all(not t or t == type_name(k.params[i][0]) for i, t in enumerate(types))]
        out = fit or out
    return out


# ------------------------------------------------------------------------------------------------ locators and actions

VALUE_TYPES = {'String', 'CharSequence', 'int', 'long', 'double', 'float', 'boolean', 'char', 'short', 'byte', 'Integer', 'Long', 'Double',
               'Float', 'Boolean', 'Character', 'Duration', 'Map', 'Object', 'StringBuilder', 'BigDecimal', 'LocalDate'}
BY_METHODS = ('id', 'name', 'className', 'tagName', 'linkText', 'partialLinkText', 'cssSelector', 'xpath')
FINDBY_KEYS = {'id': 'id', 'name': 'name', 'className': 'className', 'css': 'cssSelector', 'tagName': 'tagName', 'linkText': 'linkText',
               'partialLinkText': 'partialLinkText', 'xpath': 'xpath'}
HOW = {'ID': 'id', 'NAME': 'name', 'CLASS_NAME': 'className', 'CSS': 'cssSelector', 'TAG_NAME': 'tagName', 'LINK_TEXT': 'linkText',
       'PARTIAL_LINK_TEXT': 'partialLinkText', 'XPATH': 'xpath', 'ID_OR_NAME': 'idOrName'}
RELATIONS = ('above', 'below', 'toLeftOf', 'toRightOf', 'near', 'straightAbove', 'straightBelow', 'straightLeftOf', 'straightRightOf')
COMPOSITE = {'ByChained': 'chained', 'ByAll': 'all', 'ByIdOrName': 'idOrName'}
ELEMENT_METHODS = ('click', 'sendKeys', 'clear', 'submit', 'getText', 'getAttribute', 'getDomAttribute', 'getDomProperty', 'getCssValue', 'isDisplayed',
                   'isEnabled', 'isSelected', 'getTagName', 'getRect', 'getLocation', 'getSize', 'getScreenshotAs', 'getAccessibleName', 'getAriaRole')
SELECT_METHODS = ('selectByVisibleText', 'selectByContainsVisibleText', 'selectByValue', 'selectByIndex', 'deselectByVisibleText', 'deselectByContainsVisibleText',
                  'deselectByValue', 'deselectByIndex', 'deselectAll', 'getOptions', 'getFirstSelectedOption', 'getAllSelectedOptions', 'isMultiple')
ACTIONS_ELEM = ('moveToElement', 'click', 'doubleClick', 'contextClick', 'clickAndHold', 'release', 'dragAndDrop', 'dragAndDropBy', 'sendKeys', 'scrollToElement')
EC_ELEM = ('presenceOfElementLocated', 'visibilityOfElementLocated', 'visibilityOf', 'elementToBeClickable', 'invisibilityOfElementLocated', 'invisibilityOf',
           'invisibilityOfElementWithText', 'textToBePresentInElement', 'textToBePresentInElementLocated', 'textToBePresentInElementValue', 'textToBe', 'textMatches',
           'attributeToBe', 'attributeContains', 'attributeToBeNotEmpty', 'domAttributeToBe', 'domPropertyToBe', 'elementToBeSelected', 'elementSelectionStateToBe',
           'frameToBeAvailableAndSwitchToIt', 'numberOfElementsToBe', 'numberOfElementsToBeMoreThan', 'numberOfElementsToBeLessThan', 'stalenessOf',
           'presenceOfAllElementsLocatedBy', 'visibilityOfAllElementsLocatedBy', 'visibilityOfAllElements', 'invisibilityOfAllElements',
           'presenceOfNestedElementLocatedBy', 'presenceOfNestedElementsLocatedBy', 'visibilityOfNestedElementsLocatedBy', 'refreshed')


def new_occ(x, cls, m, tok, strategy, value, source, end):
    jf = cls.jfile
    t = jf.toks[tok]
    key = f"{jf.rel}::{t.start}"
    occ = {'id': stable_id(key), 'strategy': strategy, 'value': value, 'source': source, 'file': jf.rel, 'line': t.line, 'class': cls.qname,
           'method': m.label if m else None, 'methodId': m.id if m else None, 'field': None, 'local': None, 'parts': [], 'relations': [],
           'parents': [], 'shadow': False, 'cache': False, 'list': False, 'javadoc': '', 'actions': [], 'parameterValues': collections.defaultdict(list), 'perElement': {},
           'partOf': None, 'anchorOf': None, 'tok': tok, 'end': end}
    x.occs.append(occ)
    x.occ_at[(jf.rel, tok)] = occ
    return occ


def scan_locators(x, cls, m, a, b):
    """locator occurrences in tokens a..b of cls's file: `By.x(…)`, `new ByChained/ByAll/ByIdOrName(…)`,
    `RelativeLocator.with(…).above(…)…`"""
    T = cls.jfile.toks
    i = a
    while i < b:
        t = T[i]
        if t.text == 'By' and T[i + 1].text == '.' and T[i + 2].text in BY_METHODS and T[i + 3].text == '(' and T[i - 1].text != '.':
            e = match(T, i + 3, '(', ')')
            args = split_args(T, i + 3, e)
            v = evaluate(x, m, args[0][0], args[0][1], t.line, 0, cls) if args else None
            new_occ(x, cls, m, i, T[i + 2].text, v, 'By', e)
            i += 3
            continue
        if t.text == 'new' and T[i + 1].text in COMPOSITE and T[i + 2].text in ('(', '<'):
            o = i + 2 if T[i + 2].text == '(' else next(q for q in range(i, b) if T[q].text == '(')
            e = match(T, o, '(', ')')
            kind = COMPOSITE[T[i + 1].text]
            if kind == 'idOrName':
                args = split_args(T, o, e)
                new_occ(x, cls, m, i, 'idOrName', evaluate(x, m, args[0][0], args[0][1], t.line, 0, cls) if args else None, T[i + 1].text, e)
            else:
                occ = new_occ(x, cls, m, i, kind, None, T[i + 1].text, e)
                occ['partRanges'] = split_args(T, o, e)
            i += 2
            continue
        rel = (t.text == 'RelativeLocator' and T[i + 1].text == '.' and T[i + 2].text == 'with' and T[i + 3].text == '(') or \
              (t.text == 'with' and T[i + 1].text == '(' and T[i - 1].text != '.' and m and static_owner(x, m, 'with')[0] == 'RelativeLocator')
        if rel:
            o = i + 3 if t.text == 'RelativeLocator' else i + 1
            e = match(T, o, '(', ')')
            k, relations = e, []
            while T[k + 1].text == '.' and T[k + 2].text in RELATIONS and T[k + 3].text == '(':
                e2 = match(T, k + 3, '(', ')')
                relations.append((T[k + 2].text, split_args(T, k + 3, e2)))
                k = e2
            occ = new_occ(x, cls, m, i, 'relative', None, 'RelativeLocator', k)
            occ['baseRange'], occ['relRanges'] = (o + 1, e), relations
        i += 1


def link_composites(x):
    """composite locators' parts, a relative locator's base and anchors - occurrences of their own, marked as parts"""
    for occ in list(x.occs):
        cls = next(c for c in x.classes if c.qname == occ['class'] and c.file == occ['file'])
        m = next((mm for mm in cls.methods if mm.label == occ['method']), None) if occ['method'] else None
        T = cls.jfile.toks
        if 'partRanges' in occ:
            for p, q in occ.pop('partRanges'):
                p, q = strip_parens(T, p, q)
                part = x.occ_at.get((occ['file'], p))
                if part:
                    part['partOf'] = occ['id']
                    occ['parts'].append(part['id'])
                else:
                    occ['parts'].append(value_text(evaluate(x, m, p, q, T[p].line, 0, cls)) if q > p else '')
        if 'baseRange' in occ:
            p, q = strip_parens(T, *occ.pop('baseRange'))
            base = x.occ_at.get((occ['file'], p))
            if base:
                base['partOf'] = occ['id']
                occ['parts'].append(base['id'])
            for how, args in occ.pop('relRanges'):
                r = {'how': how, 'anchor': None, 'args': []}
                for n, (p, q) in enumerate(args):
                    p, q = strip_parens(T, p, q)
                    anc = x.occ_at.get((occ['file'], p))
                    if n == 0 and anc:
                        anc['anchorOf'] = occ['id']
                        r['anchor'] = anc['id']
                    else:
                        r['args'].append(one_line(cls.jfile.text(p, q)))
                occ['relations'].append(r)


def field_occurrences(x):
    """a page object's locator fields: `By` fields with their initialiser, `@FindBy` / `@FindBys` / `@FindAll`
    fields, and - in a class PageFactory initialises - the `WebElement` fields with no annotation, which PageFactory
    looks up by id or name equal to the field's name"""
    x.field_occ = {}
    for c in x.classes:
        T = c.jfile.toks
        for fl in c.fields:
            anns = {a.simple: a for a in fl.annotations}
            ftype = fl.type.replace(' ', '')
            occ = None
            if fl.init:
                before = len(x.occs)
                scan_locators(x, c, None, fl.init[0], fl.init[1])
                p, q = strip_parens(T, *fl.init)
                occ = x.occ_at.get((c.file, p)) if len(x.occs) > before else None
            elif any(k in anns for k in ('FindBy', 'FindBys', 'FindAll')):
                a = anns.get('FindBy') or anns.get('FindBys') or anns.get('FindAll')
                tok = a.rng[0] - 2 if a.rng else 0
                occ = findby_occ(x, c, a, tok, fl)
            elif c.key in x.pagefactory and re.match(r'(WebElement|List<WebElement>)$', ftype) and 'static' not in fl.mods:
                tok = next((i for i, t in enumerate(T) if t.line == fl.line and t.text == fl.name), 0)
                occ = new_occ(x, c, None, tok, 'idOrName', {'str': fl.name}, 'default', tok)
            if occ:
                occ['field'] = f"{c.qname}.{fl.name}"
                occ['javadoc'] = fl.javadoc
                occ['cache'] = 'CacheLookup' in anns
                occ['list'] = ftype.startswith('List<')
                x.field_occ[(c.key, fl.name)] = occ


def findby_occ(x, c, a, tok, fl):
    """the locator a `@FindBy` (or `@FindBys` / `@FindAll` of several) declares"""
    if a.simple in ('FindBys', 'FindAll'):
        occ = new_occ(x, c, None, tok, 'chained' if a.simple == 'FindBys' else 'all', None, a.simple, tok)
        T = c.jfile.toks
        for k, (p, q) in a.members():
            j = p
            while j < q:
                if T[j].text == '@' and T[j + 1].text == 'FindBy' and T[j + 2].text == '(':
                    e = match(T, j + 2, '(', ')')
                    inner = Ann('FindBy', c.jfile.text(j + 3, e), (j + 2, e), T[j].line, c.jfile)
                    part = findby_occ(x, c, inner, j, fl)
                    part['partOf'] = occ['id']
                    occ['parts'].append(part['id'])
                    j = e
                j += 1
        return occ
    how = ann_member(x, c, a, 'how')
    using = ann_member(x, c, a, 'using')
    if how or using:
        h = value_plain(how) or 'How.ID'
        strategy = HOW.get(h.split('.')[-1], h)
        return new_occ(x, c, None, tok, strategy, using, 'FindBy', tok)
    for k, strategy in FINDBY_KEYS.items():
        v = ann_member(x, c, a, k)
        if v is not None:
            return new_occ(x, c, None, tok, strategy, v, 'FindBy', tok)
    return new_occ(x, c, None, tok, 'idOrName', {'str': fl.name}, 'FindBy', tok)


def strip_cast(T, a, b):
    a, b = strip_parens(T, a, b)
    if b - a > 3 and T[a].text == '(' and T[a + 1].kind == 'id':
        k = match(T, a, '(', ')')
        if k < b - 1 and all(t.kind == 'id' or t.text in ('.', '<', '>') for t in T[a + 1:k]) and T[a + 1].text[:1].isupper():
            return strip_parens(T, k + 1, b)
    return a, b


def chain_tail(T, a, b):
    """(name token, open paren, receiver end) of a chain's last call `….name(…)`, or None"""
    if T[b - 1].text != ')':
        return None
    o = back_match(T, b - 1, a - 1)
    nm = o - 1
    if nm < a or T[nm].kind != 'id':
        return None
    return nm, o, (nm - 1 if nm - 1 >= a and T[nm - 1].text == '.' else None)


class Resolver:
    """element and locator references of expressions: an occurrence (with a position, `each` for a loop over a list),
    or a parameter of the method the expression is in - bound at its call sites"""

    def __init__(self, x):
        self.x, self.memo, self.busy = x, {}, set()

    def ret(self, callee, kind):
        key = (callee.key, kind)
        if key in self.memo:
            return self.memo[key]
        if key in self.busy or not callee.body:
            return []
        self.busy.add(key)
        out = []
        for line, _, (p, q) in callee.facts['returns']:
            for r in (self.loc(callee, p, q, line) if kind == 'loc' else self.elem(callee, p, q, line)):
                if r not in out:
                    out.append(r)
        self.busy.discard(key)
        self.memo[key] = out
        return out

    def bind(self, m, callee, call, refs, kind):
        """a callee's returned references at one call site: its parameters bound to the call's arguments"""
        out = []
        T = m.cls.jfile.toks
        for r in refs:
            if 'param' in r:
                i = r['param']
                if i < len(call['arg_toks']):
                    p, q = call['arg_toks'][i]
                    for s in (self.loc(m, p, q, call['line']) if kind == 'loc' else self.elem(m, p, q, call['line'])):
                        out.append({**s, **{k: v for k, v in r.items() if k not in ('param',)}})
            else:
                occ = r.get('occ')
                if occ:
                    record_parameter_values(self.x, m, callee, call, occ)
                out.append(r)
        return out

    def loc(self, m, a, b, line, depth=0):
        x = self.x
        T = m.cls.jfile.toks
        a, b = strip_cast(T, a, b)
        if b <= a or depth > 10:
            return []
        occ = x.occ_at.get((m.cls.file, a))
        if occ and occ['end'] == b - 1:
            return [{'occ': occ}]
        if b - a == 1 and T[a].kind == 'id':
            return self.name(m, T[a].text, line, depth, 'loc')
        if b - a == 3 and T[a].text == 'this' and T[a + 1].text == '.':
            return self.field(m.cls, T[a + 2].text)
        if all(t.kind == 'id' or t.text == '.' for t in T[a:b]) and b - a >= 3:
            owner = x.by_name.get(T[b - 3].text, [])
            for c in owner:
                if (c.key, T[b - 1].text) in x.field_occ:
                    return [{'occ': x.field_occ[(c.key, T[b - 1].text)]}]
            rt = expr_type(x, m, a, b - 2, line)
            for c in x.by_name.get(type_name(rt), []) if rt else []:
                f = self.field(c, T[b - 1].text)
                if f:
                    return f
        tail = chain_tail(T, a, b)
        if tail:
            call = next((c for c in m.facts['calls'] if c['i'] == tail[0]), None)
            if call:
                out = []
                for callee in resolve_call(x, m, call):
                    out += self.bind(m, callee, call, self.ret(callee, 'loc'), 'loc')
                return out
        return []

    def field(self, cls, name):
        for c in class_scope(self.x, cls):
            occ = self.x.field_occ.get((c.key, name))
            if occ:
                return [{'occ': occ}]
        return []

    def name(self, m, nm, line, depth, kind):
        idx = next((i for i, p in enumerate(m.params) if p[1] == nm), None)
        inits = [r for ln, r in m.facts['local_inits'].get(nm, []) if ln <= line]
        if inits:
            p, q = inits[-1]
            refs = self.loc(m, p, q, line, depth + 1) if kind == 'loc' else self.elem(m, p, q, line, depth + 1)
            if nm in m.facts.get('foreach', ()):
                refs = [{**r, 'each': True} for r in refs]
            return refs
        if idx is not None:
            ptype = type_name(m.params[idx][0])
            return [{'param': idx}] if ptype not in VALUE_TYPES else []  # a String or a number is no control
        if nm in m.facts['locals']:
            return []
        return self.field(m.cls, nm)

    def elem(self, m, a, b, line, depth=0):
        x = self.x
        T = m.cls.jfile.toks
        a, b = strip_cast(T, a, b)
        if b <= a or depth > 10:
            return []
        if T[a].text == 'new' and T[a + 1].text == 'Select' and T[a + 2].text == '(':
            e = match(T, a + 2, '(', ')')
            if e == b - 1:
                args = split_args(T, a + 2, e)
                return self.elem(m, args[0][0], args[0][1], line, depth + 1) if args else []
        if b - a == 1 and T[a].kind == 'id':
            return self.name(m, T[a].text, line, depth, 'elem')
        if b - a == 3 and T[a].text == 'this' and T[a + 1].text == '.':
            return self.field(m.cls, T[a + 2].text)
        if all(t.kind == 'id' or t.text == '.' for t in T[a:b]) and b - a >= 3:
            rt = expr_type(x, m, a, b - 2, line)
            for c in x.by_name.get(type_name(rt), []) if rt else []:
                f = self.field(c, T[b - 1].text)
                if f:
                    return f
            return []
        tail = chain_tail(T, a, b)
        if not tail:
            return []
        nm, o, recv_end = tail
        name = T[nm].text
        args = split_args(T, o, b - 1)
        if name in ('findElement', 'findElements'):
            if not args:
                return []
            locs = self.loc(m, args[0][0], args[0][1], line, depth + 1)
            if recv_end is not None:
                parents = self.elem(m, a, recv_end, line, depth + 1)
                shadow = recv_end - 2 >= a and T[recv_end - 1].text == ')' and T[recv_end - 3].text == 'getShadowRoot' if recv_end - 3 >= a else False
                for r in locs:
                    occ = r.get('occ')
                    if occ:
                        for pr in parents:
                            pid = pr['occ']['id'] if pr.get('occ') else f"param:{pr.get('param')}"
                            if pid not in occ['parents']:
                                occ['parents'].append(pid)
                        occ['shadow'] = occ['shadow'] or bool(shadow)
                        occ['list'] = occ['list'] or name == 'findElements'
            return locs
        if name == 'getShadowRoot' and recv_end is not None:
            return self.elem(m, a, recv_end, line, depth + 1)
        if name == 'get' and recv_end is not None and args:
            refs = self.elem(m, a, recv_end, line, depth + 1)
            pos = value_text(evaluate(x, m, args[0][0], args[0][1], line))
            return [{**r, 'position': pos} for r in refs]
        if name == 'until' and args:
            cm = chain_tail(T, *strip_cast(T, *args[0]))
            if cm and T[cm[0]].text in EC_ELEM:
                inner = split_args(T, cm[1], strip_cast(T, *args[0])[1] - 1)
                if inner:
                    p, q = inner[0]
                    return self.loc(m, p, q, line, depth + 1) or self.elem(m, p, q, line, depth + 1)
            return []
        if name in ('getWrappedElement',) and recv_end is not None:
            return self.elem(m, a, recv_end, line, depth + 1)
        call = next((c for c in m.facts['calls'] if c['i'] == nm), None)
        if call:
            out = []
            for callee in resolve_call(x, m, call):
                out += self.bind(m, callee, call, self.ret(callee, 'elem'), 'elem')
            return out
        return []


def record_parameter_values(x, m, callee, call, occ):
    """the values a template locator's run-time parts take at a call site of the method that builds it"""
    v = occ.get('value') or {}
    for pname in v.get('parameters', []):
        idx = next((i for i, p in enumerate(callee.params) if p[1] == pname), None)
        if idx is not None and idx < len(call['arg_values']):
            val = call['arg_values'][idx] or {'expr': call['args'][idx]}  # masked when rendered
        else:  # a local derived from a parameter: String slug = productName.toLowerCase()…
            inits = callee.facts['local_inits'].get(pname) if callee.facts else None
            if not inits:
                continue
            text = callee.cls.jfile.text(*inits[-1][1])
            src = next((i for i, p in enumerate(callee.params) if re.search(r'(?<![\w$.])' + re.escape(p[1]) + r'(?![\w$])', text)), None)
            if src is None or src >= len(call['arg_values']):
                continue
            given = call['arg_values'][src]
            val = {'expr': f"{pname} from {callee.params[src][1]} {value_text(given) if given else '<' + call['args'][src] + '>'}"}
        if val not in occ['parameterValues'][pname]:
            occ['parameterValues'][pname].append(val)
        each = per_element(x, m, call['i'])
        if each:
            occ['perElement'].setdefault(pname, each)


def frame_context(m):
    """[(line, frame path)] of a method's frame switches in source order: `switchTo().frame(x)` enters x,
    `parentFrame()` leaves one level, `defaultContent()` returns to the page"""
    out, path = [], []
    for c in m.facts['calls']:
        if c['name'] == 'frame' and 'switchTo' in c['recv']:
            path = path + [c['args'][0] if c['args'] else '?']
        elif c['name'] == 'frameToBeAvailableAndSwitchToIt':
            path = path + [c['args'][0] if c['args'] else '?']
        elif c['name'] == 'parentFrame' and 'switchTo' in c['recv']:
            path = path[:-1]
        elif c['name'] == 'defaultContent' and 'switchTo' in c['recv']:
            path = []
        else:
            continue
        out.append((c['line'], c['i'], list(path)))
    return out


def analyse_targets(x):
    """every locator occurrence, and every action applied to it: directly, through a local, a field, a loop variable,
    a `Select`, an `Actions` chain, an expected condition, a script argument, or a project method that receives it as
    a parameter (its actions reach the call site's locator) or hands it back"""
    x.occs, x.occ_at = [], {}
    for c in x.classes:
        for m in c.methods:
            if m.body:
                scan_locators(x, c, m, m.body[0] + 1, m.body[1])
    field_occurrences(x)
    link_composites(x)
    by_id = {m.id: m.key for m in x.methods}
    x.occs_by_method = collections.defaultdict(list)
    for occ in x.occs:
        if occ['methodId'] in by_id:
            x.occs_by_method[by_id[occ['methodId']]].append(occ)
    res = Resolver(x)
    x.resolver = res
    param_actions = {}
    for _ in range(8):
        for occ in x.occs:
            occ['actions'] = []
        new = collections.defaultdict(lambda: collections.defaultdict(list))
        for m in x.methods:
            if m.body:
                record_actions(x, res, m, param_actions, new)
        frozen = {k: {i: list(v) for i, v in d.items()} for k, d in new.items()}
        if frozen == param_actions:
            break
        param_actions = frozen
    x.param_actions = param_actions


def record_actions(x, res, m, param_actions, new):
    T = m.cls.jfile.toks
    frames = frame_context(m)

    def frame_at(i):
        path = []
        for _, at, p in frames:
            if at < i:
                path = p
        return path

    def put(refs, action):
        for r in refs:
            act = dict(action)
            for k in ('position', 'each'):
                if r.get(k):
                    act[k] = r[k]
            if r.get('occ'):
                if act not in r['occ']['actions']:
                    r['occ']['actions'].append(act)
            elif 'param' in r:
                lst = new[m.key][r['param']]
                if act not in lst:
                    lst.append(act)
    for c in m.facts['calls']:
        base = {'line': c['line'], 'method': m.label, 'methodId': m.id, 'file': m.cls.file}
        fr = frame_at(c['i'])
        if fr:
            base['frame'] = fr
        vals = [v if v else {'expr': a} for a, v in zip(c['args'], c['arg_values'])]  # masked when rendered
        name = c['name']
        rt = None
        if c['recv_toks']:
            ra, rb = c['recv_toks']
            if name in ELEMENT_METHODS or name in SELECT_METHODS or name in ('size', 'isEmpty', 'map', 'forEach'):
                refs = res.elem(m, ra, rb, c['line'])
                if name in ('size', 'isEmpty'):
                    put([r for r in refs if r.get('occ', {}).get('list') or r.get('occ') is None], {**base, 'action': 'count'})
                elif name in ('map', 'forEach'):
                    ref = re.search(r'WebElement::(\w+)', ' '.join(c['args']))
                    sm = chain_tail(T, ra, rb)
                    if ref and sm and T[sm[0]].text == 'stream' and sm[2] is not None:
                        put(res.elem(m, ra, sm[2], c['line']), {**base, 'action': ref.group(1), 'each': True})
                elif refs:
                    put(refs, {**base, 'action': (('select.' + name) if name in SELECT_METHODS else name), 'args': vals})
                if refs or name not in ('click', 'sendKeys'):
                    continue
            rt = expr_type(x, m, ra, rb, c['line'])
        tn = type_name(rt) if rt else (static_owner(x, m, name)[0] if not c['recv_toks'] and not method_named(x, m.cls, name) else None)
        if tn == 'Actions' and name in ACTIONS_ELEM and c['arg_toks']:
            p, q = c['arg_toks'][0]
            refs = res.elem(m, p, q, c['line'])
            put(refs, {**base, 'action': 'actions.' + name, 'args': vals[1:]})
            if name == 'dragAndDrop' and len(c['arg_toks']) > 1:
                put(res.elem(m, *c['arg_toks'][1], c['line']), {**base, 'action': 'actions.dragAndDrop (drop target)', 'args': vals[:1]})
            continue
        if name in EC_ELEM and (tn == 'ExpectedConditions' or c['recv'] == 'ExpectedConditions') and c['arg_toks']:
            p, q = c['arg_toks'][0]
            put(res.loc(m, p, q, c['line']) or res.elem(m, p, q, c['line']), {**base, 'action': 'wait.' + name, 'args': vals[1:]})
            continue
        if name in ('executeScript', 'executeAsyncScript') and len(c['arg_toks']) > 1:
            for n, (p, q) in enumerate(c['arg_toks'][1:], 1):
                put(res.elem(m, p, q, c['line']), {**base, 'action': 'script', 'args': [vals[0], {'expr': f"arguments[{n - 1}]"}]})
            continue
        if name == 'frame' and 'switchTo' in c['recv'] and c['arg_toks']:
            p, q = c['arg_toks'][0]
            put(res.elem(m, p, q, c['line']), {**base, 'action': 'switchTo.frame'})
            continue
        if name in ('findElement', 'findElements') and c['arg_toks'] and not c['arg_toks'][0][1] - c['arg_toks'][0][0] == 0:
            p, q = c['arg_toks'][0]
            whole = (c['recv_toks'][0] if c['recv_toks'] else c['i'], c['end'] + 1)
            res.elem(m, whole[0], whole[1], c['line'])  # links a child lookup to its parent
            if T[c['end'] + 1].text not in ('.',) and not any(cc['recv_toks'] and cc['recv_toks'][1] == c['end'] + 1 for cc in m.facts['calls']):
                put(res.loc(m, p, q, c['line']), {**base, 'action': 'find' if name == 'findElement' else 'findAll'})
            continue
        callees = resolve_call(x, m, c)
        for callee in callees:
            pa = param_actions.get(callee.key, {})
            for i, (p, q) in enumerate(c['arg_toks']):
                acts = pa.get(i)
                if not acts:
                    continue
                refs = res.loc(m, p, q, c['line']) or res.elem(m, p, q, c['line'])
                pnames = [pp[1] for pp in callee.params]

                def at_call(v):  # a value the callee holds in a parameter is the call site's argument
                    if v and 'expr' in v and v['expr'] in pnames:
                        j = pnames.index(v['expr'])
                        if j < len(c['arg_values']):
                            return c['arg_values'][j] or {'expr': c['args'][j]}
                    return v
                for act in acts:
                    via = [callee.label] + act.get('via', [])
                    put(refs, {**act, 'args': [at_call(v) for v in act.get('args', [])], 'via': via, 'callLine': c['line'], 'callMethod': m.label})
            for occ in x.occs_by_method.get(callee.key, []):
                record_parameter_values(x, m, callee, c, occ)


# ------------------------------------------------------------------------------------------------ data sources

def csv_rows(text, delimiter=',', quote="'", comments=False):
    """rows of a JUnit 5 `@CsvSource` record or a CSV file: cells trimmed, a quoted cell kept as written inside its
    quotes (an empty quoted cell is the empty string, an unquoted empty cell is null); `comments`: a text block or a
    CSV file, where a line starting with `#` is a comment"""
    rows = []
    for line in text.split('\n'):
        if not line.strip() or (comments and line.startswith('#')):
            continue
        cells, cur, inq, quoted_cell = [], '', False, False
        i = 0
        while i < len(line):
            ch = line[i]
            if inq:
                if ch == quote and i + 1 < len(line) and line[i + 1] == quote:
                    cur += quote
                    i += 1
                elif ch == quote:
                    inq = False
                else:
                    cur += ch
            elif ch == quote and not cur.strip():
                inq, quoted_cell, cur = True, True, ''
            elif line.startswith(delimiter, i):
                cells.append(cur if quoted_cell else (cur.strip() or None))
                cur, quoted_cell = '', False
                i += len(delimiter) - 1
            else:
                cur += ch
            i += 1
        cells.append(cur if quoted_cell else (cur.strip() or None))
        rows.append(cells)
    return rows


def resource_file(x, path, cls_file):
    """a resource path as the class loader or the working directory reads it: `/data/x.csv` under a resources root,
    a relative path under the project root"""
    p = path.lstrip('/')
    for f in x.files:
        if f.endswith('/resources/' + p) or f == p or f.endswith('/' + p):
            return f
    return None


def provider_rows(x, p):
    """literal rows a data provider returns: `new Object[][] {{…}, {…}}`, `Stream.of(Arguments.of(…), …)`,
    `arguments(…)`; the files its body names"""
    T = p.cls.jfile.toks
    rows, files = [], []
    if not p.body:
        return rows, files
    a, b = p.body
    i = a
    while i < b:
        if T[i].text == '{' and T[i + 1].text == '{':
            e = match(T, i, '{', '}')
            for q0, q1 in split_args(T, i, e):
                q0, q1 = strip_parens(T, q0, q1)
                if T[q0].text == '{':
                    rows.append([evaluate(x, p, s, t, T[q0].line) for s, t in split_args(T, q0, match(T, q0, '{', '}'))])
            i = e
        elif T[i].text in ('of', 'arguments') and T[i + 1].text == '(' and (T[i].text == 'arguments' or T[i - 2].text == 'Arguments'):
            e = match(T, i + 1, '(', ')')
            rows.append([evaluate(x, p, s, t, T[i].line) for s, t in split_args(T, i + 1, e)])
            i = e
        i += 1
    for ln, kind, v in p.facts['literals']:
        if kind in ('str', 'tb') and re.search(r'\.(csv|json|xlsx|xls|properties|ya?ml|txt)$', v, re.I):
            f = resource_file(x, v, p.cls.file)
            files.append((v, f))
    return rows, files


def data_sources_of(x, m):
    """the data a test runs with: `@CsvSource`, `@ValueSource`, `@CsvFileSource`, `@MethodSource`, `@EnumSource`,
    TestNG `dataProvider` - rows and columns (the test method's parameter names)"""
    out = []
    cols = [p[1] for p in m.params]
    anns = {a.simple: a for a in m.annotations}
    T = m.cls.jfile.toks
    if 'CsvSource' in anns:
        a = anns['CsvSource']
        v = ann_member(x, m, a, 'value')
        tb = ann_member(x, m, a, 'textBlock')
        delim = value_plain(ann_member(x, m, a, 'delimiterString')) or value_plain(ann_member(x, m, a, 'delimiter')) or ','
        quote = value_plain(ann_member(x, m, a, 'quoteCharacter')) or "'"
        records = [(w.get('str', ''), False) for w in v['list']] if v and 'list' in v else [(v['str'], False)] if v and 'str' in v else []
        if tb and 'str' in tb:
            records.append((tb['str'], True))
        rows = [r for rec, block in records for r in csv_rows(rec, delim, quote, comments=block)]
        hdr = value_plain(ann_member(x, m, a, 'useHeadersInDisplayName')) == 'true'
        out.append({'kind': 'csv-source', 'name': f"{m.label} @CsvSource", 'line': a.line, 'columns': rows[0] if hdr and rows else cols,
                    'rows': rows[1:] if hdr else rows, 'nullValues': value_plain(ann_member(x, m, a, 'nullValues'))})
    if 'ValueSource' in anns:
        a = anns['ValueSource']
        for k, (p, q) in a.members():
            v = evaluate(x, m, p, q, a.line)
            items = v['list'] if v and 'list' in v else [v] if v else []
            out.append({'kind': 'value-source', 'name': f"{m.label} @ValueSource", 'line': a.line, 'columns': cols[:1],
                        'rows': [[java_cell(w)] for w in items], 'type': k})
    if 'CsvFileSource' in anns:
        a = anns['CsvFileSource']
        for key in ('resources', 'files'):
            v = ann_member(x, m, a, key)
            for path in ([w.get('str') for w in v['list']] if v and 'list' in v else [v.get('str')] if v else []):
                f = resource_file(x, path or '', m.cls.file)
                skip = int(value_plain(ann_member(x, m, a, 'numLinesToSkip')) or 0)
                rows = []
                if f:
                    delim = value_plain(ann_member(x, m, a, 'delimiterString')) or value_plain(ann_member(x, m, a, 'delimiter')) or ','
                    rows = csv_rows(x.read(f), delim, value_plain(ann_member(x, m, a, 'quoteCharacter')) or '"', comments=True)
                out.append({'kind': 'csv-file-source', 'name': f"{m.label} @CsvFileSource", 'line': a.line, 'file': f or path,
                            'columns': rows[0] if skip and rows else cols, 'rows': rows[skip:], 'numLinesToSkip': skip})
    if 'EnumSource' in anns:
        a = anns['EnumSource']
        v = ann_member(x, m, a, 'value')
        en = (value_plain(v) or '').replace('.class', '').split('.')[-1]
        consts = [ec[0] for c in x.by_name.get(en, []) for ec in c.enum_constants]
        out.append({'kind': 'enum-source', 'name': f"{m.label} @EnumSource", 'line': a.line, 'columns': cols[:1], 'rows': [[c] for c in consts]})
    providers = []
    if 'MethodSource' in anns:
        v = ann_member(x, m, anns['MethodSource'], 'value')
        names = [w.get('str') for w in v['list']] if v and 'list' in v else [v.get('str')] if v and 'str' in v else [m.name]
        for nm in names:
            nm = (nm or '').split('#')[-1].split('(')[0]
            providers += [(p, '@MethodSource') for p in x.methods if p.name == nm and (p.cls is m.cls or '#' in (names[0] or ''))]
    t = getattr(m, 'test_ann', None)
    if t and t.simple == 'Test':
        dp = ann_member(x, m, t, 'dataProvider')
        if dp and 'str' in dp:
            dpc = value_plain(ann_member(x, m, t, 'dataProviderClass'))
            owners = x.by_name.get((dpc or '').replace('.class', '').split('.')[-1], []) if dpc else x_hierarchy(x, m.cls)
            for c in owners:
                for p in c.methods:
                    pa = next((a for a in p.annotations if a.simple == 'DataProvider'), None)
                    if pa:
                        nm = value_plain(ann_member(x, p, pa, 'name')) or p.name
                        if nm == dp['str']:
                            providers.append((p, 'dataProvider'))
    for p, how in providers:
        rows, files = provider_rows(x, p)
        pcols, frows = cols, None
        if not rows:  # a provider that reads its rows from a CSV file through a utility: the file's rows, its header row skipped
            for _, f in files:
                if f and f.lower().endswith('.csv'):
                    fr = csv_rows(x.read(f), ',', '"', comments=True)
                    if fr:
                        pcols, frows = fr[0], fr[1:]
                        break
        out.append({'kind': 'data-provider' if how == 'dataProvider' else 'method-source', 'name': f"{p.label}", 'providerId': p.id, 'line': p.line,
                    'columns': pcols, 'rows': frows if frows is not None else [[java_cell(c) for c in r] for r in rows],
                    'files': [f or v for v, f in files]})
    for s in out:
        s['rows'] = [[c if c is None or isinstance(c, str) else str(c) for c in r] for r in s.get('rows', [])]
    return out


# ------------------------------------------------------------------------------------------------ call graph

def method_edges(x, m):
    """the call edges of one method body: calls, constructions, method references"""
    out = []
    for c in m.facts['calls']:
        for tgt in resolve_call(x, m, c):
            if tgt is not m:
                out.append((tgt, 'call', c['line']))
    for n in m.facts['news']:
        for cls in x.by_name.get(type_name(n['type']), []):
            for ct in [mm for mm in cls.methods if mm.kind == 'constructor'] or []:
                if (len(ct.params) == len(n['args']) or not any(len(k.params) == len(n['args']) for k in cls.methods if k.kind == 'constructor')) and ct is not m:
                    out.append((ct, n.get('chain') or 'new', n['line']))
    for line, recv, name, i in m.facts['method_refs']:
        out += [(t, 'reference', line) for t in ref_targets(x, m, recv, name, i, line)]
    out += resource_closes(x, m)
    return out


def resource_closes(x, m):
    """[(close method, 'close', line)] of each resource a `try (…)` of the method opens whose type is a project class with a `close()`:
    the close runs on every path out of the block, and is no call in the body"""
    out = []
    if not m.body:
        return out
    T = m.cls.jfile.toks
    for i in range(m.body[0] + 1, m.body[1]):
        if T[i].text != 'try' or T[i].kind != 'id' or T[i + 1].text != '(':
            continue
        k = match(T, i + 1, '(', ')')
        for p, q in top_split(T, i + 2, k, ';'):
            if q <= p:
                continue
            eq = next((j for j in range(p, q) if T[j].text == '=' and T[j].kind == 'op'), None)
            if eq is not None and eq - p >= 2:  # a declaration: its type, else (var) the type of what it is initialised with
                ty = type_name(re.sub(r'^final\s+', '', m.cls.jfile.text(p, eq - 1).strip()))
                if ty == 'var':
                    ty = type_name(expr_type(x, m, eq + 1, q, T[p].line))
            else:  # a variable declared earlier, or any expression
                ty = type_name(expr_type(x, m, p, q, T[p].line))
            for cls in x.by_name.get(ty, []):
                for t in [mm for mm in method_named(x, cls, 'close', 0) if mm.body and mm is not m]:
                    out.append((t, 'close', T[i].line))
    return out


def ref_targets(x, m, recv, name, i, line):
    """the project methods a method reference `recv::name` (its `::` at token i) names"""
    T = m.cls.jfile.toks
    if recv in ('this', m.cls.name):
        owners = [m.cls]
    elif x.by_name.get(recv):
        owners = x.by_name[recv]
    else:  # a method reference on a variable or a field: auditDao::record, this.api::call - the receiver's declared type
        start = i - 1
        while start - 2 >= 0 and T[start - 1].text == '.' and T[start - 2].kind == 'id':
            start -= 2
        owners = x.by_name.get(type_name(expr_type(x, m, start, i, line)), [])
    return [t for c in owners for t in method_named(x, c, name)]


def functional_method(x, type_text):
    """the one abstract method of the project interface a type names, None for any other type"""
    for cls in x.by_name.get(type_name(type_text), []):
        if cls.kind == 'interface':
            abstract = [mm for mm in cls.methods if mm.kind == 'method' and not mm.body and not ({'static', 'default'} & set(mm.mods))]
            if len(abstract) == 1:
                return abstract[0]
    return None


def add_dispatch_edges(x):
    """a method reference or a lambda handed to a project method or constructor as a project functional interface is called
    through that interface's method: an edge `dispatch` from the interface method to each project method the reference
    names or the lambda calls"""
    for m in x.methods:
        T = m.cls.jfile.toks
        sites = [(c, resolve_call(x, m, c)) for c in m.facts['calls']]
        for n in m.facts['news']:
            if not n.get('chain'):
                sites.append((n, [k for cls in x.by_name.get(type_name(n['type']), []) for k in cls.methods
                                  if k.kind == 'constructor' and len(k.params) == len(n['args'])]))
        for site, targets in sites:
            for t in targets:
                for i, (p, q) in enumerate(site['arg_toks'][:len(t.params)]):
                    fm = functional_method(x, t.params[i][0])
                    if not fm:
                        continue
                    if q - p == 1 and T[p].kind == 'id':  # a variable that holds the lambda
                        inits = [(ln, r) for ln, r in m.facts['local_inits'].get(T[p].text, []) if ln <= site['line']]
                        if inits and any(T[k].text == '->' for k in range(*inits[-1][1])):
                            p, q = inits[-1][1]
                    handed = [(tt, line) for line, recv, name, k in m.facts['method_refs'] if p <= k < q for tt in ref_targets(x, m, recv, name, k, line)]
                    if any(T[k].text == '->' for k in range(p, q)):
                        handed += [(tt, T[p].line) for cc in m.facts['calls'] if p <= cc['i'] < q for tt in resolve_call(x, m, cc)]
                    for tt, line in handed:  # the line where the reference or the lambda is handed over
                        if tt is not fm and not any(e[0] is tt and e[1] == 'dispatch' for e in fm.edges):
                            fm.edges.append((tt, 'dispatch', line))


JACKSON_WRITE = ('writeValueAsString', 'writeValueAsBytes', 'writeValue', 'valueToTree')
JACKSON_READ = ('readValue', 'readValues', 'convertValue', 'treeToValue')
JSON_READ_AS = ('as', 'getObject', 'getList', 'getMap')


def json_classes(x, m, p, q, line, read):
    """the project classes an expression written as JSON (`read` false: its type) or a class literal read as JSON (`X.class`,
    `X[].class`) names, with the project classes their fields hold"""
    if read:
        names = re.findall(r'\b(\w+)(?:\[\])?\.class\b', src_text(x, m, p, q))
    else:
        nw = next((n for n in m.facts['news'] if n['i'] == p), None)
        names = [type_name(nw['type']) if nw else type_name(expr_type(x, m, p, q, line))]
    out, stack = [], [c for nm in names for c in x.by_name.get(nm, [])]
    while stack:
        c = stack.pop()
        if c not in out:
            out.append(c)
            stack += [k for fl in c.fields for nm in re.findall(r'\w+', fl.type) for k in x.by_name.get(nm, [])]
    return out


def mark_json_mapped(x):
    """the classes JSON is mapped to or from: a REST Assured `body(object)` or `as(X.class)`, a Jackson `ObjectMapper` read or
    write, a Jackson annotation on the class - and the project classes their fields hold. Each is `json-mapped`
    (`cls.json`: [(method, line, how)]), and its accessors are reached through an edge `json` from each method that writes
    it (the getters) or reads it (the setters and the constructors)"""
    for c in x.classes:
        c.json = []
    for m in x.methods:
        imports = m.cls.jfile.imports
        rest = any(i.startswith('io.restassured') for i in imports)
        jackson = any(i.startswith('com.fasterxml.jackson') for i in imports)
        for c in m.facts['calls']:
            A, ln = c['arg_toks'], c['line']
            write, read = [], []
            if rest and c['name'] == 'body' and len(A) == 1:
                write = json_classes(x, m, *A[0], ln, False)
            elif rest and c['name'] in JSON_READ_AS and A:
                read = [k for a in A for k in json_classes(x, m, *a, ln, True)]
            elif jackson and c['name'] in JACKSON_WRITE and A:
                write = json_classes(x, m, *A[-1], ln, False)
            elif jackson and c['name'] in JACKSON_READ and len(A) > 1:
                read = json_classes(x, m, *A[-1], ln, True)
            for how, classes in (('written', write), ('read', read)):
                for cls in classes:
                    cls.json.append((m, ln, how))
                    for acc in cls.methods:
                        reached = re.fullmatch(r'(?:get|is)[A-Z]\w*' if how == 'written' else r'set[A-Z]\w*', acc.name) if acc.kind == 'method' else how == 'read' and acc.kind == 'constructor'
                        if reached and acc is not m and not any(e[0] is acc for e in m.edges):
                            m.edges.append((acc, 'json', ln))
    for c in x.classes:
        if any(i.startswith('com.fasterxml.jackson.annotation') for i in c.jfile.imports) and any(
                a.simple.startswith('Json') for a in c.annotations + [a for fl in c.fields for a in fl.annotations] + [a for mm in c.methods for a in mm.annotations]):
            c.json.append((None, c.line, 'annotated'))


def init_methods(x):
    """per class, the initialisers that run when it loads or is constructed: each field initialiser as a pseudo-method
    of its own (never listed as a method) and the initializer blocks"""
    out = {}
    for c in x.classes:
        pms = []
        for fl in c.fields:
            if fl.init:
                pm = Method(c, f"<field {fl.name}>", [], '', fl.mods, [], fl.line, fl.line, (fl.init[0] - 1, fl.init[1]), 'initializer')
                java_facts(x, pm)
                pms.append(pm)
        out[c.key] = pms
    return out


def add_init_edges(x):
    """a class's initialisers run before its first use: every method that calls into or constructs a class (its
    superclasses included), and every test of it, has an `init` edge to what the class's initialisers call - field
    initialisers (`static final Properties P = load();`) and initializer blocks - and so on through the classes those
    reach"""
    pms = x.init_pms = init_methods(x)
    targets = {}
    for c in x.classes:
        out = [(b, 'init', b.line) for b in c.methods if b.kind == 'initializer' and b.body]
        for pm in pms[c.key]:
            out += [(t, 'init', ln) for t, _, ln in method_edges(x, pm)]
        targets[c.key] = out
    for m in x.methods:
        touched = [t.cls for t, how, _ in m.edges if t.cls is not m.cls] + ([m.cls] if m.role == 'test' else [])
        done, have, added = set(), {t.key for t, _, _ in m.edges}, []
        while touched:
            c = touched.pop()
            for h in x_hierarchy(x, c):
                if h.key in done:
                    continue
                done.add(h.key)
                for t, how, ln in targets[h.key]:
                    if t is not m and t.key not in have:
                        have.add(t.key)
                        added.append((t, how, ln))
                    if t.cls is not m.cls and t.cls.key not in done:
                        touched.append(t.cls)
        m.edges += added


def build_edges(x):
    """call edges between project methods, plus the runner's own dispatch: a test's hooks (its class and superclasses),
    its data provider, the listeners and extensions its class or suite registers, its retry analyzer, and the
    initialisers of the classes it uses"""
    for m in x.methods:
        m.edges = method_edges(x, m)
    suite_listeners = [cls for s in x.testng for p, e, _ in s.elements if local(e.tag) == 'listener'
                       for cls in x.by_name.get((e.get('class-name') or '').split('.')[-1], [])]
    for m in x.tests:
        nest = [m.cls]  # a JUnit @Nested class runs inside its enclosing class's instance: the outer hooks run first
        while nest[-1].outer and 'static' not in nest[-1].mods and any(a.simple == 'Nested' for a in nest[-1].annotations):
            nest.append(nest[-1].outer)
        hier = [c for level in reversed(nest) for c in reversed(x_hierarchy(x, level))]  # outermost, superclass first
        for c in hier:
            for h in c.methods:
                if h.role == 'hook' and h.hook_ann.simple in HOOK_BEFORE:
                    m.edges.append((h, 'before', h.line))
        for c in reversed(hier):
            for h in c.methods:
                if h.role == 'hook' and h.hook_ann.simple not in HOOK_BEFORE:
                    m.edges.append((h, 'after', h.line))
        hier = list(reversed(hier))
        for src in data_sources_of(x, m):
            for p in x.methods:
                if p.id == src.get('providerId'):
                    m.edges.append((p, 'data', p.line))
        listeners = list(suite_listeners)
        for c in hier:
            for a in c.annotations:
                if a.simple in ('ExtendWith', 'Listeners', 'RunWith'):
                    v = ann_member(x, c, a, 'value')
                    for nm in ([value_plain(w) for w in v['list']] if v and 'list' in v else [value_plain(v)] if v else []):
                        listeners += x.by_name.get((nm or '').replace('.class', '').split('.')[-1], [])
            for fl in c.fields:
                if any(a.simple in ('RegisterExtension', 'Rule', 'ClassRule') for a in fl.annotations):
                    listeners += x.by_name.get(type_name(fl.type), [])
        t = getattr(m, 'test_ann', None)
        ra = value_plain(ann_member(x, m, t, 'retryAnalyzer')) if t else None
        if ra:
            listeners += [(c, 'retry') for c in x.by_name.get(ra.replace('.class', '').split('.')[-1], [])]
        seen = set()
        for item in listeners:
            c, how = item if isinstance(item, tuple) else (item, 'listener')
            for h in c.methods:
                if h.body and h.kind == 'method' and h.key not in seen:
                    seen.add(h.key)
                    m.edges.append((h, how, h.line))
    add_dispatch_edges(x)
    mark_json_mapped(x)
    add_init_edges(x)
    add_entry_edges(x)


def reachable(x, roots):
    seen, order, stack = set(), [], list(roots)
    while stack:
        m = stack.pop(0)
        if m.key in seen:
            continue
        seen.add(m.key)
        order.append(m)
        stack += [t for t, _, _ in m.edges if t.key not in seen]
    return order


# ------------------------------------------------------------------------------------------------ Selenium IDE

# command -> (what its target holds, what its value holds); `locator` targets are UI targets. The current IDE's commands, the
# ones only its runtime accepts, and the names of the older IDE line its runtime rejects (selenium/schema.md says which)
SIDE_COMMANDS = {
    'open': ('url', None), 'click': ('locator', None), 'clickAt': ('locator', 'coord'), 'doubleClick': ('locator', None), 'doubleClickAt': ('locator', 'coord'),
    'type': ('locator', 'text'), 'sendKeys': ('locator', 'keys'), 'select': ('locator', 'option'), 'addSelection': ('locator', 'option'),
    'removeSelection': ('locator', 'option'), 'check': ('locator', None), 'uncheck': ('locator', None), 'mouseOver': ('locator', None),
    'mouseOut': ('locator', None), 'mouseDown': ('locator', None), 'mouseDownAt': ('locator', 'coord'), 'mouseUp': ('locator', None),
    'mouseUpAt': ('locator', 'coord'), 'mouseMoveAt': ('locator', 'coord'), 'mouseMove': ('locator', None), 'dragAndDropToObject': ('locator', 'locator'),
    'editContent': ('locator', 'text'), 'submit': ('locator', None), 'store': ('text', 'variable'), 'storeText': ('locator', 'variable'),
    'storeValue': ('locator', 'variable'), 'storeAttribute': ('attribute', 'variable'), 'storeTitle': ('variable', 'variable'),
    'storeElementCount': ('locator', 'variable'), 'storeXpathCount': ('xpath', 'variable'), 'storeJson': ('json', 'variable'),
    'storeWindowHandle': ('variable', None), 'selectWindow': ('handle', None), 'selectFrame': ('frame', None), 'close': (None, None),
    'executeScript': ('script', 'variable'), 'executeAsyncScript': ('script', 'variable'), 'runScript': ('script', None), 'run': ('test', None),
    'if': ('condition', None), 'elseIf': ('condition', None), 'else': (None, None), 'end': (None, None), 'while': ('condition', 'number'),
    'do': (None, None), 'repeatIf': ('condition', 'number'), 'times': ('number', 'number'), 'forEach': ('variable', 'variable'),
    'echo': ('text', None), 'pause': ('number', None), 'setSpeed': ('number', None), 'setWindowSize': ('size', None), 'debugger': (None, None),
    'assert': ('variable', 'text'), 'verify': ('variable', 'text'), 'assertTitle': ('text', None), 'verifyTitle': ('text', None),
    'assertText': ('locator', 'text'), 'verifyText': ('locator', 'text'), 'assertNotText': ('locator', 'text'), 'verifyNotText': ('locator', 'text'),
    'assertValue': ('locator', 'text'), 'verifyValue': ('locator', 'text'), 'assertNotValue': ('locator', 'text'), 'verifyNotValue': ('locator', 'text'),
    'assertElementPresent': ('locator', None), 'verifyElementPresent': ('locator', None),
    'assertElementNotPresent': ('locator', None), 'verifyElementNotPresent': ('locator', None), 'assertChecked': ('locator', None), 'verifyChecked': ('locator', None),
    'assertNotChecked': ('locator', None), 'verifyNotChecked': ('locator', None), 'assertEditable': ('locator', None), 'verifyEditable': ('locator', None),
    'assertNotEditable': ('locator', None), 'verifyNotEditable': ('locator', None), 'assertSelectedLabel': ('locator', 'text'), 'verifySelectedLabel': ('locator', 'text'),
    'assertSelectedValue': ('locator', 'text'), 'verifySelectedValue': ('locator', 'text'), 'assertNotSelectedValue': ('locator', 'text'),
    'verifyNotSelectedValue': ('locator', 'text'), 'assertNotSelectedLabel': ('locator', 'text'), 'verifyNotSelectedLabel': ('locator', 'text'),
    'assertAlert': ('text', None), 'assertConfirmation': ('text', None), 'assertPrompt': ('text', None),
    'verifyAlert': ('text', None), 'verifyConfirmation': ('text', None), 'verifyPrompt': ('text', None),
    'acceptAlert': (None, None), 'acceptConfirmation': (None, None), 'dismissConfirmation': (None, None), 'answerPrompt': ('text', None),
    'dismissPrompt': (None, None),
    'chooseOkOnNextConfirmation': (None, None), 'chooseCancelOnNextConfirmation': (None, None), 'chooseCancelOnNextPrompt': (None, None),
    'answerOnNextPrompt': ('text', None), 'webdriverAnswerOnVisiblePrompt': ('text', None), 'webdriverChooseOkOnVisibleConfirmation': (None, None),
    'webdriverChooseCancelOnVisibleConfirmation': (None, None), 'webdriverChooseCancelOnVisiblePrompt': (None, None),
    'waitForElementPresent': ('locator', 'number'), 'waitForElementNotPresent': ('locator', 'number'), 'waitForElementVisible': ('locator', 'number'),
    'waitForElementNotVisible': ('locator', 'number'), 'waitForElementEditable': ('locator', 'number'), 'waitForElementNotEditable': ('locator', 'number'),
    'waitForText': ('locator', 'text'),
}
OPENERS, CLOSERS, MIDDLES = ('if', 'while', 'times', 'forEach', 'do'), ('end', 'repeatIf'), ('else', 'elseIf')
LOCATOR_PREFIX = re.compile(r'^(id|name|css|xpath|linkText|partialLinkText|link|identifier|dom|class|tagName|label|index|value|handle|relative)=(.*)$', re.S)
VARIABLE = re.compile(r'\$\{([^}]+)\}')
ALT_KEYS = ('targets', 'targetFallback', 'fallbackTargets')  # where a recording keeps a command's recorded alternatives


def side_locator(target):
    """(strategy, value) of a recorded locator: `id=x`, `css=x`, `xpath=x`, `linkText=x`, `partialLinkText=x`,
    `name=x`; a target starting with `//` or `(` is an XPath"""
    if not isinstance(target, str) or not target:
        return None, target
    m = LOCATOR_PREFIX.match(target)
    if m:
        return m.group(1), m.group(2)
    if target.startswith(('//', '(/')):
        return 'xpath (implicit)', target
    return 'unknown', target


class SideCommand:
    def __init__(self, test, n, raw):
        self.test, self.n, self.raw = test, n, raw
        self.command = raw.get('command', '')
        self.target, self.value = raw.get('target', ''), raw.get('value', '')
        self.alt_key = next((k for k in ALT_KEYS if raw.get(k)), 'targets')
        self.targets = raw.get(self.alt_key) or []
        self.comment = raw.get('comment', '')
        self.id = raw.get('id', '')
        self.depth, self.frame, self.window, self.line = 0, [], 'main', 0
        self.disabled = self.command.startswith('//')  # the IDE disables a command by prefixing its name

    @property
    def name(self):
        return self.command[2:] if self.disabled else self.command

    @property
    def roles(self):
        return SIDE_COMMANDS.get(self.name, (None, None))


class SideTest:
    def __init__(self, project, raw):
        self.project, self.raw = project, raw
        self.uuid, self.name = raw.get('id', ''), raw.get('name', '')
        self.key = f"{project.rel}::{self.uuid or self.name}"
        self.id = stable_id(self.key)
        self.commands = [SideCommand(self, n, c) for n, c in enumerate(raw.get('commands') or [], 1)]
        depth, frame, window = 0, [], 'main'
        for c in self.commands:
            if c.name in CLOSERS or c.name in MIDDLES:
                depth = max(0, depth - 1)
            c.depth, c.frame, c.window = depth, list(frame), window
            if c.name in OPENERS or c.name in MIDDLES:
                depth += 1
            if c.name == 'selectFrame':
                t = c.target or ''
                frame = frame[:-1] if t == 'relative=parent' else [] if t == 'relative=top' else frame + [t]
            elif c.name == 'selectWindow':
                window, frame = c.target or '?', []
            if c.raw.get('opensWindow') and c.raw.get('windowHandleName'):
                pass  # the new window becomes current only when a later selectWindow names its handle variable
        self.calls = []

    @property
    def label(self):
        return self.name


class SideProject:
    def __init__(self, x, rel):
        self.x, self.rel = x, rel
        self.text = x.read(rel)
        self.data = json.loads(self.text)
        if not isinstance(self.data, dict) or not isinstance(self.data.get('tests'), list):
            raise ValueError('not a Selenium IDE project (no `tests` list)')
        self.name, self.url, self.version = self.data.get('name', ''), self.data.get('url', ''), self.data.get('version', '')
        self.tests = [SideTest(self, t) for t in self.data['tests'] if isinstance(t, dict)]
        self.suites = []
        for s in self.data.get('suites') or []:
            s = dict(s)
            s['key'] = f"{rel}::suite::{s.get('id') or s.get('name')}"
            s['sid'] = stable_id(s['key'])
            self.suites.append(s)
        by_name = collections.defaultdict(list)
        for t in self.tests:
            by_name[t.name].append(t)
        for t in self.tests:
            for c in t.commands:
                if c.name == 'run' and not c.disabled:
                    for callee in by_name.get(c.target, []):
                        t.calls.append((callee, 'run', c.n))
        lines = self.text.split('\n')
        pos = {}
        for i, ln in enumerate(lines, 1):
            for mm in re.finditer(r'"id"\s*:\s*"([^"]+)"', ln):
                pos.setdefault(mm.group(1), i)
        for t in self.tests:
            t.line = pos.get(t.uuid, 0)
            for c in t.commands:
                c.line = pos.get(c.id, 0)

    def suites_of(self, test):
        return [s for s in self.suites if test.uuid in (s.get('tests') or [])]

    def collect_secrets(self):
        """values typed into a control whose locator names a credential, values stored into a credential-named
        variable, and the credential members of a script's object literal"""
        x = self.x
        for t in self.tests:
            for c in t.commands:
                locs = [c.target] + [tv[0] for tv in c.targets if isinstance(tv, list) and tv]
                if c.name in ('type', 'sendKeys', 'editContent') and any(SENSITIVE.search(str(l)) for l in locs) and c.value and not VARIABLE.fullmatch(c.value):
                    x.secrets.add(c.value)
                if c.name == 'store' and SENSITIVE.search(c.value or '') and c.target:
                    x.secrets.add(c.target)
                for text in (c.target, c.value, c.comment):
                    if isinstance(text, str):
                        for mm in SECRET_IN_TEXT[2].finditer(text):
                            if mm.group(3):
                                x.secrets.add(mm.group(3))


# ------------------------------------------------------------------------------------------------ locator parsing

CSS_TOKEN = re.compile(r'''\s*(?P<comb>[>+~])\s*|(?P<ws>\s+)|(?P<tag>\*|[A-Za-z][\w-]*)|\#(?P<id>(?:\\.|[\w-])+)|\.(?P<cls>(?:\\.|[\w-])+)
                         |\[\s*(?P<attr>[\w:-]+)\s*(?:(?P<op>[~|^$*]?=)\s*(?:"(?P<dq>(?:\\.|[^"])*)"|'(?P<sq>(?:\\.|[^'])*)'|(?P<bare>[^\]\s]+))\s*(?P<flag>[iIsS])?)?\s*\]
                         |::?(?P<pseudo>[\w-]+)(?:\((?P<parg>(?:[^()]|\([^()]*\))*)\))?''', re.X)


def split_top(s, sep):
    out, depth, q, cur = [], 0, None, ''
    for ch in s:
        if q:
            q = None if ch == q else q
        elif ch in '"\'':
            q = ch
        elif ch in '([':
            depth += 1
        elif ch in ')]':
            depth -= 1
        elif ch == sep and depth == 0:
            out.append(cur)
            cur = ''
            continue
        cur += ch
    out.append(cur)
    return out


def parse_css(sel):
    """a CSS selector as its alternatives, each a chain of compounds {combinator, tag, id, classes, attrs, pseudos};
    None when a part does not read as CSS"""
    alts = []
    for alt in split_top(sel, ','):
        chain, cur, pos, comb = [], None, 0, ''
        s = alt.strip()
        while pos < len(s):
            m = CSS_TOKEN.match(s, pos)
            if not m or m.end() == pos:
                return None
            pos = m.end()
            if m.group('comb') or m.group('ws'):
                if cur:
                    chain.append(cur)
                    cur = None
                comb = m.group('comb') or (comb if comb else ' ')
                continue
            if cur is None:
                cur = {'combinator': comb.strip() or (' ' if chain else ''), 'tag': None, 'id': None, 'classes': [], 'attrs': [], 'pseudos': []}
                comb = ''
            if m.group('tag'):
                cur['tag'] = m.group('tag')
            elif m.group('id'):
                cur['id'] = m.group('id').replace('\\', '')
            elif m.group('cls'):
                cur['classes'].append(m.group('cls').replace('\\', ''))
            elif m.group('attr'):
                v = next((m.group(k) for k in ('dq', 'sq', 'bare') if m.group(k) is not None), None)
                cur['attrs'].append({'name': m.group('attr'), 'op': m.group('op'), 'value': v, **({'flag': m.group('flag')} if m.group('flag') else {})})
            elif m.group('pseudo'):
                cur['pseudos'].append({'name': m.group('pseudo'), 'arg': m.group('parg')})
        if cur:
            chain.append(cur)
        alts.append(chain)
    return alts


XPATH_PRED = re.compile(r'''(?P<fn>contains|starts-with|ends-with)\s*\(\s*(?P<subj>@[\w:-]+|text\(\)|\.|normalize-space\((?:@[\w:-]+|text\(\)|\.)?\))\s*,\s*(?P<q>["'])(?P<v>.*?)(?P=q)\s*\)
                          |(?P<subj2>@[\w:-]+|text\(\)|\.|normalize-space\((?:@[\w:-]+|text\(\)|\.)?\))\s*(?P<op>!?=)\s*(?P<q2>["'])(?P<v2>.*?)(?P=q2)
                          |^\s*(?P<pos>\d+|last\(\)(?:\s*-\s*\d+)?)\s*$''', re.X)


def parse_xpath(xp):
    """an XPath's location steps {axis, test, predicates: [{subject, op, value} | {position}]} - the hints a
    translation reads: tags, attribute and text conditions, positions"""
    steps, cur, depth, q = [], '', 0, None
    s = xp.strip()
    for i, ch in enumerate(s):
        if q:
            q = None if ch == q else q
        elif ch in '"\'':
            q = ch
        elif ch in '[(':
            depth += 1
        elif ch in '])':
            depth -= 1
        elif ch == '/' and depth == 0:
            steps.append(cur)
            cur = ''
            continue
        cur += ch
    steps.append(cur)
    out, descendant = [], False
    for st in steps:
        if st == '':
            descendant = True
            continue
        m = re.match(r'^(?:(?P<axis>[\w-]+)::)?(?P<test>[^\[]*)(?P<preds>.*)$', st, re.S)
        preds = []
        p = m.group('preds')
        for pr in re.findall(r'\[((?:[^\[\]]|\[[^\[\]]*\])*)\]', p):
            hits = []
            for mm in XPATH_PRED.finditer(pr):
                if mm.group('fn'):
                    hits.append({'subject': mm.group('subj'), 'op': mm.group('fn'), 'value': mm.group('v')})
                elif mm.group('subj2'):
                    hits.append({'subject': mm.group('subj2'), 'op': mm.group('op'), 'value': mm.group('v2')})
                elif mm.group('pos'):
                    hits.append({'position': mm.group('pos')})
            preds.append({'text': pr, 'conditions': hits})
        out.append({'axis': m.group('axis') or ('descendant-or-self' if descendant else 'child'), 'test': m.group('test').strip(), 'predicates': preds})
        descendant = False
    return out


def locator_flags(strategy, parsed):
    """`classOnly` - nothing but class names identifies the control; `positional` - a position does (`:nth-child`,
    an XPath step's `[n]`, `last()`)"""
    flags = {}
    if strategy == 'className':
        flags['classOnly'] = True
    css = (parsed or {}).get('css')
    if css:
        comps = [cp for alt in css for cp in alt]
        if comps and all(cp['classes'] and not cp['tag'] and not cp['id'] and not cp['attrs'] for cp in comps):
            flags['classOnly'] = True
        if any(p['name'] in ('nth-child', 'nth-of-type', 'nth-last-child', 'first-child', 'last-child') for cp in comps for p in cp['pseudos']):
            flags['positional'] = True
    for st in (parsed or {}).get('xpath') or []:
        if any('position' in cond for pr in st['predicates'] for cond in pr['conditions']):
            flags['positional'] = True
    return flags


def parsed_locator(strategy, value):
    if not isinstance(value, str):
        return None
    if strategy in ('cssSelector', 'css'):
        return {'css': parse_css(value)}
    if strategy in ('xpath', 'xpath (implicit)'):
        return {'xpath': parse_xpath(value)}
    return None


# ------------------------------------------------------------------------------------------------ renderings

def scope_of(x, scope):
    """(methods, recorded tests, feature files) a `--scope` selects with everything they reach: a test class's file, folder
    or name; a recording's file or a recorded test's name; a feature file or its folder. None = the whole source"""
    if not scope:
        return None
    s = scope.replace('\\', '/').strip('/')
    roots = [m for m in x.roots if m.cls.file == s or m.cls.file.startswith(s + '/') or m.cls.name == s or m.cls.qname == s
             or m.cls.file.endswith('/' + s) or os.path.basename(m.cls.file) == s]
    sides = [t for p in x.sides for t in p.tests if p.rel == s or p.rel.startswith(s + '/') or t.name == s or os.path.basename(p.rel) == s]
    feats = {f['file'] for f in x.features if f['file'] == s or f['file'].startswith(s + '/') or f['file'].endswith('/' + s) or os.path.basename(f['file']) == s}
    if not roots and not sides and not feats:
        raise SystemExit(f"--scope {scope}: no test class, entry-point class, recording, recorded test or feature file of that name or path")
    if feats:  # a scenario binds by its step texts: every glue method is in a feature file's scope
        roots += [m for m in x.glue if m not in roots]
    seen = {m.key for m in reachable(x, roots)}
    stack = list(sides)
    tset = set()
    while stack:
        t = stack.pop()
        if t.key in tset:
            continue
        tset.add(t.key)
        stack += [c for c, _, _ in t.calls]
    return seen, tset, feats


def in_scope(sc, obj):
    if sc is None:
        return True
    return obj.key in sc[0] if isinstance(obj, Method) else obj.key in sc[1]


def ann_text(x, a):
    return x.safe(one_line(a.text()))


def test_details(x, m):
    """a test's runner, display name, tags or groups, order, enablement, budgets and data - every attribute its
    annotations carry"""
    parts = [m.runner]
    for a in m.annotations:
        if vocab_ann(m.cls.jfile, a) and a.simple not in ('Test',) + TEST_ANN or (a.simple in TEST_ANN and a.rng):
            parts.append(ann_text(x, a))
    return parts


def display_name(x, m):
    """a test's display name: JUnit `@DisplayName("…")`, TestNG `@Test(description = "…")`, masked; None when it has none"""
    for a in m.annotations:
        key = {'DisplayName': 'value', 'Test': 'description'}.get(a.simple)
        v = ann_member(x, m, a, key) if key else None
        if v and 'str' in v:
            return x.mask(v['str'])
    return None


def params_text(x, m):
    """a method's parameters as declared: each with the annotations written on it, their literals included"""
    return ', '.join(' '.join([ann_text(x, a) for a in getattr(p, 'anns', ())] + [p[0], p[1]]) for p in m.params)


def annotated_params(x, m):
    """the parameters of a test or a hook as `; parameters …` when any parameter carries an annotation, else ''"""
    return f"; parameters {params_text(x, m)}" if any(getattr(p, 'anns', None) for p in m.params) else ''


def action_text(x, act):
    args = ', '.join(x.vtext(v) for v in act.get('args', []))
    s = f"{act['action']}({args})"
    if act.get('position'):
        s += f" at position {act['position']}"
    if act.get('each'):
        s += ' on each match'
    s += f" @{act['file']}:{act['line']} in {act['method']}"
    if act.get('via'):
        s += f" via {' > '.join(act['via'])} (called at line {act.get('callLine')} in {act.get('callMethod')})"
    if act.get('frame'):
        s += f" in frame {' > '.join(x.safe(f) for f in act['frame'])}"
    return s


def occ_label(x, occ):
    v = occ['value']
    name = occ['field'] or (f"{occ['method']}:{occ['line']}" if occ['method'] else f"{occ['class']}:{occ['line']}")
    return f"{name} ({occ['id']})"


def occ_text(x, occ, by_id=None):
    """a locator as the source declares it: `strategy value`; a composite with its parts, a relative locator with its
    base and relations"""
    by_id = by_id or {o['id']: o for o in x.occs}
    if occ['strategy'] in ('chained', 'all', 'relative'):
        parts = [occ_text(x, by_id[p], by_id) if isinstance(p, int) and p in by_id else x.safe(str(p)) for p in occ['parts']]
        s = f"{occ['strategy']}[{'; '.join(parts)}]"
        for r in occ['relations']:
            anc = occ_text(x, by_id[r['anchor']], by_id) if r['anchor'] in by_id else ''
            s += f" .{r['how']}({anc}{', ' if anc and r['args'] else ''}{', '.join(x.safe(a) for a in r['args'])})"
        return s
    return f"{occ['strategy']} {x.vtext(occ['value'])}"


def profile(x):
    L = [f"# Selenium source profile — {x.root}", '']
    if x.errors:
        L.append('## PARSE ERRORS')
        for f, err, lost in x.errors:
            L.append(f"  PARSE ERROR {f}: {err} — missing from every output: {lost}")
        L.append('')
    L.append('## SOURCE')
    kinds = [f"Java project ({', '.join(x.runners()) or 'no test runner imported'})" if x.jfiles else None,
             f"Selenium IDE recordings ×{len(x.sides)}" if x.sides else None]
    L.append(f"  kind: {'; '.join(k for k in kinds if k) or 'nothing readable'}")
    for p in x.poms:
        L.append(f"  maven {p['file']}: {p['groupId']}:{p['artifactId']}:{p['version']}" + (f" name={quoted(p['name'])}" if p['name'] else '')
                 + (f" packaging={p['packaging']}" if p['packaging'] else '') + (f" modules={p['modules']}" if p['modules'] else ''))
        if p['description']:
            L.append(f"    description: {quoted(p['description'])}")
        for k, v in p['properties'].items():
            L.append(f"    property {k} = {quoted(x.mask(v))}")
        for d in p['dependencies']:
            L.append(f"    dependency {d['groupId']}:{d['artifactId']}:{d['version'] or '(managed)'}" + (f" scope={d['scope']}" if d['scope'] else ''))
        for pl in p['plugins']:
            L.append(f"    plugin {pl['artifactId']}:{pl['version']}")
            for k, v in pl['configuration']:
                L.append(f"      {k} = {quoted(x.mask(v))}")
    for g in x.gradles:
        L.append(f"  gradle {g['file']}: runner {g['runner'] or 'not set'}")
        for d in g['dependencies']:
            L.append(f"    dependency {d['groupId']}:{d['artifactId']}:{d['version']} ({d['scope']})")
        for k, v in g['systemProperties']:
            L.append(f"    systemProperty {k} = {x.safe(v)}")
    sel = x.dep_version('org.seleniumhq.selenium', r'selenium-(java|api|remote-driver|chrome-driver|support)')
    L.append(f"  selenium-java: {sel or 'not declared'}; runners: {', '.join(x.runners()) or '-'}")
    other = sorted({f"{d['groupId']}:{d['artifactId']}" for d in x.dependencies() if not d['groupId'].startswith(('org.seleniumhq', 'org.junit', 'org.testng'))})
    if other:
        L.append(f"  other libraries: {', '.join(other)}")
    if x.kinds['feature']:
        L.append(f"  feature files ×{len(x.kinds['feature'])} (Gherkin scenarios, read in the files, their scenarios and Examples tables with ids in data; their runners and glue: § SUPPORT CLASSES, § CALL GRAPH): {', '.join(x.kinds['feature'][:20])}")
    L.append('')
    L.append('## FILES')
    for k in sorted(x.kinds):
        L.append(f"  {k} ×{len(x.kinds[k])}: {', '.join(f + (f' [run output ({x.run_output[f]})]' if f in x.run_output else '') for f in x.kinds[k][:40])}" + (' …' if len(x.kinds[k]) > 40 else ''))
    L.append('')
    if x.testng:
        L.append('## TESTNG SUITES')
        for s in x.testng:
            L.append(f"  suite file {s.rel}")
            for path, e, line in s.elements:
                attrs = ' '.join(f"{k}={quoted(x.mask(v), 'json')}" for k, v in e.attrib.items())
                txt = (e.text or '').strip()
                L.append(f"    {line:4d} {path}" + (f" {attrs}" if attrs else '') + (f" text={quoted(x.mask(txt), 'json')}" if txt else ''))
        L.append('')
    L.append('## RUN CONFIGURATION')
    for d in drivers_and_options(x):
        L.append('  ' + d)
    L.append('')
    L += entry_profile(x)
    if x.tests or x.hooks:
        L.append('## TESTS')
        for c in x.classes:
            ts = [m for m in c.methods if m.role == 'test']
            if not ts:
                continue
            L.append(f"  class {c.qname} ({c.id}) {c.file}:{c.line} role={c.role}" + (f" extends {c.extends[0]}" if c.extends else ''))
            for a in c.annotations:
                L.append(f"    class annotation {ann_text(x, a)}")
            if c.javadoc:
                L.append(f"    doc: {x.safe(c.javadoc)}")
            for m in ts:
                srcs = data_sources_of(x, m)
                L.append(f"    test {m.name} ({m.id}) line {m.line} [{'; '.join(test_details(x, m))}]{annotated_params(x, m)}"
                         + (f" data: {', '.join(s['name'] + ' ×' + str(len(s['rows'])) for s in srcs)}" if srcs else ''))
                if m.javadoc:
                    L.append(f"      doc: {x.safe(m.javadoc)}")
        L.append('')
        L.append('## HOOKS')
        for h in x.hooks:
            others = [ann_text(x, a) for a in h.annotations if a is not h.hook_ann and vocab_ann(h.cls.jfile, a)]
            L.append(f"  {h.label} ({h.id}) {h.cls.file}:{h.line} {'; '.join([ann_text(x, h.hook_ann)] + others)} — {HOOK_ANN[h.hook_ann.simple]}"
                     + (f"; applies to the tests of {h.cls.qname} and its subclasses" if h.cls.role == 'test base' else '') + annotated_params(x, h))
        L.append('')
    pos = [c for c in x.classes if c.role in ('page object', 'page base')]
    if pos:
        L.append('## PAGE OBJECTS')
        by_id = {o['id']: o for o in x.occs}
        for c in pos:
            init = 'PageFactory' if c.key in x.pagefactory else 'By fields' if any(fl.type.strip() == 'By' for fl in c.fields) else '-'
            L.append(f"  {c.role} {c.qname} ({c.id}) {c.file}:{c.line}" + (f" extends {c.extends[0]}" if c.extends else '') + f" init={init}")
            if c.javadoc:
                L.append(f"    doc: {x.safe(c.javadoc)}")
            for fl in c.fields:
                occ = x.field_occ.get((c.key, fl.name))
                if occ:
                    L.append(f"    locator {fl.name} ({occ['id']}) line {fl.line}: {occ_text(x, occ, by_id)}" + (' cached' if occ['cache'] else '')
                             + (' list' if occ['list'] else '') + f" [{occ['source']}]" + (f" — {x.safe(fl.javadoc)}" if fl.javadoc else ''))
                    for a in fl.annotations:
                        L.append(f"      {ann_text(x, a)}")
            for m in c.methods:
                if m.kind != 'initializer':
                    L.append(f"    method {m.name}({params_text(x, m)}) -> {m.ret.strip() or '-'} ({m.id}) line {m.line}"
                             + (f" — {x.safe(m.javadoc)}" if m.javadoc else ''))
        L.append('')
    sup = [c for c in x.classes if c.role in ('driver factory', 'listener', 'support', 'test base', 'enum', 'cucumber runner', 'glue')]
    if sup:
        L.append('## SUPPORT CLASSES')
        for c in sup:
            L.append(f"  {c.role} {c.qname} ({c.id}) {c.file}:{c.line}" + (f" extends {c.extends[0]}" if c.extends else '')
                     + (f" implements {', '.join(c.implements)}" if c.implements else '') + (' json-mapped' if c.json else '')
                     + (f" — {x.safe(c.javadoc)}" if c.javadoc else ''))
            for a in c.annotations:
                L.append(f"    class annotation {ann_text(x, a)}")
            for m in c.methods:
                if m.kind != 'initializer':
                    L.append(f"    method {m.name} ({m.id}) line {m.line} role={m.role}")
        L.append('')
    consts = [(c, fl) for c in x.classes for fl in c.fields if fl.init and 'final' in fl.mods and not x.field_occ.get((c.key, fl.name))]
    if consts:
        L.append('## CONSTANTS')
        for c, fl in consts:
            v = evaluate(x, None, fl.init[0], fl.init[1], fl.line, 0, c)
            L.append(f"  {c.qname}.{fl.name} = {x.vtext(v) if v and 'expr' not in v else x.safe(one_line(c.jfile.text(*fl.init)))}  ({c.file}:{fl.line})"
                     + (f" — {x.safe(fl.javadoc)}" if fl.javadoc else ''))
        L.append('')
    L.append('## DATA')
    for m in x.tests:
        for s in data_sources_of(x, m):
            L.append(f"  {s['kind']} {s['name']} ({source_id(s)}) line {s['line']} columns={quoted(x.mask(s['columns']))}" + (f" file={s['file']}" if s.get('file') else '')
                     + (f" reads {s['files']}" if s.get('files') else ''))
            for r in s['rows']:
                L.append(f"    row {quoted(x.mask_row(r))}")
    unread = unread_keys(x)
    for f, kv in x.props:
        L.append(f"  properties {f}")
        for line, k, v in kv:
            L.append(f"    {line:4d} {k} = {quoted(x.mask(v)) if not SENSITIVE.search(k) else '***'}" + (f" — {unread[1]}" if (f, k) in unread[0] else ''))
    for t in x.tables:
        for sheet, rows in t['sheets'].items():
            L.append(f"  {t['kind']} {t['file']}" + (f" sheet {quoted(sheet)}" if sheet else '') + f" rows ×{max(0, len(rows) - 1)} header={quoted(x.mask(rows[0]) if rows else [])}")
            for r in rows[1:]:
                L.append(f"    row {quoted(x.mask_row(r))}")
    for f, doc in x.jsons:
        L.append(f"  json {f}")
        for path, v in json_leaves(doc):
            L.append(f"    {path} = {quoted(x.mask(v), 'json') if isinstance(v, str) else json.dumps(v)}")
    for f, keys in x.env_files:
        L.append(f"  env file {f}: keys {keys} (values never shown)")
    L.append('')
    L.append('## CONFIGURATION READS')
    for m in x.methods:
        for c in m.facts['calls']:
            if is_config_read(c):
                L.append(f"  {m.label} ({m.id}) {m.cls.file}:{c['line']} {x.safe(c['recv'] + '.' if c['recv'] else '')}{c['name']}({', '.join(x.vtext(v) if v else x.safe(a) for a, v in zip(c['args'], c['arg_values']))})")
    L.append('')
    L += http_profile(x) + db_profile(x)
    L.append('## WAITS AND TIMEOUTS')
    for line in waits(x):
        L.append('  ' + line)
    L.append('')
    L.append('## LOCATOR VOCABULARY')
    cnt = collections.Counter(o['strategy'] for o in x.occs)
    L.append('  locator occurrences, a composite\'s parts each counted (the catalog counts controls): '
             + (', '.join(f"{k} ×{v}" for k, v in sorted(cnt.items())) if cnt else 'none'))
    acts = collections.Counter(a['action'] for o in x.occs for a in o['actions'])
    L.append('  actions: ' + (', '.join(f"{k} ×{v}" for k, v in sorted(acts.items())) or 'none'))
    vocab = collections.Counter(n for m in x.methods for n, _ in member_calls(x, m))
    L.append('  members: ' + (', '.join(f"{k} ×{v}" for k, v in sorted(vocab.items())) or 'none'))
    L.append('')
    L.append('## EVIDENCE')
    for line in evidence(x):
        L.append('  ' + line)
    L.append('')
    if x.roots:
        L.append('## CALL GRAPH')
        for m in x.roots:
            L.append(f"  root {m.label} ({m.id})" + (f" {m.role} ({m.entry['kind']})" if m.entry else '') + (f" glue {glue_label(x, m)}" if m.role == 'glue' else ''))
        seen = {k.key for k in reachable(x, x.roots)}
        for m in x.methods:
            if m.edges:
                L.append(f"  {m.label} ({m.id}) -> " + '; '.join(f"{t.label} ({t.id}) {how}@{ln}" for t, how, ln in m.edges))
        un = [m for m in x.methods if is_unreached(m, seen)]
        L.append('  unreached: ' + ('; '.join(f"{m.label} ({m.id})" for m in un) if un else 'none'))
        L.append('')
    for p in x.sides:
        L.append(f"## RECORDING {p.rel}")
        L.append(f"  project {quoted(p.name)} id={p.data.get('id', '')} version={quoted(str(p.version))} url={quoted(p.url)}")
        for k, v in p.data.items():
            if k not in ('id', 'name', 'version', 'url', 'tests', 'suites'):
                L.append(f"  {k} = {json.dumps(x.mask(v), ensure_ascii=False)}")
        for s in p.suites:
            names = [t.name for tid in s.get('tests') or [] for t in p.tests if t.uuid == tid]
            L.append(f"  suite {quoted(s.get('name', ''))} ({s['sid']}) persistSession={json.dumps(s.get('persistSession'))} parallel={json.dumps(s.get('parallel'))}"
                     f" timeout={json.dumps(s.get('timeout'))} tests={quoted(names)}"
                     + ''.join(f" {k}={json.dumps(x.mask(v), ensure_ascii=False)}" for k, v in s.items() if k not in ('id', 'name', 'persistSession', 'parallel', 'timeout', 'tests', 'key', 'sid')))
        for t in p.tests:
            cmds = collections.Counter(c.name for c in t.commands)
            L.append(f"  test {quoted(t.name)} ({t.id}) uuid={t.uuid} line {t.line} commands ×{len(t.commands)}"
                     + (f" runs {quoted([c.name for c, _, _ in t.calls])}" if t.calls else '') + f" suites {quoted([s.get('name') for s in p.suites_of(t)])}")
            L.append(f"    vocabulary: {', '.join(f'{k} ×{v}' for k, v in sorted(cmds.items()))}")
            stores = [(c.n, c.name, c.value or c.target) for c in t.commands if c.name.startswith('store') or c.name in ('executeScript', 'executeAsyncScript') and c.value]
            if stores:
                L.append(f"    variables: {'; '.join(f'{n} {k} → {x.safe(v)}' for n, k, v in stores)}")
        strat = collections.Counter(side_locator(c.target)[0] for t in p.tests for c in t.commands if c.roles[0] == 'locator')
        alts = collections.Counter(tv[1] for t in p.tests for c in t.commands for tv in c.targets if isinstance(tv, list) and len(tv) > 1)
        L.append(f"  target strategies: {', '.join(f'{k} ×{v}' for k, v in sorted(strat.items()))}")
        L.append(f"  recorded alternatives: {', '.join(f'{k} ×{v}' for k, v in sorted(alts.items()))}")
        L.append('')
    return '\n'.join(L) + '\n'


def is_config_read(c):
    """a call that reads a configuration value: a system property, an environment variable, a `Properties` or a config reader's getter"""
    return (c['name'] in ('getProperty', 'getenv') and c['recv'] in ('System', '')) or (c['name'] == 'getProperty' and c['recv'] != 'System') \
        or bool(re.search(r'config', c['recv'], re.I) and c['name'].startswith('get'))


def key_literals(x, m, p, q, line, seen):
    """(literal keys, methods) of a configuration read's key expression: the strings it takes - a literal, a constant, or
    a parameter's arguments at every call site, followed through the callers - and the methods that read with a key no
    literal gives"""
    v = evaluate(x, m, p, q, line)
    if v and 'str' in v:
        return {v['str']}, []
    T = m.cls.jfile.toks
    if q - p == 1 and T[p].kind == 'id' and not m.facts['local_inits'].get(T[p].text):
        idx = next((i for i, pr in enumerate(m.params) if pr[1] == T[p].text), None)
        if idx is not None and (m.key, idx) not in seen:
            seen.add((m.key, idx))
            keys, runtime = set(), []
            for caller, cc in get_sites(x).get(m.key, []):
                if idx < len(cc['arg_toks']):
                    k, r = key_literals(x, caller, *cc['arg_toks'][idx], cc['line'], seen)
                    keys |= k
                    runtime += [mm for mm in r if mm not in runtime]
            return keys, runtime
        if idx is not None:
            return set(), []
    return set(), [m]


FRAMEWORK_PROPERTIES = re.compile(r'(?:junit-platform|testng|allure|cucumber)\.properties$|' + LOGGING_FILE.pattern, re.I)  # read by a framework, not by the project's code


def unread_keys(x):
    """({(file, key)} of the properties keys that appear as a literal nowhere in the Java sources, the suite files and the
    build files, the mark to print beside each): a read with a key no literal gives - a variable, a computed name - could
    reach any key, so the mark then says that instead of calling the key unreferenced"""
    if not hasattr(x, 'unread'):
        keys, runtime = set(), []
        for m in x.methods:
            for c in m.facts['calls']:
                if is_config_read(c) and c['name'] != 'getenv' and c['arg_toks']:
                    k, r = key_literals(x, m, *c['arg_toks'][0], c['line'], set())
                    keys |= k
                    runtime += [mm for mm in r if mm not in runtime]
        params = {id(t) for c in x.classes for m in c.methods for a in m.annotations if a.simple == 'Parameters' and a.rng
                  for t in c.jfile.toks[a.rng[0]:a.rng[1]]}  # a TestNG parameter's name is no property key, nor is a suite's `<parameter>`
        lits = {unquote(t) for jf in x.jfiles for t in jf.toks if t.kind in ('str', 'tb') and id(t) not in params} | keys
        suite = [f"{k}={v}" for s in x.testng for path, e, _ in s.elements if not path.endswith('parameter') for k, v in e.attrib.items()]
        blob = '\n'.join([x.read(f) for k in ('pom', 'gradle') for f in x.kinds[k]] + suite + [v for _, kv in x.props for _, _, v in kv])
        out = {(f, k) for f, kv in x.props if not FRAMEWORK_PROPERTIES.match(os.path.basename(f)) for _, k, _ in kv if k not in lits and not any(l.startswith('-D' + k) for l in lits)
               and not re.search(r'(?<![\w.-])' + re.escape(k) + r'(?![\w.-])', blob)}
        mark = 'no literal reference' + (f"; reads with run-time keys exist: {'; '.join(f'{m.label} ({m.id})' for m in runtime)}" if runtime
                                         else ' in the code')
        x.unread = (out, mark)
    return x.unread


def when_text_of(x, m, idx):
    """` when <conditions>` the token idx of a method sits under (its `if` branches and `catch` blocks, outermost first), '' under none"""
    u = under(x, m, idx)
    return f" when {' and '.join(u)}" if u else ''


def drivers_and_options(x):
    """the browsers a project starts, the options it sets, the grid it may reach"""
    out = []
    for m in x.methods:
        for n in m.facts['news']:
            if type_name(n['type']) in DRIVER_CLASSES or type_name(n['type']).endswith(('Options', 'Service', 'DesiredCapabilities', 'MutableCapabilities')):
                out.append(f"{m.label} ({m.id}) {m.cls.file}:{n['line']} new {n['type']}({x.safe(', '.join(n['args']))})" + when_text_of(x, m, n['i']))
        for c in m.facts['calls']:
            rt = type_name(expr_type(x, m, *c['recv_toks'], c['line'])) if c['recv_toks'] else ''
            if c['name'] in ('addArguments', 'setCapability', 'setHeadless', 'setBinary', 'setExperimentalOption', 'setPageLoadStrategy', 'setAcceptInsecureCerts',
                             'setUnhandledPromptBehaviour', 'setBrowserVersion', 'setPlatformName', 'addPreference', 'chromedriver', 'firefoxdriver', 'edgedriver',
                             'browserInDocker', 'remoteAddress') or (c['name'] in ('setup', 'create') and (rt == 'WebDriverManager' or re.search(r'WebDriverManager|wdm', c['recv'])))                    or (rt == 'Window' and c['name'] in ('maximize', 'minimize', 'fullscreen', 'setSize', 'setPosition')):
                out.append(f"{m.label} ({m.id}) {m.cls.file}:{c['line']} {x.safe(c['recv'])}.{c['name']}({', '.join(x.vtext(v) if v else x.safe(a) for a, v in zip(c['args'], c['arg_values']))})" + when_text_of(x, m, c['i']))
    return out or ['no driver construction found']


DUR_FACTORIES = {'ofNanos': 1e-9, 'ofMillis': 1e-3, 'ofSeconds': 1, 'ofMinutes': 60, 'ofHours': 3600, 'ofDays': 86400}
DUR_LABELS = {'ofNanos': 'ns', 'ofMillis': 'ms', 'ofSeconds': 's', 'ofMinutes': 'min', 'ofHours': 'h', 'ofDays': 'd'}
DUR_UNITS = {'NANOSECONDS': 1e-9, 'MICROSECONDS': 1e-6, 'MILLISECONDS': 1e-3, 'SECONDS': 1, 'MINUTES': 60, 'HOURS': 3600, 'DAYS': 86400}
DUR_PLUS = {'plusNanos': 1e-9, 'plusMillis': 1e-3, 'plusSeconds': 1, 'plusMinutes': 60, 'plusHours': 3600, 'plusDays': 86400}
DUR_MINUS = {k.replace('plus', 'minus'): v for k, v in DUR_PLUS.items()}
WAIT_CALLS = ('implicitlyWait', 'pageLoadTimeout', 'scriptTimeout', 'setScriptTimeout', 'withTimeout', 'pollingEvery')


def dur_fmt(n):
    """a duration in seconds as the profile prints it: whole seconds as `N s`, else milliseconds"""
    if n >= 1 and abs(n - round(n)) < 1e-9:
        return f"{int(round(n))} s"
    ms = n * 1000
    return f"{ms:g} ms" if ms >= 1 else f"{n * 1e9:g} ns"


def dur_number(x, m, a, b, line, depth=0):
    """a number an expression computes as (value or None, text with its run-time parts as `{{name}}`, provenance text):
    literals, a configuration read or a constant (the value of its key or initialiser), `+ - * /` over them"""
    T = m.cls.jfile.toks
    a, b = strip_parens(T, a, b)
    if b <= a or depth > 6:
        return None, '', ''
    for ops in (('+', '-'), ('*', '/')):
        nest, top = 0, []
        for j in range(a, b):
            tx = T[j].text
            if T[j].kind == 'op' and tx in '([{':
                nest += 1
            elif T[j].kind == 'op' and tx in ')]}':
                nest -= 1
            elif nest == 0 and T[j].kind == 'op' and tx in ops and j > a and T[j - 1].kind != 'op':
                top.append(j)
        if top:
            k = top[-1]
            n1, s1, p1 = dur_number(x, m, a, k, line, depth + 1)
            n2, s2, p2 = dur_number(x, m, k + 1, b, line, depth + 1)
            op = T[k].text
            sign = {'*': '×', '/': '÷'}.get(op, op)
            sym = f"{s1} {sign} {s2}"
            if n1 is None or n2 is None or (op == '/' and n2 == 0):
                return None, sym, ''
            n = n1 + n2 if op == '+' else n1 - n2 if op == '-' else n1 * n2 if op == '*' else n1 / n2
            return n, f"{n:g}", f"{p1 or s1} {sign} " + (s2 if not p2 else f"({p2})")
    g = getter_value(x, m, a, b, line)
    if g and g[1] is None:
        return g[0], f"{g[0]:g}", g[2]
    if b - a == 1 and T[a].kind == 'id':
        od = option_default(x, m.cls, T[a].text)
        if od and od[1] and re.fullmatch(r'-?\d+(?:\.\d+)?[lL]?', od[1]):
            return float(od[1].rstrip('lL')), f"{float(od[1].rstrip('lL')):g}", f"option {od[0]} default {od[1]}"
    nums = []
    vs = resolve_values(x, m, a, b, line)
    for v in vs:
        raw = v.get('num') or (v.get('str') if re.fullmatch(r'-?\d+(?:\.\d+)?', v.get('str') or '') else None)
        if raw:
            nums.append((float(re.sub(r'[_lLfFdD]', '', raw)), ''))
        elif v.get('config'):
            hit = config_value(x, v['config'])
            if hit and re.fullmatch(r'\s*-?\d+(?:\.\d+)?\s*', hit[1] or ''):
                nums.append((float(hit[1]), f"{v['config']} = {hit[1].strip()}"))
    nums = [n for n in nums if n[1]] or nums  # a key the properties file holds wins over its default
    if nums and len({n[0] for n in nums}) == 1:
        return nums[0][0], f"{nums[0][0]:g}", nums[0][1]
    if len(vs) == 1 and 'template' in vs[0]:
        return None, vs[0]['template'], ''
    if len(vs) == 1 and 'expr' in vs[0]:
        return None, '{{' + re.sub(r'\s+', '', vs[0]['expr']) + '}}', ''
    return None, '', ''


def dur_of(x, m, a, b, line, depth=0):
    """a `Duration` expression as (seconds or None, text with run-time parts as `{{name}}`, provenance text, plain): the
    factories (`Duration.ofSeconds(n)`, `Duration.of(n, ChronoUnit.X)`), `multipliedBy`, `dividedBy`, `plus`, `minus`, `plusX`,
    `minusX`, and a local, a field or a parameter that holds one. `plain`: a factory over one literal. None when it is none of these"""
    T = m.cls.jfile.toks
    a, b = strip_parens(T, a, b)
    if b <= a or depth > 6:
        return None
    if b - a == 1 and T[a].kind == 'id':
        name = T[a].text
        inits = [(ln, r) for ln, r in m.facts['local_inits'].get(name, []) if ln <= line]
        if inits:
            ln, (p, q) = inits[-1]
            return dur_of(x, m, p, q, ln, depth + 1)
        if any(p[1] == name for p in m.params):
            vals = caller_durations(x, m, [p[1] for p in m.params].index(name), depth)
            return vals[0] if len(vals) == 1 else (None, '{{' + name + '}}', '', False)
        fl = field_of(x, m.cls, name)
        srcs = []
        if fl and fl.init:
            pm = next((p for p in x.init_pms[fl.cls.key] if p.name == f"<field {name}>"), None)
            if pm:
                srcs.append((pm, fl.init[0], fl.init[1], fl.line))
        if fl:
            srcs += [(mm, p, q, ln) for mm, p, q, ln in field_assignments(x, fl.cls, name)]
        if len(srcs) == 1:
            mm, p, q, ln = srcs[0]
            return dur_of(x, mm, p, q, ln, depth + 1)
        return None
    g = getter_value(x, m, a, b, line)
    if g and g[1] is not None:
        return g[1], '', g[2], False
    tc = chain_maps(m)[0].get(b - 1)
    if not tc or tc['i'] < a:
        return None
    nm, A = tc['name'], tc['arg_toks']
    if tc['recv'] in ('Duration', 'java.time.Duration') and (nm in DUR_FACTORIES or nm == 'of') and A:
        if nm == 'of':
            unit = re.sub(r'\s+', '', m.cls.jfile.text(*A[1])).split('.')[-1] if len(A) == 2 else ''
            if unit not in DUR_UNITS:
                return None
            f_, label = DUR_UNITS[unit], unit.lower()
        else:
            f_, label = DUR_FACTORIES[nm], DUR_LABELS[nm]
        n, sym, prov = dur_number(x, m, *A[0], line)
        plain = n is not None and not prov and A[0][1] - A[0][0] == 1 and T[A[0][0]].kind == 'num'
        return (n * f_ if n is not None else None), (f"{sym} {label}" if sym else ''), prov, plain
    if not tc['recv_toks'] or nm not in ('multipliedBy', 'dividedBy', 'plus', 'minus') + tuple(DUR_PLUS) + tuple(DUR_MINUS):
        return None
    base = dur_of(x, m, *tc['recv_toks'], line, depth + 1)
    if not base or not A:
        return None
    bn, bsym, bprov, _ = base
    if nm in ('multipliedBy', 'dividedBy'):
        k, ksym, kprov = dur_number(x, m, *A[0], line)
        sign = '×' if nm == 'multipliedBy' else '÷'
        sym = f"{bsym} {sign} {ksym}" if ksym else ''
        if bn is None or k is None or (nm == 'dividedBy' and k == 0):
            return None, sym, '', False
        return (bn * k if nm == 'multipliedBy' else bn / k), sym, f"{bprov or bsym} {sign} {kprov or ksym}", False
    if nm in ('plus', 'minus'):
        other = dur_of(x, m, *A[0], line, depth + 1)
        if not other:
            return None
        on, osym, oprov, _ = other
        sign = '+' if nm == 'plus' else '-'
        sym = f"{bsym} {sign} {osym}"
        if bn is None or on is None:
            return None, sym, '', False
        return (bn + on if nm == 'plus' else bn - on), sym, f"{bprov or bsym} {sign} {oprov or osym}", False
    sign = '+' if nm in DUR_PLUS else '-'
    f_ = DUR_PLUS.get(nm) or DUR_MINUS[nm]
    n, sym, prov = dur_number(x, m, *A[0], line)
    unit = nm[4:].lower() if sign == '+' else nm[5:].lower()
    if bn is None or n is None:
        return None, f"{bsym} {sign} {sym} {unit}", '', False
    return (bn + n * f_ if sign == '+' else bn - n * f_), f"{bsym} {sign} {sym} {unit}", f"{bprov or bsym} {sign} {prov or sym} {unit}", False


def caller_durations(x, m, idx, depth):
    """[dur_of result] for the argument at position idx that the callers of a method (a constructor too) hand it, one per distinct value"""
    out, seen = [], set()
    for o in x.methods:
        if not o.body or not any(t is m for t, _, _ in o.edges):
            continue
        for site in o.facts['calls'] + o.facts['news']:
            hit = m in resolve_call(x, o, site) if 'name' in site else (type_name(site['type']) == m.cls.name and m.kind == 'constructor' and len(site['args']) == len(m.params))
            if hit and idx < len(site['arg_toks']):
                r = dur_of(x, o, *site['arg_toks'][idx], site['line'], depth + 1)
                if r and r[0] is not None and (r[0], r[2]) not in seen:
                    seen.add((r[0], r[2]))
                    out.append(r)
    return out


def dur_note(x, m, c, args):
    """what the duration arguments of a wait call or a construction come to: ` = 30 s (ui.timeout.seconds = 15 × 2)`, the
    run-time parts as `{{name}}`; '' when each is a literal already or none is a duration"""
    parts, plain = [], True
    for p, q in args:
        r = dur_of(x, m, p, q, c['line'])
        if not r or not (r[0] is not None or r[1]):
            continue
        n, sym, prov, is_plain = r
        plain = plain and is_plain
        parts.append((dur_fmt(n) if n is not None else sym) + (f" ({prov})" if n is not None and prov and not is_plain else ''))
    return f" = {', '.join(parts)}" if parts and not plain else ''


def sleep_note(x, m, c):
    """a pause's length: `Thread.sleep(ms)`, `TimeUnit.X.sleep(n)`, `sleepUninterruptibly(n, unit)`"""
    A = c['arg_toks']
    if not A:
        return ''
    if c['recv'].startswith('TimeUnit.'):
        unit = c['recv'].split('.')[-1]
    elif c['name'] == 'sleepUninterruptibly' and len(A) == 2:
        unit = re.sub(r'\s+', '', m.cls.jfile.text(*A[1])).split('.')[-1]
    else:
        unit = 'MILLISECONDS'
    f_ = DUR_UNITS.get(unit)
    if not f_:
        return ''
    label = {'MILLISECONDS': 'ms', 'SECONDS': 's', 'MINUTES': 'min'}.get(unit, unit.lower())
    n, sym, prov = dur_number(x, m, *A[0], c['line'])
    if n is not None and not prov and A[0][1] - A[0][0] == 1 and m.cls.jfile.toks[A[0][0]].kind == 'num':
        return ''
    if n is not None:
        return f" = {dur_fmt(n * f_)}" + (f" ({prov})" if prov else '')
    return f" = {sym} {label}" if sym else ''


def waits(x):
    out = []
    for m in x.methods:
        for c in m.facts['calls']:
            if c['name'] in WAIT_CALLS + ('ignoring', 'ignoreAll', 'withMessage'):
                out.append(f"{m.label} ({m.id}) {m.cls.file}:{c['line']} {c['name']}({x.safe(', '.join(c['args']))})"
                           + (dur_note(x, m, c, c['arg_toks']) if c['name'] in WAIT_CALLS else ''))
        for n in m.facts['news']:
            if type_name(n['type']) in ('WebDriverWait', 'FluentWait'):
                out.append(f"{m.label} ({m.id}) {m.cls.file}:{n['line']} new {n['type']}({x.safe(', '.join(n['args']))})" + dur_note(x, m, n, n['arg_toks'][1:]))
        for c in m.facts['calls']:
            if c['name'] == 'sleep' and c['recv'] in ('Thread', 'TimeUnit.SECONDS', 'TimeUnit.MILLISECONDS', 'Uninterruptibles') or c['name'] == 'sleepUninterruptibly':
                out.append(f"{m.label} ({m.id}) {m.cls.file}:{c['line']} fixed pause {c['recv']}.sleep({x.safe(', '.join(c['args']))})" + sleep_note(x, m, c))
    return out or ['none']


FILE_APPENDERS = {'File', 'RollingFile', 'RandomAccessFile', 'RollingRandomAccessFile', 'MemoryMappedFile'}


def inline_element(x, e):
    """an element as one rendering: its name, every attribute, its text, and its children in brackets"""
    attrs = ''.join(f" {local(k)}={quoted(x.mask(v), 'json')}" for k, v in e.attrib.items())
    txt = (e.text or '').strip()
    kids = [inline_element(x, c) for c in e if isinstance(c.tag, str)]
    return local(e.tag) + attrs + (f" text={quoted(x.mask(txt), 'json')}" if txt else '') + (f" [{'; '.join(kids)}]" if kids else '')


def append_note(e, framework):
    """what a file appender does with an existing file: the `append` attribute of log4j 2, the `append` child of logback
    (both default true) - none for an appender that writes no file"""
    if framework == 'log4j2' and local(e.tag) in FILE_APPENDERS or framework == 'logback' and e.get('class', '').endswith('FileAppender'):
        flag = e.get('append') if framework == 'log4j2' else next(((c.text or '').strip() for c in e if local(c.tag) == 'append'), None)
        return ' — overwrites the file at each run' if (flag or '').lower() == 'false' else ' — appends to the file'
    return ''


def logging_lines(x):
    """the logging configuration files: per appender its kind, target, append or overwrite and layout, then the loggers
    with their levels and appender references - every element and attribute as the file holds it"""
    out = []
    for rel, framework, root in x.logging:
        out.append(f"logging {rel} ({framework})")
        out.append(f"  {inline_element(x, type(root)(root.tag, root.attrib))}")
        for c in root:
            if not isinstance(c.tag, str):
                continue
            tag = local(c.tag)
            if framework == 'log4j2' and tag in ('Appenders', 'Loggers'):
                out.append(f"  {tag}" + ''.join(f" {k}={quoted(x.mask(v), 'json')}" for k, v in c.attrib.items()))
                for k in c:
                    if isinstance(k.tag, str):
                        out.append(f"    {inline_element(x, k)}" + (append_note(k, framework) if tag == 'Appenders' else ''))
            else:
                out.append(f"  {inline_element(x, c)}" + (append_note(c, framework) if tag == 'appender' else ''))
    for f, kv in x.props:  # a properties form: each key under the prefix before its last dot
        if LOGGING_FILE.match(os.path.basename(f)):
            groups = collections.OrderedDict()
            for _, k, v in kv:
                prefix, _, name = k.rpartition('.')
                groups.setdefault(prefix, []).append(f"{name if prefix else k}={quoted(x.mask(v)) if not SENSITIVE.search(k) else '***'}")
            out.append(f"logging {f} (properties)")
            out += [f"  {prefix or '(no prefix)'} {' '.join(items)}" for prefix, items in groups.items()]
    return out


def evidence(x):
    out = logging_lines(x)
    for m in x.methods:
        for c in m.facts['calls']:
            if c['name'] in ('getScreenshotAs', 'attach', 'addAttachment', 'saveScreenshot', 'takeScreenshot', 'copy', 'write', 'log') and \
                    (c['name'] not in ('copy', 'write', 'log') or re.search(r'screenshot|Files|Reporter', c['recv'] + ' '.join(c['args']), re.I)):
                out.append(f"{m.label} ({m.id}) {m.cls.file}:{c['line']} {x.safe(c['recv'])}.{c['name']}({x.safe(', '.join(c['args']))})")
    for c in x.classes:
        if c.role == 'listener':
            out.append(f"listener {c.qname} ({c.id}) implements {', '.join(c.extends + c.implements)}: {', '.join(m.name for m in c.methods if m.kind == 'method')}")
    return out or ['none']


def source_id(s):
    return stable_id(f"datasource::{s['kind']}::{s['name']}::{s.get('file', '')}")


def is_unreached(m, seen):
    """a method with logic no root reaches - never a runner's entry (test, hook, listener, data provider), a class
    initialiser (it runs when the class loads) or an empty constructor"""
    return m.key not in seen and bool(m.body) and m.role not in ('test', 'hook', 'listener', 'data-provider', 'entry point', 'scheduled job') and m.kind != 'initializer' and not (m.kind == 'constructor' and m.body[1] - m.body[0] <= 1)


ITERATING = LIST_LAMBDAS + ('forEachOrdered', 'forEachRemaining')


def iterations(x, m):
    """the places a method runs a body once per element: a lambda handed to `forEach`, `map`, `filter`, … on a collection, a map or
    a stream (`kind` lambda: its parameters, what it iterates, the token range of its body) and a for-each loop (`kind` for)"""
    f = m.facts
    if 'iterations' in f:
        return f['iterations']
    out, T, jf = [], m.cls.jfile.toks, m.cls.jfile
    if m.body:
        by_end = chain_maps(m)[0]
        for c in f['calls']:
            if c['name'] not in ITERATING or not c['recv_toks'] or type_name(expr_type(x, m, *c['recv_toks'], c['line'])) == 'Optional':
                continue
            for p, q in c['arg_toks']:
                lam = next((k for k in range(p, q) if T[k].text == '->'), None)
                if lam is not None:
                    head = [T[k].text for k in range(*strip_parens(T, p, lam)) if T[k].kind == 'id']
                    body = (lam + 1, q)
                elif q - p >= 3 and any(T[k].text == '::' for k in range(p, q)):
                    head, body = [], (p, q)
                else:
                    continue
                prev = by_end.get(c['i'] - 2)
                first = c
                while prev and prev['name'] in ITERATING and prev['recv_toks']:
                    first, prev = prev, by_end.get(prev['i'] - 2)
                if prev and prev['name'] in ('stream', 'parallelStream') and prev['recv_toks']:
                    base = x.code_text(jf, *prev['recv_toks'])
                else:
                    base = x.code_text(jf, *first['recv_toks'])
                out.append({'kind': 'lambda', 'name': c['name'], 'line': c['line'], 'params': head, 'base': base, 'body': body})
        a, b = m.body
        for i in range(a + 1, b):
            if T[i].text == 'for' and T[i + 1].text == '(':
                k = match(T, i + 1, '(', ')')
                colon = next((q for q in range(i + 2, k) if T[q].text == ':' and T[q - 1].kind == 'id'), None)
                if colon:
                    end = stmt_end(T, k + 1, b)
                    out.append({'kind': 'for', 'name': 'for', 'line': T[i].line, 'params': [T[colon - 1].text], 'base': x.code_text(jf, colon + 1, k), 'body': (k + 1, end)})
    f['iterations'] = out
    return out


def iteration_text(it):
    """what an iteration is called on a card and in a locator's marking: `forEach over row (label, value)`"""
    return f"{it['name']} over {it['base']} ({', '.join(it['params'])})" if it['params'] else f"{it['name']} over {it['base']}"


def per_element(x, m, idx):
    """`per entry of row` / `per element of rows`: what the innermost iteration around token idx of a method runs once per, or None"""
    inner = [it for it in iterations(x, m) if it['body'][0] <= idx < it['body'][1]]
    if not inner:
        return None
    it = max(inner, key=lambda i: i['body'][0])
    return f"per {'entry' if it['kind'] == 'lambda' and len(it['params']) == 2 else 'element'} of {it['base']}"


def try_block(T, k, a):
    """(first token, end token) of the block a `catch` at token k guards, found scanning back over the catch blocks of the same `try`"""
    j = k - 1
    while j > a and T[j].text == '}':
        o = back_match(T, j, a)
        before = o - 1
        if T[before].text == 'try':
            return o, j + 1
        if T[before].text == ')':  # try (resource) { … } or catch (E e) { … }
            po = back_match(T, before, a)
            if T[po - 1].text == 'try':
                return o, j + 1
            if T[po - 1].text == 'catch' and T[po - 2].text == '}':
                j = po - 2
                continue
        return None
    return None


PREDICATE_CALLS = ('filter', 'anyMatch', 'allMatch', 'noneMatch', 'removeIf', 'takeWhile', 'dropWhile')
COMPARATOR_CALLS = ('sorted', 'min', 'max', 'sort')


def worked_locals(x, m, p, q, line):
    """` [attempts = 1 + config.retryCount() = 2 (retry.count in file: 1)]` for each local a loop's condition (tokens p..q) names whose
    initialiser reads a project getter that reads a properties key: the value the loop bound comes to"""
    T = m.cls.jfile.toks
    out = []
    for k in range(p, q):
        if T[k].kind != 'id' or T[k - 1].text == '.' or T[k + 1].text == '(':
            continue
        inits = [(ln, r) for ln, r in m.facts['local_inits'].get(T[k].text, []) if ln <= line]
        if not inits or any(T[j].text == T[k].text for j in range(*inits[-1][1])):
            continue
        ln, (ip, iq) = inits[-1]
        reads = [g for c in m.facts['calls'] if ip <= c['i'] < iq and not c['arg_toks'] and (g := getter_value(x, m, c['recv_toks'][0] if c['recv_toks'] else c['i'], c['end'] + 1, ln))]
        n = dur_number(x, m, ip, iq, ln)[0] if reads else None
        if n is not None:
            text = f"{T[k].text} = {x.code_text(m.cls.jfile, ip, iq)} = {n:g} ({'; '.join(g[2] + f' = {g[0]:g}' for g in reads)})"
            if text not in out:
                out.append(text)
    return f" [{'; '.join(out)}]" if out else ''


def conditions_of(x, m):
    """[(line, kind, text)] of each condition a method decides on, in source order: `if`, `else if`, `while`, `do-while`, a `for`
    loop's condition, a ternary's condition, a `switch` selector - each as its source text - and each `catch` with the calls its
    guarded block makes"""
    f = m.facts
    if 'conditions' in f:
        return f['conditions']
    out, T, jf = [], m.cls.jfile.toks, m.cls.jfile
    if m.body:
        a, b = m.body
        for i in range(a + 1, b):
            t = T[i]
            if t.text in ('if', 'while', 'switch', 'for') and T[i + 1].text == '(' and T[i - 1].text != '.' and t.kind == 'id':
                k = match(T, i + 1, '(', ')')
                if t.text == 'if':
                    out.append((t.line, 'else if' if T[i - 1].text == 'else' else 'if', x.code_text(jf, i + 2, k)))
                elif t.text == 'while':
                    do = T[i - 1].text == '}' and T[back_match(T, i - 1, a) - 1].text == 'do'
                    out.append((t.line, 'do-while' if do else 'while', x.code_text(jf, i + 2, k) + worked_locals(x, m, i + 2, k, t.line)))
                elif t.text == 'switch':
                    out.append((t.line, 'switch', x.code_text(jf, i + 2, k)))
                else:
                    parts = top_split(T, i + 2, k, ';')
                    if len(parts) == 3 and parts[1][1] > parts[1][0]:
                        out.append((t.line, 'for', x.code_text(jf, *parts[1]) + worked_locals(x, m, *parts[1], t.line)))
            elif t.text == 'catch' and T[i + 1].text == '(' and t.kind == 'id':
                k = match(T, i + 1, '(', ')')
                blk = try_block(T, i, a)
                calls = uniq([f"{c['recv']}.{c['name']}" if c['recv'] else c['name'] for c in f['calls'] if blk and blk[0] <= c['i'] < blk[1]])
                out.append((t.line, 'catch', f"({x.code_text(jf, i + 2, k)})" + (f" guards {x.safe(', '.join(calls))}" if calls else ' guards no call')))
            elif t.text == '?' and t.kind == 'op' and T[i + 1].text not in ('extends', 'super', '>', '.') and T[i - 1].text not in ('<', ',') or \
                    t.text == '?' and t.kind == 'op' and T[i - 1].text == ',' and T[i + 1].text not in ('extends', 'super', '>'):
                j, depth = i - 1, 0
                while j > a:
                    tx = T[j].text
                    if T[j].kind == 'op':
                        if tx in ')]}':
                            depth += 1
                        elif tx in '([{':
                            if depth == 0:
                                break
                            depth -= 1
                        elif depth == 0 and tx in ('=', ',', ';', '->', '?', ':', '+=', '-='):
                            break
                    elif depth == 0 and tx in ('return', 'case', 'yield'):
                        break
                    j -= 1
                out.append((t.line, 'ternary', x.code_text(jf, j + 1, i)))
        for c in f['calls']:  # a lambda that decides: the predicate of a stream or a collection call, a comparator
            if c['name'] in PREDICATE_CALLS or c['name'] in COMPARATOR_CALLS:
                for p, q in c['arg_toks']:
                    if any(T[k].text == '->' for k in range(p, q)) and (c['name'] in PREDICATE_CALLS or T[p].text == '('):
                        out.append((c['line'], 'comparator' if c['name'] in COMPARATOR_CALLS else c['name'], x.code_text(jf, p, q)))
    f['conditions'] = sorted(out, key=lambda c: c[0])
    return f['conditions']


def class_card(x, c):
    L = [f"## {c.kind} {c.qname} ({c.id}) {c.file}:{c.line}-{c.end_line} role={c.role}" + (' json-mapped' if c.json else '')]
    if c.extends or c.implements:
        L.append(f"  extends {c.extends} implements {c.implements}")
    if c.json:
        L.append('  json-mapped: ' + '; '.join(f"{how} by {m.label} ({m.id}) line {ln}" if m else 'Jackson annotations' for m, ln, how in c.json))
    if c.javadoc:
        L.append(f"  doc: {x.safe(c.javadoc)}")
    for a in c.annotations:
        L.append(f"  annotation {ann_text(x, a)}")
    for fl in c.fields:
        init = x.safe(one_line(c.jfile.text(*fl.init))) if fl.init else ''
        L.append(f"  field {' '.join(fl.mods)} {fl.type} {fl.name}".replace('  ', ' ') + (f" = {init}" if init else '') + f"  (line {fl.line})"
                 + (f" — {x.safe(fl.javadoc)}" if fl.javadoc else ''))
        for a in fl.annotations:
            L.append(f"    {ann_text(x, a)}")
        occ = x.field_occ.get((c.key, fl.name))
        if occ:
            L.append(f"    locator ({occ['id']}): {occ_text(x, occ)}")
            for act in occ['actions']:
                L.append(f"      {action_text(x, act)}")
    for name, args, line in c.enum_constants:
        L.append(f"  constant {name}({x.safe(one_line(c.jfile.text(*args))) if args else ''})  (line {line})")
    return '\n'.join(L)


def card(x, m, seen):
    f = m.facts
    shown = display_name(x, m) if m.role == 'test' else None
    L = [f"### {m.label} ({m.id}) {m.cls.file}:{m.line}-{m.end_line} {m.role}" + (f" displayName {quoted(shown, 'json')}" if shown else '')
         + (' UNREACHED' if seen is not None and is_unreached(m, seen) else '')]
    if m.javadoc:
        L.append(f"  doc: {x.safe(m.javadoc)}")
    for a in m.annotations:
        L.append(f"  annotation {ann_text(x, a)}")
    L.append(f"  signature: {' '.join(m.mods)} {m.ret} {m.name}({params_text(x, m)})".replace('  ', ' '))
    if m.entry:
        L.append('  entry point:')
        L += [f"    {t}" for t in entry_lines(x, m)]
    else:
        writes, reads = method_file_lines(x, m)
        for head, lines in (('exits', method_exit_lines(x, m)), ('writes', writes), ('reads', reads)):
            if lines:
                L.append(f"  {head}:")
                L += [f"    {t}" for t in lines]
    if m.role == 'test':
        L.append(f"  test: {'; '.join(test_details(x, m))}")
        for s in data_sources_of(x, m):
            L.append(f"  data: {s['kind']} {s['name']} ({source_id(s)}) columns={quoted(x.mask(s['columns']))} rows ×{len(s['rows'])}"
                     + (f" file={s['file']}" if s.get('file') else ''))
            for r in s['rows']:
                L.append(f"    row {quoted(x.mask_row(r))}")
        for _, _, text in uniq(file_links(x)[3].get(m.key, [])):
            L.append(f"  data: {x.safe(text)}")
    callers = [(o, how, ln) for o in x.methods for (t, how, ln) in o.edges if t is m]
    if callers:
        L.append(f"  callers: {'; '.join(f'{o.label} ({o.id}) {how}@{ln}' for o, how, ln in callers)}")
    if m.edges:
        L.append('  calls (project):')
        for t, how, ln in m.edges:
            L.append(f"    {ln} {how} {t.label} ({t.id})")
    mc = member_calls(x, m)
    if mc:
        L.append(f"  selenium and runner members: {', '.join(f'{n}@{ln}' for n, ln in mc)}")
    occs = x.occs_by_method.get(m.key, [])
    if occs:
        L.append('  locators:')
        for occ in occs:
            if occ['partOf'] or occ['anchorOf']:
                continue
            pv = '; '.join(f"{k} in {' | '.join(x.vtext(v) for v in vs)}" + (f" {occ['perElement'][k]}" if k in occ['perElement'] else '') for k, vs in occ['parameterValues'].items() if vs)
            L.append(f"    {occ['line']} ({occ['id']}) {occ_text(x, occ)}" + (f" parameters=[{pv}]" if pv else ''))
    acts = [(o, a) for o in x.occs for a in o['actions'] if a['methodId'] == m.id and not a.get('via')]
    acts += [(o, a) for o in x.occs for a in o['actions'] if a.get('via') and a.get('callMethod') == m.label and a['via'][0] in [t.label for t, _, _ in m.edges]]
    if acts:
        L.append('  actions:')
        for o, a in sorted(acts, key=lambda p: p[1].get('callLine') or p[1]['line']):
            L.append(f"    {a.get('callLine') or a['line']} {occ_label(x, o)} {occ_text(x, o)} -> {action_text(x, a)}")
    pa = x.param_actions.get(m.key, {})
    for i, lst in sorted(pa.items()):
        if i < len(m.params):
            L.append(f"  parameter {m.params[i][1]} receives: {'; '.join(action_text(x, a) for a in lst)}")
    for name, text in http_receives(x, m):
        L.append(f"  parameter {name} receives {text}")
    nav = [c for c in f['calls'] if c['name'] in ('get', 'to', 'back', 'forward', 'refresh') and re.search(r'driver|navigate\(\)', c['recv'], re.I)]
    carried = nav_carried(x, m)
    if nav or carried:
        items = []
        for c in nav:
            got = nav_values(x, m, c) if is_navigation(x, m, c) else []
            by_url = collections.OrderedDict()
            for g in got:
                by_url.setdefault(x.vtext(g['url']), []).append(f"{g['caller'].label}:{g['line']}")
            items.append(f"{c['line']} {x.safe(c['recv'])}.{c['name']}({', '.join(x.vtext(v) if v else x.safe(a) for a, v in zip(c['args'], c['arg_values']))})"
                         + (f" receives {' | '.join(u + ' from ' + ', '.join(cs) for u, cs in by_url.items())}" if got else ''))
        items += [f"{ln} via {t.label}: {x.vtext(v)}" for ln, t, v in carried]
        L.append('  navigation: ' + '; '.join(items))
    sw = [c for c in f['calls'] if 'switchTo' in c['recv'] or c['name'] in ('switchTo', 'alertIsPresent', 'numberOfWindowsToBe', 'frameToBeAvailableAndSwitchToIt', 'newWindow',
                                                                           'getWindowHandles', 'getWindowHandle') or is_alert_answer(x, m, c)]
    if sw:
        L.append('  frames, windows, dialogs: ' + '; '.join(f"{c['line']} {x.safe(c['recv'])}.{c['name']}({x.safe(', '.join(c['args']))})" for c in sw if c['name'] != 'switchTo'))
    for head, lines in (('http', http_lines(x, m)), ('sql', sql_lines(x, m))):
        if lines:
            L.append(f"  {head}:")
            L += [f"    {ln}" for ln in lines]
    checks = http_checks(x, m)
    if f['asserts'] or checks:
        L.append('  checkpoints:')
        for c in f['asserts']:
            T = m.cls.jfile.toks
            start = c['recv_toks'][0] if c['recv_toks'] else c['i']
            end = c['end']
            while T[end + 1].text == '.' and T[end + 2].kind == 'id' and T[end + 3].text == '(':  # an AssertJ chain: assertThat(x).isEqualTo(y)
                end = match(T, end + 3, '(', ')')
            L.append(f"    {c['line']} {x.safe(one_line(m.cls.jfile.text(start, end + 1)))}")
        L += [f"    {ln}" for ln in checks]
    if f['sleeps']:
        L.append('  fixed pauses: ' + '; '.join(f"{ln} {r}.sleep({x.safe(', '.join(a))})" for ln, r, a in f['sleeps']))
    if f['logs']:
        L.append('  logs: ' + '; '.join(f"{ln} {r}.{lv}({x.safe(', '.join(a))})" for ln, r, lv, a in f['logs']))
    if f['throws']:
        L.append('  throws: ' + '; '.join(f"{ln} {x.safe(t)}" for ln, t, _ in f['throws']))
    if f['catches']:
        L.append('  catches: ' + '; '.join(f"{ln} ({x.safe(t)})" for ln, t in f['catches']))
    if f['returns']:
        L.append('  returns: ' + '; '.join(f"{ln} {x.safe(t)}" for ln, t, _ in f['returns']))
    conds = conditions_of(x, m)
    if conds:
        L.append('  conditions:')
        L += [f"    {ln} {kind} {text}" for ln, kind, text in conds]
    ctrl = collections.Counter(f['control'])
    ctrl.update(iteration_text(it) for it in iterations(x, m) if it['kind'] == 'lambda')
    if ctrl:
        L.append('  control: ' + ', '.join(f"{k} ×{v}" for k, v in sorted(ctrl.items())))
    if f['literals']:
        L.append('  literals:')
        for ln, k, v in f['literals']:
            L.append(f"    {ln} {k} {quoted(x.mask(v), 'json') if k in ('str', 'tb', 'chr') else v}")
    return '\n'.join(L)


def side_card(x, t):
    p = t.project
    L = [f"### recorded test {t.name} ({t.id}) {p.rel} uuid={t.uuid} line {t.line} commands ×{len(t.commands)}"]
    suites = [f"{s.get('name')} ({s['sid']})" for s in p.suites_of(t)]
    L.append(f"  suites: {', '.join(suites) or '-'}")
    callers = [(o, n) for o in p.tests for c, _, n in o.calls if c is t]
    if callers:
        L.append(f"  run by: {'; '.join(f'{o.name} ({o.id}) step {n}' for o, n in callers)}")
    if t.calls:
        L.append(f"  runs: {'; '.join(f'step {n} {c.name} ({c.id})' for c, _, n in t.calls)}")
    groups = collections.defaultdict(list)
    for c in t.commands:
        role = 'disabled' if c.disabled else 'checkpoint' if c.name.startswith(('assert', 'verify')) else 'wait' if c.name.startswith('waitFor') or c.name == 'pause' \
            else 'control' if c.name in OPENERS + CLOSERS + MIDDLES + ('break',) else 'data' if c.name.startswith('store') or c.name in ('executeScript', 'executeAsyncScript', 'echo') \
            else 'dialog' if is_dialog(c.name) else 'window' if c.name in ('selectWindow', 'selectFrame', 'close', 'setWindowSize', 'open') \
            else 'action'
        groups[role].append(c)
    for role in ('action', 'window', 'dialog', 'data', 'wait', 'checkpoint', 'control', 'disabled'):
        for c in groups.get(role, []):
            L.append(f"  {role} {c.n}: {side_line(x, c)}")
    return '\n'.join(L)


def is_dialog(name):
    """a recorded command that answers or reads a browser dialog"""
    return any(w in name for w in ('Alert', 'Confirmation', 'Prompt'))


def side_line(x, c):
    """one recorded command as the renderings print it: its name, target and value as written (masked), its comment,
    its flags, its frame and window, its recorded alternatives"""
    s = f"{c.command} target={quoted(x.mask(c.target), 'json')}"
    if c.value != '' or c.roles[1] == 'number':  # an empty wait budget or loop limit is a value of its own: no limit, the default limit
        s += f" value={quoted(x.mask(c.value), 'json') if isinstance(c.value, str) else json.dumps(c.value)}"
    if c.comment:
        s += f" # {x.safe(c.comment)}"
    for k, v in c.raw.items():
        if k not in ('id', 'command', 'target', 'value', 'comment', c.alt_key):
            s += f" {k}={json.dumps(x.mask(v), ensure_ascii=False)}"
    if c.frame:
        s += f" [frame {' > '.join(x.safe(f) for f in c.frame)}]"
    if c.window != 'main':
        s += f" [window {x.safe(c.window)}]"
    if c.targets:
        s += (' alternatives=' if c.alt_key == 'targets' else f" alternatives ({c.alt_key})=") + '; '.join(f"{quoted(x.mask(tv[0]), 'json')} ({tv[1] if len(tv) > 1 else '?'})" for tv in c.targets if isinstance(tv, list) and tv)
    return s


def cards(x, scope=None):
    sc = scope_of(x, scope)
    seen = {k.key for k in reachable(x, x.roots)}
    L = [f"# Selenium cards — {x.root}" + (f" (scope {scope})" if scope else ''), '']
    for c in x.classes:
        ms = [m for m in c.methods if in_scope(sc, m)]
        if sc is not None and not ms:
            continue
        L.append(class_card(x, c))
        for m in ms:
            L.append(card(x, m, seen))
        L.append('')
    for p in x.sides:
        ts = [t for t in p.tests if in_scope(sc, t)]
        if ts:
            L.append(f"## recording {p.rel} project {quoted(p.name)} url={quoted(p.url)}")
            for t in ts:
                L.append(side_card(x, t))
            L.append('')
    return '\n'.join(L) + '\n'


def lookup(x, what):
    hits = []
    for c in x.classes:
        if what in (str(c.id), c.name, c.qname, c.file, c.key):
            hits.append(('class', c))
        for m in c.methods:
            if what in (str(m.id), m.label, f"{c.name}.{m.name}", m.key):
                hits.append(('method', m))
    for p in x.sides:
        for t in p.tests:
            if what in (str(t.id), t.name, t.uuid, t.key):
                hits.append(('recorded', t))
    return hits


def dump(x, what):
    hits = lookup(x, what)
    if not hits:
        return None, f"nothing named {what!r} (a class, Class.method, a recorded test's name or UUID, or an id from profile/cards)"
    out = []
    if len(hits) > 1 and not what.isdigit():
        out.append(f"# {len(hits)} objects are named {what!r}; each is printed under its id - cite the one meant by its id")
    for kind, o in hits:
        if kind == 'recorded':
            p = o.project
            out.append(f"# recorded test {o.name} ({o.id}) {p.rel} uuid={o.uuid} line {o.line} — project {quoted(p.name)} url={quoted(p.url)}")
            for c in o.commands:
                out.append(f"{c.n:4d} {'  ' * c.depth}{side_line(x, c)}" + (f"  (line {c.line})" if c.line else ''))
            continue
        jf = o.jfile if kind == 'class' else o.cls.jfile
        first, last = min(o.line, getattr(o, 'decl_line', o.line)), o.end_line  # a multi-line annotation is part of the object
        while first > 1 and (jf.lines[first - 2].strip().startswith(('@', '*', '/**', '*/')) or (jf.lines[first - 2].strip().endswith(')') and jf.lines[first - 2].strip().startswith('"'))):
            first -= 1
        label = o.label if kind == 'method' else o.qname
        head = f"# {kind} {label} ({o.id}) {jf.rel}:{first}-{last}"
        if kind == 'method' and o.role == 'test':
            head += f" test [{'; '.join(test_details(x, o))}]"
        out.append(head)
        for i in range(first, last + 1):
            ln = jf.lines[i - 1]
            if ln.strip():
                out.append(f"{i:5d} {x.source_line(jf, i)}")
    return '\n'.join(out), None


def compact(v):
    """a JSON value with its empty members left out - '', [], {} and null - keys kept otherwise, in file order"""
    if isinstance(v, dict):
        return {k: compact(w) for k, w in v.items() if w not in ('', [], {}, None)}
    if isinstance(v, list):
        return [compact(w) for w in v]
    return v


def raw(x, what, commands=None, find=None, suite=None, project=None):
    """a recording's JSON as the file holds it, read afresh: a test (or some of its commands, or the commands holding
    a text), a suite, or a project's own keys; empty members left out, every other key kept, values masked"""
    if not x.sides:
        return None, 'raw reads Selenium IDE recordings; this source has none (a Java source is read in its own lines - dump names them)'
    out = []
    for p in x.sides:
        with open(os.path.join(x.root, p.rel), encoding='utf-8-sig') as fh:
            doc = json.load(fh)
        if project and project in (p.rel, os.path.basename(p.rel)):
            out.append(f"# project {p.rel}")
            out.append(json.dumps(x.mask(compact({k: v for k, v in doc.items() if k not in ('tests', 'suites')})), indent=2, ensure_ascii=False))
        if suite:
            for s in doc.get('suites') or []:
                if suite in (s.get('name'), s.get('id'), str(stable_id(f"{p.rel}::suite::{s.get('id') or s.get('name')}"))):
                    out.append(f"# suite in {p.rel}")
                    out.append(json.dumps(x.mask(compact(s)), indent=2, ensure_ascii=False))
        if what:
            for t in doc.get('tests') or []:
                tid = stable_id(f"{p.rel}::{t.get('id') or t.get('name')}")
                if what not in (t.get('name'), t.get('id'), str(tid)):
                    continue
                cmds = t.get('commands') or []
                sel = [(n, c) for n, c in enumerate(cmds, 1) if (not commands or n in commands)
                       and (not find or find in json.dumps(c, ensure_ascii=False))]
                if not commands and not find:
                    out.append(f"# test {t.get('name')} ({tid}) in {p.rel}")
                    out.append(json.dumps(x.mask(compact({k: v for k, v in t.items() if k != 'commands'})), indent=2, ensure_ascii=False))
                for n, c in sel:
                    out.append(f"# test {t.get('name')} ({tid}) command {n}")
                    out.append(json.dumps(x.mask(compact(c)), indent=2, ensure_ascii=False))
    if not out:
        return None, f"nothing named {what or suite or project!r} in the recordings"
    return '\n'.join(out), None


def is_alert_answer(x, m, c):
    """`accept` or `dismiss` on a receiver that is a browser dialog - typed `Alert` or reached from `switchTo().alert()`; a
    REST Assured `accept(...)` or any other method of that name is not"""
    if c['name'] not in ('accept', 'dismiss'):
        return False
    if re.search(r'alert', c['recv'], re.I):
        return True
    return bool(c['recv_toks']) and type_name(expr_type(x, m, *c['recv_toks'], c['line'])) == 'Alert'


def is_navigation(x, m, c):
    """`driver.get(url)` on a receiver typed as a driver, or `navigate().to(url)`"""
    if c['name'] == 'to' and c['recv'].replace(' ', '').endswith('navigate()'):
        return True
    if c['name'] != 'get' or not c['recv_toks'] or len(c['args']) != 1:
        return False
    t = type_name(expr_type(x, m, *c['recv_toks'], c['line']))
    return t in DRIVER_CLASSES or t == 'WebDriver'


def java_target_entry(x, occ, by_id):
    v = x.mask_value(occ['value'])
    plain = value_plain(v)
    e = {'id': occ['id'], 'name': occ['field'] or (f"{occ['method']}:{occ['line']}" if occ['method'] else f"{occ['class']}:{occ['line']}"),
         'strategy': occ['strategy'], 'value': plain, 'valueKind': next((k for k in ('str', 'template', 'expr', 'list') if v and k in v), None),
         'parameters': (v or {}).get('parameters', []), 'parameterValues': {k: [value_text(x.mask_value(w)) for w in vs] for k, vs in occ['parameterValues'].items() if vs},
         'perElement': dict(occ['perElement']),
         'parsed': parsed_locator(occ['strategy'], plain if v and 'str' in v else (v or {}).get('template')),
         'source': occ['source'], 'file': occ['file'], 'line': occ['line'], 'class': occ['class'], 'method': occ['method'], 'field': occ['field'],
         'description': x.safe(occ['javadoc']) or None, 'cache': occ['cache'], 'list': occ['list'], 'shadow': occ['shadow'],
         'parents': occ['parents'], 'parts': [by_id[p]['id'] if isinstance(p, int) and p in by_id else x.safe(p) for p in occ['parts']],
         'relations': [{'how': r['how'], 'anchor': r['anchor'], 'args': [x.safe(a) for a in r['args']]} for r in occ['relations']],
         'locator': occ_text(x, occ, by_id), 'technology': 'browser',
         **locator_flags(occ['strategy'], parsed_locator(occ['strategy'], plain if v and 'str' in v else (v or {}).get('template'))),
         'actions': [{**{k: w for k, w in a.items() if k not in ('args',)}, 'args': [x.vtext(w) for w in a.get('args', [])],
                      **({'frame': [x.safe(f) for f in a['frame']]} if a.get('frame') else {})} for a in occ['actions']]}
    return {k: w for k, w in e.items() if w not in (None, [], {}, False)}


def targets(x, scope=None):
    sc = scope_of(x, scope)
    by_id = {o['id']: o for o in x.occs}
    methods_in = {m.id for m in x.methods if in_scope(sc, m)}
    controls = []
    for occ in x.occs:
        if occ['partOf'] or occ['anchorOf']:
            continue
        if sc is not None and occ['methodId'] not in methods_in and not any(a['methodId'] in methods_in for a in occ['actions']):
            continue
        controls.append(java_target_entry(x, occ, by_id))
    parts = [java_target_entry(x, o, by_id) for o in x.occs if o['partOf'] or o['anchorOf']]
    recorded = []
    keyed = {}
    for p in x.sides:
        for t in p.tests:
            if not in_scope(sc, t):
                continue
            for c in t.commands:
                tr, vr = c.roles
                for role, val, which in ((tr, c.target, 'target'), (vr, c.value, 'value')):
                    if role not in ('locator', 'attribute', 'xpath', 'frame') or not val or (role == 'frame' and str(val).startswith(('index=', 'relative='))):
                        continue
                    loc = val.rsplit('@', 1)[0] if role == 'attribute' else val
                    key = (p.rel, c.window, tuple(c.frame), loc)
                    e = keyed.get(key)
                    if not e:
                        strategy, v = side_locator(loc) if role != 'xpath' else ('xpath', loc)
                        e = {'id': stable_id('::'.join([p.rel, c.window, '>'.join(c.frame), loc])), 'recording': p.rel, 'project': p.name, 'url': p.url,
                             'target': x.mask(loc), 'strategy': strategy, 'value': x.mask(v), 'parsed': parsed_locator(strategy, v),
                             **locator_flags(strategy, parsed_locator(strategy, v)), **({'parameterised': True} if VARIABLE.search(loc or '') else {}),
                             'frame': [x.safe(f) for f in c.frame], 'window': x.safe(c.window), 'alternatives': [], 'commands': [], 'technology': 'browser'}
                        keyed[key] = e
                        recorded.append(e)
                    if which == 'target':
                        for tv in c.targets:
                            if isinstance(tv, list) and tv and [x.mask(tv[0]), tv[1] if len(tv) > 1 else None] not in e['alternatives']:
                                e['alternatives'].append([x.mask(tv[0]), tv[1] if len(tv) > 1 else None])
                    e['commands'].append({'test': t.name, 'testId': t.id, 'step': c.n, 'command': c.command, 'as': which,
                                          **({'target': x.mask(c.target)} if which == 'value' or role == 'attribute' else {}),
                                          **({'value': x.mask(c.value) if isinstance(c.value, str) else c.value} if c.value != '' and which == 'target' else {}),
                                          **({'comment': x.safe(c.comment)} if c.comment else {}),
                                          **{k: x.mask(v) for k, v in c.raw.items() if k not in ('id', 'command', 'target', 'value', 'comment') + ALT_KEYS}})
    nav = []
    for m in x.methods:
        if not in_scope(sc, m):
            continue
        for c in m.facts['calls']:
            if is_navigation(x, m, c):
                e = {'method': m.label, 'line': c['line'], 'call': c['name'], 'url': x.vtext(c['arg_values'][0]) if c['arg_values'] and c['arg_values'][0] else x.safe(c['args'][0] if c['args'] else '')}
                got = nav_values(x, m, c)
                if got:
                    e['urls'] = [{'url': x.vtext(g['url']), 'caller': g['caller'].label, 'line': g['line']} for g in got]
                nav.append(e)
        nav += [{'method': m.label, 'line': ln, 'call': f"via {t.label}", 'url': x.vtext(v)} for ln, t, v in nav_carried(x, m)]
    nav += [{'test': t.name, 'step': c.n, 'call': 'open', 'url': x.mask(c.target)} for p in x.sides for t in p.tests if in_scope(sc, t) for c in t.commands if c.name == 'open']
    dialogs = [{'method': m.label, 'line': c['line'], 'call': f"{c['recv']}.{c['name']}", 'args': [x.safe(a) for a in c['args']]}
               for m in x.methods if in_scope(sc, m) for c in m.facts['calls'] if is_alert_answer(x, m, c) or (c['name'] in ('sendKeys', 'getText') and re.search(r'alert', c['recv'], re.I))]
    dialogs += [{'test': t.name, 'step': c.n, 'command': c.command, 'target': x.mask(c.target)} for p in x.sides for t in p.tests if in_scope(sc, t)
                for c in t.commands if is_dialog(c.name)]
    windows = [{'method': m.label, 'line': c['line'], 'call': f"{x.safe(c['recv'])}.{c['name']}", 'args': [x.safe(a) for a in c['args']]}
               for m in x.methods if in_scope(sc, m) for c in m.facts['calls'] if (c['name'] in ('newWindow', 'getWindowHandles', 'close') and re.search(r'switchTo|driver', c['recv'])) or (c['name'] == 'window' and 'switchTo' in c['recv'])]
    windows += [{'test': t.name, 'step': c.n, 'command': c.command, 'target': x.mask(c.target), **({k: c.raw[k] for k in ('opensWindow', 'windowHandleName', 'windowTimeout') if k in c.raw})}
                for p in x.sides for t in p.tests if in_scope(sc, t) for c in t.commands if c.name in ('selectWindow', 'close', 'storeWindowHandle') or c.raw.get('opensWindow')]
    keys = [{'method': m.label, 'line': c['line'], 'call': f"{x.safe(c['recv'])}.{c['name']}", 'args': [x.safe(a) for a in c['args']]}
            for m in x.methods if in_scope(sc, m) for c in m.facts['calls'] if c['name'] in ('keyDown', 'keyUp', 'sendKeys') and c['recv'] and type_name(expr_type(x, m, *c['recv_toks'], c['line'])) == 'Actions']
    every = controls + recorded
    counts = {'controls': len(controls), 'recordedControls': len(recorded),
              'byStrategy': dict(sorted(collections.Counter(e['strategy'] for e in every).items())),
              'classOnly': sum(1 for e in every if e.get('classOnly')), 'positional': sum(1 for e in every if e.get('positional')),
              'parameterised': sum(1 for e in every if e.get('parameters') or e.get('parameterised'))}
    doc = {'source': x.root, 'technology': 'browser', 'counts': counts, 'browsers': drivers_and_options(x), 'controls': controls, 'locatorParts': parts,
           'recordedControls': recorded, 'navigations': nav, 'dialogs': dialogs, 'windows': windows, 'keyboard': keys}
    md = [f"# Selenium UI target catalog — {x.root}", '', f"Technology: browser (every Selenium WebDriver page) — `<html>` + `<webctrl>`; see selenium/selectors-guide.md.", '',
          f"Counts (controls; a composite's parts are counted inside it): {json.dumps(counts, ensure_ascii=False)}", '']
    if controls:
        md.append('## Java locators')
        for e in controls:
            md.append(f"- `{e['name']}` ({e['id']}) {e['file']}:{e['line']} — {e['locator']}" + (f" — {e['description']}" if e.get('description') else ''))
            if e.get('parameterValues'):
                md.append(f"  - parameters: {'; '.join(f'{k} in ' + ' | '.join(v) + (' ' + e['perElement'][k] if k in e.get('perElement', {}) else '') for k, v in e['parameterValues'].items())}")
            for a in e.get('actions', []):
                md.append(f"  - {a['action']}({', '.join(a['args'])}) @{a['file']}:{a['line']} in {a['method']}" + (f" via {' > '.join(a['via'])} (line {a.get('callLine')})" if a.get('via') else '')
                          + (f" at position {a['position']}" if a.get('position') else '') + (' on each match' if a.get('each') else '') + (f" in frame {' > '.join(a['frame'])}" if a.get('frame') else ''))
        md.append('')
    if recorded:
        md.append('## Recorded targets')
        for e in recorded:
            md.append(f"- {quoted(e['target'], 'json')} ({e['id']}) {e['recording']} — {e['strategy']}" + (f" [frame {' > '.join(e['frame'])}]" if e['frame'] else '')
                      + (f" [window {e['window']}]" if e['window'] != 'main' else ''))
            if e['alternatives']:
                md.append('  - alternatives: ' + '; '.join(f"{quoted(v, 'json')} ({s})" for v, s in e['alternatives']))
            for c in e['commands']:
                md.append(f"  - {c['test']} step {c['step']} {c['command']}" + (f" value={quoted(c['value'], 'json') if isinstance(c['value'], str) else json.dumps(c['value'])}" if 'value' in c else '')
                          + (f" target={quoted(c['target'], 'json')}" if 'target' in c else '') + (f" # {c['comment']}" if c.get('comment') else ''))
        md.append('')
    for title, items in (('Navigations', nav), ('Dialogs', dialogs), ('Windows', windows), ('Keyboard', keys)):
        if items:
            md.append(f"## {title}")
            md += [f"- {json.dumps(i, ensure_ascii=False)}" for i in items]
            md.append('')
    return doc, '\n'.join(md) + '\n'


FILE_READERS = {'newInputStream': 'Files', 'newBufferedReader': 'Files', 'readAllLines': 'Files', 'readString': 'Files', 'readAllBytes': 'Files', 'lines': 'Files',
                'newByteChannel': 'Files', 'create': 'WorkbookFactory', 'FileInputStream': None, 'FileReader': None, 'XSSFWorkbook': None, 'HSSFWorkbook': None,
                'CSVReader': None, 'readFileToString': None, 'readLines': 'FileUtils', 'ZipFile': None}
FILE_WRITERS = {'ofFile': 'BodyHandlers', 'copy': 'Files', 'write': 'Files', 'writeString': 'Files', 'newOutputStream': 'Files', 'newBufferedWriter': 'Files',
                'copyURLToFile': None, 'copyInputStreamToFile': None, 'FileOutputStream': None, 'FileWriter': None, 'writeStringToFile': None,
                'writeByteArrayToFile': None}
PATH_JOINERS = {'get', 'of'}


def opened_files(x, m):
    """[(literal, data file, line)] of the data files a method opens by a literal path: an argument of a call or a construction that is
    a path or a name (`getResourceAsStream("/data/x.csv")`, `Paths.get("src", "test", "resources", "x.csv")`, `new File("x.csv")`,
    a reader utility handed the literal) and resolves to a CSV, Excel or JSON file of the project"""
    f = m.facts
    if 'opens' in f:
        return f['opens']
    files = {t['file'] for t in x.tables} | {fp for fp, _ in x.jsons}
    out = []
    asserting = {id(c) for c in f['asserts']}
    for c in f['calls'] + f['news']:
        if id(c) in asserting or c.get('name') in LOG_NAMES or c.get('name', '').startswith('assert') or c.get('chain'):
            continue
        strs = [(v or {}).get('str') for v in c['arg_values']]
        cands = [s for s in strs if s]
        if len([s for s in strs if s]) > 1 and (c.get('name') in PATH_JOINERS or 'type' in c):
            cands.append('/'.join(s for s in strs if s))
        for s in cands:
            fil = resource_file(x, s, m.cls.file)
            if fil in files and fil not in [o[1] for o in out]:
                out.append((s, fil, c['line']))
    f['opens'] = out
    return out


def file_params(x, t, names, depth=0):
    """the indexes of the parameters of project method `t` its body hands to a call or construction named in `names`, or to a project
    method that does so"""
    key = ('fparams', id(names))
    f = t.facts
    if key in f:
        return f[key]
    f[key] = set()
    out = set()
    if t.body and depth < 3:
        T = t.cls.jfile.toks
        derived = {p[1]: {p[1]} for p in t.params}
        for name, inits in f['local_inits'].items():  # a local made from a parameter: `File f = new File(path)`
            for ln, (p, q) in inits:
                ids = {T[k].text for k in range(p, q) if T[k].kind == 'id'}
                for pn, group in derived.items():
                    if pn in ids and name not in derived:
                        group.add(name)
        for c in f['calls'] + f['news']:
            nm = c.get('name') or type_name(c.get('type', ''))
            targets = resolve_call(x, t, c) if 'name' in c else []
            for i, (p, q) in enumerate(c['arg_toks']):
                ids = {T[k].text for k in range(p, q) if T[k].kind == 'id'}
                hit = [idx for idx, pr in enumerate(t.params) if ids & derived[pr[1]]]
                if not hit:
                    continue
                if (nm in names and (names[nm] is None or names[nm] in c.get('recv', ''))) or any(i in file_params(x, tg, names, depth + 1) for tg in targets):
                    out.update(hit)
    f[key] = out
    return out


def path_values(x, m, a, b, line):
    """(the values of a path expression, the values of its parts): `Paths.get(a, b)`, `Path.of(a, b)`, `new File(a, b)` joined with `/`, else its values"""
    T = m.cls.jfile.toks
    a, b = strip_parens(T, a, b)
    tc = chain_maps(m)[0].get(b - 1)
    parts = None
    if tc and tc['name'] in PATH_JOINERS and tc['recv'] in ('Paths', 'Path', 'java.nio.file.Paths', 'java.nio.file.Path') and tc['i'] >= a:
        parts = tc['arg_toks']
    elif T[a].text == 'new' and T[a + 1].text == 'File' and T[a + 2].text == '(' and match(T, a + 2, '(', ')') == b - 1:
        parts = split_args(T, a + 2, b - 1)
    if not parts:
        vs = resolve_values(x, m, a, b, line)
        return vs, vs
    combos, seen = [[]], []
    for p, q in parts:
        opts = resolve_values(x, m, p, q, line) or [{'template': '{{' + src_text(x, m, p, q) + '}}', 'parameters': []}]
        seen += opts
        combos = [r + [value_plain(o)] for r in combos for o in opts][:8]
    return uniq([{'template': '/'.join(r), 'parameters': re.findall(r'\{\{(.*?)\}\}', '/'.join(r))} if '{{' in '/'.join(r) else {'str': '/'.join(r)} for r in combos]), seen


def runtime_files(x):
    """the files a method has a project method write at a path it gives and then has another project method read: the data of a
    run its export does not hold (a workbook the page links to, downloaded and read). One entry per producing call:
    {host, producer, producer call, consumers, path values, from}"""
    if hasattr(x, 'runtime'):
        return x.runtime
    out = []
    for m in x.methods:
        if not m.body:
            continue
        T = m.cls.jfile.toks
        f = m.facts
        for c in f['calls']:
            for t in resolve_call(x, m, c):
                writes = file_params(x, t, FILE_WRITERS)
                if t is m or not writes:
                    continue
                for w in sorted(writes):
                    if w >= len(c['arg_toks']):
                        continue
                    pa, pb = c['arg_toks'][w]
                    tracked = set()
                    if pb - pa == 1 and T[pa].kind == 'id':
                        tracked.add(T[pa].text)
                    start = c['recv_toks'][0] if c['recv_toks'] else c['i']
                    if type_name(t.ret) in ('Path', 'File', 'String'):
                        for name, inits in f['local_inits'].items():
                            if any(p == start and q - 1 == c['end'] for ln, (p, q) in inits):
                                tracked.add(name)
                    consumers = []
                    for c2 in f['calls']:
                        if c2 is c:
                            continue
                        for r in resolve_call(x, m, c2):
                            for i in sorted(file_params(x, r, FILE_READERS)):
                                if i >= len(c2['arg_toks']) or r is t:
                                    continue
                                p2, q2 = c2['arg_toks'][i]
                                head = T[p2].text if T[p2].kind == 'id' else None
                                nested = p2 <= start and c['end'] < q2
                                if nested or head in tracked or src_text(x, m, p2, q2) == src_text(x, m, pa, pb):
                                    consumers.append((r, c2['line']))
                    if consumers:
                        paths, parts = path_values(x, m, pa, pb, c['line'])
                        out.append({'host': m, 'producer': t, 'line': c['line'], 'path': paths, 'parts': parts,
                                    'from': [src_text(x, m, p, q) for i, (p, q) in enumerate(c['arg_toks']) if i != w], 'consumers': consumers})
    x.runtime = out
    return out


def file_links(x):
    """(file id by path, runtime files, [(method, (literal, data file, line))] of the data files opened by a literal path, tests' files
    {test key: [(source id, name)]}) - the data files and the downloaded files each test's code reaches"""
    if hasattr(x, 'links'):
        return x.links
    sid = {t['file']: stable_id(f"datafile::{t['file']}") for t in x.tables}
    sid.update({fp: stable_id(f"datafile::{fp}") for fp, _ in x.jsons})
    runtime = runtime_files(x)
    for r in runtime:
        r['id'] = stable_id(f"runtime-file::{r['host'].key}::{r['line']}")
        r['name'] = x.mask(value_plain(r['path'][0])) if r['path'] else f"file written by {r['producer'].label}"
    openers = [(m, o) for m in x.methods for o in opened_files(x, m)]
    by_test = collections.defaultdict(list)
    for m, (lit, fil, ln) in openers:
        for t in reaching_tests(x, [m]):
            by_test[t.key].append((sid[fil], fil, f"data file {fil} ({sid[fil]}) opened by {m.label}@{ln}"))
    for r in runtime:
        for t in reaching_tests(x, [r['host']]):
            by_test[t.key].append((r['id'], r['name'], f"runtime file {r['name']} ({r['id']}) written by {r['producer'].label}@{r['line']}"
                                   f" in {r['host'].label}, read by {', '.join(f'{c.label}@{ln}' for c, ln in r['consumers'])}"))
    x.links = (sid, runtime, openers, by_test)
    return x.links


def reaching_tests(x, methods):
    """the tests that are one of `methods` or reach one through the call graph, hooks included"""
    keys = {m.key for m in methods}
    if not hasattr(x, 'reach'):
        x.reach = {}
    out = []
    for t in x.tests:
        if t.key not in x.reach:
            x.reach[t.key] = {k.key for k in reachable(x, [t])}
        if t.key in keys or x.reach[t.key] & keys:
            out.append(t)
    return out


def data(x, scope=None):
    sc = scope_of(x, scope)
    procs, sources = [], {}
    run_cfg = collections.defaultdict(list)  # class name -> TestNG <test> blocks that select it
    for s in x.testng:
        for t in s.tests():
            rid = stable_id(f"{s.rel}::test::{t['name']}")
            sources[rid] = {'id': rid, 'name': t['name'], 'kind': 'testng-test', 'file': s.rel, 'suite': s.name, 'parameters': x.mask(t['parameters']),
                            'classes': [c for c, _, _ in t['classes']], 'groupsInclude': t['groupsInclude'], 'groupsExclude': t['groupsExclude'],
                            'packages': t['packages'], 'usedBy': []}
            for c, inc, exc in t['classes']:
                run_cfg[c.split('.')[-1]].append(rid)
            for pk in t['packages']:
                for c in x.classes:
                    if c.jfile.package == pk.rstrip('.*') or (pk.endswith('.*') and c.jfile.package.startswith(pk[:-2])):
                        run_cfg[c.name].append(rid)
    file_sid, all_runtime, all_openers, file_tests = file_links(x)  # the files each test's code opens, or downloads and reads
    runtime = [r for r in all_runtime if in_scope(sc, r['host'])]
    openers = [(m, o) for m, o in all_openers if in_scope(sc, m)]
    for m in x.methods:
        if not in_scope(sc, m):  # a method without a body (an interface's or an abstract one) has its id on the cards too
            continue
        p = {'id': m.id, 'name': m.label, 'kind': 'entry-point' if m.entry else {'test': 'test', 'hook': 'hook', 'data-provider': 'data-provider'}.get(m.role, 'method'),
             'role': m.role, 'file': m.cls.file, 'line': m.line, 'class': m.cls.qname, 'recordset': None, 'calls': []}
        if m.entry:
            p['entryKind'] = m.entry['kind']
            p['entryVia'] = m.entry['via']
            rep = entry_report(x, m)
            p['arguments'] = rep['arguments']
            if m.entry.get('launches'):
                p['launches'] = {'command': m.entry['launches'].label, 'commandId': m.entry['launches'].id}
            p['exitCodes'] = [{'line': s['line'], 'api': s['api'], 'code': x.mask(value_plain(s['code']) if s['code'] and 'expr' not in s['code'] else s['text']), 'when': s['when'],
                               'method': s['m'].label, 'methodId': s['m'].id, **({'source': s['note']} if s.get('implicit') else {})} for s, _ in entry_exits(x, m)]
            p['schedules'] = rep['schedules']
        if m.role == 'test':
            p['runner'] = m.runner
            p['details'] = test_details(x, m)
            if display_name(x, m):
                p['displayName'] = display_name(x, m)
            cfgs = [r for c in x_hierarchy(x, m.cls) for r in run_cfg.get(c.name, [])]
            p['runConfigurations'] = cfgs
            ds = data_sources_of(x, m)
            for s in ds:
                sid = source_id(s)
                if sid not in sources:
                    sources[sid] = {'id': sid, **{k: ([x.mask_row(r) for r in v] if k == 'rows' else x.mask(v) if k == 'columns' else v) for k, v in s.items()}, 'usedBy': []}
                sources[sid]['usedBy'].append(m.id)
            if ds:
                p['parametrised'] = True
                p['dataSources'] = [source_id(s) for s in ds]
            files = uniq([(i, n) for i, n, _ in file_tests.get(m.key, [])])
            if files:
                p['files'] = [sid for sid, _ in files]
            p['recordset'] = (ds and ds[0]['name']) or (files and files[0][1]) or (cfgs and sources[cfgs[0]]['name']) or None
            for r in cfgs:
                sources[r]['usedBy'].append(m.id)
        for t, how, ln in m.edges:
            p['calls'].append({'calleeId': t.id, 'callee': t.label, 'kind': how, 'line': ln, 'recordset': None})
        procs.append(p)
    for pj in x.sides:
        for s in pj.suites:
            sources[s['sid']] = {'id': s['sid'], 'name': s.get('name', ''), 'kind': 'ide-suite', 'file': pj.rel, 'persistSession': s.get('persistSession'),
                                 'parallel': s.get('parallel'), 'timeout': s.get('timeout'), 'usedBy': []}
        for t in pj.tests:
            if not in_scope(sc, t):
                continue
            suites = pj.suites_of(t)
            for s in suites:
                sources[s['sid']]['usedBy'].append(t.id)
            procs.append({'id': t.id, 'name': t.name, 'kind': 'recorded-test', 'file': pj.rel, 'uuid': t.uuid, 'line': t.line,
                          'recordset': suites[0].get('name') if suites else None, 'suites': [s['sid'] for s in suites],
                          'calls': [{'calleeId': c.id, 'callee': c.name, 'kind': how, 'step': n, 'recordset': None} for c, how, n in t.calls]})
    for ft in x.features:
        if sc is not None and ft['file'] not in sc[2]:
            continue
        keys = collections.Counter()
        for s in ft['scenarios']:
            rule = s['rule']['name'] if s['rule'] else None
            key = f"{ft['file']}::scenario::{rule or ''}::{s['name']}"
            keys[key] += 1
            pid = stable_id(key if keys[key] == 1 else f"{key}#{keys[key]}")  # scenario names repeat: the later copies by their order
            tags = uniq(ft['tags'] + (s['rule']['tags'] if s['rule'] else []) + s['ownTags'])
            ids = []
            for i, e in enumerate(s['examples'], 1):
                eid = stable_id(f"{ft['file']}::examples::{s['line']}::{i}")
                ids.append(eid)
                sources[eid] = {'id': eid, 'name': f"{s['name']}::{e['name'] or 'Examples'}", 'kind': 'examples', 'file': ft['file'], 'line': e['line'],
                                'scenario': s['name'], 'scenarioId': pid, 'tags': uniq(tags + e['tags']), 'columns': x.mask(e['header'] or []),
                                'rows': [x.mask_row(r) for r in e['rows']], 'usedBy': [pid]}
            p = {'id': pid, 'name': s['name'], 'kind': 'scenario-outline' if s['outline'] else 'scenario', 'role': 'scenario', 'file': ft['file'],
                 'line': s['line'], 'feature': ft['name'], 'rule': rule, 'tags': tags, 'recordset': sources[ids[0]]['name'] if ids else None, 'calls': []}
            if ids:
                p['parametrised'], p['dataSources'] = True, ids
            procs.append(p)
    for f, kv in x.props:
        sid = stable_id(f"properties::{f}")
        sources[sid] = {'id': sid, 'name': f, 'kind': 'properties', 'drives': False, 'keys': [k for _, k, _ in kv]}
    for t in x.tables:
        sid = stable_id(f"datafile::{t['file']}")
        sources[sid] = {'id': sid, 'name': t['file'], 'kind': f"data-file ({t['kind']})", 'sheets': {k: {'header': x.mask(v[0]) if v else [], 'rows': len(v) - 1 if v else 0} for k, v in t['sheets'].items()},
                        'openedBy': [], 'usedBy': []}
    for f, doc in x.jsons:
        sid = stable_id(f"datafile::{f}")
        sources[sid] = {'id': sid, 'name': f, 'kind': 'data-file (json)', 'leaves': len(json_leaves(doc)), 'openedBy': [], 'usedBy': []}
    for m, (lit, fil, ln) in openers:  # a data file is used by every method that opens it by a literal path and by the tests reaching that method
        s = sources[file_sid[fil]]
        s['openedBy'].append({'method': m.label, 'methodId': m.id, 'line': ln})
        s['usedBy'] += [i for i in [m.id] + [t.id for t in reaching_tests(x, [m]) if in_scope(sc, t)] if i not in s['usedBy']]
    for t in x.tests:
        if in_scope(sc, t):
            for ds in data_sources_of(x, t):
                s = sources.get(file_sid.get(ds.get('file') or ''))
                if s and t.id not in s['usedBy']:
                    s['usedBy'].append(t.id)
    for r in runtime:  # a file the run downloads and reads: an input whose rows the export does not hold
        sources[r['id']] = {'id': r['id'], 'name': r['name'], 'kind': 'runtime-file', 'rowsKnown': False,
                            'path': [x.mask(value_plain(v)) for v in r['path']], 'configuration': config_note(x, r['parts']),
                            'producer': {'method': r['producer'].label, 'methodId': r['producer'].id, 'calledBy': r['host'].label, 'calledById': r['host'].id, 'line': r['line'],
                                         'from': [x.mask(s) for s in r['from']]},
                            'consumers': [{'method': c.label, 'methodId': c.id, 'line': ln} for c, ln in r['consumers']],
                            'usedBy': [i for i in uniq([r['host'].id] + [t.id for t in reaching_tests(x, [r['host']]) if in_scope(sc, t)])]}
    for f, keys in x.env_files:
        sid = stable_id(f"env::{f}")
        sources[sid] = {'id': sid, 'name': f, 'kind': 'env-file', 'drives': False, 'keys': keys}
    sources.update(http_sources(x))
    sources.update(db_sources(x))
    sources.update(file_sources(x, lambda m: in_scope(sc, m)))
    for s in log_sources(x, lambda m: in_scope(sc, m)).values():
        sources[s['id']] = s
    by_id = {pp['id']: pp for pp in procs}
    for s in sources.values():
        if s['kind'] in ('output-file', 'input-file'):
            for e in s['entryPoints']:
                if e['entryId'] in by_id:
                    by_id[e['entryId']].setdefault('outputs' if s['kind'] == 'output-file' else 'inputs', []).append(s['id'])
    envs = collections.OrderedDict()
    for m in x.methods:
        for c in m.facts['calls']:
            if c['name'] in ('getenv', 'getProperty') and c['recv'] == 'System' and c['arg_values'] and c['arg_values'][0] and 'str' in c['arg_values'][0]:
                key = c['arg_values'][0]['str']
                e = envs.setdefault((c['name'], key), {'id': stable_id(f"{c['name']}::{key}"), 'name': key, 'kind': 'env-var' if c['name'] == 'getenv' else 'system-property',
                                                       'drives': False, 'sensitive': bool(SENSITIVE.search(key)), 'default': None, 'readBy': []})
                if len(c['args']) > 1:
                    e['default'] = x.vtext(c['arg_values'][1]) if c['arg_values'][1] else x.safe(c['args'][1])
                e['readBy'].append(f"{m.label}:{c['line']}")
    for e in envs.values():
        sources[e['id']] = e
    md = [f"# Selenium data sources — {x.root}", '']
    for s in sources.values():
        md.append(f"- `{s['name']}` ({s['id']}) {s['kind']}" + (' — provenance, drives nothing' if s.get('drives') is False else ''))
        for k, v in s.items():
            if k in ('id', 'name', 'kind', 'drives'):
                continue
            if k == 'rows':
                for r in v:
                    md.append(f"  - row {quoted(r)}")
            else:
                md.append(f"  - {k}: {quoted(v) if isinstance(v, (str, list, dict)) else json.dumps(v)}")
    for s in sources.values():  # the JSON holds a Java number, boolean or null of a row as that JSON type
        if s.get('rows'):
            s['rows'] = [[c.typed() if isinstance(c, JavaLit) else c for c in r] for r in s['rows']]
    return procs, list(sources.values()), '\n'.join(md) + '\n'


# ------------------------------------------------------------------------------------------------ resolved values

CONFIG_TEXT = re.compile(r'^((?:[\w$]+\.)*)(getProperty|getenv|get\w*|read\w*|property|prop|value)\(("(?:\\.|[^"\\])*")(?:,(.*))?\)$')
SECRET_NAME = re.compile(SENSITIVE.pattern + r'|authori[sz]ation|cookie|session|bearer|\bauth', re.I)
REST_VERBS = ('get', 'post', 'put', 'patch', 'delete', 'head', 'options', 'trace', 'request')
REST_RECV = {'RequestSpecification', 'RequestSender', 'RestAssured'}
SPEC_PARAMS = {'queryParam': 'query', 'queryParams': 'query', 'pathParam': 'path', 'pathParams': 'path', 'formParam': 'form', 'formParams': 'form',
               'param': 'param', 'params': 'param', 'multiPart': 'multipart'}
AUTH_NAMES = ('basic', 'digest', 'ntlm', 'form', 'oauth', 'oauth2', 'certificate')
EXPECT_NAMES = ('statusCode', 'statusLine', 'body', 'header', 'headers', 'cookie', 'cookies', 'contentType', 'time')
STATUS_GETTERS = ('statusCode', 'getStatusCode', 'getResponseCode', 'code')
RESPONSE_TYPES = ('Response', 'ValidatableResponse', 'ExtractableResponse', 'HttpResponse', 'HttpURLConnection')
STATUS_TYPES = ('int', 'Integer', 'long', 'Long')
SQL_LITERAL = re.compile(r'^\s*(?:SELECT\s+(?:\*|DISTINCT\b|[\w.]+\s*[,(]|.*\bFROM\b)|INSERT\s+INTO\s|UPDATE\s+\S+\s+SET\s|DELETE\s+FROM\s|CREATE\s+(?:UNIQUE\s+|OR\s+REPLACE\s+)?(?:TABLE|INDEX|VIEW|SEQUENCE|TRIGGER|PROCEDURE)\b'
                         r'|DROP\s+(?:TABLE|INDEX|VIEW|SEQUENCE)\b|ALTER\s+TABLE\s|TRUNCATE\s+TABLE\s|MERGE\s+INTO\s|CALL\s+\w|WITH\s+\w+\s+AS\b)', re.I)
RS_READS = ('getString', 'getInt', 'getLong', 'getBoolean', 'getDouble', 'getFloat', 'getShort', 'getByte', 'getBigDecimal', 'getDate', 'getTime',
            'getTimestamp', 'getObject', 'getBytes', 'getNString', 'getArray', 'getBlob', 'getClob')
TX_CALLS = ('setAutoCommit', 'commit', 'rollback', 'setSavepoint', 'releaseSavepoint', 'setTransactionIsolation', 'setReadOnly', 'close')
EXEC_CALLS = ('executeQuery', 'executeUpdate', 'execute', 'executeLargeUpdate', 'executeBatch', 'executeLargeBatch')


def chain_maps(m):
    """a method's calls by the token that closes them and by the token that ends their receiver: the links of a chain"""
    f = m.facts
    if 'by_end' not in f:
        f['by_end'] = {c['end']: c for c in f['calls']}
        f['by_next'] = {c['i'] - 2: c for c in f['calls'] if c['recv_toks']}
    return f['by_end'], f['by_next']


def call_chain(m, c):
    """the calls of the receiver chain ending at call `c`, the first one first, `c` last"""
    by_end, _ = chain_maps(m)
    out = [c]
    while out[0]['recv_toks']:
        prev = by_end.get(out[0]['i'] - 2)
        if not prev:
            break
        out.insert(0, prev)
    return out


def chain_after(m, c):
    """the calls that continue the chain after call `c`"""
    _, by_next = chain_maps(m)
    out = []
    while by_next.get(c['end']):
        c = by_next[c['end']]
        out.append(c)
    return out


def get_sites(x):
    """[(caller, call or construction)] of each project method and constructor"""
    if not hasattr(x, 'sites'):
        x.sites = collections.defaultdict(list)
        for m in x.methods + [pm for pms in x.init_pms.values() for pm in pms]:  # a field initialiser calls and constructs too
            for c in m.facts['calls']:
                for t in resolve_call(x, m, c):
                    x.sites[t.key].append((m, c))
            for n in m.facts['news']:
                if n.get('chain'):
                    continue
                for cls in x.by_name.get(type_name(n['type']), []):
                    for k in cls.methods:
                        if k.kind == 'constructor' and len(k.params) == len(n['args']):
                            x.sites[k.key].append((m, n))
    return x.sites


def uniq(vals):
    out = []
    for v in vals:
        if v not in out:
            out.append(v)
    return out


def unwrap_url(m, a, b):
    """`URI.create(x)`, `new URI(x)`, `new URL(x)`, `….toURL()`: the expression x"""
    for _ in range(3):
        by_end, _n = chain_maps(m)
        tc = by_end.get(b - 1)
        if tc and tc['name'] in ('toURL', 'toUri', 'toURI') and tc['recv_toks'] and tc['recv_toks'][0] == a:
            a, b = tc['recv_toks']
            continue
        if tc and tc['name'] == 'create' and tc['recv'] in ('URI', 'java.net.URI') and len(tc['arg_toks']) == 1 and tc['recv_toks'][0] == a:
            a, b = tc['arg_toks'][0]
            continue
        n = next((n for n in m.facts['news'] if n['end'] == b - 1 and n['i'] == a and type_name(n['type']) in ('URI', 'URL') and len(n['arg_toks']) == 1), None)
        if n:
            a, b = n['arg_toks'][0]
            continue
        break
    return a, b


def resolve_values(x, m, a, b, line, depth=0, cls=None, bound=None):
    """the values an expression takes, as value dicts: a literal or constant; a concatenation or `String.format` with
    each run-time part as `{{name}}` - a configuration read (`Config.get("key")`, `System.getProperty("key", default)`)
    as `{{key}}` and its default as a second value; a parameter, a field or a local with the values its call sites,
    constructions or assignments give it; `bound`: values given for parameters by name, in place of those"""
    cls = cls or m.cls
    T = cls.jfile.toks
    a, b = strip_parens(T, a, b)
    if b <= a or depth > 6:
        return []
    a, b = unwrap_url(m, a, b)
    v = evaluate(x, m, a, b, line, 0, cls)
    if v is None:
        return []
    if 'template' in v:
        parts, combos = re.split(r'(\{\{.*?\}\})', v['template']), [[]]
        for part in parts:
            if part.startswith('{{') and part.endswith('}}'):
                opts = bound[part[2:-2]] if bound and part[2:-2] in bound else placeholder_options(x, m, part[2:-2], line, depth, cls)
                if opts:
                    combos = [r + [value_plain(o)] for r in combos for o in opts][:8]
                    continue
            combos = [r + [part] for r in combos]
        out = []
        for r in combos:
            s = ''.join(r)
            ph = re.findall(r'\{\{(.*?)\}\}', s)
            out.append({'template': s, 'parameters': ph} if ph else {'str': s})
        return uniq(out)
    if 'expr' in v:
        nm = re.sub(r'\s+', '', v['expr'])
        if bound and nm in bound:
            return bound[nm]
        return placeholder_options(x, m, nm, line, depth, cls) or [{'template': '{{' + nm + '}}', 'parameters': [nm]}
                                                                    if re.fullmatch(r'[A-Za-z_$][\w$]*', nm) and nm not in ('null', 'true', 'false', 'this') else v]
    return [v]


def placeholder_options(x, m, name, line, depth, cls):
    """the values a run-time part can take: None when nothing is known about it"""
    cm = CONFIG_TEXT.match(name)
    if cm and (cm.group(2) in ('getProperty', 'getenv') or re.search(r'config|prop|setting|env|reader', cm.group(1), re.I)):
        key = java_value(cm.group(3))
        out = [{'template': '{{' + ('env.' if cm.group(2) == 'getenv' else '') + key + '}}', 'parameters': [key], 'config': key}]
        if cm.group(4) and re.fullmatch(r'"(?:\\.|[^"\\])*"', cm.group(4).strip()):
            out.append({'str': java_value(cm.group(4).strip())})
        return out
    if re.fullmatch(r'(?:this\.)?[A-Za-z_$][\w$]*', name):
        return origins_of_name(x, m, name.replace('this.', ''), line, depth, cls)
    return None


def field_assignments(x, cls, name):
    """(method, first token, end token, line) of each `name = …;` and `this.name = …;` in the methods of a class"""
    out, T = [], cls.jfile.toks
    for mm in cls.methods:
        if not mm.body:
            continue
        a, b = mm.body
        for i in range(a + 1, b):
            if T[i].text == name and T[i + 1].text == '=' and (T[i - 1].text == '.' and T[i - 2].text == 'this' or T[i - 1].text != '.' and name not in mm.facts['locals']):
                e, depth = i + 2, 0
                while e < b:
                    tx = T[e].text
                    depth += tx in '([{'
                    depth -= tx in ')]}'
                    if depth == 0 and tx == ';':
                        break
                    e += 1
                out.append((mm, i + 2, e, T[i].line))
    return out


def known(vals):
    """the values of a run-time part that say something: those that are not an unresolved expression"""
    return uniq([v for v in vals if 'expr' not in v]) or None


def origins_of_name(x, m, name, line, depth, cls):
    """a parameter's values at the call sites of its method, a local's last initialiser, a field's initialiser and
    assignments (a constructor's parameter at the constructions): None when none is known"""
    if depth > 6:
        return None
    out = []
    if m is not None and m.facts:
        inits = [(ln, r) for ln, r in m.facts['local_inits'].get(name, []) if ln <= line]
        idx = next((i for i, p in enumerate(m.params) if p[1] == name), None)
        if idx is not None and not inits:
            if getattr(x, 'symbolic', None) is m:  # the parameters of the method whose HTTP calls are read stay `{{name}}`: its callers' values are on their lines
                return None
            for caller, cc in get_sites(x).get(m.key, []):
                if idx < len(cc['arg_toks']):
                    out += resolve_values(x, caller, *cc['arg_toks'][idx], cc['line'], depth + 1)
            return known(out)
        if inits and name not in m.facts.get('foreach', ()):
            ln, (p, q) = inits[-1]
            if not re.search(r'(?<![\w$.])' + re.escape(name) + r'(?![\w$])', m.cls.jfile.text(p, q)):
                return known(resolve_values(x, m, p, q, ln, depth + 1))
        if name in m.facts['locals']:
            return None
    fl = field_of(x, cls, name)
    if not fl:
        return None
    if fl.init:
        pm = next((p for p in x.init_pms[fl.cls.key] if p.name == f"<field {name}>"), None)
        if pm:
            out += resolve_values(x, pm, fl.init[0], fl.init[1], fl.line, depth + 1, fl.cls)
    for mm, p, q, ln in field_assignments(x, fl.cls, name):
        out += resolve_values(x, mm, p, q, ln, depth + 1, fl.cls)
    return known(out)


def vals_text(x, vs):
    return ' | '.join(x.vtext(v) for v in vs) if vs else '<?>'


def src_text(x, m, p, q):
    return x.code_text(m.cls.jfile, p, q)


def config_value(x, key):
    """(file, value) of a key in a properties file, None when no file holds it"""
    for f, kv in x.props:
        for _, k, v in kv:
            if k == key:
                return f, v
    return None


def getter_config(x, t, depth=0):
    """{key, file, raw, factor} of a project method that reads one properties key: a string literal argument in its body, or in the
    project methods it calls, that names a key a properties file holds; `factor` is the seconds per unit of the `Duration` factory the
    chain applies to the value (`Duration.ofSeconds`), None when it applies none. None when no key is found"""
    key, factor = key_and_factor(x, t, depth)
    if key is None:
        return None
    file, raw = config_value(x, key)
    return {'key': key, 'file': file, 'raw': raw, 'factor': factor}


def key_and_factor(x, t, depth=0):
    """(properties key, Duration seconds per unit) found in a method's body and in the project methods it calls, each None when absent"""
    if depth > 3 or not t.body:
        return None, None
    key = factor = None
    callees = []
    for c in t.facts['calls']:
        if c['recv'] in ('Duration', 'java.time.Duration') and c['name'] in DUR_FACTORIES and factor is None:
            factor = DUR_FACTORIES[c['name']]
        for v in c['arg_values']:
            if key is None and v and 'str' in v and not SENSITIVE.search(v['str']) and config_value(x, v['str']):
                key = v['str']
        callees += [k for k in resolve_call(x, t, c) if k is not t]
    for k in callees:
        if key is None or factor is None:
            k_key, k_factor = key_and_factor(x, k, depth + 1)
            key, factor = key or k_key, factor or k_factor
    return key, factor


def getter_value(x, m, a, b, line):
    """what a call of a project getter in tokens a..b comes to: (number, seconds or None, `key in file`), None when the tokens are no
    such call, the getter reads no properties key or the key holds no number"""
    T = m.cls.jfile.toks
    a, b = strip_parens(T, a, b)
    tc = chain_maps(m)[0].get(b - 1) if b > a else None
    if not tc or (tc['recv_toks'][0] if tc['recv_toks'] else tc['i']) != a or tc['arg_toks']:
        return None
    targets = [t for t in resolve_call(x, m, tc) if t.body and not t.params]
    cfg = getter_config(x, targets[0]) if len(targets) == 1 else None
    if not cfg or not re.fullmatch(r'\s*-?\d+(?:\.\d+)?\s*', cfg['raw'] or ''):
        return None
    n = float(cfg['raw'])
    return n, (n * cfg['factor'] if cfg['factor'] else None), f"{cfg['key']} in {cfg['file']}"


def config_note(x, vs):
    """` (file: "value")` for each configuration key among the values, the value of a credential key never shown"""
    out = []
    for v in vs:
        key = v.get('config') if isinstance(v, dict) else None
        hit = key and config_value(x, key)
        if hit:
            out.append(f"{key} in {hit[0]}" + ('' if SENSITIVE.search(key) else f" = {quoted(x.mask(hit[1]), 'json')}"))
    return out


# ------------------------------------------------------------------------------------------------ HTTP calls

# The media types of each constant of `io.restassured.http.ContentType`, from the enum's constructor arguments in the REST
# Assured source (the `ContentType` class; the order is the source's). `contentType(ContentType.X)` sends the first one
# (it sets the Content-Type header from `ContentType.toString()`, which returns the first); `accept(ContentType.X)` sends
# all of them joined by `,` (`ContentType.getAcceptHeader()`).
REST_ASSURED_CONTENT_TYPES = {
    'ANY': ['*/*'],
    'TEXT': ['text/plain'],
    'JSON': ['application/json', 'application/javascript', 'text/javascript', 'text/json'],
    'XML': ['application/xml', 'text/xml', 'application/xhtml+xml'],
    'HTML': ['text/html'],
    'URLENC': ['application/x-www-form-urlencoded'],
    'BINARY': ['application/octet-stream'],
    'MULTIPART': ['multipart/form-data', 'multipart/alternative', 'multipart/byteranges', 'multipart/digest', 'multipart/mixed',
                  'multipart/parallel', 'multipart/related', 'multipart/report', 'multipart/signed', 'multipart/encrypted'],
}


def content_type_constant(m, text):
    """the REST Assured `ContentType` constant an expression names - `ContentType.JSON`, the qualified name, or the bare
    constant a static import brings in - or None"""
    imports = m.cls.jfile.imports
    text = re.sub(r'\s+', '', text)
    fq = 'io.restassured.http.ContentType'
    mm = re.fullmatch(r'(?:' + re.escape(fq) + r'|(ContentType))\.(\w+)', text)
    if mm and (not mm.group(1) or fq in imports or 'io.restassured.http.*' in imports) and mm.group(2) in REST_ASSURED_CONTENT_TYPES:
        return mm.group(2)
    if re.fullmatch(r'\w+', text) and text in REST_ASSURED_CONTENT_TYPES and ('static' + fq + '.' + text in imports or 'static' + fq + '.*' in imports):
        return text
    return None


def with_media(m, vals, accept=False):
    """a value of a REST Assured `ContentType` constant carries the media types it sends: the first for a content type, all
    for an `Accept` header"""
    out = []
    for v in vals:
        const = content_type_constant(m, v['expr']) if 'expr' in v else None
        out.append({**v, 'sends': ','.join(REST_ASSURED_CONTENT_TYPES[const] if accept else REST_ASSURED_CONTENT_TYPES[const][:1])} if const else v)
    return out


TAGGED = ('headers', 'cookies', 'params', 'auth', 'body', 'misc', 'expect')  # the lists of a specification whose items carry the condition they are set under


class Checked(str):
    """an expected status as the source writes it, with the method that checks it and how: `then` (a `then().statusCode(…)` or
    `expect()` check of the response) or `assertion` (an assertion on a status the call returns)"""

    def __new__(cls, text, owner=None, how='then'):
        self = super().__new__(cls, text)
        self.owner, self.how = owner, how
        return self


def uniq_checked(vals):
    out, seen = [], set()
    for v in vals:
        k = (str(v), getattr(getattr(v, 'owner', None), 'key', None), getattr(v, 'how', None))
        if k not in seen:
            seen.add(k)
            out.append(v)
    return out


@contextlib.contextmanager
def symbolic(x, m):
    """while the HTTP calls of method `m` are read, its own parameters are not replaced by the values its callers pass"""
    prev = getattr(x, 'symbolic', None)
    x.symbolic = m
    try:
        yield
    finally:
        x.symbolic = prev


class Pair(tuple):
    """a header, cookie or parameter of a specification with the conditions it is set under (`when`, the source text of each
    enclosing `if` condition), the method that wrote them (`owner`), and the condition that is false at a call site that
    passes a literal (`off`)"""

    def __new__(cls, items, when=(), owner=None, off=None, bound=False):
        self = super().__new__(cls, items)
        self.when, self.owner, self.off, self.bound = list(when), owner, off, bound
        return self


class CStr(str):
    """a body, option or check of a specification as text, with the conditions it is set under like a `Pair`"""

    def __new__(cls, text, when=(), owner=None, off=None):
        self = super().__new__(cls, text)
        self.when, self.owner, self.off = list(when), owner, off
        return self


def stmt_end(T, i, limit):
    """the token after the statement that starts at token i: a block, an `if` with its `else`, or up to the `;`"""
    if T[i].text == '{':
        return match(T, i, '{', '}') + 1
    if T[i].text == 'if' and T[i + 1].text == '(':
        e = stmt_end(T, match(T, i + 1, '(', ')') + 1, limit)
        return stmt_end(T, e + 1, limit) if T[e].text == 'else' else e
    depth = 0
    while i < limit:
        tx = T[i].text
        if tx in ('(', '[', '{'):
            depth += 1
        elif tx in (')', ']', '}'):
            depth -= 1
        elif tx == ';' and depth <= 0:
            return i + 1
        i += 1
    return limit


def if_ranges(m):
    """[(first token, end token, condition text)] of each branch of each `if` in a method: the `then` branch under the
    condition, the `else` branch under its negation"""
    f = m.facts
    if 'ifs' not in f:
        out, T = [], m.cls.jfile.toks
        if m.body:
            a, b = m.body
            for i in range(a + 1, b):
                if T[i].text == 'if' and T[i + 1].text == '(' and T[i - 1].text != '.':
                    close = match(T, i + 1, '(', ')')
                    cond = one_line(m.cls.jfile.text(i + 2, close))
                    e = stmt_end(T, close + 1, b)
                    out.append((close + 1, e, cond))
                    if T[e].text == 'else':
                        out.append((e + 1, stmt_end(T, e + 1, b), f"!({cond})"))
        f['ifs'] = sorted(out)
    return f['ifs']


def conditions_at(m, idx):
    """the conditions of the `if` branches that enclose token idx of a method, the outermost first"""
    return [c for st, en, c in if_ranges(m) if st <= idx < en]


def tag_conditions(m, c, spec, before):
    """the items a call added to a specification, the conditions its place in the method sets them under on each"""
    when = conditions_at(m, c['i'])
    for k in TAGGED:
        for n in range(before[k], len(spec[k])):
            item = spec[k][n]
            if not isinstance(item, (Pair, CStr)):
                spec[k][n] = (Pair if isinstance(item, tuple) else CStr)(item, when, m.key)


def eval_condition(cond, bound):
    """True or False for a simple condition over parameters the call site gives a literal (`bound`: parameter -> `null`,
    `true`, `false` or `literal`); None for any other"""
    c = cond.strip()
    mm = re.fullmatch(r'!\((.*)\)', c)
    if mm:
        r = eval_condition(mm.group(1), bound)
        return None if r is None else not r
    mm = re.fullmatch(r'(\w+)\s*(==|!=)\s*null', c)
    if mm and mm.group(1) in bound:
        return (bound[mm.group(1)] == 'null') == (mm.group(2) == '==')
    mm = re.fullmatch(r'(!?)\s*(\w+)', c)
    if mm and bound.get(mm.group(2)) in ('true', 'false'):
        return (bound[mm.group(2)] == 'true') != bool(mm.group(1))
    return None


def bind_values(x, vals, t, c, caller):
    """values whose `{{name}}` parts name parameters of project method `t`, with each replaced by the values call `c` of `caller`
    passes (a run-time part of the caller stays `{{name}}`)"""
    A = c['arg_toks']
    names = {p[1]: i for i, p in enumerate(t.params) if i < len(A)}
    out = []
    for v in vals or []:
        if 'template' not in v or not any(p in names for p in v.get('parameters', [])):
            out.append(v)
            continue
        combos = [[]]
        for part in re.split(r'(\{\{.*?\}\})', v['template']):
            nm = part[2:-2] if part.startswith('{{') and part.endswith('}}') else None
            opts = resolve_values(x, caller, *A[names[nm]], c['line']) if nm in names else None
            if opts:
                combos = [r + [value_plain(o)] for r in combos for o in opts][:8]
            else:
                combos = [r + [part] for r in combos]
        for r in combos:
            s = ''.join(r)
            ph = re.findall(r'\{\{(.*?)\}\}', s)
            out.append({'template': s, 'parameters': ph} if ph else {'str': s})
    return uniq(out)


def bind_texts(x, texts, t, c, caller):
    """argument source texts that are a parameter of `t` (a path parameter), as the source text of what call `c` passes"""
    A = c['arg_toks']
    names = {p[1]: i for i, p in enumerate(t.params) if i < len(A)}
    return [src_text(x, caller, *A[names[s]]) if s in names else s for s in texts]


def carry_spec(x, spec, t, c, caller):
    """the specification of helper `t` as the call `c` of `caller` gets it: a setting made under a condition on a parameter
    that the call gives a literal is resolved - dropped from the conditions when it holds, `off` when it does not"""
    T = caller.cls.jfile.toks
    bound = {}
    for i, (p, q) in enumerate(c['arg_toks']):
        if i < len(t.params) and q - p == 1:
            tx = T[p].text
            bound[t.params[i][1]] = tx if tx in ('null', 'true', 'false') else 'literal' if T[p].kind in ('str', 'tb', 'chr', 'num') else None
    out = dict(spec)
    for k in TAGGED:
        items = []
        for item in spec[k]:
            if getattr(item, 'when', None) and item.owner == t.key:
                keep, off = [], None
                for cond in item.when:
                    r = eval_condition(cond, {a: b for a, b in bound.items() if b})
                    if r is False:
                        off = cond
                        break
                    if r is None:
                        keep.append(cond)
                item = Pair(item, keep, item.owner, off, item.bound) if isinstance(item, tuple) else CStr(item, keep, item.owner, off)
            items.append(item)
        out[k] = items
    for k in ('headers', 'cookies', 'params'):  # the values the call passes for the helper's parameters
        out[k] = [bind_item(x, item, t, c, caller) for item in out[k]]
    for k in ('base', 'basePath', 'port'):
        out[k] = bind_values(x, spec[k], t, c, caller)
    return out


def bind_item(x, item, t, c, caller):
    """a header, cookie or parameter with the values of its name and value bound to the call's arguments"""
    new = tuple(bind_values(x, el, t, c, caller) if isinstance(el, list) else el for el in item)
    if isinstance(item, Pair):
        return Pair(new, item.when, item.owner, item.off, item.bound or new != tuple(item))
    return new


def strip_enclosing(spec, m, call):
    """the conditions that enclose the HTTP call itself are the call's, not its settings': taken off the settings of the same method"""
    enclosing = conditions_at(m, call['i'])
    for k in TAGGED:
        for item in spec[k]:
            if getattr(item, 'when', None) and item.owner == m.key:
                item.when = [c for c in item.when if c not in enclosing]


def when_text(x, item):
    w = getattr(item, 'when', None)
    return f" when {x.safe(' && '.join(w))}" if w else ''


def setting_text(x, item, label, name, value=None):
    """a header, cookie, parameter or option of a request as the card prints it: with the condition it is set under, or not
    sent where the call site makes that condition false"""
    off = getattr(item, 'off', None)
    if off:
        return f"{label} {name} not sent ({x.safe(off)} is false at this call)"
    return f"{label} {name}" + (f" = {value}" if value is not None else '') + when_text(x, item)


def inside_lambda(x, m, idx):
    """(call text, project method) of the call whose lambda argument holds token idx - `retry(() -> request()…)` - else None"""
    T = m.cls.jfile.toks
    best = None
    for c in m.facts['calls']:
        for p, q in c['arg_toks']:
            if p <= idx < q and any(T[k].text == '->' for k in range(p, q)) and (best is None or q - p < best[0]):
                tg = resolve_call(x, m, c)
                if tg:
                    best = (q - p, c, tg[0])
    return (f"{best[1]['name']}(...)", best[2]) if best else None


def filter_calls(x, m, p, q, line):
    """the project methods a REST Assured filter calls - a lambda, a variable that holds one, an instance of a project
    class - each as the chain through the functional-interface dispatch: [[method label, dispatched method label, …], …]"""
    T = m.cls.jfile.toks
    rng = (p, q) if any(T[k].text == '->' for k in range(p, q)) else None
    if rng is None and q - p == 1 and T[p].kind == 'id':
        inits = [(ln, r) for ln, r in m.facts['local_inits'].get(T[p].text, []) if ln <= line]
        if inits and any(T[k].text == '->' for k in range(*inits[-1][1])):
            rng = inits[-1][1]
    called = []
    if rng:
        called = [t for c in m.facts['calls'] if rng[0] <= c['i'] < rng[1] for t in resolve_call(x, m, c)]
    else:
        for cls in x.by_name.get(type_name(expr_type(x, m, p, q, line)), []):
            called += [t for fm in cls.methods if fm.name == 'filter' for t, how, _ in fm.edges if how == 'call']

    def chains(t, seen):
        nxt = [tg for tg, how, _ in t.edges if how == 'dispatch' and tg.key not in seen]
        return [[t.label] + ch for tg in nxt for ch in chains(tg, seen | {tg.key})] or [[t.label]]
    out = []
    for t in called:
        for ch in chains(t, {t.key}):
            if ch not in out:
                out.append(ch)
    return out


def new_spec():
    return {'base': [], 'basePath': [], 'port': [], 'headers': [], 'cookies': [], 'params': [], 'auth': [], 'body': [], 'misc': [], 'expect': [], 'notes': []}


def pairs_of(x, m, c, spec, key, kind=None):
    """(name values, value values) of a header, cookie or parameter call: `header(n, v)`, `headers(n1, v1, n2, v2)`; any
    other shape (a `Header` object, a map) as its source text"""
    A, ln = c['arg_toks'], c['line']

    def item(n, v):
        pair = (resolve_values(x, m, *n, ln), with_media(m, resolve_values(x, m, *v, ln)) if v else None)
        return (kind,) + pair if kind else pair
    plural = c['name'] in ('headers', 'cookies', 'queryParams', 'pathParams', 'formParams', 'params')
    if plural and len(A) >= 2 and len(A) % 2 == 0 and not any('Map' in str(expr_type(x, m, p, q, ln)) for p, q in A):
        for k in range(0, len(A), 2):
            spec[key].append(item(A[k], A[k + 1]))
    elif not plural and len(A) >= 2:
        spec[key].append(item(A[0], A[1]))
    elif A:
        spec[key].append(item(A[0], None) if not plural else ((kind,) if kind else ()) + ([{'expr': src_text(x, m, A[0][0], A[-1][1])}], None))


def apply_member(x, m, c, spec, depth, state):
    """one call of a request specification's chain, as the request facts it sets"""
    name, A, ln = c['name'], c['arg_toks'], c['line']
    vals = lambda k: resolve_values(x, m, *A[k], ln) if k < len(A) else []
    if state.get('expect'):
        if name in ('when', 'given', 'with'):
            state['expect'] = False
        else:
            spec['expect'].append(f"{name}({', '.join(src_text(x, m, p, q) for p, q in A)})")
        return
    if name == 'expect':
        state['expect'] = True
    elif name in ('baseUri', 'basePath', 'port'):
        spec[{'baseUri': 'base'}.get(name, name)] += vals(0)
    elif name in ('header', 'headers'):
        pairs_of(x, m, c, spec, 'headers')
    elif name in ('cookie', 'cookies'):
        pairs_of(x, m, c, spec, 'cookies')
    elif name in ('contentType', 'accept'):
        consts = [content_type_constant(m, src_text(x, m, p, q)) for p, q in A]
        if name == 'accept' and len(A) > 1 and all(consts):  # accept(ContentType.JSON, ContentType.XML): one header, every media type
            value = [{'expr': ', '.join(src_text(x, m, p, q) for p, q in A), 'sends': ','.join(t for k in consts for t in REST_ASSURED_CONTENT_TYPES[k])}]
        else:
            value = with_media(m, vals(0), accept=name == 'accept')
        spec['headers'].append(([{'str': 'Content-Type' if name == 'contentType' else 'Accept'}], value))
    elif name == 'body':
        spec['body'].append(src_text(x, m, A[0][0], A[-1][1]) if A else '')
    elif name in SPEC_PARAMS:
        pairs_of(x, m, c, spec, 'params', SPEC_PARAMS[name])
    elif name == 'preemptive':
        state['preemptive'] = True
    elif name in AUTH_NAMES:
        user = f" user {vals_text(x, vals(0))}" if name in ('basic', 'digest', 'ntlm', 'form') and A else ''
        spec['auth'].append(('preemptive ' if state.get('preemptive') else '') + name + user + (' secret ***' if A else ''))
    elif name in ('spec', 'specification') and A and depth < 4:
        p, q = A[0]
        if q - p == 1 and m.cls.jfile.toks[p].kind == 'id':
            gather_var(x, m, m.cls.jfile.toks[p].text, ln, spec, depth + 1)
        else:
            tc = chain_maps(m)[0].get(q - 1)
            if tc:
                gather_spec(x, m, call_chain(m, tc), None, spec, depth + 1)
    elif name in ('given', 'with', 'when', 'and', 'that', 'auth'):
        pass
    else:
        chains = filter_calls(x, m, *A[0], ln) if name == 'filter' and len(A) == 1 else []
        if chains:  # a filter: the project methods it calls, through the functional-interface dispatch
            label = src_text(x, m, *A[0]) if len(src_text(x, m, *A[0])) <= 40 else '(lambda)'
            spec['misc'] += [f"filter {label} → {' → '.join(ch)}" for ch in chains]
        else:
            spec['misc'].append(f"{name}({', '.join(src_text(x, m, p, q) for p, q in A)})")


def gather_spec(x, m, chain, v_call, spec, depth, skip_var=None):
    """the request facts of the chain that builds a request specification, through the helper that returns one, the
    variable or the field that holds one"""
    first = chain[0] if chain else v_call
    members = list(chain)
    T = m.cls.jfile.toks
    if first['recv_toks'] is None:
        if first['name'] not in ('given', 'with', 'when', 'expect') and first is not v_call:
            tg = resolve_call(x, m, first)
            if tg and depth < 4:
                spec_of_method(x, tg[0], spec, depth + 1)
            members = members[1:]
    else:
        s_, e_ = first['recv_toks']
        text = one_line(m.cls.jfile.text(s_, e_)).replace('this.', '')
        if re.fullmatch(r'[A-Za-z_$][\w$]*', text) and text != skip_var and not text[:1].isupper() and depth < 4:
            gather_var(x, m, text, first['line'], spec, depth + 1)
    state = {}
    for c in members:
        if c is not v_call:
            before = {k: len(spec[k]) for k in TAGGED}
            apply_member(x, m, c, spec, depth, state)
            tag_conditions(m, c, spec, before)


def in_lambda(T, start, idx):
    """the token at `idx` is inside the block of a lambda (`-> { … }`) within the method body that starts at `start`"""
    depth = 0
    for i in range(idx - 1, start, -1):
        if T[i].text == '}':
            depth += 1
        elif T[i].text == '{':
            if depth == 0 and T[i - 1].text == '->':
                return True
            depth = max(0, depth - 1)
    return False


def spec_of_method(x, t, spec, depth):
    """the request facts of the specification a project method returns"""
    by_end, _ = chain_maps(t)
    for line, _, (p, q) in t.facts['returns']:
        T = t.cls.jfile.toks
        if in_lambda(T, t.body[0], p - 1):
            continue
        if q - p == 1 and T[p].kind == 'id':
            gather_var(x, t, T[p].text, line, spec, depth)
        elif by_end.get(q - 1):
            gather_spec(x, t, call_chain(t, by_end[q - 1]), None, spec, depth)


def gather_var(x, m, name, line, spec, depth):
    """the request facts of a variable that holds a specification: its initialisers and reassignments in order; a
    parameter's arguments at the call sites; a field's initialiser and assignments"""
    by_end, _ = chain_maps(m)
    inits = [(ln, r) for ln, r in m.facts['local_inits'].get(name, []) if ln <= line]
    if inits:
        for ln, (p, q) in inits:
            tc = by_end.get(q - 1)
            if tc and depth < 6:
                gather_spec(x, m, call_chain(m, tc), None, spec, depth, skip_var=name)
        return
    idx = next((i for i, p in enumerate(m.params) if p[1] == name), None)
    if idx is not None:
        for caller, cc in get_sites(x).get(m.key, []):
            if idx < len(cc['arg_toks']) and depth < 4:
                p, q = cc['arg_toks'][idx]
                tc = chain_maps(caller)[0].get(q - 1)
                if tc:
                    gather_spec(x, caller, call_chain(caller, tc), None, spec, depth + 1)
        return
    fl = field_of(x, m.cls, name)
    if fl and depth < 4:
        if fl.init:
            pm = next((p for p in x.init_pms[fl.cls.key] if p.name == f"<field {name}>"), None)
            tc = chain_maps(pm)[0].get(fl.init[1] - 1) if pm else None
            if tc:
                gather_spec(x, pm, call_chain(pm, tc), None, spec, depth + 1)
        for mm, p, q, ln in field_assignments(x, fl.cls, name):
            tc = chain_maps(mm)[0].get(q - 1)
            if tc:
                gather_spec(x, mm, call_chain(mm, tc), None, spec, depth + 1)


def new_entry(kind, m, c, verb=None):
    return {'kind': kind, 'm': m, 'owner': m, 'line': c['line'], 'call': c, 'verb': verb, 'path': [], 'url': [], 'pathParams': [], 'spec': new_spec(),
            'expect': {'status': [], 'body': [], 'headers': [], 'time': [], 'other': []}, 'extract': [], 'via': [], 'returned': False, 'returns_status': False,
            'sent': [], 'client': [], 'inside': None, 'checks': []}


def is_rest_verb(x, m, V, chain):
    if V['recv_toks']:
        rt = type_name(expr_type(x, m, *V['recv_toks'], V['line']))
        if rt in REST_RECV:
            return True
        return not rt and any(c['name'] in ('given', 'when') for c in chain)
    return not method_named(x, m.cls, V['name']) and static_owner(x, m, V['name'])[0] == 'RestAssured'


def phase_after(phase, c):
    """the response phase after call `c` of a chain: `then()` and `assertThat()` validate, `extract()` reads"""
    return {'then': 'validate', 'assertThat': 'validate', 'extract': 'extract'}.get(c['name'], phase)


def apply_after(x, e, m, c, phase):
    """a call on a response (or a connection) as the check or the read it is"""
    A, ln = c['arg_toks'], c['line']
    text = f"{c['name']}({', '.join(src_text(x, m, p, q) for p, q in A)})"
    name = c['name']
    if e['kind'] == 'urlconn' and name.startswith(('set', 'add')) or e['kind'] == 'urlconn' and name in ('getOutputStream',):
        if name == 'setRequestMethod' and A:
            e['verb'] = resolve_values(x, m, *A[0], ln)
        elif name in ('setRequestProperty', 'addRequestProperty') and len(A) == 2:
            e['spec']['headers'].append((resolve_values(x, m, *A[0], ln), resolve_values(x, m, *A[1], ln)))
        elif name == 'getOutputStream':
            e['spec']['body'].append('written to getOutputStream()')
        else:
            e['spec']['misc'].append(text)
        return
    if phase == 'validate':
        if name in ('then', 'assertThat', 'and', 'using', 'spec', 'rootPath', 'extract'):
            return
        if name != 'log':
            e['checks'].append((ln, 'then().' + text))
        if name == 'statusCode':
            e['expect']['status'].append(Checked(src_text(x, m, A[0][0], A[-1][1]) if A else '', m, 'then'))
        elif name in ('header', 'headers', 'cookie', 'cookies', 'contentType'):
            e['expect']['headers'].append(text)
        elif name == 'body':
            e['expect']['body'].append(text)
        elif name == 'time':
            e['expect']['time'].append(text)
        elif name != 'log':
            e['expect']['other'].append(text)
        return
    if name in ('then', 'extract', 'assertThat', 'and', 'using'):
        return
    e['extract'].append(text)


def http_entries(x, m):
    f = m.facts
    if 'http' in f:
        return f['http']
    if f.get('http_busy'):
        return []
    with symbolic(x, m):
        return read_http_entries(x, m)


def read_http_entries(x, m):
    """every HTTP call of a method: REST Assured, `java.net.http`, `HttpURLConnection` - with the request facts of its
    chain, a specification a helper hands over included, what the chain after it expects and reads, and the HTTP calls of
    every project method this one calls, carried with the values this method passes"""
    f = m.facts
    if 'http' in f:
        return f['http']
    if f.get('http_busy'):
        return []
    f['http_busy'] = True
    calls, by_end, ents, by_call = f['calls'], chain_maps(m)[0], [], {}
    T = m.cls.jfile.toks
    for V in calls:
        if V['name'] in REST_VERBS:
            chain = call_chain(m, V)[:-1]
            if not is_rest_verb(x, m, V, chain):
                continue
            e = new_entry('rest', m, V, V['name'].upper() if V['name'] != 'request' else None)
            A, k = V['arg_toks'], 0
            if V['name'] == 'request':
                e['verb'] = [{'expr': src_text(x, m, *A[0])}] if A else None
                k = 1
            if len(A) > k:
                e['path'] = resolve_values(x, m, *A[k], V['line'])
                e['pathParams'] = [src_text(x, m, p, q) for p, q in A[k + 1:]]
            gather_spec(x, m, chain, V, e['spec'], 0)
            strip_enclosing(e['spec'], m, V)
            if not e['spec']['base'] and getattr(x, 'rest_defaults', {}).get('base'):
                e['spec']['base'] = x.rest_defaults['base']
            ents.append(e)
            by_call[V['i']] = e
        elif V['name'] == 'newBuilder' and V['recv'] in ('HttpRequest', 'java.net.http.HttpRequest'):
            chain = [V] + chain_after(m, V)
            e = new_entry('jdk', m, V, 'GET')
            if V['arg_toks']:
                e['url'] = resolve_values(x, m, *V['arg_toks'][0], V['line'])
            for c in chain[1:]:
                A, nm = c['arg_toks'], c['name']
                if nm == 'uri' and A:
                    e['url'] = resolve_values(x, m, *A[0], c['line'])
                elif nm in ('GET', 'DELETE', 'HEAD'):
                    e['verb'] = nm
                elif nm in ('POST', 'PUT', 'PATCH'):
                    e['verb'] = nm
                    e['spec']['body'].append(src_text(x, m, *A[0]) if A else '')
                elif nm == 'method' and A:
                    e['verb'] = [{'expr': src_text(x, m, *A[0])}] if not resolve_values(x, m, *A[0], c['line']) else resolve_values(x, m, *A[0], c['line'])
                    if len(A) > 1:
                        e['spec']['body'].append(src_text(x, m, *A[1]))
                elif nm in ('header', 'setHeader'):
                    pairs_of(x, m, c, e['spec'], 'headers')
                elif nm == 'headers':
                    pairs_of(x, m, c, e['spec'], 'headers')
                elif nm != 'build':
                    e['spec']['misc'].append(f"{nm}({', '.join(src_text(x, m, p, q) for p, q in A)})")
            ents.append(e)
            by_call[chain[-1]['i']] = e
        elif V['name'] == 'openConnection' and V['recv_toks']:
            e = new_entry('urlconn', m, V, 'GET')
            e['url'] = resolve_values(x, m, *V['recv_toks'], V['line'])
            ents.append(e)
            by_call[V['i']] = e
    for e in ents:  # a call made in a lambda handed to a project method: `retry(() -> …)`
        e['inside'] = inside_lambda(x, m, e['call']['i'])
    for c in calls:  # the HTTP calls of a project method this one calls, whatever it returns; the response a helper hands back is continued by the calls that follow
        if c['i'] in by_call:
            continue
        for t in resolve_call(x, m, c):
            if t is m:
                continue
            cand = [r for r in http_entries(x, t) if r['kind'] != 'spec']
            cont = [r for r in cand if (r['returned'] and type_name(t.ret) in RESPONSE_TYPES) or (r['returns_status'] and type_name(t.ret) in STATUS_TYPES)][:1]
            for r in cand:
                spec = carry_spec(x, r['spec'], t, c, m)
                e = {**r, 'm': m, 'line': c['line'], 'call': c, 'via': [t.label] + r['via'], 'returned': False, 'returns_status': r['returns_status'] and r in cont and type_name(t.ret) in STATUS_TYPES,
                     'expect': {k: list(v) for k, v in r['expect'].items()}, 'extract': [], 'carried': True, 'root': r.get('root', r), 'checks': [], 'spec': spec, 'inside': None,
                     'path': bind_values(x, r['path'], t, c, m), 'url': bind_values(x, r['url'], t, c, m), 'pathParams': bind_texts(x, r['pathParams'], t, c, m)}
                ents.append(e)
                if r in cont:
                    by_call[c['i']] = e
    var_entries = {}

    def anchor(cc):
        chain = call_chain(m, cc)
        for k, c in enumerate(chain):
            if c['i'] in by_call:
                return by_call[c['i']], chain[k + 1:], 'resp'
        root = chain[0]
        if root['recv_toks'] and root['recv_toks'][1] - root['recv_toks'][0] in (1, 3):
            s_, e_ = root['recv_toks']
            nm = T[e_ - 1].text
            if T[e_ - 1].kind == 'id' and nm in var_entries and (e_ - s_ == 1 or T[s_].text == 'this'):
                return var_entries[nm][0], chain, var_entries[nm][1]
        return None

    def link_vars():
        for name, inits in f['local_inits'].items():
            for ln, (p, q) in inits:
                tc = by_end.get(q - 1)
                r = anchor(tc) if tc else None
                if r:
                    ph = r[2]
                    for c in r[1]:
                        ph = phase_after(ph, c)
                    var_entries[name] = (r[0], ph)
    link_vars()
    for c in calls:  # sends: the request value and the client's settings
        if c['name'] in ('send', 'sendAsync') and c['recv_toks'] and type_name(expr_type(x, m, *c['recv_toks'], c['line'])) == 'HttpClient' and c['arg_toks']:
            p, q = c['arg_toks'][0]
            tc = by_end.get(q - 1)
            r = anchor(tc) if tc else None
            if not r and q - p == 1 and T[p].text in var_entries:
                r = (var_entries[T[p].text][0], [], 'resp')
            if r:
                e = r[0]
                by_call[c['i']] = e
                e['sent'].append(f"{c['name']}@{c['line']} {', '.join(src_text(x, m, p2, q2) for p2, q2 in c['arg_toks'][1:])}".strip())
                s_, e_ = c['recv_toks']
                src = [(ln, rng) for ln, rng in f['local_inits'].get(T[s_].text, [])] if e_ - s_ == 1 else [(c['line'], (s_, e_))]
                for ln, (p2, q2) in src[-1:]:
                    tc2 = by_end.get(q2 - 1)
                    if tc2:
                        e['client'] += [f"{cc['name']}({', '.join(src_text(x, m, pa, qa) for pa, qa in cc['arg_toks'])})"
                                        for cc in call_chain(m, tc2) if cc['name'] not in ('newBuilder', 'newHttpClient', 'build')]
    link_vars()
    for cc in calls:  # what follows a response or a connection
        r = anchor(cc)
        if r and r[1] and r[1][-1] is cc:
            ph = r[2]
            for c in r[1][:-1]:
                ph = phase_after(ph, c)
            apply_after(x, r[0], m, cc, ph)
    for ac in f['asserts']:  # an assertion on a status getter, the other argument the expected status
        A = ac['arg_toks']
        for j, (p, q) in enumerate(A[:2]):
            if q - p == 1 and T[p].kind == 'id' and f['local_inits'].get(T[p].text):
                p, q = f['local_inits'][T[p].text][-1][1]
            tc = by_end.get(q - 1)
            r = anchor(tc) if tc else None
            if not r:
                continue
            e, after = r[0], r[1]
            if (after and after[-1] is tc and tc['name'] in STATUS_GETTERS) or (not after and e.get('returns_status')):
                if len(A) > 1:
                    o = A[1 - j]
                    e['expect']['status'].append(Checked(src_text(x, m, *o), m, 'assertion'))
                else:
                    nx = chain_after(m, ac)
                    if nx and nx[0]['arg_toks']:
                        e['expect']['status'].append(Checked(f"{nx[0]['name']}({src_text(x, m, *nx[0]['arg_toks'][0])})", m, 'assertion'))
    for e in ents:
        for k in ('status', 'body', 'headers', 'time', 'other'):
            e['expect'][k] = uniq_checked(e['expect'][k]) if k == 'status' else uniq(e['expect'][k])
        e['extract'] = uniq(e['extract'])
    for line, text, (p, q) in f['returns']:  # an entry the method returns, or the status it returns
        if q - p == 1 and T[p].kind == 'id' and T[p].text in var_entries:
            var_entries[T[p].text][0]['returned'] = True
            continue
        tc = by_end.get(q - 1)
        r = anchor(tc) if tc else None
        if r:
            r[0]['returned'] = True
            if r[1] and r[1][-1] is tc and tc['name'] in STATUS_GETTERS:
                r[0]['returns_status'] = True
    if type_name(m.ret) in ('RequestSpecification', 'RequestSender'):  # the specification this method builds, for its callers to complete
        spec = new_spec()
        spec_of_method(x, m, spec, 0)
        if any(spec[k] for k in ('base', 'basePath', 'port', 'headers', 'cookies', 'params', 'auth', 'body', 'misc', 'expect')):
            e = new_entry('spec', m, {'line': m.line})
            e['spec'] = spec
            ents.append(e)
    f['http'] = sorted(ents, key=lambda e: e['line'])
    f['http_busy'] = False
    return f['http']


def rest_defaults(x):
    """`RestAssured.baseURI = …;` and its siblings: the defaults of every specification"""
    out = collections.defaultdict(list)
    for m in x.methods:
        T = m.cls.jfile.toks
        if not m.body:
            continue
        for i in range(m.body[0] + 1, m.body[1]):
            if T[i].text in ('baseURI', 'basePath', 'port') and T[i - 1].text == '.' and T[i - 2].text == 'RestAssured' and T[i + 1].text == '=':
                e = i + 2
                while T[e].text != ';':
                    e += 1
                out[{'baseURI': 'base'}.get(T[i].text, T[i].text)] += resolve_values(x, m, i + 2, e, T[i].line)
    return out


def http_label(x, e):
    verb = e['verb']
    return verb if isinstance(verb, str) else ' | '.join(x.mask(value_plain(v) or '') if 'str' in v else x.vtext(v) for v in verb) if verb else '?'


def http_url(x, e):
    return vals_text(x, e['path'] if e['kind'] == 'rest' else e['url'])


def status_text(x, vals, by=False):
    """expected statuses as written; `by`: each with the method that checks it and how (`200 (BookerApiClient.getBooking then, T.t assertion)`),
    a status checked in several places once"""
    if not by:
        return ', '.join(x.safe(s) for s in vals)
    groups = collections.OrderedDict()
    for s in vals:
        o = getattr(s, 'owner', None)
        groups.setdefault(str(s), []).append(f"{o.label} {s.how}" if o else None)
    return '; '.join(f"{x.safe(s)}" + (f" ({', '.join(uniq([w for w in ws if w]))})" if any(ws) else '') for s, ws in groups.items())


def carried_text(x, e):
    """an HTTP call of a project method this one calls, as the caller's card prints it: the call, what it expects, the values this
    call passes for the callee's parameters, what the caller reads from the response"""
    sp, ex = e['spec'], e['expect']
    owner = e['owner']
    head = f"{e['line']} via {' > '.join(e['via'])} ({owner.id}): {http_label(x, e)} {http_url(x, e)}"
    if e['kind'] == 'rest' and e['pathParams']:
        head += f" path parameters [{', '.join(e['pathParams'])}]"
    exp = []
    if ex['status']:
        exp.append('status ' + status_text(x, ex['status'], True))
    for k, label in (('body', 'body'), ('headers', 'headers'), ('time', 'time'), ('other', '')):
        if ex[k]:
            exp.append((label + ' ' if label else '') + ', '.join(x.safe(s) for s in ex[k]))
    if exp:
        head += ' — expects ' + '; '.join(exp)
    parts = [head]
    for item in sp['params']:
        parts.append(setting_text(x, item, f"{item[0]} parameter", vals_text(x, item[1]), vals_text(x, item[2]) if item[2] is not None else None))
    for key, label in (('headers', 'header'), ('cookies', 'cookie')):
        for item in sp[key]:
            if getattr(item, 'off', None) or getattr(item, 'bound', False):
                parts.append(setting_text(x, item, label, vals_text(x, item[0]), vals_text(x, item[1]) if item[1] is not None else None))
    if e['extract']:
        parts.append('reads ' + ', '.join(x.safe(s) for s in e['extract']))
    return '; '.join(parts)


def http_text(x, e):
    """one HTTP call as the card prints it"""
    if e.get('carried'):
        return carried_text(x, e)
    sp = e['spec']
    parts = [f"{e['line']} request specification returned" if e['kind'] == 'spec' else f"{e['line']} {http_label(x, e)} {http_url(x, e)}"]
    if e['kind'] == 'rest' and e['pathParams']:
        parts[0] += f" path parameters [{', '.join(e['pathParams'])}]"
    if sp['base']:
        parts.append('base ' + vals_text(x, sp['base']))
    if sp['basePath']:
        parts.append('basePath ' + vals_text(x, sp['basePath']))
    if sp['port']:
        parts.append('port ' + vals_text(x, sp['port']))
    for item in sp['headers']:
        parts.append(setting_text(x, item, 'header', vals_text(x, item[0]), vals_text(x, item[1]) if item[1] is not None else None))
    for item in sp['cookies']:
        parts.append(setting_text(x, item, 'cookie', vals_text(x, item[0]), vals_text(x, item[1]) if item[1] is not None else None))
    for item in sp['params']:
        parts.append(setting_text(x, item, f"{item[0]} parameter", vals_text(x, item[1]), vals_text(x, item[2]) if item[2] is not None else None))
    for key, label in (('auth', 'auth'), ('body', 'body'), ('misc', 'with'), ('expect', 'expects')):
        for item in sp[key]:
            parts.append(setting_text(x, item, label, x.safe(item)))
    ex = e['expect']
    if ex['status']:
        parts.append('expects status ' + ', '.join(x.safe(s) for s in ex['status']))
    for k, label in (('body', 'body'), ('headers', 'headers'), ('time', 'time'), ('other', '')):
        if ex[k]:
            parts.append('expects ' + (label + ' ' if label else '') + ', '.join(x.safe(s) for s in ex[k]))
    if e['extract']:
        parts.append('reads ' + ', '.join(x.safe(s) for s in e['extract']))
    if e['client']:
        parts.append('client ' + ', '.join(x.safe(s) for s in e['client']))
    if e['sent']:
        parts.append('sent ' + '; '.join(x.safe(s) for s in e['sent']))
    for n in sp['notes']:
        parts.append(n)
    if e['inside']:
        parts.append(f"inside {e['inside'][0]} ({e['inside'][1].label} {e['inside'][1].id})")
    if e['via']:
        parts.append('via ' + ' > '.join(e['via']))
    return '; '.join(parts)


def http_endpoints(x):
    """{base text: {(verb, path text): {'entries': [...], 'methods': {...}, 'status': [...]}}} over the whole source"""
    out = collections.OrderedDict()
    for m in x.methods:
        for e in http_entries(x, m):
            if e['kind'] == 'spec':
                continue
            r = e.get('root', e)  # a carried call belongs to the endpoint its own call makes, whatever the values its caller passes
            base = vals_text(x, r['spec']['base']) if r['spec']['base'] else '(no base URI set)' if r['kind'] == 'rest' else '(absolute URL)'
            grp = out.setdefault(base, {'vals': r['spec']['base'], 'endpoints': collections.OrderedDict()})
            ep = grp['endpoints'].setdefault((http_label(x, r), http_url(x, r)), {'entries': [], 'methods': collections.OrderedDict(), 'status': []})
            ep['entries'].append(e)
            ep['methods'][m.key] = (m, e['line'])
            ep['status'] = uniq_checked(ep['status'] + e['expect']['status'])
    return out


# ------------------------------------------------------------------------------------------------ database calls

def split_top(text, sep=','):
    """a text split at `sep` outside parentheses and quotes"""
    out, depth, cur, q = [], 0, '', None
    for ch in text:
        if q:
            cur += ch
            q = None if ch == q else q
            continue
        if ch in '\'"`':
            q = ch
        elif ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        elif ch == sep and depth == 0:
            out.append(cur)
            cur = ''
            continue
        cur += ch
    out.append(cur)
    return out


def strip_sql(text):
    return re.sub(r'\s+', ' ', re.sub(r'--[^\n]*|/\*.*?\*/', ' ', text, flags=re.S)).strip()


def sql_tables(text):
    """the tables a statement names, in order"""
    t = re.sub(r"'(?:[^']|'')*'", "''", strip_sql(text))
    ident = r'[`"\[]?[\w.${}]+[`"\]]?'
    out = []
    for mm in re.finditer(r'\b(?:INTO|UPDATE|TABLE|TRUNCATE|JOIN|ON\s+TABLE)\s+(?:IF\s+(?:NOT\s+)?EXISTS\s+|ONLY\s+)?(' + ident + ')', t, re.I):
        out.append(mm.group(1))
    for mm in re.finditer(r'\bINDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?[\w.]+\s+ON\s+(' + ident + ')', t, re.I):
        out.append(mm.group(1))
    for mm in re.finditer(r'\bFROM\s+([^()]*?)(?=\bWHERE\b|\bGROUP\b|\bORDER\b|\bHAVING\b|\bLIMIT\b|\bUNION\b|\bJOIN\b|\bON\b|\)|;|$)', t, re.I):
        for piece in mm.group(1).split(','):
            w = piece.strip().split(' ')[0]
            if w:
                out.append(w)
    names = []
    for n in out:
        n = n.strip('`"[]')
        if n and n.upper() not in ('SELECT', 'DUAL', 'SET', 'VALUES') and n.lower() not in [k.lower() for k in names]:
            names.append(n)
    return names


def sql_verb(text):
    mm = re.match(r'\s*(?:--[^\n]*\n\s*|/\*.*?\*/\s*)*([A-Za-z]+)', text, re.S)
    return mm.group(1).upper() if mm else '?'


def parse_ddl(text):
    """(table, [column definitions], [table constraints]) of a CREATE TABLE statement, None for any other"""
    t = strip_sql(text)
    mm = re.match(r'CREATE\s+(?:\w+\s+)*?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([`"\[]?[\w.]+[`"\]]?)\s*\((.*)\)[^)]*$', t, re.I)
    if not mm:
        return None
    cols, cons = [], []
    for piece in split_top(mm.group(2)):
        piece = piece.strip()
        if piece:
            (cons if re.match(r'(?:PRIMARY|FOREIGN|UNIQUE|CONSTRAINT|CHECK|INDEX|KEY|FULLTEXT)\b', piece, re.I) else cols).append(piece)
    return mm.group(1).strip('`"[]'), cols, cons


def sql_inserts(text):
    """(table, columns or None, rows) of an INSERT … VALUES statement, None for any other"""
    t = strip_sql(text)
    mm = re.match(r'INSERT\s+INTO\s+([`"\[]?[\w.]+[`"\]]?)\s*(\(([^)]*)\))?\s*VALUES\s*(.*)$', t, re.I)
    if not mm:
        return None
    rows = []
    for g in re.finditer(r'\(((?:[^()\']|\'(?:[^\']|\'\')*\')*)\)', mm.group(4)):
        rows.append([c.strip().strip("'") if c.strip().startswith("'") else c.strip() for c in split_top(g.group(1))])
    return mm.group(1).strip('`"[]'), [c.strip() for c in mm.group(3).split(',')] if mm.group(3) else None, rows


def split_sql(text):
    """(statement text, first line) of each statement of a SQL script: split at `;` outside quotes and comments"""
    out, cur, i, line, start = [], '', 0, 1, 1
    while i < len(text):
        ch = text[i]
        if text.startswith('--', i):
            j = text.find('\n', i)
            j = len(text) if j < 0 else j
            cur += text[i:j]
            i = j
            continue
        if text.startswith('/*', i):
            j = text.find('*/', i + 2)
            j = len(text) if j < 0 else j + 2
            line += text.count('\n', i, j)
            cur += text[i:j]
            i = j
            continue
        if ch in '\'"`':
            j = i + 1
            while j < len(text) and not (text[j] == ch and text[j + 1:j + 2] != ch):
                j += 2 if text[j] == ch else 1
            cur += text[i:j + 1]
            line += text.count('\n', i, j + 1)
            i = j + 1
            continue
        if ch == ';':
            if strip_sql(cur):
                out.append((cur.strip(), start))
            cur, start = '', line
            i += 1
            continue
        if ch == '\n':
            line += 1
            if not cur.strip():
                start = line
        cur += ch
        i += 1
    if strip_sql(cur):
        out.append((cur.strip(), start))
    fixed = []
    for stmt, ln in out:  # the first line of a statement is the line of its first word, not of the comments above it
        lead = len(stmt) - len(re.sub(r'^(?:\s*--[^\n]*\n|\s*/\*.*?\*/)*\s*', '', stmt, flags=re.S))
        fixed.append((stmt, ln + stmt.count('\n', 0, lead)))
    return fixed


def sql_files(x):
    """the SQL scripts of the source: each statement with its verb, tables, columns and seed rows"""
    if not hasattr(x, 'sqlfiles'):
        x.sqlfiles = []
        for f in x.kinds['sql']:
            sts = []
            for text, ln in split_sql(x.read(f)):
                d, ins = parse_ddl(text), sql_inserts(text)
                sts.append({'text': strip_sql(text), 'line': ln, 'verb': sql_verb(text), 'tables': sql_tables(text), 'ddl': d, 'insert': ins})
            x.sqlfiles.append({'file': f, 'id': stable_id(f"sqlfile::{f}"), 'statements': sts, 'readBy': []})
        for sf in x.sqlfiles:  # which method reads each file: the callee that receives its path, else the method that names it
            for m in x.methods:
                for c in m.facts['calls'] + m.facts['news']:
                    for k, v in enumerate(c.get('arg_values') or []):
                        if v and 'str' in v and v['str'].lower().endswith('.sql') and resource_file(x, v['str'], m.cls.file) == sf['file']:
                            tg = resolve_call(x, m, c) if 'name' in c else []
                            for r in (tg or [m]):
                                if (r, c['line'], m) not in sf['readBy']:
                                    sf['readBy'].append((r, c['line'], m))
    return x.sqlfiles


def sql_reads(x, m):
    return [sf for sf in sql_files(x) if any(r is m for r, _, _ in sf['readBy'])]


def sql_events(x, m):
    """the JDBC statements, connections and transaction calls of a method"""
    f = m.facts
    if 'sql' in f:
        return f['sql']
    calls, by_end = f['calls'], chain_maps(m)[0]
    T = m.cls.jfile.toks
    stmts, conns, tx, rs_free = [], [], [], []
    st_by_call, st_by_var, rs_by_var = {}, collections.defaultdict(list), collections.defaultdict(list)

    def typed(c, *names):
        return bool(c['recv_toks']) and type_name(expr_type(x, m, *c['recv_toks'], c['line'])) in names

    def var_of(c):
        for name, inits in f['local_inits'].items():
            for ln, (p, q) in inits:
                if p <= c['i'] < q:
                    return name
        return None

    def new_stmt(c, sql, mode):
        s = {'line': c['line'], 'sql': sql, 'mode': mode, 'exec': [], 'binds': [], 'keys': False, 'reads': [], 'batch': False, 'm': m}
        stmts.append(s)
        return s
    for c in calls:
        nm = c['name']
        if nm in ('prepareStatement', 'prepareCall') and c['recv_toks'] and not resolve_call(x, m, c) and c['arg_toks']:
            s = new_stmt(c, resolve_values(x, m, *c['arg_toks'][0], c['line']), 'prepared' if nm == 'prepareStatement' else 'callable')
            if len(c['args']) > 1 and re.search(r'RETURN_GENERATED_KEYS|String\s*\[|int\s*\[', c['args'][1]):
                s['keys'] = True
            st_by_call[c['i']] = s
            v = var_of(c)
            if v:
                st_by_var[v].append((c['line'], s))
        elif nm == 'createStatement' and typed(c, 'Connection'):
            st_by_call[c['i']] = {'holder': True}
            v = var_of(c)
            if v:
                st_by_var[v].append((c['line'], {'holder': True}))
        elif nm == 'getConnection' and (typed(c, 'DriverManager', 'DataSource', 'HikariDataSource') or (c['recv'] == '' and static_owner(x, m, nm)[0] == 'DriverManager')):
            conns.append({'line': c['line'], 'm': m, 'call': c, 'kind': 'DriverManager' if 'DriverManager' in (c['recv'] or 'DriverManager') else 'DataSource',
                          'args': [resolve_values(x, m, p, q, c['line']) for p, q in c['arg_toks']]})
        elif nm in TX_CALLS and typed(c, 'Connection'):
            tx.append(f"{nm}({', '.join(src_text(x, m, p, q) for p, q in c['arg_toks'])})@{c['line']}")

    def stmt_of(c):
        chain = call_chain(m, c)
        for k, cc in enumerate(chain):
            if cc['i'] in st_by_call and cc is not c:
                return st_by_call[cc['i']]
        r = c['recv_toks']
        name = T[r[0]].text if r and r[1] - r[0] == 1 else T[r[0] + 2].text if r and r[1] - r[0] == 3 and T[r[0]].text == 'this' else None
        hit = [s for ln, s in st_by_var.get(name, []) if ln <= c['line']]
        return hit[-1] if hit else None
    for c in calls:
        nm = c['name']
        s = stmt_of(c) if c['recv_toks'] else None
        if not s:
            continue
        if s.get('holder'):
            if nm in EXEC_CALLS + ('addBatch',) and c['arg_toks']:
                ns = new_stmt(c, resolve_values(x, m, *c['arg_toks'][0], c['line']), 'statement')
                ns['exec'].append(f"{nm}@{c['line']}")
                ns['batch'] = nm == 'addBatch'
                v = var_of(c)
                if v and nm == 'executeQuery':
                    rs_by_var[v].append((c['line'], ns))
            continue
        if nm in EXEC_CALLS or nm == 'addBatch':
            s['exec'].append(f"{nm}@{c['line']}")
            s['batch'] = s['batch'] or nm in ('addBatch', 'executeBatch', 'executeLargeBatch')
            v = var_of(c)
            if v and nm == 'executeQuery':
                rs_by_var[v].append((c['line'], s))
        elif nm == 'getGeneratedKeys':
            s['keys'] = True
            v = var_of(c)
            if v:
                rs_by_var[v].append((c['line'], s))
        elif re.match(r'set[A-Z]\w*$', nm) and len(c['arg_toks']) >= 2 and nm not in ('setFetchSize', 'setQueryTimeout', 'setMaxRows'):
            s['binds'].append((src_text(x, m, *c['arg_toks'][0]), src_text(x, m, c['arg_toks'][1][0], c['arg_toks'][-1][1]), resolve_values(x, m, *c['arg_toks'][1], c['line']), nm, c['line']))
    for c in calls:  # result reads: by column name or index
        if c['name'] in RS_READS and c['arg_toks'] and c['recv_toks']:
            r = c['recv_toks']
            item = f"{c['name']}({src_text(x, m, *c['arg_toks'][0])})"
            hit = [s for ln, s in rs_by_var.get(T[r[0]].text if r[1] - r[0] == 1 else None, []) if ln <= c['line']]
            if hit:
                hit[-1]['reads'].append(item)
            elif typed(c, 'ResultSet'):
                rs_free.append(item)
    f['sql'] = {'statements': stmts, 'connections': conns, 'tx': tx, 'free_reads': rs_free, 'files': sql_reads(x, m)}
    return f['sql']


def stmt_plain(s):
    """a statement's text: its first value, the run-time parts as `{{name}}`"""
    return value_plain(s['sql'][0]) if s['sql'] else ''


def stmt_values(s):
    """the (text, value) of each form a statement takes whose text is in the source: a table name handed in as a parameter
    gives one per value"""
    return [(value_plain(v), v) for v in s['sql'] if ('str' in v or 'template' in v) and SQL_LITERAL.match((value_plain(v) or '') + ' ')]


def stmt_runtime(s):
    """a statement whose text is not in the source: no value of it starts with a SQL verb"""
    return not any(('str' in v or 'template' in v) and SQL_LITERAL.match((value_plain(v) or '') + ' ') for v in s['sql'])


def stmt_text(x, s, files):
    """one statement as the card prints it"""
    txt = stmt_plain(s)
    parts = [f"{s['line']} {sql_verb(txt) if not stmt_runtime(s) else 'SQL'} {' '.join(sql_tables(txt))}".rstrip() + ' ' + vals_text(x, s['sql'])]
    parts.append(s['mode'] + (' with generated keys' if s['keys'] else '') + ('; batch' if s['batch'] else ''))
    if s['exec']:
        parts.append('runs ' + ', '.join(s['exec']))
    if s['binds']:
        parts.append('params ' + ', '.join(f"{i} {setter} = {x.safe(e)}" for i, e, v, setter, ln in s['binds']))
    if s['reads']:
        parts.append('reads ' + ', '.join(x.safe(r) for r in s['reads']))
    if stmt_runtime(s) and files:
        parts.append('statements of ' + ', '.join(sf['file'] for sf in files))
    return '; '.join(parts)


def conn_text(x, c):
    A = c['args']
    parts = [f"{c['line']} {c['kind']}.getConnection"]
    if c['kind'] == 'DriverManager' and A:
        parts.append('url ' + vals_text(x, A[0]))
        if len(A) > 1:
            parts.append('user ' + vals_text(x, A[1]))
        if len(A) > 2:
            parts.append('password from ' + password_source(x, A[2]))
    return '; '.join(parts)


def password_source(x, vs):
    """where a password value comes from, never the value: a configuration key, a literal, a run-time value"""
    out = []
    for v in vs:
        if v.get('config'):
            out.append(f"config key {v['config']}")
        elif 'str' in v:
            out.append('a literal (masked)')
        else:
            out.append(x.safe(value_plain(v)))
    return ' | '.join(uniq(out)) or 'nothing'


def db_tables(x):
    """{table: {'ddl': [(file or method, line, columns, constraints)], 'inserts': [...], 'statements': {text: {...}}}} over the whole source"""
    tables = collections.OrderedDict()
    key = lambda n: tables.setdefault(n.lower(), {'name': n, 'ddl': [], 'seed': [], 'statements': collections.OrderedDict()})
    for sf in sql_files(x):
        for s in sf['statements']:
            if s['ddl']:
                key(s['ddl'][0])['ddl'].append((sf['file'], s['line'], s['ddl'][1], s['ddl'][2]))
            if s['insert']:
                key(s['insert'][0])['seed'].append((sf['file'], s['line'], s['insert'][1], s['insert'][2]))
    for m in x.methods:
        for s in sql_events(x, m)['statements']:
            for txt, val in stmt_values(s):
                d = parse_ddl(txt)
                if d:
                    key(d[0])['ddl'].append((m.cls.file, s['line'], d[1], d[2]))
                for t in sql_tables(txt):
                    st = key(t)['statements'].setdefault(txt, {'verb': sql_verb(txt), 'methods': collections.OrderedDict(), 'values': [val], 'stmts': []})
                    st['methods'][m.key] = (m, s['line'])
                    st['stmts'].append(s)
    return tables


def db_statements(x):
    """every distinct statement text with the methods that run it"""
    out = collections.OrderedDict()
    for m in x.methods:
        for s in sql_events(x, m)['statements']:
            for txt, val in stmt_values(s):
                st = out.setdefault(txt, {'verb': sql_verb(txt), 'tables': sql_tables(txt), 'methods': collections.OrderedDict(), 'values': [val], 'stmts': []})
                st['methods'][m.key] = (m, s['line'])
                st['stmts'].append(s)
    return out


def http_lines(x, m):
    return [http_text(x, e) for e in http_entries(x, m)]


def http_receives(x, m):
    """[(parameter, text)] of the parameters of a method that its own HTTP calls print as `{{name}}`: the values each caller passes"""
    names = []
    for e in http_entries(x, m):
        if e.get('carried') or e['kind'] == 'spec':
            continue
        sp = e['spec']
        lists = [e['path'], e['url'], sp['base'], sp['basePath'], sp['port']]
        for k in ('headers', 'cookies', 'params'):
            lists += [el for item in sp[k] for el in item if isinstance(el, list)]
        for vs in lists:
            for v in vs or []:
                names += [p for p in v.get('parameters', []) if any(q[1] == p for q in m.params) and p not in names]
    out = []
    for name in names:
        idx = next(i for i, q in enumerate(m.params) if q[1] == name)
        by_val = collections.OrderedDict()
        for caller, cc in get_sites(x).get(m.key, []):
            if idx < len(cc['arg_toks']):
                with symbolic(x, caller):
                    vals = resolve_values(x, caller, *cc['arg_toks'][idx], cc['line'])
                for v in vals:
                    by_val.setdefault(x.vtext(v), []).append(f"{caller.label}:{cc['line']}")
        if by_val:
            out.append((name, ' | '.join(f"{v} from {', '.join(cs)}" for v, cs in by_val.items())))
    return out


def http_checks(x, m):
    """the checks a method makes on an HTTP response - `then().statusCode(200)`, `then().body(path, matcher)`, a specification's
    `expect()` - as card lines: the line, the check, the call it is made on"""
    out = []
    for e in http_entries(x, m):
        on = 'request specification' if e['kind'] == 'spec' else f"{http_label(x, e)} {http_url(x, e)}"
        checks = list(e['checks'])
        if not e.get('carried'):
            checks += [(e['line'], 'expect().' + str(ex)) for ex in e['spec']['expect']]
        out += [f"{ln} {x.safe(text)} on {on}" for ln, text in checks]
    return out


def sql_lines(x, m):
    ev = sql_events(x, m)
    out = [stmt_text(x, s, ev['files']) for s in ev['statements']]
    out += [conn_text(x, c) for c in ev['connections']]
    if ev['tx']:
        out.append('transaction ' + '; '.join(x.safe(t) for t in ev['tx']))
    if ev['free_reads']:
        out.append('result reads ' + ', '.join(x.safe(r) for r in uniq(ev['free_reads'])))
    for sf in ev['files']:
        out.append(f"reads SQL file {sf['file']} ({sf['id']})")
    return out


def nav_values(x, t, c):
    """what `driver.get(…)` in a helper receives when its argument is made of the helper's parameters: the argument's value
    at each call site of the helper"""
    if not c['arg_toks']:
        return []
    p, q = c['arg_toks'][0]
    T = t.cls.jfile.toks
    names = {T[k].text for k in range(p, q) if T[k].kind == 'id'}
    params = [(i, pr[1]) for i, pr in enumerate(t.params) if pr[1] in names and not t.facts['local_inits'].get(pr[1])]
    if not params:
        return []
    out = []
    for caller, cc in get_sites(x).get(t.key, []):
        if 'name' not in cc:
            continue
        bound = {nm: resolve_values(x, caller, *cc['arg_toks'][i], cc['line']) for i, nm in params if i < len(cc['arg_toks'])}
        for v in resolve_values(x, t, p, q, c['line'], 0, None, bound):
            out.append({'caller': caller, 'line': cc['line'], 'url': v})
    return out


def nav_carried(x, m):
    """(line, helper, url value) of each call of this method to a helper that navigates to what it receives"""
    out = []
    for c in m.facts['calls']:
        for t in resolve_call(x, m, c):
            for tc in t.facts['calls']:
                if is_navigation(x, t, tc):
                    for nv in nav_values(x, t, tc):
                        if nv['caller'] is m and nv['line'] == c['line']:
                            out.append((c['line'], t, nv['url']))
    return out


def plain_vals(x, vs):
    return x.mask(' | '.join(value_plain(v) or '' for v in vs))


def entry_names(e):
    """the names of the headers, cookies and parameters a request sets"""
    sp = e['spec']
    return {'headers': [(n, i) for i in sp['headers'] for n in [i[0]]], 'cookies': [(n, i) for i in sp['cookies'] for n in [i[0]]],
            'params': [(n, i) for i in sp['params'] for n in [i[1]]]}


def http_profile(x):
    eps = http_endpoints(x)
    if not eps:
        return []
    L = ['## HTTP']
    for base, grp in eps.items():
        notes = config_note(x, grp['vals'])
        L.append(f"  base {base}" + (f" ({'; '.join(notes)})" if notes else ''))
        for (verb, path), ep in grp['endpoints'].items():
            L.append(f"    {verb} {path}" + (f" — expects status {status_text(x, ep['status'], True)}" if ep['status'] else ''))
            names = {k: uniq([vals_text(x, n) + when_text(x, i) for e in ep['entries'] for n, i in entry_names(e)[k] if not getattr(i, 'off', None)])
                     for k in ('headers', 'cookies', 'params')}
            for k, label in (('headers', 'headers'), ('cookies', 'cookies'), ('params', 'parameters')):
                if names[k]:
                    L.append(f"      {label}: {', '.join(names[k])}")
            ex = uniq([f"{k} {x.safe(t)}" for e in ep['entries'] for k in ('body', 'headers', 'time', 'other') for t in e['expect'][k]])
            if ex:
                L.append(f"      expects: {'; '.join(ex)}")
            L.append(f"      called by: {'; '.join(f'{m.label} ({m.id}) line {ln}' for m, ln in ep['methods'].values())}")
    L.append('')
    return L


def http_sources(x):
    out = {}
    for base, grp in http_endpoints(x).items():
        for (verb, path), ep in grp['endpoints'].items():
            sid = stable_id(f"http::{base}::{verb}::{path}")
            names = {k: uniq([plain_vals(x, n) + (f" when {x.mask(' && '.join(i.when))}" if getattr(i, 'when', None) else '')
                              for e in ep['entries'] for n, i in entry_names(e)[k] if not getattr(i, 'off', None)]) for k in ('headers', 'cookies', 'params')}
            out[sid] = {'id': sid, 'name': f"{verb} {path}", 'kind': 'http-endpoint', 'drives': False, 'base': x.mask(base), 'verb': verb,
                        'path': x.mask(' | '.join(plain_vals(x, e['path'] if e['kind'] == 'rest' else e['url']) for e in ep['entries'][:1])),
                        'expectedStatus': uniq([x.mask(str(s)) for s in ep['status']]),
                        'expectedStatusBy': [{'status': x.mask(s), 'checks': [{'method': o.label, 'methodId': o.id, 'how': h} for o, h in
                                                                           uniq([(getattr(v, 'owner', None), getattr(v, 'how', None)) for v in ep['status'] if str(v) == s]) if o]}
                                             for s in uniq([str(v) for v in ep['status']])], 'expects': uniq([x.mask(t) for e in ep['entries'] for k in ('body', 'headers', 'time', 'other') for t in e['expect'][k]]),
                        'headers': names['headers'], 'cookies': names['cookies'], 'parameters': names['params'],
                        'calledBy': [{'method': m.label, 'methodId': m.id, 'line': ln} for m, ln in ep['methods'].values()], 'usedBy': [m.id for m, _ in ep['methods'].values()]}
    return out


def db_profile(x):
    tables, stmts, files = db_tables(x), db_statements(x), sql_files(x)
    conns = [(m, c) for m in x.methods for c in sql_events(x, m)['connections']]
    runtime = [(m, s) for m in x.methods for s in sql_events(x, m)['statements'] if stmt_runtime(s)]
    if not (tables or stmts or files or conns):
        return []
    L = ['## DATABASE']
    for m, c in conns:
        L.append(f"  connection {m.label} ({m.id}) {m.cls.file}:{c['line']} — {conn_text(x, c).split('; ', 1)[1] if '; ' in conn_text(x, c) else c['kind']}"
                 + (f" ({'; '.join(config_note(x, [v for a in c['args'][:2] for v in a]))})" if config_note(x, [v for a in c['args'][:2] for v in a]) else ''))
    for t in tables.values():
        L.append(f"  table {x.safe(t['name'])}")
        for f, ln, cols, cons in t['ddl']:
            L.append(f"    ddl {f}:{ln} columns [{x.safe('; '.join(cols))}]" + (f" constraints [{x.safe('; '.join(cons))}]" if cons else ''))
        for f, ln, cols, rows in t['seed']:
            L.append(f"    seed {f}:{ln} rows ×{len(rows)}" + (f" columns {x.safe(cols)}" if cols else ''))
            for r in rows:
                L.append(f"      row {quoted(x.mask_row(r))}")
        for txt, st in t['statements'].items():
            L.append(f"    {st['verb']} {x.vtext(st['values'][0])} — {'; '.join(f'{m.label} ({m.id}) line {ln}' for m, ln in st['methods'].values())}")
    other = [(txt, st) for txt, st in stmts.items() if not st['tables']]
    for txt, st in other:
        L.append(f"  statement {st['verb']} {x.vtext(st['values'][0])} — {'; '.join(f'{m.label} ({m.id}) line {ln}' for m, ln in st['methods'].values())}")
    for m, s in runtime:
        fs = sql_events(x, m)['files']
        L.append(f"  statement built at run time {m.label} ({m.id}) line {s['line']}: {vals_text(x, s['sql'])}" + (f" — statements of {', '.join(sf['file'] for sf in fs)}" if fs else ''))
    for sf in files:
        L.append(f"  sql file {sf['file']} ({sf['id']}) statements ×{len(sf['statements'])}"
                 + (f"; read by {'; '.join(f'{r.label} ({r.id}) line {ln}' for r, ln, _ in sf['readBy'])}" if sf['readBy'] else '; read by no method of the source'))
        for s in sf['statements']:
            L.append(f"    {s['line']} {s['verb']} {' '.join(x.safe(t) for t in s['tables'])}: {quoted(x.mask(s['text']), 'json')}")
    L.append('')
    return L


def db_sources(x):
    out = {}
    for m in x.methods:
        for c in sql_events(x, m)['connections']:
            sid = stable_id(f"database::{m.key}::{c['line']}")
            a = c['args']
            out[sid] = {'id': sid, 'name': f"{m.label} line {c['line']} getConnection", 'kind': 'database', 'drives': False, 'driver': c['kind'],
                        'url': plain_vals(x, a[0]) if a else None, 'user': plain_vals(x, a[1]) if len(a) > 1 else None,
                        'passwordFrom': x.mask(password_source(x, a[2])) if len(a) > 2 else None,
                        'configuration': config_note(x, [v for vs in a[:2] for v in vs]), 'usedBy': [m.id]}
    for txt, st in db_statements(x).items():
        sid = stable_id(f"sql::{txt}")
        s0 = st['stmts'][0]
        out[sid] = {'id': sid, 'name': f"{st['verb']} {' '.join(st['tables'])}".strip(), 'kind': 'sql', 'drives': False, 'text': x.mask(txt), 'verb': st['verb'], 'tables': st['tables'],
                    'mode': s0['mode'], 'parameters': [f"{i} {setter} = {x.mask(e)}" for i, e, v, setter, ln in s0['binds']], 'generatedKeys': any(s['keys'] for s in st['stmts']),
                    'usedBy': [m.id for m, _ in st['methods'].values()]}
    for sf in sql_files(x):
        out[sf['id']] = {'id': sf['id'], 'name': sf['file'], 'kind': 'sql-file', 'drives': False,
                         'statements': [{'line': s['line'], 'verb': s['verb'], 'tables': s['tables'], 'text': x.mask(s['text'])} for s in sf['statements']],
                         'tables': uniq([t for s in sf['statements'] for t in s['tables']]),
                         'columns': {s['ddl'][0]: [x.mask(c) for c in s['ddl'][1]] for s in sf['statements'] if s['ddl']},
                         'seedRows': {s['insert'][0]: [x.mask_row(r) for r in s['insert'][2]] for s in sf['statements'] if s['insert']},
                         'readBy': [r.id for r, _, _ in sf['readBy']]}
    return out


# ------------------------------------------------------------------------------------------------ entry points

# A program run from `main`, a command, a scheduler or a job is read like a test: its entry points are roots of the call
# graph. What each entry point takes (command-line arguments), gives (exit codes, files) and when it runs (schedules)
# is read from the code, never executed.

MAIN_PARAM = re.compile(r'String(?:\[\]|\.\.\.)$')
SCHEDULER_TYPES = {'ScheduledExecutorService', 'ScheduledThreadPoolExecutor'}
POOL_TYPES = SCHEDULER_TYPES | {'ExecutorService', 'Executor', 'ThreadPoolExecutor', 'ForkJoinPool'}
SCHEDULE_CALLS = {'scheduleAtFixedRate': 'fixed rate', 'scheduleWithFixedDelay': 'fixed delay', 'schedule': 'once'}
JOB_NAMES = ('run', 'call', 'execute', 'executeInternal')
CLEAN_CALLS = ('toFile', 'toString', 'toAbsolutePath', 'normalize', 'getAbsolutePath', 'toPath', 'getPath', 'getCanonicalPath', 'toRealPath',
               'getAbsoluteFile', 'trim', 'strip')
FILES_WRITE = {'write': 0, 'writeString': 0, 'newBufferedWriter': 0, 'newOutputStream': 0, 'createFile': 0, 'createDirectories': 0,
               'createDirectory': 0, 'copy': 1, 'move': 1}
FILES_READ = {'newBufferedReader': 0, 'readAllLines': 0, 'readString': 0, 'readAllBytes': 0, 'lines': 0, 'newInputStream': 0}
WORKBOOK_TYPES = {'Workbook', 'XSSFWorkbook', 'HSSFWorkbook', 'SXSSFWorkbook'}
QUARTZ_BUILDERS = ('CronScheduleBuilder', 'SimpleScheduleBuilder', 'CalendarIntervalScheduleBuilder', 'DailyTimeIntervalScheduleBuilder')


def is_main(m):
    """`public static void main(String[] args)`, `String... args`, and the instance `void main()` of Java 21 and later"""
    if m.kind != 'method' or m.name != 'main' or not m.body or 'private' in m.mods or m.ret.strip() != 'void':
        return False
    return not m.params or (len(m.params) == 1 and MAIN_PARAM.match(m.params[0][0]) is not None)


def picocli_ann(c_or_m_ann_owner, jf, simple):
    """the annotation `@simple` of picocli on an annotated element, None when it has none"""
    return next((a for a in c_or_m_ann_owner if a.simple == simple and ann_fqn(jf, a.name).startswith('picocli.')), None)


def find_entries(x):
    """the entry points the code declares: a main method, a picocli command's `call` or `run`, a Quartz job's `execute`, a Spring
    `@Scheduled` method; the ones a scheduler, an executor or a thread is handed are found once the call graph is built"""
    x.entries = []

    def add(m, kind, via):
        if not m.entry:
            m.entry = {'kind': kind, 'via': via}
            m.role = 'scheduled job' if kind in ('scheduled', 'job') else 'entry point'
            x.entries.append(m)
    for c in x.classes:
        jf = c.jfile
        types = [t.split('<')[0].split('.')[-1] for t in c.extends + c.implements]
        command = picocli_ann(c.annotations, jf, 'Command')
        quartz = (any(i.startswith('org.quartz') for i in jf.imports) or any(t.startswith('org.quartz.') for t in c.extends + c.implements)) and not x.by_name.get('Job')
        for m in c.methods:
            if m.role in ('test', 'hook') or not m.body:
                continue
            if is_main(m):
                add(m, 'main', 'main method')
            elif m.kind != 'method':
                continue
            elif any(a.simple == 'Scheduled' and ann_fqn(jf, a.name).startswith('org.springframework.') for a in m.annotations):
                add(m, 'scheduled', '@Scheduled method')
            elif picocli_ann(m.annotations, jf, 'Command'):
                add(m, 'command', 'picocli @Command method')
            elif command and not m.params and ((m.name == 'call' and 'Callable' in types) or (m.name == 'run' and 'Runnable' in types)):
                add(m, 'command', 'picocli @Command class')
            elif quartz and ((m.name == 'execute' and 'Job' in types) or (m.name == 'executeInternal' and 'QuartzJobBean' in types)):
                add(m, 'job', 'Quartz job')
    x.roots = list(x.tests) + [e for e in x.entries if e not in x.tests] + x.glue


def job_methods(x, cls):
    """the method a scheduler, an executor, a thread or a picocli `CommandLine` runs on an instance of a project class: `call`
    (Callable), `run` (Runnable, TimerTask, Thread, a picocli command), `execute` (a Quartz job)"""
    types = [t.split('<')[0].split('.')[-1] for t in cls.extends + cls.implements]
    order = [n for n, t in (('call', 'Callable'), ('run', 'Runnable'), ('run', 'TimerTask'), ('run', 'Thread'), ('execute', 'Job'), ('executeInternal', 'QuartzJobBean')) if t in types]
    for name in order + list(JOB_NAMES):
        hit = [mm for mm in method_named(x, cls, name) if mm.body and mm.kind == 'method' and len(mm.params) <= 1]
        if hit:
            return hit[:1]
    return []


def value_classes(x, m, a, b, line, cls=None, depth=0):
    """the project classes an expression's value is an instance of: `new X(…)`, `this`, `X.class`, a local or a field initialised or
    assigned from one, else the class its declared type names"""
    cls = cls or m.cls
    T = cls.jfile.toks
    a, b = strip_parens(T, a, b)
    if b <= a or depth > 6:
        return []
    if T[a].text == 'new' and T[a + 1].kind == 'id':
        k = a + 1
        while T[k + 1].text == '.' and T[k + 2].kind == 'id':
            k += 2
        return x.by_name.get(T[k].text, [])
    if b - a == 1 and T[a].text == 'this':
        return [cls]
    if b - a == 3 and T[a].kind == 'id' and T[a + 1].text == '.' and T[a + 2].text == 'class':
        return x.by_name.get(T[a].text, [])
    if all(t.kind == 'id' or t.text == '.' for t in T[a:b]) and T[a].kind == 'id':
        name = T[b - 1].text
        if m is not None and m.facts and b - a == 1:
            inits = [(ln, r) for ln, r in m.facts['local_inits'].get(name, []) if ln <= line]
            if inits:
                ln, (p, q) = inits[-1]
                found = value_classes(x, m, p, q, ln, m.cls, depth + 1)
                if found:
                    return found
        fl = field_of(x, cls, name) if m is not None else None
        if fl:
            out = []
            for mm, p, q, ln in field_assignments(x, fl.cls, name):
                out += value_classes(x, mm, p, q, ln, fl.cls, depth + 1)
            pm = next((p for p in x.init_pms[fl.cls.key] if p.name == f"<field {name}>"), None) if getattr(x, 'init_pms', None) and fl.init else None
            if pm:
                out += value_classes(x, pm, fl.init[0], fl.init[1], fl.line, fl.cls, depth + 1)
            if out:
                return out
        if m is not None:
            declared = [c for c in x.by_name.get(type_name(expr_type(x, m, a, b, line)), []) if c.kind != 'interface']
            if declared and not any(t.name in ('Runnable', 'Callable') for t in declared):
                return declared
    return []


def lambda_targets(x, m, a, b):
    """the project methods a lambda or a method reference in tokens a..b calls"""
    T = m.cls.jfile.toks
    out = []
    for c in m.facts['calls']:
        if a <= c['i'] < b:
            out += resolve_call(x, m, c)
    for line, recv, name, i in m.facts['method_refs']:
        if a <= i < b:
            out += ref_targets(x, m, recv, name, i, line)
    for n in m.facts['news']:  # a lambda that runs a command through picocli hands that command over
        if a <= n['i'] < b and type_name(n['type']) == 'CommandLine' and n['arg_toks']:
            out += [j for cls in value_classes(x, m, *n['arg_toks'][0], n['line']) for j in job_methods(x, cls)]
    return out


def handed_jobs(x, m, a, b, line):
    """the methods the job argument in tokens a..b runs: a lambda's or a method reference's project calls, the `run` / `call` of a
    project class instance"""
    T = m.cls.jfile.toks
    a, b = strip_parens(T, a, b)
    if any(T[k].text in ('->', '::') for k in range(a, b)) and not any(T[k].text == 'new' for k in range(a, a + 1)):
        return lambda_targets(x, m, a, b)
    out = []
    for cls in value_classes(x, m, a, b, line):
        out += job_methods(x, cls)
    return out


def handoff_kind(x, m, c):
    """`scheduled` for a call that hands a job to a scheduler, `job` for one that hands it to an executor, else None"""
    nm = c['name']
    if nm not in SCHEDULE_CALLS and nm not in ('submit', 'execute') or not c['arg_toks']:
        return None
    rt = type_name(expr_type(x, m, *c['recv_toks'], c['line'])) if c['recv_toks'] else ''
    if nm in ('scheduleAtFixedRate', 'scheduleWithFixedDelay'):
        return 'scheduled' if rt in SCHEDULER_TYPES or (rt not in x.by_name and not resolve_call(x, m, c)) else None
    if nm == 'schedule':
        return 'scheduled' if rt in SCHEDULER_TYPES else None
    return 'job' if rt in POOL_TYPES else None


def add_entry_edges(x):
    """the jobs the code hands over - to a scheduler, an executor, a thread, a Quartz trigger, a picocli `CommandLine` - are entry
    points, and the method that hands them over has an edge to each: `schedule` (a scheduler, executor, thread or trigger runs it),
    `command` (picocli's `CommandLine` runs it). A hand-over in a method only tests reach is a test's own plumbing, not an entry"""
    x.handing = set()
    own = list(x.entries)
    from_tests = {k.key for k in reachable(x, x.tests)}
    from_entries = {k.key for k in reachable(x, own)}
    for m in x.methods:
        if not m.body or m.role in ('test', 'hook') or (m.key in from_tests and m.key not in from_entries):
            continue
        T = m.cls.jfile.toks

        def hand(targets, how, kind, line):
            for t in targets:
                if t is m:
                    continue
                x.handing.add(m.key)
                if not t.entry:
                    t.entry = {'kind': kind, 'via': 'handed to ' + {'schedule': 'a scheduler, an executor or a thread', 'command': 'picocli CommandLine'}[how]}
                    t.role = 'scheduled job' if kind in ('scheduled', 'job') else 'entry point'
                    x.entries.append(t)
                    if t.cls.role in ('support', 'enum'):
                        t.cls.role = 'scheduled job' if kind in ('scheduled', 'job') else 'entry point'
                if all(e[0] is not t or e[1] != how for e in m.edges):
                    m.edges.append((t, how, line))
        for c in m.facts['calls']:
            kind = handoff_kind(x, m, c)
            if kind:
                hand(handed_jobs(x, m, *c['arg_toks'][0], c['line']), 'schedule', kind, c['line'])
            elif c['name'] == 'newJob' and c['arg_toks'] and re.search(r'JobBuilder|^$', c['recv']):
                hand([j for cls in value_classes(x, m, *c['arg_toks'][0], c['line']) for j in job_methods(x, cls)], 'schedule', 'job', c['line'])
            elif c['name'] in ('call', 'run') and c['recv'] == 'CommandLine' and c['arg_toks']:
                hand([j for cls in value_classes(x, m, *c['arg_toks'][0], c['line']) for j in job_methods(x, cls)], 'command', 'command', c['line'])
        for n in m.facts['news']:
            if type_name(n['type']) == 'CommandLine' and n['arg_toks'] and not n.get('chain'):
                hand([j for cls in value_classes(x, m, *n['arg_toks'][0], n['line']) for j in job_methods(x, cls)], 'command', 'command', n['line'])
            elif type_name(n['type']) == 'Thread' and n['arg_toks'] and not n.get('chain'):
                hand(handed_jobs(x, m, *n['arg_toks'][0], n['line']), 'schedule', 'job', n['line'])
    x.roots = list(x.tests) + [e for e in x.entries if e not in x.tests] + x.glue
    x.closure = {}
    mark_launchers(x)


def entry_closure(x, e):
    """the keys of the methods an entry point reaches"""
    if e.key not in x.closure:
        x.closure[e.key] = {k.key for k in reachable(x, [e])}
    return x.closure[e.key]


def entries_reaching(x, methods):
    """the entry points that are one of `methods` or reach one; a launcher's command is the entry point it launches"""
    keys = {m.key for m in methods}
    return [e for e in x.entries if not e.entry.get('launches') and (e.key in keys or entry_closure(x, e) & keys)]


def launchers_of(x, e):
    """the `main` methods that only launch a picocli command entry point: `System.exit(new CommandLine(new X()).execute(args))`"""
    return [l for l in x.entries if l.entry.get('launches') is e]


def mark_launchers(x):
    """a `main` method whose only work is to run one picocli command through `CommandLine` and exit with its result is that command's
    launcher (`entry['launches']`): the command is the entry point, the launcher keeps its id and its `command` edge"""
    for m in x.entries:
        if m.entry['kind'] != 'main' or m.entry.get('launches'):
            continue
        cmds = uniq(entry_commands(x, m))
        if len(cmds) != 1 or cmds[0].cls is m.cls and cmds[0] is m:
            continue
        cmd = cmds[0]
        if any(how not in ('command', 'init') and not (t.cls is cmd.cls) for t, how, _ in m.edges):
            continue
        sites = exit_sites(x, m)
        if all(site['viaExecute'] for site in sites):
            m.entry['launches'] = cmd


# -------------------------------------------------------------------------------- command-line arguments

PICOCLI_OWNERS = ('Option', 'Parameters')


def command_elements(x, cls, seen=None):
    """[(annotation, field or method, owning class)] of the `@Option` and `@Parameters` a picocli command declares: its fields and
    methods, those of its superclasses, and those of the classes of its `@Mixin` and `@ArgGroup` fields"""
    seen = set() if seen is None else seen
    out = []
    for h in x_hierarchy(x, cls):
        if h.key in seen:
            continue
        seen.add(h.key)
        for fl in h.fields:
            a = next((a for a in fl.annotations if a.simple in PICOCLI_OWNERS and ann_fqn(h.jfile, a.name).startswith('picocli.')), None)
            if a:
                out.append((a, fl, h))
            elif any(an.simple in ('Mixin', 'ArgGroup') and ann_fqn(h.jfile, an.name).startswith('picocli.') for an in fl.annotations):
                for sub in x.by_name.get(type_name(fl.type), []):
                    out += command_elements(x, sub, seen)
        for mm in h.methods:
            a = next((a for a in mm.annotations if a.simple in PICOCLI_OWNERS and ann_fqn(h.jfile, a.name).startswith('picocli.')), None)
            if a:
                out.append((a, mm, h))
    return out


def element_text(x, a, owner, h):
    """one `@Option` or `@Parameters` as a rendering writes it: each member as written, the default it resolves to"""
    cls = h
    kind = 'option' if a.simple == 'Option' else 'parameters'
    members = {k: ann_member(x, h, a, k) for k, _ in a.members()}
    if isinstance(owner, Field):
        target = f"field {owner.type} {owner.name} (line {owner.line})"
        init = evaluate(x, None, owner.init[0], owner.init[1], owner.line, 0, h) if owner.init else None
    else:
        target = f"method {owner.name}({params_text(x, owner)}) (line {owner.line})"
        init = None
    names = members.get('names') if kind == 'option' else None
    head = (x.vtext(names) if names else f"index {x.vtext(members.get('index'))}" if members.get('index') else 'all')
    parts = [f"{kind} {head} -> {target}"]
    for k in ('required', 'description'):
        if members.get(k) is not None:
            parts.append(f"{k}={x.vtext(members[k])}")
    for k, v in members.items():
        if k not in ('names', 'index', 'required', 'description', 'defaultValue') and v is not None:
            parts.append(f"{k}={x.vtext(v)}")
    if members.get('defaultValue') is not None:
        parts.append(f"default {x.vtext(members['defaultValue'])} (defaultValue)")
    elif init is not None:
        parts.append(f"default {x.vtext(init)} (field initialiser)")
    else:
        parts.append('default none')
    return '; '.join(parts)


def args_reads(x, m, depth=0, name=None, via=None):
    """[{index, line, tokens, var, default, where}] of the reads of a main method's `args` (and of a project method's parameter it
    is handed to, two levels deep): `args[i]`, with the statement it sits in, the local it is assigned to and the default the
    statement or an earlier initialiser gives that local; the places `args` is handed on whole or iterated"""
    f = m.facts
    key = ('args', name or '', depth)
    if key in f:
        return f[key]
    f[key] = out = []
    if not m.body:
        return out
    T = m.cls.jfile.toks
    a, b = m.body
    name = name or (m.params[0][1] if m.params else None)
    if not name:
        return out
    where = m.label
    for i in range(a + 1, b):
        t = T[i]
        if t.kind != 'id' or t.text != name or T[i - 1].text == '.' or (T[i - 1].kind == 'id' and T[i - 1].text not in JAVA_KEYWORDS):
            continue
        if T[i + 1].text == '[' and T[i + 2].kind == 'num' and T[i + 3].text == ']':
            s = i
            while s > a and T[s - 1].text not in (';', '{', '}') :
                s -= 1
            e = stmt_end(T, s, b)
            var = None
            if T[s].kind == 'id' and T[s + 1].text == '=':
                var = T[s].text
            elif T[s].kind == 'id' and T[s + 1].kind == 'id' and T[s + 2].text == '=':
                var = T[s + 1].text
            default = None
            q = next((k for k in range(s, e) if T[k].text == '?' and T[k].kind == 'op'), None)
            col = next((k for k in range(q or s, e) if T[k].text == ':' and T[k].kind == 'op'), None) if q else None
            if q and col:
                then, other = (q + 1, col), (col + 1, e - 1 if T[e - 1].text == ';' else e)
                pick = other if any(T[k].text == name for k in range(*then)) else then
                default = evaluate(x, m, *pick, T[i].line)
            elif var:
                prior = [(ln, r) for ln, r in f['local_inits'].get(var, []) if ln < T[i].line and not any(T[k].text == name for k in range(*r))]
                if prior:
                    default = evaluate(x, m, *prior[0][1], prior[0][0])
            out.append({'index': T[i + 2].text, 'line': T[i].line, 'stmt': (s, e), 'var': var, 'default': default, 'where': where, 'via': via, 'm': m})
            continue
        nxt = T[i + 1].text
        if nxt in (',', ')') and T[i - 1].text in ('(', ','):
            call = next((c for c in f['calls'] + f['news'] if c['i'] < i < c['end'] and any(p == i and q == i + 1 for p, q in c['arg_toks'])), None)
            if call is not None:
                idx = [k for k, (p, q) in enumerate(call['arg_toks']) if p == i and q == i + 1][0]
                tgts = resolve_call(x, m, call) if 'name' in call else []
                tgts = [tg for tg in tgts if idx < len(tg.params) and tg.body]
                if tgts and depth < 2:
                    for tg in tgts:
                        out += args_reads(x, tg, depth + 1, tg.params[idx][1], f"{where}:{T[i].line}")
                else:
                    out.append({'whole': True, 'line': T[i].line, 'call': (call.get('recv', '') + '.' if call.get('recv') else '') + (call.get('name') or 'new ' + call.get('type', '')),
                                'where': where, 'via': via, 'm': m, 'nargs': len(call['arg_toks'])})
        elif nxt == ':' and T[i - 1].text != '?':
            out.append({'whole': True, 'line': T[i].line, 'call': 'for-each', 'where': where, 'via': via, 'm': m})
    return out


def args_lines(x, m):
    out = []
    for r in args_reads(x, m):
        loc = f" (in {r['where']})" if r['where'] != m.label else ''
        if r.get('whole'):
            out.append(f"line {r['line']} args handed on whole: {x.safe(r['call'])}{loc}")
        else:
            jf = r['m'].cls.jfile
            out.append(f"args[{r['index']}] line {r['line']}: {x.code_text(jf, *r['stmt'])}" + (f" -> {r['var']}" if r['var'] else '')
                       + (f" default {x.vtext(r['default'])}" if r['default'] else '') + loc)
    return out


def entry_arguments(x, m):
    """the lines that say what an entry point reads from its command line"""
    e = m.entry
    if not e:
        return []
    out = []
    if e['kind'] == 'main':
        out += args_lines(x, m)
        for cls in uniq([e2.cls for e2 in entry_commands(x, m)]):
            out.append(f"command {cls.qname} ({cls.id}) takes the arguments handed to CommandLine")
    if e['kind'] == 'command':
        cls = m.cls
        command = picocli_ann(cls.annotations, cls.jfile, 'Command')
        if command and command.rng:
            out.append('command ' + '; '.join(f"{k}={member_text(x, cls, command, k, rng)}" for k, rng in command.members()))
        for a, owner, h in command_elements(x, cls):
            out.append(element_text(x, a, owner, h))
    return out


def member_text(x, cls, a, key, rng):
    """an annotation member's value as a rendering writes it: a literal as it is, any other expression with the value it comes to"""
    v = ann_member(x, cls, a, key)
    T = a.jf.toks
    src = one_line(a.jf.text(*rng))
    if rng[1] - rng[0] == 1 and T[rng[0]].kind in ('str', 'tb', 'chr', 'num') or T[rng[0]].text == '{':
        return x.vtext(v)
    return x.vtext(v) + f" ({x.safe(src)})" if v and 'expr' not in v else f"<{x.safe(src)}>"


def option_default(x, cls, name):
    """(names, default) of a picocli option or parameter field of the class: the names as `--a, -b` and the default as text, None when
    the field is none or has no default"""
    fl = field_of(x, cls, name)
    a = next((a for a in fl.annotations if a.simple in PICOCLI_OWNERS and ann_fqn(fl.cls.jfile, a.name).startswith('picocli.')), None) if fl else None
    if not a:
        return None
    names = ann_member(x, fl.cls, a, 'names')
    dv = ann_member(x, fl.cls, a, 'defaultValue')
    init = evaluate(x, None, fl.init[0], fl.init[1], fl.line, 0, fl.cls) if fl.init else None
    d = value_plain(dv) if dv else value_plain(init) if init else None
    return (', '.join(value_plain(v) for v in names['list']) if names and 'list' in names else value_plain(names) if names else 'parameter'), d


def option_note(x, cls, name):
    """`name = option --names, default D` when `name` is a picocli option or parameter field of the class, else None"""
    fl = field_of(x, cls, name)
    if not fl:
        return None
    a = next((a for a in fl.annotations if a.simple in PICOCLI_OWNERS and ann_fqn(fl.cls.jfile, a.name).startswith('picocli.')), None)
    if not a:
        return None
    names = ann_member(x, fl.cls, a, 'names')
    dv = ann_member(x, fl.cls, a, 'defaultValue')
    init = evaluate(x, None, fl.init[0], fl.init[1], fl.line, 0, fl.cls) if fl.init else None
    return f"{name} = {'option ' + x.vtext(names) if names else 'parameter'}, default " + (x.vtext(dv) if dv else x.vtext(init) if init else 'none')


def expr_notes(x, m, p, q, line, locals_=True):
    """what the names in tokens p..q come to: a command option and its default, a constant's value, a local's initialiser"""
    T = m.cls.jfile.toks
    out, k = [], p
    while k < q:
        t = T[k]
        if t.kind != 'id' or t.text in JAVA_KEYWORDS or (k > p and T[k - 1].text == '.'):
            k += 1
            continue
        e = k
        while e + 2 < q and T[e + 1].text == '.' and T[e + 2].kind == 'id':
            e += 2
        name = ''.join(tt.text for tt in T[k:e + 1])
        k = e + 1
        if k < q and T[k].text == '(':
            continue
        note = option_note(x, m.cls, name) if '.' not in name else None
        if not note:
            v = resolve_name(x, m, name, line, 0, m.cls)
            if v and ('num' in v or 'str' in v):
                note = f"{name} = {x.vtext(v)}"
        if not note and '.' not in name and locals_:
            inits = [(ln, r) for ln, r in m.facts['local_inits'].get(name, []) if ln <= line]
            if inits and not any(T[j].text == name for j in range(*inits[-1][1])):
                note = f"{name} = {x.code_text(m.cls.jfile, *inits[-1][1])}"
        if note and note not in out:
            out.append(note)
    return out


def entry_commands(x, m):
    """the command entry points a method hands to `CommandLine`"""
    return [t for t, how, _ in m.edges if how == 'command']


# -------------------------------------------------------------------------------- exit codes

def catch_conditions(m, idx):
    """`catch (…)` for each catch block that encloses token idx of a method"""
    f = m.facts
    if 'catch_ranges' not in f:
        out, T = [], m.cls.jfile.toks
        if m.body:
            for i in range(m.body[0] + 1, m.body[1]):
                if T[i].text == 'catch' and T[i].kind == 'id' and T[i + 1].text == '(':
                    k = match(T, i + 1, '(', ')')
                    if T[k + 1].text == '{':
                        out.append((k + 1, match(T, k + 1, '{', '}'), 'catch (' + one_line(m.cls.jfile.text(i + 2, k)) + ')'))
        f['catch_ranges'] = out
    return [c for s, e, c in f['catch_ranges'] if s <= idx < e]


def under(x, m, idx):
    """the conditions a token of a method sits under, outermost first: its `if` branches and the `catch` blocks"""
    return [x.safe(c) for c in conditions_at(m, idx) + catch_conditions(m, idx)]


def exit_sites(x, m):
    """[{line, api, code, note, when}] of each `System.exit`, `Runtime.exit` and `Runtime.halt` of a method, and for a picocli command
    each `return` of its `call` or `run` - the exit code `CommandLine.execute` hands back"""
    f = m.facts
    if 'exit_sites' in f:
        return f['exit_sites']
    out = []
    T = m.cls.jfile.toks
    for c in f['calls']:
        nm, recv = c['name'], c['recv']
        if nm == 'exit' and recv in ('System', 'java.lang.System'):
            api = 'System.exit'
        elif nm in ('exit', 'halt') and re.fullmatch(r'(?:java\.lang\.)?Runtime\s*\.\s*getRuntime\s*\(\s*\)', recv):
            api = f"Runtime.{nm}"
        else:
            continue
        v = c['arg_values'][0] if c['arg_values'] else None
        note = ''
        if c['arg_toks']:
            p, q = c['arg_toks'][0]
            ids = T[p:q]
            if any(t.text == 'execute' for t in ids):
                note = 'the exit code CommandLine.execute returns: what the command returns, or its error code'
            elif len(ids) == 1 and ids[0].kind == 'id':
                inits = [(ln, r) for ln, r in f['local_inits'].get(ids[0].text, []) if ln <= c['line']]
                if inits and any(T[k].text == 'execute' for k in range(*inits[-1][1])):
                    note = f"{ids[0].text} is the exit code CommandLine.execute returns: what the command returns, or its error code"
        notes = [] if note or not c['arg_toks'] else expr_notes(x, m, *c['arg_toks'][0], c['line'], False)
        out.append({'line': c['line'], 'api': api, 'code': v, 'text': c['args'][0] if c['args'] else '', 'note': note, 'notes': notes, 'when': under(x, m, c['i']), 'm': m,
                    'viaExecute': 'CommandLine.execute returns' in note})
    if m.entry and m.entry['kind'] == 'command' and m.name in ('call', 'run'):
        for line, text, (p, q) in f['returns']:
            if m.name == 'call':
                out.append({'line': line, 'api': 'return', 'code': evaluate(x, m, p, q, line), 'text': text, 'note': 'returned to CommandLine.execute, which hands it back as the exit code',
                            'notes': expr_notes(x, m, p, q, line, False), 'when': under(x, m, p), 'm': m})
        if not m.params:
            out += picocli_exits(x, m)
    f['exit_sites'] = out
    return out


# the exit codes picocli's `CommandLine.execute` returns with no code of the command's own, by `@Command` attribute and the default
# picocli 4.7.7 gives it (platform source: the attribute's AnnotationDefault in picocli.CommandLine.Command)
PICOCLI_EXITS = (
    ('exitCodeOnInvalidInput', 2, 'invalid command-line input (a missing required option or parameter, an unknown option, a value that does not convert)', None),
    ('exitCodeOnExecutionException', 1, 'an exception leaves the command', None),
    ('exitCodeOnUsageHelp', 0, 'the usage help is asked for (--help, -h)', 'help'),
    ('exitCodeOnVersionHelp', 0, 'the version is asked for (--version, -V)', 'help'),
    ('exitCodeOnSuccess', 0, 'the command finishes without an exception', 'run'))


def picocli_exits(x, m):
    """[site] of the exit codes picocli returns for a command class: its invalid input, an exception leaving `call` or `run`, the
    standard help options when `mixinStandardHelpOptions` is set, and the normal end of a `run`; each as the `@Command` attribute
    sets it, else picocli's default"""
    cls = m.cls
    ann = picocli_ann(cls.annotations, cls.jfile, 'Command')
    if not ann:
        return []
    members = dict(ann.members())
    mixin = ann_member(x, cls, ann, 'mixinStandardHelpOptions')
    out = []
    for key, default, when, only in PICOCLI_EXITS:
        if only == 'help' and not (mixin and mixin.get('bool') == 'true') or only == 'run' and m.name != 'run':
            continue
        if key in members:
            p, q = members[key]
            v, notes, src = ann_member(x, cls, ann, key), expr_notes(x, m, p, q, ann.line, False), f"set by @Command {key}"
        else:
            v, notes, src = {'num': str(default)}, [], f"picocli default of @Command {key}: the attribute is not set"
        out.append({'line': ann.line, 'api': f"picocli {key}", 'code': v, 'text': str(default), 'note': src, 'notes': notes, 'when': [when], 'm': m, 'implicit': True})
    return out


def exits_with_execute(x, m):
    """whether a method exits with the code `CommandLine.execute` returns: `System.exit(new CommandLine(…).execute(args))`"""
    return any(s.get('viaExecute') for s in exit_sites(x, m))


def exit_reach(x, e):
    """the methods whose exits are an entry point's: those it reaches through calls, not through a hand-over to a scheduler, an
    executor or a thread (the job is its own entry point and keeps its exits), and through a picocli command only where the method
    holding the hand-over exits with the code `CommandLine.execute` returns"""
    seen, order, stack = set(), [], [e]
    while stack:
        m = stack.pop(0)
        if m.key in seen:
            continue
        seen.add(m.key)
        order.append(m)
        for t, how, _ in m.edges:
            if how == 'schedule' or how == 'command' and not exits_with_execute(x, m):
                continue
            stack.append(t)
    return order


def entry_exits(x, e):
    """[(site, method)] of the exit codes of an entry point, its own first"""
    if getattr(e, 'entry', None) and e.entry.get('launches'):
        return [(s, e) for s in exit_sites(x, e)]
    return [(s, mm) for mm in sorted(exit_reach(x, e), key=lambda mm: (mm is not e, mm.cls.file, mm.line)) if mm.role not in ('test', 'hook') for s in exit_sites(x, mm)]


def exit_line(x, s):
    if s.get('implicit'):
        return f"line {s['line']} {s['api']} = {x.vtext(s['code'])}" + (f" [{'; '.join(x.safe(n) for n in s['notes'])}]" if s['notes'] else '') + f" when {' and '.join(s['when'])} — {s['note']}"
    code = x.vtext(s['code']) if s['code'] and 'expr' not in s['code'] else x.safe(s['text'])
    return (f"line {s['line']} {s['api']}({code})" if s['api'] != 'return' else f"line {s['line']} returns {code}") \
        + (f" when {' and '.join(s['when'])}" if s['when'] else '') + (f" [{'; '.join(x.safe(n) for n in s['notes'])}]" if s.get('notes') else '') + (f" — {s['note']}" if s['note'] else '')


def method_exit_lines(x, m):
    return [exit_line(x, s) for s in exit_sites(x, m)]


# -------------------------------------------------------------------------------- schedules

def schedules(x):
    """[{kind, jobs, where, line, cadence, values}] of every schedule the code sets: a scheduler's `scheduleAtFixedRate`,
    `scheduleWithFixedDelay` and `schedule`, a Quartz trigger, a Spring `@Scheduled` method"""
    if hasattr(x, 'sched'):
        return x.sched
    out = []
    for m in x.methods:
        if not m.body:
            continue
        T = m.cls.jfile.toks
        f = m.facts
        if m.key in getattr(x, 'handing', ()):
            for c in f['calls']:
                if handoff_kind(x, m, c) != 'scheduled':
                    continue
                A = c['arg_toks']
                kind = SCHEDULE_CALLS[c['name']]
                unit = re.sub(r'\s+', '', m.cls.jfile.text(*A[-1])).split('.')[-1] if len(A) >= 2 else ''
                nums = []
                notes = []
                for p, q in A[1:-1] if len(A) > 2 else []:
                    n, sym, prov = dur_number(x, m, p, q, c['line'])
                    worked = None
                    cv = unit_conversion(x, m, p, q, c['line'])
                    if cv:  # TimeUnit.HOURS.toSeconds(periodHours): the quantity in its own unit, then in seconds
                        qn, qu, qprov = cv
                        worked = f"{qn:g} {TIME_LABELS[qu]} ({dur_fmt(qn * DUR_UNITS[qu])}{', from ' + qprov if qprov else ''}"
                        n = qn * DUR_UNITS[qu] / DUR_UNITS[unit] if unit in DUR_UNITS else None
                        notes.append(f"period = {x.code_text(m.cls.jfile, p, q)}, in {unit}")
                    elif n is None:
                        worked = first_run_phrase(x, m, p, q, c['line'])
                    nums.append((n, f"{n:g}" if n is not None else x.code_text(m.cls.jfile, p, q), worked))
                    if n is None or cv:
                        notes += expr_notes(x, m, p, q, c['line'])
                fac = DUR_UNITS.get(unit)
                secs = lambda n: f" = {dur_fmt(n * fac)}" if fac and n is not None and unit != 'SECONDS' else ''
                if kind == 'once' and nums:
                    cadence = f"once, {nums[0][1]} {unit} after it is scheduled{secs(nums[0][0])}"
                elif len(nums) == 2:
                    counts = f"{kind}: the period counts from " + ("the start of one run" if kind == 'fixed rate' else "the end of one run")
                    every = f"{nums[1][2]}; {counts})" if nums[1][2] else f"{nums[1][1]} {unit}{secs(nums[1][0])} ({counts})"
                    cadence = f"every {every}, first run " + (nums[0][2] or f"after {nums[0][1]} {unit}")
                else:
                    cadence = f"{kind}: " + x.safe(', '.join(c['args'][1:]))
                if notes:
                    cadence += f" [{'; '.join(x.safe(n) for n in uniq(notes))}]"
                jobs = handed_jobs(x, m, *A[0], c['line'])
                out.append({'kind': kind, 'jobs': jobs, 'where': m, 'line': c['line'], 'cadence': cadence, 'api': c['name']})
        for c in f['calls']:  # a Quartz trigger: the schedule handed to withSchedule, the job named by newJob
            if c['name'] == 'withSchedule' and c['arg_toks'] and any(i.startswith('org.quartz') for i in m.cls.jfile.imports) and m.role not in ('test', 'hook'):
                jobs = [j for n in f['calls'] if n['name'] == 'newJob' and n['arg_toks'] for cls in value_classes(x, m, *n['arg_toks'][0], n['line']) for j in job_methods(x, cls)]
                text = x.safe(one_line(m.cls.jfile.text(*c['arg_toks'][0])))
                cron = [java_value(lit) for lit in raw_literals(m.cls.jfile.text(*c['arg_toks'][0])) if lit[0] == '"']
                out.append({'kind': 'trigger', 'jobs': jobs, 'where': m, 'line': c['line'], 'cadence': f"withSchedule({text})", 'api': 'withSchedule', 'cron': cron})
        sched = next((a for a in m.annotations if a.simple == 'Scheduled' and ann_fqn(m.cls.jfile, a.name).startswith('org.springframework.')), None)
        if sched:
            vals = [(k, ann_member(x, m, sched, k)) for k, _ in sched.members()]
            out.append({'kind': '@Scheduled', 'jobs': [m], 'where': m, 'line': sched.line, 'cadence': ', '.join(f"{k} = {x.vtext(v)}" for k, v in vals) or 'no member', 'api': '@Scheduled'})
    x.sched = out
    return out


TIME_LABELS = {'NANOSECONDS': 'ns', 'MICROSECONDS': 'us', 'MILLISECONDS': 'ms', 'SECONDS': 's', 'MINUTES': 'min', 'HOURS': 'h', 'DAYS': 'd'}


def unit_conversion(x, m, p, q, line):
    """(quantity, its unit, where the quantity comes from) of `TimeUnit.HOURS.toSeconds(periodHours)` in tokens p..q whose quantity is
    worked out, else None"""
    tc = chain_maps(m)[0].get(q - 1)
    recv = re.sub(r'\s+', '', tc['recv']) if tc else ''
    if tc and tc['i'] >= p and tc['arg_toks'] and re.fullmatch(r'(?:java\.util\.concurrent\.)?TimeUnit\.[A-Z]+', recv) \
            and tc['name'] in ('toNanos', 'toMicros', 'toMillis', 'toSeconds', 'toMinutes', 'toHours', 'toDays'):
        n, _, prov = dur_number(x, m, *tc['arg_toks'][0], line)
        unit = recv.split('.')[-1]
        if n is not None and unit in DUR_UNITS:
            return n, unit, prov
    return None


def first_run_phrase(x, m, p, q, line):
    """`at the next 06:00 local time (option --at; the JVM's default time zone)` for a delay that a project method computes from the
    current time and a time-of-day option, else None; a local the delay names is followed to its initialiser"""
    T = m.cls.jfile.toks
    a, b = strip_parens(T, p, q)
    if b - a == 1 and T[a].kind == 'id':
        inits = [(ln, r) for ln, r in m.facts['local_inits'].get(T[a].text, []) if ln <= line]
        if inits:
            line, (a, b) = inits[-1]
    for c in m.facts['calls']:
        if a <= c['i'] < b and len(c['arg_toks']) == 1:
            (ap, aq), = c['arg_toks']
            od = option_default(x, m.cls, T[ap].text) if aq - ap == 1 and T[ap].kind == 'id' else None
            for t in resolve_call(x, m, c):
                now = next((k for k in t.facts['calls'] if k['name'] == 'now'), None) if t.body else None
                if now and od:
                    zone = f"time zone {x.code_text(t.cls.jfile, *now['arg_toks'][0])}" if now['arg_toks'] else "the JVM's default time zone"
                    text = f"at the next {od[1]} local time (option {od[0]}; {zone})" if od[1] else f"at the next time of day of option {od[0]} (no default; {zone})"
                    qm = next((k for k in range(a, b) if T[k].text == '?' and T[k].kind == 'op'), None)
                    skip = [option_default(x, m.cls, T[k].text) for k in range(a, qm or a) if T[k].kind == 'id']
                    return text + ''.join(f", unless option {o[0]} is set (then after its value)" for o in skip if o)
    return None


def schedule_line(x, s):
    jobs = ', '.join(f"{j.label} ({j.id})" for j in s['jobs']) or ('a job outside the project' if s['kind'] in ('trigger', '@Scheduled') else f"a lambda or a job outside the project, handed over in {s['where'].label}")
    where = s['where']
    return f"{jobs} — {s['kind']}: {s['cadence']} — set in {where.label} ({where.id}) {where.cls.file}:{s['line']}"


def entry_schedules(x, e):
    """the schedules that run an entry point, and the ones its closure sets"""
    keys = entry_closure(x, e)
    return [s for s in schedules(x) if e in s['jobs'] or s['where'].key in keys]


# -------------------------------------------------------------------------------- files

def pattern_text(x, m, rng, line):
    """a date pattern argument's text: the literal, or the value a configuration key it reads holds"""
    v = evaluate(x, m, *rng, line)
    if v and 'str' in v:
        return v['str']
    for pth in file_path_values(x, m, *rng, line):
        text = config_paths(x, pth)[0]
        if '{{' not in text:
            return text
    return None


def pattern_of(x, m, a, b, line, depth=0):
    """the pattern literal of a date formatter an expression is: `DateTimeFormatter.ofPattern("…")`, `new SimpleDateFormat("…")`,
    a local or a field holding one"""
    T = m.cls.jfile.toks
    a, b = strip_parens(T, a, b)
    if b <= a or depth > 4:
        return None
    by_end, _ = chain_maps(m)
    tc = by_end.get(b - 1)
    if tc and tc['name'] == 'ofPattern' and tc['arg_toks'] and tc['i'] >= a:
        return pattern_text(x, m, tc['arg_toks'][0], line)
    n = next((n for n in m.facts['news'] if n['i'] == a and n['end'] == b - 1 and type_name(n['type']) in ('SimpleDateFormat', 'DateTimeFormatterBuilder') and n['arg_toks']), None)
    if n:
        return pattern_text(x, m, n['arg_toks'][0], line)
    if b - a == 1 and T[a].kind == 'id':
        name = T[a].text
        inits = [(ln, r) for ln, r in m.facts['local_inits'].get(name, []) if ln <= line]
        if inits:
            ln, (p, q) = inits[-1]
            return pattern_of(x, m, p, q, ln, depth + 1)
        fl = field_of(x, m.cls, name)
        pm = next((p for p in x.init_pms[fl.cls.key] if p.name == f"<field {name}>"), None) if fl and fl.init else None
        if pm:
            return pattern_of(x, pm, fl.init[0], fl.init[1], fl.line, depth + 1)
    return None


def join_paths(left, right, sibling=False):
    if sibling:
        left = left.rpartition('/')[0]
    if not left:
        return right
    return left + ('' if left.endswith(('/', '\\')) else '/') + right


def config_paths(x, text):
    """a template with each `{{key}}` a properties file holds (a credential key never) written as that file's value, and the keys it
    expanded"""
    keys = []

    def expand(mm):
        hit = config_value(x, mm.group(1)) if not SENSITIVE.search(mm.group(1)) else None
        if hit:
            keys.append(f"{mm.group(1)} in {hit[0]}")
            return hit[1]
        return mm.group(0)
    out = re.sub(r'\{\{([^{}]+)\}\}', expand, text)
    if getattr(x, 'cfg_keys', None) is not None:
        x.cfg_keys += keys  # keys expanded inside the expression too (a `replace` over one) are the event's
    return out, keys


def file_path_values(x, m, a, b, line, depth=0):
    """the paths an expression gives, as templates whose run-time parts are `{{name}}`: literals, concatenations, `String.format`,
    `Paths.get`, `Path.of`, `new File`, `resolve`, `replace`, a date formatted by a pattern (`{{yyyyMMdd}}`, the pattern as
    written), a local, a field, a parameter (the values its callers give), a configuration read"""
    T = m.cls.jfile.toks
    a, b = strip_parens(T, a, b)
    if b <= a or depth > 14:
        return []
    jf = m.cls.jfile
    plus = top_split(T, a, b, '+')
    if len(plus) > 1 and all(q > p for p, q in plus):
        combos = ['']
        for p, q in plus:
            opts = file_path_values(x, m, p, q, line, depth + 1) or ['{{' + re.sub(r'\s+', '', jf.text(p, q)) + '}}']
            combos = [c + o for c in combos for o in opts][:8]
        return combos
    top = top_split(T, a, b, '?')
    if len(top) == 2 and top[0][1] > top[0][0]:  # a ternary: either branch
        col = top_split(T, top[1][0], b, ':')
        if len(col) == 2:
            return uniq(file_path_values(x, m, *col[0], line, depth + 1) + file_path_values(x, m, *col[1], line, depth + 1))[:8]
    by_end, _ = chain_maps(m)
    n = next((n for n in m.facts['news'] if n['i'] == a and n['end'] == b - 1 and type_name(n['type']) == 'File'), None)
    if n and n['arg_toks']:
        combos = ['']
        for idx, (p, q) in enumerate(n['arg_toks']):
            opts = file_path_values(x, m, p, q, line, depth + 1) or ['{{' + re.sub(r'\s+', '', jf.text(p, q)) + '}}']
            combos = [join_paths(c, o) if idx else o for c in combos for o in opts][:8]
        return combos
    tc = by_end.get(b - 1)
    if tc and tc['i'] >= a:
        nm, A = tc['name'], tc['arg_toks']
        if nm in CLEAN_CALLS and tc['recv_toks'] and not A:
            return file_path_values(x, m, *tc['recv_toks'], line, depth + 1)
        if nm in ('get', 'of') and tc['recv'] in ('Paths', 'Path', 'java.nio.file.Paths', 'java.nio.file.Path') and A:
            combos = ['']
            for idx, (p, q) in enumerate(A):
                opts = file_path_values(x, m, p, q, line, depth + 1) or ['{{' + re.sub(r'\s+', '', jf.text(p, q)) + '}}']
                combos = [join_paths(c, o) if idx else o for c in combos for o in opts][:8]
            return combos
        if nm in ('resolve', 'resolveSibling') and tc['recv_toks'] and len(A) == 1:
            base = file_path_values(x, m, *tc['recv_toks'], line, depth + 1) or ['{{' + re.sub(r'\s+', '', tc['recv']) + '}}']
            opts = file_path_values(x, m, *A[0], line, depth + 1) or ['{{' + re.sub(r'\s+', '', jf.text(*A[0])) + '}}']
            return [join_paths(bs, o, nm == 'resolveSibling') for bs in base for o in opts][:8]
        if nm == 'replace' and tc['recv_toks'] and len(A) == 2:
            old = evaluate(x, m, *A[0], line)
            base = [config_paths(x, bs)[0] for bs in file_path_values(x, m, *tc['recv_toks'], line, depth + 1)]
            new = file_path_values(x, m, *A[1], line, depth + 1) or ['{{' + re.sub(r'\s+', '', jf.text(*A[1])) + '}}']
            if old and 'str' in old and base:
                return [bs.replace(old['str'], nw) for bs in base for nw in new][:8]
        tgts = [t for t in resolve_call(x, m, tc) if t.body and t.facts['returns'] and type_name(t.ret) in ('String', 'Path', 'File')] if tc['recv'] not in ('Paths', 'Path') else []
        if tgts and nm not in CLEAN_CALLS and nm not in ('replace', 'resolve', 'resolveSibling', 'format') and not (
                CONFIG_TEXT.match(re.sub(r'\s+', '', jf.text(a, b))) and re.search(r'config|prop|setting|env|reader', tc['recv'], re.I)):
            got = []
            if not hasattr(x, 'bindings'):
                x.bindings = {}
            for t in tgts[:2]:
                mine = {(t.key, pr[1]): (m, A[k], line) for k, pr in enumerate(t.params) if k < len(A)}
                saved = {k: x.bindings.get(k) for k in mine}
                x.bindings.update(mine)  # inside this call's result, a parameter is the argument this call passes
                try:
                    for ln, txt, (rp, rq) in t.facts['returns']:
                        got += file_path_values(x, t, rp, rq, ln, depth + 1)
                finally:
                    for k, v in saved.items():
                        if v is None:
                            x.bindings.pop(k, None)
                        else:
                            x.bindings[k] = v
            if got:
                return uniq(got)[:8]
        if nm == 'format' and A and tc['recv'] not in ('String',):
            pat = pattern_of(x, m, *A[0], line) or (pattern_of(x, m, *tc['recv_toks'], line) if tc['recv_toks'] else None)
            if pat:
                return ['{{' + pat + '}}']
        if nm == 'format' and tc['recv_toks'] and len(A) == 1 and pattern_of(x, m, *tc['recv_toks'], line):
            return ['{{' + pattern_of(x, m, *tc['recv_toks'], line) + '}}']
    if b - a == 1 and T[a].kind == 'id':
        name = T[a].text
        inits = [(ln, r) for ln, r in m.facts['local_inits'].get(name, []) if ln <= line and name not in m.facts.get('foreach', ())]
        if inits:
            ln, (p, q) = inits[-1]
            if not re.search(r'(?<![\w$.])' + re.escape(name) + r'(?![\w$])', jf.text(p, q)):
                got = file_path_values(x, m, p, q, ln, depth + 1)
                if got:
                    return got
    if (b - a == 1 and T[a].kind == 'id') or (b - a == 3 and T[a].text == 'this' and T[a + 1].text == '.' and T[b - 1].kind == 'id'):
        name = T[b - 1].text
        fl = field_of(x, m.cls, name)
        idx = next((i for i, p in enumerate(m.params) if p[1] == name), None)
        if fl and idx is None and any(an.simple in PICOCLI_OWNERS and ann_fqn(fl.cls.jfile, an.name).startswith('picocli.') for an in fl.annotations):
            return ['{{' + name + '}}']  # a command-line option: its value is the run's
        bound = getattr(x, 'bindings', {}).get((m.key, name)) if idx is not None else None
        if bound and not m.facts['local_inits'].get(name):
            return file_path_values(x, bound[0], *bound[1], bound[2], depth + 1)
        if idx is not None and not m.facts['local_inits'].get(name):
            got = []
            sites = get_sites(x).get(m.key, [])
            scope = getattr(x, 'path_scope', None)
            sites = [s for s in sites if scope is None or s[0].key in scope[1]] or sites  # an entry point's files come from the calls its own run makes
            for caller, cc in sites:
                if idx < len(cc['arg_toks']):
                    got += file_path_values(x, caller, *cc['arg_toks'][idx], cc['line'], depth + 1)
            if got:
                return uniq(got)[:8]
        elif fl and idx is None:
            got = []
            pm = next((p for p in x.init_pms[fl.cls.key] if p.name == f"<field {name}>"), None) if fl.init else None
            if pm:
                got += file_path_values(x, pm, fl.init[0], fl.init[1], fl.line, depth + 1)
            for mm, p, q, ln in field_assignments(x, fl.cls, name):
                got += file_path_values(x, mm, p, q, ln, depth + 1)
            if got:
                return uniq(got)[:8]
    if T[a].text == 'String' and b - a > 4 and T[a + 1].text == '.' and T[a + 2].text == 'format' and match(T, a + 3, '(', ')') == b - 1:
        args = split_args(T, a + 3, b - 1)
        fmt = evaluate(x, m, *args[0], line) if args else None
        if fmt and 'str' in fmt:
            rest = [file_path_values(x, m, p, q, line, depth + 1) or ['{{' + re.sub(r'\s+', '', jf.text(p, q)) + '}}'] for p, q in args[1:]]
            out, pos, k = '', 0, 0
            for mm in FORMAT_SPEC.finditer(fmt['str']):
                out += fmt['str'][pos:mm.start()]
                pos = mm.end()
                if mm.group(1) == '%':
                    out += '%'
                elif mm.group(1) == 'n':
                    out += '\n'
                else:
                    out += rest[k][0] if k < len(rest) else mm.group()
                    k += 1
            return [out + fmt['str'][pos:]]
    out = []
    for v in resolve_values(x, m, a, b, line):
        if 'str' in v:
            out.append(v['str'])
        elif 'template' in v:
            out.append(v['template'])
        elif 'num' in v:
            out.append(v['num'])
        else:
            out.append('{{' + re.sub(r'\s+', '', v.get('expr', jf.text(a, b))) + '}}')
    return uniq(out)[:8]


def path_arg_is_path(x, m, a, b, line):
    """an argument that names a file - a string, a `File`, a `Path`, a construction of either - not a stream or a writer handed on"""
    T = m.cls.jfile.toks
    a, b = strip_parens(T, a, b)
    if T[a].text == 'new':
        return T[a + 1].text == 'File'
    t = type_name(expr_type(x, m, a, b, line))
    return t in ('String', 'File', 'Path', 'URI', '') or T[a].kind in ('str', 'tb')


def file_events(x, m):
    """[{dir, api, line, i, end, paths, format, via, sheets, workbook, var}] of the files a method writes (`write`), reads (`read`) or
    makes (`mkdir`): `Files` methods, `FileWriter`, `FileOutputStream`, `PrintWriter` / `PrintStream` on a path, `FileReader`,
    `FileInputStream`, `Scanner` on a file, a POI workbook written to an output stream (with its sheet names), a commons-csv printer
    over a writer"""
    f = m.facts
    scope = getattr(x, 'path_scope', None)
    key = ('file_events', scope[0] if scope else None)
    if key in f:
        return f[key]
    out = []
    f[key] = out

    def event(kind, api, c, start, idx):
        A = c['arg_toks']
        if len(A) <= idx or not path_arg_is_path(x, m, *A[idx], c['line']):
            return
        x.cfg_keys = []
        exp = [config_paths(x, pth) for pth in file_path_values(x, m, *A[idx], c['line'])]
        seen_keys, x.cfg_keys = x.cfg_keys, None
        paths = [e[0] for e in exp]
        var = None
        for name, inits in f['local_inits'].items():
            if any(p <= start and c['end'] < q for ln, (p, q) in inits):
                var = name
        ext = [re.search(r'\.(\w{1,5})$', pth.rstrip('/')) for pth in paths]
        fmt = 'directory' if api.endswith(('createDirectories', 'createDirectory')) else next((e.group(1).lower() for e in ext if e), '')
        append = None
        if api in ('FileWriter', 'FileOutputStream') and len(A) > 1:
            v = evaluate(x, m, *A[1], c['line'])
            append = v['bool'] == 'true' if v and 'bool' in v else None
        out.append({'dir': kind, 'api': api, 'line': c['line'], 'i': start, 'end': c['end'], 'paths': paths, 'format': fmt, 'via': [], 'sheets': [], 'workbook': None,
                    'var': var, 'append': append, 'arg': A[idx], 'config': uniq(seen_keys + [k for e in exp for k in e[1]])})
    for c in f['calls']:
        if c['recv'] in ('Files', 'java.nio.file.Files'):
            start = c['recv_toks'][0]
            if c['name'] in FILES_WRITE:
                event('mkdir' if c['name'].startswith('create') and c['name'] != 'createFile' else 'write', f"Files.{c['name']}", c, start, FILES_WRITE[c['name']])
            elif c['name'] in FILES_READ:
                event('read', f"Files.{c['name']}", c, start, FILES_READ[c['name']])
        elif c['recv'] == 'CSVParser' and c['name'] == 'parse' and c['arg_toks']:
            event('read', 'CSVParser.parse', c, c['recv_toks'][0], 0)
        elif c['recv'] == 'WorkbookFactory' and c['name'] == 'create' and c['arg_toks'] and m.cls.jfile.toks[c['arg_toks'][0][0]].text == 'new':
            event('read', 'WorkbookFactory.create', c, c['recv_toks'][0], 0)
    for n in f['news']:
        t = type_name(n['type'])
        if n.get('chain') or not n['arg_toks']:
            continue
        if t in ('FileWriter', 'FileOutputStream', 'PrintWriter', 'PrintStream'):
            event('write', t, n, n['i'], 0)
        elif t in ('FileReader', 'FileInputStream'):
            event('read', t, n, n['i'], 0)
        elif t == 'Scanner' and m.cls.jfile.toks[n['arg_toks'][0][0]].text == 'new' or t == 'Scanner' and type_name(expr_type(x, m, *n['arg_toks'][0], n['line'])) in ('File', 'Path'):
            event('read', 'Scanner', n, n['i'], 0)
        elif t in ('XSSFWorkbook', 'HSSFWorkbook') and m.cls.jfile.toks[n['arg_toks'][0][0]].text == 'new' and m.cls.jfile.toks[n['arg_toks'][0][0] + 1].text == 'File':
            event('read', t, n, n['i'], 0)
    contains = lambda ev, p, q: p <= ev['i'] and ev['end'] < q
    for n in f['news']:  # a commons-csv printer over a writer: the file is a CSV
        if type_name(n['type']) == 'CSVPrinter' and n['arg_toks']:
            p, q = n['arg_toks'][0]
            name = m.cls.jfile.toks[p].text if q - p == 1 else None
            for ev in out:
                if contains(ev, p, q) or (name and ev['var'] == name):
                    ev['via'].append('CSVPrinter')
                    ev['format'] = 'csv'
    for c in f['calls']:  # a POI workbook written to an output stream: the sheets it was given
        if c['name'] == 'write' and c['arg_toks'] and c['recv_toks'] and type_name(expr_type(x, m, *c['recv_toks'], c['line'])) in WORKBOOK_TYPES:
            p, q = c['arg_toks'][0]
            name = m.cls.jfile.toks[p].text if q - p == 1 else None
            sheets = workbook_sheets(x, m, c['recv'])
            for ev in out:
                if ev['dir'] == 'write' and (contains(ev, p, q) or (name and ev['var'] == name)):
                    ev['via'].append('POI workbook ' + c['recv'])
                    ev['workbook'], ev['sheets'] = c['recv'], sheets
                    ev['format'] = ev['format'] or 'xlsx'
    return out


def workbook_sheets(x, m, recv, depth=0):
    """the sheet names a workbook is given: `createSheet("…")` on it in the method, else in the project methods it calls"""
    out = []
    for c in m.facts['calls']:
        if c['name'] == 'createSheet' and c['recv'] == recv:
            v = evaluate(x, m, *c['arg_toks'][0], c['line']) if c['arg_toks'] else None
            out.append(value_plain(v) if v and 'expr' not in v else '{{' + (c['args'][0] if c['args'] else 'unnamed') + '}}' if c['arg_toks'] else '<default name>')
    if not out and depth < 3:
        for t, how, _ in m.edges:
            if how == 'call':
                out += workbook_sheets(x, t, next((p[1] for p in t.params if type_name(p[0]) in WORKBOOK_TYPES), recv), depth + 1)
    return uniq(out)


def event_text(x, ev):
    paths = ' | '.join(quoted(x.mask(p), 'json') for p in ev['paths']) or '<?>'
    return (f"line {ev['line']} {ev['api']} -> {paths}" + (f" ({ev['format']})" if ev['format'] else '')
            + (' appends' if ev['append'] else ' overwrites' if ev['append'] is False else '')
            + (f" via {', '.join(ev['via'])}" if ev['via'] else '')
            + (f" sheets {', '.join(quoted(x.mask(s), 'json') for s in ev['sheets'])}" if ev['sheets'] else '')
            + (f" (from {'; '.join(x.safe(k) for k in ev['config'])})" if ev['config'] else ''))


def kept_events(x, m, kinds):
    """the events of a method of those kinds, an input that is a data file of the project left to the data catalog"""
    out = []
    files = {t['file'] for t in x.tables} | {fp for fp, _ in x.jsons}
    for ev in file_events(x, m):
        if ev['dir'] not in kinds:
            continue
        if ev['dir'] == 'read' and all(re.match(r'\{\{[^{}]*\(', p) for p in ev['paths']):
            continue  # the file a project method returns: the runtime-file source is its data
        if ev['dir'] == 'read' and ev['paths'] and all(resource_file(x, p, m.cls.file) in files for p in ev['paths'] if '{{' not in p) and not any('{{' in p for p in ev['paths']):
            continue
        out.append(ev)
    return out


def method_file_lines(x, m):
    """(writes, reads) lines of the files a method itself writes, makes and reads"""
    return [event_text(x, ev) for ev in kept_events(x, m, ('write', 'mkdir'))], [event_text(x, ev) for ev in kept_events(x, m, ('read',))]


def file_sources(x, in_scope_fn=lambda m: True):
    """the output and input files of the source as data sources, one per writing or reading site"""
    out = {}
    for m in x.methods:
        if not m.body or not in_scope_fn(m):
            continue
        for ev in kept_events(x, m, ('write', 'mkdir', 'read')):
            reading = ev['dir'] == 'read'
            sid = stable_id(f"{'input' if reading else 'output'}::{m.key}::{ev['line']}")
            paths = [x.mask(p) for p in ev['paths']]
            notes = ev['config']
            entries = entries_reaching(x, [m])
            recv = []
            for e in entries:
                for a in entry_arg_names(x, e):
                    if any('{{' + a['name'] + '}}' in p for p in ev['paths']):
                        recv.append({'entry': e.label, 'entryId': e.id, **{k: v for k, v in a.items() if k != 'name'}, 'argument': a['name']})
            rec = {'id': sid, 'name': paths[0] if paths else ev['api'], 'kind': 'input-file' if reading else 'output-file', 'path': paths, 'api': ev['api'], 'format': ev['format'],
                   'line': ev['line'], 'method': m.label, 'methodId': m.id, 'entryPoints': [{'entry': e.label, 'entryId': e.id, 'kind': e.entry['kind']} for e in entries],
                   'usedBy': uniq([m.id] + [e.id for e in entries])}
            if not reading:
                rec['drives'] = False
                rec['append'] = ev['append']
                rec['sheets'] = [x.mask(s) for s in ev['sheets']]
                rec['via'] = ev['via']
            if notes:
                rec['configuration'] = [x.mask(n) for n in notes]
            if recv:
                rec['receivedAs'] = recv
            out[sid] = rec
    return out


LOG_VARIABLE = re.compile(r'\$\{(sys|env):([^:}]+)(?::-([^}]*))?\}')


def condition_paths(x, m, p, q, line):
    """[(condition, [path templates])] of the value of a path expression: one pair per branch when it is, or names a local initialised
    with, `cond ? a : b`, else one pair with an empty condition"""
    T = m.cls.jfile.toks
    a, b = strip_parens(T, p, q)
    tc = chain_maps(m)[0].get(b - 1)
    if tc and tc['i'] >= a and tc['name'] in CLEAN_CALLS and tc['recv_toks'] and not tc['arg_toks']:
        a, b = tc['recv_toks']
    if b - a == 1 and T[a].kind == 'id':
        inits = [(ln, r) for ln, r in m.facts['local_inits'].get(T[a].text, []) if ln <= line]
        if inits:
            line, (a, b) = inits[-1]
    top = top_split(T, a, b, '?')
    if len(top) == 2 and top[0][1] > top[0][0]:
        col = top_split(T, top[1][0], b, ':')
        if len(col) == 2:
            cond = x.safe(x.code_text(m.cls.jfile, *top[0]))
            return [(cond, file_path_values(x, m, *col[0], line)), (f"!({cond})", file_path_values(x, m, *col[1], line))]
    return [('', file_path_values(x, m, a, b, line))]


def log_sources(x, in_scope_fn=lambda m: True):
    """the file a log4j 2 file appender writes, as an `output-file` of format `log`: its `fileName` with each `${sys:name}` the code sets
    (`System.setProperty`) resolved to the path expression it is given (a condition on a branch kept), its default when the
    property is unset, and each place the code removes the appender"""
    out = {}
    for rel, framework, root in x.logging:
        if framework != 'log4j2':
            continue
        for ap in root.iter():
            if not isinstance(ap.tag, str) or local(ap.tag) not in FILE_APPENDERS or not ap.get('fileName'):
                continue
            raw, name = ap.get('fileName'), ap.get('name', '')
            paths, sets, default = [], [], []
            for vm in LOG_VARIABLE.finditer(raw):
                kind, prop, dflt = vm.groups()
                if dflt is not None:
                    default.append(raw.replace(vm.group(0), dflt))
                for m in x.methods:
                    if not m.body or not in_scope_fn(m):
                        continue
                    for c in m.facts['calls']:
                        if kind == 'sys' and c['name'] == 'setProperty' and c['recv'] in ('System', 'java.lang.System') and len(c['arg_toks']) == 2                                 and (c['arg_values'][0] or {}).get('str') == prop:
                            x.path_scope = None
                            branches = [(cond, [config_paths(x, pth)[0] for pth in vals]) for cond, vals in condition_paths(x, m, *c['arg_toks'][1], c['line'])]
                            sets.append((m, c, branches))
            if not sets:
                paths = [LOG_VARIABLE.sub(lambda vm: vm.group(3) or vm.group(0), raw)]
            removals = []
            for m in x.methods:
                for c in m.facts['calls'] if m.body and in_scope_fn(m) else []:
                    if c['name'] == 'removeAppender' and any((v or {}).get('str') == name for v in c['arg_values']):
                        removals.append({'method': m.label, 'methodId': m.id, 'line': c['line'], 'when': under(x, m, c['i'])})
            rec_base = {'kind': 'output-file', 'api': f"log4j2 appender {local(ap.tag)} {quoted(name, 'json')}", 'format': 'log', 'drives': False,
                        'append': (ap.get('append') or 'true').lower() != 'false', 'sheets': [], 'via': [f"log4j2 appender {local(ap.tag)} {quoted(name, 'json')} in {rel}"],
                        'appender': {'file': rel, 'name': name, 'fileName': raw}, 'removedBy': removals}
            for m, c, branches in sets or [(None, None, [('', paths)])]:
                entries = entries_reaching(x, [m]) if m else []
                templates = [pth for _, vals in branches for pth in vals]
                sid = stable_id(f"output::log::{rel}::{name}::{m.key if m else ''}")
                out[sid] = {'id': sid, 'name': x.mask(' | '.join(templates)) if templates else raw, 'path': [x.mask(t) for t in templates], **rec_base,
                            'line': c['line'] if c else None, 'method': m.label if m else None, 'methodId': m.id if m else None,
                            'entryPoints': [{'entry': e.label, 'entryId': e.id, 'kind': e.entry['kind']} for e in entries],
                            'usedBy': uniq(([m.id] if m else []) + [e.id for e in entries]),
                            'setBy': {'property': LOG_VARIABLE.search(raw).group(2), 'method': m.label, 'methodId': m.id, 'line': c['line'],
                                      'branches': [{'when': cond, 'path': [x.mask(v) for v in vals]} for cond, vals in branches]} if m else None,
                            'default': [x.mask(d) for d in default]}
    return out


RUN_OUTPUT_KINDS = ('csv', 'xlsx', 'json', 'other')


def template_regex(x, template, defaults):
    """a regex for the files a path template names - each `{{option}}` with a default replaced by it, a leading `{{…}}/` any folders, any
    other `{{…}}` one name - None for a template that is only run-time parts"""
    text = re.sub(r'\{\{([^{}]+)\}\}', lambda mm: defaults.get(mm.group(1)) or mm.group(0), template).replace('\\', '/')
    if not re.sub(r'\{\{[^{}]+\}\}', '', text).strip('/'):
        return None
    rx = ''.join('[^/]*' if part.startswith('{{') else re.escape(part) for part in re.split(r'(\{\{[^{}]+\}\})', text))
    if rx.startswith('[^/]*/'):
        rx = '(?:.*/)?' + rx[len('[^/]*/'):]
    return re.compile(rx)


def run_outputs(x):
    """{file: why} of the files in the source tree that an earlier run left: one whose path an `output-file` template names (a log
    appender's file included), one under a folder the code makes, one in an `output/` folder at the project root that no code reads. They
    are run output, not data: no rows and no data source"""
    if not x.classes:
        return {}
    defaults = {}
    for c in x.classes:
        for a, owner, h in command_elements(x, c) if picocli_ann(c.annotations, c.jfile, 'Command') else []:
            if isinstance(owner, Field):
                od = option_default(x, h, owner.name)
                if od and od[1]:
                    defaults.setdefault(owner.name, od[1])
    written = sorted([r for r in file_sources(x).values() if r['kind'] == 'output-file'] + list(log_sources(x).values()), key=lambda r: r['format'] == 'directory')
    reads = [template_regex(x, t, defaults) for r in file_sources(x).values() if r['kind'] == 'input-file' for t in r['path']]
    out = {}
    for f in x.files:
        if file_kind(f) not in RUN_OUTPUT_KINDS:
            continue
        why = None
        for r in written:
            for t in r['path']:
                rx = template_regex(x, t, defaults)
                if rx and r['format'] != 'directory' and rx.fullmatch(f):
                    why = f"matches {quoted(t, 'json')}"
                elif rx and r['format'] == 'directory' and re.match(rx.pattern + '/', f):
                    why = f"under the folder {quoted(t, 'json')} the code makes"
                if why:
                    break
            if why:
                break
        if not why and f.split('/')[0].lower() == 'output' and '/' in f and not any(rx and rx.fullmatch(f) for rx in reads):
            why = 'in an output/ folder at the project root that no code reads'
        if why:
            out[f] = why
    return out


def entry_arg_names(x, e):
    """[{name, ...}] the command-line arguments an entry point receives, by the name a template shows: a picocli option's or
    parameter's field, `args[i]`"""
    out = []
    if e.entry['kind'] == 'command':
        for a, owner, h in command_elements(x, e.cls):
            names = ann_member(x, h, a, 'names')
            out.append({'name': owner.name if isinstance(owner, Field) else owner.name, 'names': [value_plain(v) for v in names['list']] if names and 'list' in names else [value_plain(names)] if names else [],
                        'kind': 'option' if a.simple == 'Option' else 'parameters'})
    if e.entry['kind'] == 'main':
        out += [{'name': f"args[{r['index']}]", 'index': r['index']} for r in args_reads(x, e) if not r.get('whole')]
    for c in entry_commands(x, e):
        out += entry_arg_names(x, c)
    return out


def entry_report(x, e):
    """the groups of lines that say what an entry point reads, gives and does: arguments, exit codes, schedules, files written and
    read - own to it and reached through its calls"""
    keys = entry_closure(x, e)
    reached = [m for m in x.methods if m.key in keys and m.role not in ('test', 'hook')]
    x.path_scope = (e.key, keys)
    try:
        return entry_report_in_scope(x, e, keys, reached)
    finally:
        x.path_scope = None


def entry_report_in_scope(x, e, keys, reached):
    launcher = e.entry.get('launches')
    rep = {'arguments': entry_arguments(x, e), 'exits': [], 'schedules': [] if launcher else [schedule_line(x, s) for s in entry_schedules(x, e)], 'writes': [], 'reads': []}
    rep['exits'] = [exit_line(x, s) + ('' if m is e else f" (in {m.label})") for s, m in entry_exits(x, e)]
    for m in sorted([] if launcher else reached, key=lambda mm: (mm is not e, mm.cls.file, mm.line)):
        tag = '' if m is e else f" (in {m.label})"
        w, r = method_file_lines(x, m)
        rep['writes'] += [t + tag for t in w]
        rep['reads'] += [t + tag for t in r]
    return rep


def entry_lines(x, e):
    """`entry_report` as card and profile lines under their group headings"""
    rep = entry_report(x, e)
    out = [f"kind: {e.entry['kind']} ({e.entry['via']})"]
    if e.entry.get('launches'):
        c = e.entry['launches']
        out.append(f"launches command {c.label} ({c.id}): its arguments, exit codes, schedules and files are under that entry")
    for l in launchers_of(x, e):
        out.append(f"launched by {l.label} ({l.id}) {l.cls.file}:{l.line} — " + '; '.join(exit_line(x, s) for s in exit_sites(x, l)))
    for head in ('arguments', 'exits', 'schedules', 'writes', 'reads'):
        if rep[head]:
            out.append(f"{head}:")
            out += [f"  {t}" for t in rep[head]]
    return out


def entry_profile(x):
    if not x.entries:
        return []
    L = ['## ENTRY POINTS']
    for e in x.entries:
        if e.entry.get('launches'):
            continue
        L.append(f"  {e.label} ({e.id}) {e.cls.file}:{e.line} role={e.role}")
        L += [f"    {t}" for t in entry_lines(x, e)]
    L.append('')
    scs = schedules(x)
    if scs:
        L.append('## SCHEDULES')
        L += [f"  {schedule_line(x, s)}" for s in scs]
        L.append('')
    return L


# ------------------------------------------------------------------------------------------------ schema

class SchemaRows(list):
    """schema.md's rows in file order, [(patterns, status)], each pattern compiled once and each name's status kept"""

    def __init__(self, rows):
        super().__init__(rows)
        self.compiled = [([re.compile('.*'.join(re.escape(s) for s in p.split('*'))) for p in pats], status) for pats, status in rows]
        self.memo = {}


def schema_rows(path=SCHEMA_FILE):
    rows = []
    if os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            for line in fh:
                if line.startswith('| `'):
                    cells = [c.strip() for c in line.strip().strip('|').split('|')]
                    rows.append((re.findall(r'`([^`]+)`', cells[0]), cells[-1]))
    return SchemaRows(rows)


def schema_status(rows, name):
    """the status of the first row a pattern of which matches the whole name, None when no row does"""
    if name in rows.memo:
        return rows.memo[name]
    st = next((status for rxs, status in rows.compiled if any(rx.fullmatch(name) for rx in rxs)), None)
    rows.memo[name] = st
    return st


# ------------------------------------------------------------------------------------------------ check

RAW_LITERAL = re.compile(r'"""(?:\\.|[^\\])*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])+\'|(?<![\w$.])(?:0[xX][0-9a-fA-F_]+[lL]?|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?[fFdDlL]?)(?![\w$])|\b(?:true|false)\b')
JAVA_ESCAPE = re.compile(r'\\(?:u+([0-9a-fA-F]{4})|([0-3][0-7]{0,2}|[4-7][0-7]?)|(.))', re.S)
JAVA_ESCAPED = {'b': '\b', 't': '\t', 'n': '\n', 'f': '\f', 'r': '\r', 's': ' ', '"': '"', "'": "'", '\\': '\\', '\n': ''}
RAW_BY = re.compile(r'\bBy\s*\.\s*(id|name|className|tagName|linkText|partialLinkText|cssSelector|xpath)\s*\(\s*("(?:\\.|[^"\\\n])*")\s*\)')
RAW_FINDBY = re.compile(r'@FindBy\s*\(([^()]*(?:\([^()]*\)[^()]*)*)\)')
RAW_TEST = re.compile(r'@(?:[\w.]+\.)?(Test|ParameterizedTest|RepeatedTest|TestFactory|TestTemplate)\b(?:\s*\((?:[^()]|\([^()]*\))*\))?(?:\s*@[\w.]+(?:\s*\((?:[^()]|\([^()]*\))*\))?)*\s*'
                      r'(?:(?:public|protected|private|static|final|synchronized)\s+)*(?:<[^>]*>\s*)?[\w.<>\[\], ?]+\s+(\w+)\s*\(')


def blank_comments(code):
    """the code with every comment blanked to spaces (line breaks kept) and every string, char and text block kept - a
    `//` inside a string (an XPath) is no comment"""
    return re.sub(r'"""(?:\\.|[^\\])*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])+\'|//[^\n]*|/\*.*?\*/',
                  lambda mm: re.sub(r'[^\n]', ' ', mm.group()) if mm.group().startswith('/') else mm.group(), code, flags=re.S)


def raw_literals(code):
    """literals of a code span read with one regular expression (comments blanked first, strings kept) - shares nothing
    with the tokenizer"""
    blank, pos = [], 0
    for mm in re.finditer(r'"""(?:\\.|[^\\])*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])+\'|//[^\n]*|/\*.*?\*/', code, re.S):
        blank.append(code[pos:mm.start()])
        t = mm.group()
        blank.append(re.sub(r'[^\n]', ' ', t) if t.startswith('/') else t)
        pos = mm.end()
    blank.append(code[pos:])
    text = ''.join(blank)
    lits = []
    for mm in RAW_LITERAL.finditer(text):
        lit = mm.group()
        if lit[0].isdigit():
            j = mm.start() - 1
            while j >= 0 and text[j].isspace():
                j -= 1
            if j >= 0 and text[j] == '-':
                k = j - 1
                while k >= 0 and text[k].isspace():
                    k -= 1
                head = text[:k + 1]
                if k < 0 or (text[k] in '=(,:?!<>&|+-*/%[{;~^' and not head.endswith(('++', '--'))) or re.search(r'\b(?:return|case|throw)$', head):
                    lit = '-' + lit
        lits.append(lit)
    return lits


def java_value(lit):
    """the value of a Java string, char or text-block literal as written, its escapes decoded here, apart from the
    tokenizer: a text block's incidental indentation and its opening line break dropped, as the compiler does"""
    if lit.startswith('"""'):
        body = lit[3:-3]
        lines = body.split('\n')[1:] if '\n' in body else [body]
        widths = [len(ln) - len(ln.lstrip(' \t')) for ln in lines if ln.strip()]
        if lines and not lines[-1].strip():
            widths.append(len(lines[-1]))
        cut = min(widths) if widths else 0
        body = '\n'.join(ln[cut:].rstrip(' \t') for ln in lines)
    else:
        body = lit[1:-1]
    return JAVA_ESCAPE.sub(lambda m: chr(int(m.group(1), 16)) if m.group(1) else chr(int(m.group(2), 8)) if m.group(2)
                           else JAVA_ESCAPED.get(m.group(3), m.group(0)), body)


RAW_REST = re.compile(r'(?:\bwhen\s*\(\s*\)|\bRestAssured|\))\s*\.\s*(get|post|put|patch|delete|head|options|trace)\s*\(')
RAW_URL = re.compile(r'\b(?:URI\s*\.\s*create|new\s+URI|new\s+URL)\s*\(')
RAW_HEADER = re.compile(r'\.\s*(header|cookie|setHeader|setRequestProperty|addRequestProperty|queryParam|formParam)\s*\(\s*("(?:\\.|[^"\\\n])*")\s*,')
RAW_STATUS = re.compile(r'\.\s*statusCode\s*\(\s*(\d{3})\s*\)')
RAW_SQL = re.compile(r'^\s*(?:SELECT\s+(?:\*|DISTINCT\b|[\w.]+\s*[,(]|[^;]*?\bFROM\b)|INSERT\s+INTO\s|UPDATE\s+\S+\s+SET\s|DELETE\s+FROM\s|CREATE\s+(?:UNIQUE\s+|OR\s+REPLACE\s+)?(?:TABLE|INDEX|VIEW)\b'
                     r'|DROP\s+(?:TABLE|INDEX|VIEW)\b|ALTER\s+TABLE\s|TRUNCATE\s+TABLE\s|MERGE\s+INTO\s)', re.I)


def raw_call_args(code, pos):
    """the text between the parenthesis that opens at `pos` and the one that closes it, counted here with the strings skipped"""
    depth, i = 0, pos
    while i < len(code):
        ch = code[i]
        if ch in '"\'':
            q = re.compile(r'"""(?:\\.|[^\\])*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])+\'').match(code, i)
            i = q.end() if q else i + 1
            continue
        depth += ch == '('
        depth -= ch == ')'
        if depth == 0:
            return code[pos + 1:i]
        i += 1
    return code[pos + 1:]


RAW_SCENARIO = re.compile(r'^\s*(?:Scenario Outline|Scenario Template|Scenario|Example)\s*:(.*)$')
RAW_EXAMPLES = re.compile(r'^\s*(?:Examples|Scenarios)\s*:')


def written(v, blob, source=False):
    """value `v` appears in a text rendering as the rendering writes it: `visible` as a value; on a surface of source
    lines (`source`), line by line as the source holds it"""
    if source:
        return all(visible(ln.strip()) in blob for ln in v.split('\n') if ln.strip())
    return visible(v, True) in blob


def check(x):
    misses = collections.defaultdict(list)
    total = collections.Counter()
    hidden = lambda v: isinstance(v, str) and (mask_text(v) != v or any(s in v for s in x.secrets))

    def test(surface, what, where, value, blob, source=False):
        if value is None or hidden(value):
            return
        total[surface] += 1
        if not written(value, blob, source):
            misses[(surface, what)].append(f"{where} {quoted(value[:70])}")
    prof = profile(x)
    card_text = cards(x)
    tdoc, tmd = targets(x)
    tjson = json.dumps(tdoc, ensure_ascii=False)
    procs, sources, smd = data(x)
    sjson = json.dumps(sources, ensure_ascii=False)
    pjson = json.dumps(procs, ensure_ascii=False)
    seen = {k.key for k in reachable(x, x.roots)}
    card_text = cards(x)
    in_json = lambda v, blob: json.dumps(v, ensure_ascii=False)[1:-1] in blob
    # -- every literal of every method body: in its dump as written, on its card as its value
    for m in x.methods:
        if not m.body:
            continue
        jf = m.cls.jfile
        span = jf.code[jf.toks[m.body[0]].start:jf.toks[m.body[1]].end]
        dtext, _ = dump(x, str(m.id))
        ctext = card(x, m, seen)
        for lit in raw_literals(span):
            kind = 'str' if lit[0] in '"\'' else 'num' if lit[0].isdigit() or lit[0] == '-' else 'bool'
            dec = java_value(lit) if kind == 'str' else lit.rstrip('lLfFdD') if kind == 'num' else lit
            if kind == 'str':
                test('dump', f'literal ({kind})', f"{m.cls.file}:{m.line} {m.label}", lit if not lit.startswith('"""') else lit[3:-3], dtext or '', source=True)
                test('cards', f'literal ({kind})', f"{m.cls.file}:{m.line} {m.label}", dec, ctext)
            else:
                total['dump'] += 1
                if not re.search(r'(?<![\w.])' + re.escape(dec.lstrip('-')), dtext or ''):
                    misses[('dump', f'literal ({kind})')].append(f"{m.cls.file}:{m.line} {m.label} {dec}")
                total['cards'] += 1
                if not re.search(r'(?<![\w.])' + re.escape(dec.lstrip('-')), ctext):
                    misses[('cards', f'literal ({kind})')].append(f"{m.cls.file}:{m.line} {m.label} {dec}")
    # -- field initialisers and every annotation's literals on the class card
    for c in x.classes:
        blob = class_card(x, c)
        for fl in c.fields:
            if fl.init:
                for lit in raw_literals(c.jfile.text(*fl.init)):
                    if lit[0] in '"\'':
                        test('cards', 'field initialiser', f"{c.file}:{fl.line} {c.qname}.{fl.name}", lit if not lit.startswith('"""') else lit[3:-3], blob, source=True)
            for a in fl.annotations:
                for lit in raw_literals(a.args):
                    if lit[0] in '"\'':
                        test('cards', 'field annotation', f"{c.file}:{a.line} {c.qname}.{fl.name}", lit, blob, source=True)
        for a in c.annotations:
            for lit in raw_literals(a.args):
                if lit[0] in '"\'':
                    test('cards', 'class annotation', f"{c.file}:{a.line} {c.qname}", lit, blob, source=True)
                    test('profile', 'class annotation', f"{c.file}:{a.line} {c.qname}", lit, prof, source=True) if c.role == 'test class' else None
        for m in c.methods:
            ctext = None
            for a in m.annotations:
                for lit in raw_literals(a.args):
                    if lit[0] not in '"\'':
                        continue
                    ctext = ctext or card(x, m, seen)
                    test('cards', 'method annotation', f"{c.file}:{a.line} {m.label}", lit, ctext, source=True)
                    if m.role in ('test', 'hook') and vocab_ann(c.jfile, a):
                        test('profile', 'test annotation', f"{c.file}:{a.line} {m.label}", lit, prof, source=True)
    # -- every declared test, found by a scanner of its own, in the process inventory and the profile
    names = {(p['file'], p['name'].split('.')[-1]) for p in procs if p['kind'] == 'test'}
    for jf in x.jfiles:
        code = blank_comments(jf.code)
        for mm in RAW_TEST.finditer(code):
            total['data'] += 1
            if (jf.rel, mm.group(2)) not in names:
                misses[('data', 'test (missing)')].append(f"{jf.rel}:{code.count(chr(10), 0, mm.start()) + 1} {mm.group(2)}")
    # -- every scenario and Examples cell of a feature file, found by a scanner of its own, in the process inventory and the data sources
    scenarios = {(p['file'], p['line'], p['name']) for p in procs if p.get('role') == 'scenario'}
    for f in x.kinds['feature']:
        lines = x.read(f).splitlines()
        lang = next((mm.group(1) for ln in lines for mm in [re.match(r'\s*#\s*language\s*:\s*([\w-]+)', ln)] if mm), 'en')
        if lang != 'en':
            total['data'] += 1
            misses[('data', f'feature file in Gherkin language {lang} (scenarios and Examples not listed: read them in the file)')].append(f)
            continue
        examples = False
        for n, ln in enumerate(lines, 1):
            st = ln.strip()
            mm = RAW_SCENARIO.match(ln)
            if mm:
                total['data'] += 1
                if (f, n, mm.group(1).strip()) not in scenarios:
                    misses[('data', 'scenario (missing)')].append(f"{f}:{n} {quoted(mm.group(1).strip())}")
            if RAW_EXAMPLES.match(ln):
                examples = True
            elif examples and st.startswith('|'):
                for cell in re.split(r'(?<!\\)\|', st)[1:-1]:
                    cell = re.sub(r'\\([|n\\])', lambda e: '\n' if e.group(1) == 'n' else e.group(1), cell.strip())
                    test('data', 'examples cell', f"{f}:{n}", cell or None, smd)
            elif st and not st.startswith('#'):
                examples = False
    # -- data rows: each cell of an inline CSV record or value list, split here, in the data sources
    for m in x.tests:
        for a in m.annotations:
            if a.simple in ('CsvSource', 'ValueSource'):
                for lit in raw_literals(a.args):
                    if lit[0] != '"':
                        continue
                    rec = java_value(lit)
                    for line in rec.split('\n'):
                        if lit.startswith('"""') and line.startswith('#'):
                            continue  # a text block's comment line
                        cells = [cc.strip() for cc in re.split(r",(?=(?:[^']*'[^']*')*[^']*$)", line)] if a.simple == 'CsvSource' else [rec]
                        for cell in cells:
                            cell = cell[1:-1] if len(cell) >= 2 and cell[0] == cell[-1] == "'" else cell
                            if cell and not hidden(cell):
                                total['data'] += 1
                                if not in_json(cell, sjson):
                                    misses[('data', f'row cell ({a.simple})')].append(f"{m.cls.file}:{a.line} {m.label} {quoted(cell[:60])}")
    # -- locators: every `By.x("…")` and `@FindBy(… = "…")` value, read here, in the target catalog
    for jf in x.jfiles:
        code = blank_comments(jf.code)
        for rx, what in ((RAW_BY, 'By'), (RAW_FINDBY, 'FindBy')):
            for mm in rx.finditer(code):
                lits = [mm.group(2)] if what == 'By' else [l for l in raw_literals(mm.group(1)) if l[0] == '"']
                for lit in lits:
                    v = java_value(lit)
                    if hidden(v):
                        continue
                    total['targets'] += 1
                    if not in_json(v, tjson):
                        misses[('targets', f'locator ({what})')].append(f"{jf.rel}:{code.count(chr(10), 0, mm.start()) + 1} {quoted(v[:60])}")
    # -- a locator declaration in the dump of its class, whole - a locator's value is no secret, whatever its field is named
    for c in x.classes:
        code = blank_comments(c.jfile.code)
        dtext = None
        for mm in RAW_BY.finditer(code):
            ln = code.count('\n', 0, mm.start()) + 1
            if c.line <= ln <= c.end_line and not any(i.line <= ln <= i.end_line for i in c.inner):
                dtext = dtext if dtext is not None else dump(x, str(c.id))[0] or ''
                test('dump', 'locator line', f"{c.file}:{ln}", mm.group(0), dtext, source=True)
    # -- the code of a dumped line, as written: whatever sits outside its string literals and comments is the source's own
    shape = lambda ln: re.sub(r'\s+', ' ', re.sub(r'//.*$', '', re.sub(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])+\'', '""', ln))).strip()
    for jf in x.jfiles:
        multi = [(mm.start(), mm.end()) for mm in re.finditer(r'"""(?:\\.|[^\\])*?"""|/\*.*?\*/', jf.code, re.S)]
        skip, off = set(), 0
        for n, ln in enumerate(jf.lines, 1):
            if any(a_ < off + len(ln) and off < b_ for a_, b_ in multi):
                skip.add(n)
            off += len(ln) + 1
        for c in jf.classes:
            for dl in (dump(x, str(c.id))[0] or '').split('\n'):
                mm = re.match(r'\s*(\d+) (.*)$', dl)
                if mm and int(mm.group(1)) not in skip:
                    total['dump'] += 1
                    if shape(mm.group(2)) != shape(visible(jf.lines[int(mm.group(1)) - 1])):
                        misses[('dump', 'code line')].append(f"{jf.rel}:{mm.group(1)} {quoted(shape(mm.group(2))[:60])}")
    # -- a literal handed to a method together with a locator field (type(userName, "…")): the value the helper types or
    #    chooses, read here from the call, in the catalog
    for c in x.classes:
        scope_keys = {h.key for h in class_scope(x, c)}
        fields = {name for key, name in x.field_occ if key in scope_keys}
        if not fields:
            continue
        for m in c.methods:
            if not m.body:
                continue
            jf = c.jfile
            span = jf.code[jf.toks[m.body[0]].start:jf.toks[m.body[1]].end]
            span = blank_comments(span)
            for mm in re.finditer(r'\b\w+\s*\(\s*(?:this\s*\.\s*)?(\w+)\s*,\s*("(?:\\.|[^"\\\n])*")\s*\)', span):
                if mm.group(1) in fields:
                    v = java_value(mm.group(2))
                    if v and not hidden(v):
                        total['targets'] += 1
                        if not in_json(v, tjson):
                            misses[('targets', 'helper value')].append(f"{c.file}:{m.line} {m.label} {quoted(v[:60])}")
    # -- every action value the catalog holds for a control, in its markdown rendering too
    for occ in x.occs:
        for act in occ['actions']:
            for v in act.get('args', []):
                if v and 'str' in v and not hidden(v['str']):
                    total['targets'] += 1
                    if not written(v['str'], tmd):
                        misses[('targets', f"action value ({act['action']})")].append(f"{occ['file']}:{act['line']} {quoted(v['str'][:60])}")
    # -- HTTP and database calls: read here from the source with scanners of their own - a REST Assured verb call with a path
    #    literal, a URL literal of `java.net.http` and `HttpURLConnection`, a header, cookie or parameter name, a status literal, a
    #    SQL literal, a SQL script's tables, columns and seed values - on the card of the method that holds it, in profile § HTTP
    #    or § DATABASE and in the data sources
    def section(text, name):
        mm = re.search(r'^## ' + name + r'\n(.*?)(?=^## |\Z)', text, re.S | re.M)
        return mm.group(1) if mm else ''
    prof_http, prof_db = section(prof, 'HTTP'), section(prof, 'DATABASE')
    data_http = json.dumps([v for v in sources if v.get('kind') == 'http-endpoint'], ensure_ascii=False)
    data_db = json.dumps([v for v in sources if v.get('kind') in ('database', 'sql', 'sql-file')], ensure_ascii=False)

    def block(text, head):
        """the lines of one group of a card (`  http:`, `  sql:`): the surface a call's values must be on"""
        lines, out, on = text.split('\n'), [], False
        for ln in lines:
            if ln.startswith('  ') and not ln.startswith('   '):
                on = ln.strip() == head
            elif on:
                out.append(ln)
        return '\n'.join(out)

    def method_at(jf, line):
        hits = [m for c in x.classes if c.jfile is jf for m in c.methods if m.body and m.line <= line <= m.end_line]
        return min(hits, key=lambda m: m.end_line - m.line) if hits else None

    def surfaces(surface, what, where, value, card_blob, prof_blob, data_blob):
        test(surface, f"{what} (card)", where, value, card_blob)
        test(surface, f"{what} (profile)", where, value, prof_blob)
        total[surface] += 1
        if not hidden(value) and not in_json(value, data_blob):
            misses[(surface, f"{what} (data)")].append(f"{where} {quoted(value[:70])}")
    STR = re.compile(r'"""(?:\\.|[^\\])*?"""|"(?:\\.|[^"\\\n])*"')
    for jf in x.jfiles:
        code = blank_comments(jf.code)
        line_of = lambda pos: code.count('\n', 0, pos) + 1
        http_file = any(i.startswith(('io.restassured', 'java.net.http', 'java.net.HttpURLConnection', 'java.net.URL', 'java.net.URI', 'java.net.*')) for i in jf.imports) or 'HttpURLConnection' in code
        for mm in RAW_REST.finditer(code) if http_file else []:
            args = raw_call_args(code, mm.end() - 1)
            first = re.match(r'\s*("(?:\\.|[^"\\\n])*")', args)
            v = java_value(first.group(1)) if first else None
            if not v or not (v.startswith('/') or v.startswith('http')):
                continue
            ln = line_of(mm.start())
            m_ = method_at(jf, ln)
            blob = block(card(x, m_, seen), 'http:') if m_ else card_text
            where = f"{jf.rel}:{ln}"
            surfaces('http', 'verb', where, mm.group(1).upper(), blob, prof_http, data_http)
            surfaces('http', 'path', where, v, blob, prof_http, data_http)
        for mm in RAW_URL.finditer(code) if http_file else []:
            ln = line_of(mm.start())
            m_ = method_at(jf, ln)
            blob = block(card(x, m_, seen), 'http:') if m_ else card_text
            for lit in STR.findall(raw_call_args(code, mm.end() - 1)):
                surfaces('http', 'url part', f"{jf.rel}:{ln}", java_value(lit), blob, prof_http, data_http)
        for mm in RAW_HEADER.finditer(code) if http_file else []:
            ln = line_of(mm.start())
            m_ = method_at(jf, ln)
            if m_:
                surfaces('http', f"{mm.group(1)} name", f"{jf.rel}:{ln}", java_value(mm.group(2)), block(card(x, m_, seen), 'http:'), prof_http, data_http)
        for mm in RAW_STATUS.finditer(code) if http_file else []:
            ln = line_of(mm.start())
            m_ = method_at(jf, ln)
            if m_:
                surfaces('http', 'status', f"{jf.rel}:{ln}", mm.group(1), block(card(x, m_, seen), 'http:'), prof_http, data_http)
        for mm in STR.finditer(code):  # a literal that is a SQL statement, each piece of a concatenation, read here
            v = java_value(mm.group())
            if not RAW_SQL.match(v) or code[max(0, mm.start() - 1):mm.start()] == '+':
                continue
            pieces, pos = [v], mm.end()
            while True:
                nxt = re.compile(r'\s*\+\s*("(?:\\.|[^"\\\n])*")').match(code, pos)
                if not nxt:
                    break
                pieces.append(java_value(nxt.group(1)))
                pos = nxt.end()
            ln = line_of(mm.start())
            m_ = method_at(jf, ln)
            blob = block(card(x, m_, seen), 'sql:') if m_ else card_text
            for piece in pieces:
                if piece.strip():
                    surfaces('sql', 'statement text', f"{jf.rel}:{ln}", piece.strip() if not piece.strip().isspace() else piece, blob, prof_db, data_db)
    for f in x.kinds['sql']:  # a script's tables and columns, read here
        text = re.sub(r'--[^\n]*|/\*.*?\*/', ' ', x.read(f), flags=re.S)
        surfaces('sql', 'sql file', f, f, prof_db, prof_db, data_db)
        for stmt in text.split(';'):
            ct = re.match(r'\s*CREATE\s+(?:\w+\s+)*?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`"\[]?([\w.]+)[`"\]]?\s*\((.*)\)[^)]*$', stmt, re.I | re.S)
            if ct:
                surfaces('sql', 'table', f, ct.group(1), prof_db, prof_db, data_db)
                depth, cur, pieces = 0, '', []
                for ch in ct.group(2) + ',':
                    if ch == ',' and depth == 0:
                        pieces.append(cur)
                        cur = ''
                        continue
                    depth += ch == '('
                    depth -= ch == ')'
                    cur += ch
                for piece in pieces:
                    w = re.match(r'\s*[`"\[]?(\w+)', piece)
                    if w and w.group(1).upper() not in ('PRIMARY', 'FOREIGN', 'UNIQUE', 'CONSTRAINT', 'CHECK', 'INDEX', 'KEY', 'FULLTEXT'):
                        surfaces('sql', 'column', f"{f} {ct.group(1)}", w.group(1), prof_db, prof_db, data_db)
            ins = re.match(r"\s*INSERT\s+INTO\s+[`\"\[]?([\w.]+)[`\"\]]?[^()]*\(?.*?VALUES\s*(.*)$", stmt, re.I | re.S)
            if ins:
                surfaces('sql', 'seed table', f, ins.group(1), prof_db, prof_db, data_db)
                for cell in re.findall(r"'((?:[^']|'')*)'", ins.group(2)):
                    if cell:
                        surfaces('sql', 'seed value', f"{f} {ins.group(1)}", cell.replace("''", "'"), prof_db, prof_db, data_db)
    # -- parameter annotations: every literal an annotation written on a parameter carries, read from the declaration here, in
    #    the signature on the card and - for a test or a hook - in its line of the profile
    for c in x.classes:
        jf = c.jfile
        code = blank_comments(jf.code)
        starts = [0]
        for ln in jf.lines:
            starts.append(starts[-1] + len(ln) + 1)
        for m in c.methods:
            head = re.compile(r'\b' + re.escape(m.name) + r'\s*\(').search(code, starts[m.line - 1]) if m.params else None
            if not head:
                continue
            decl = raw_call_args(code, head.end() - 1)
            sig = next((ln for ln in card(x, m, seen).split('\n') if ln.startswith(' signature:')), '')
            for am in re.finditer(r'@[\w.]+\s*\(', decl):
                for lit in raw_literals(raw_call_args(decl, am.end() - 1)):
                    test('cards', 'parameter annotation', f"{c.file}:{m.line} {m.label}", lit, sig, source=True)
                    if m.role in ('test', 'hook'):
                        test('profile', 'parameter annotation', f"{c.file}:{m.line} {m.label}", lit, prof, source=True)
    # -- an `if` branch that sets a request header, cookie or parameter without making the call: the condition on the call's card;
    #    a REST Assured content type or accept constant: the media types it sends; a `then()` check: a line of the checkpoints
    nospace = lambda t: re.sub(r'\s+', '', t)
    for jf in x.jfiles:
        if not any(i.startswith('io.restassured') for i in jf.imports):
            continue
        code = blank_comments(jf.code)
        line_of = lambda pos: code.count('\n', 0, pos) + 1
        for im in re.finditer(r'\bif\s*\(', code):
            cond = raw_call_args(code, im.end() - 1)
            after = im.end() + len(cond) + 1
            while after < len(code) and code[after].isspace():
                after += 1
            if code[after:after + 1] == '{':
                depth, end = 0, after
                while end < len(code):
                    q = re.compile(r'"""(?:\\.|[^\\])*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])+\'').match(code, end)
                    if q:
                        end = q.end()
                        continue
                    depth += code[end] == '{'
                    depth -= code[end] == '}'
                    end += 1
                    if depth == 0:
                        break
                body = code[after:end]
            else:
                body = code[after:code.find(';', after) + 1]
            m_ = method_at(jf, line_of(im.start()))
            if m_ and re.search(r'\.\s*(?:header|cookie|queryParam|formParam|param|pathParam)\s*\(', body) \
                    and not re.search(r'\.\s*(?:get|post|put|patch|delete|head|options)\s*\(', body):
                test('http', 'condition (card)', f"{jf.rel}:{line_of(im.start())}", 'when ' + re.sub(r'\s+', ' ', cond.strip()), block(card(x, m_, seen), 'http:'))
        if any(i in ('io.restassured.http.ContentType', 'io.restassured.http.*') for i in jf.imports):
            for mm in re.finditer(r'\.\s*(contentType|accept)\s*\(([^()]*)\)', code):
                consts = re.findall(r'\bContentType\s*\.\s*(\w+)', mm.group(2))
                m_ = method_at(jf, line_of(mm.start()))
                if len(consts) == 1 and consts[0] in REST_ASSURED_CONTENT_TYPES and m_:
                    types = REST_ASSURED_CONTENT_TYPES[consts[0]]
                    test('http', 'media type (card)', f"{jf.rel}:{line_of(mm.start())}", ','.join(types) if mm.group(1) == 'accept' else types[0],
                         block(card(x, m_, seen), 'http:'))
        for tm in re.finditer(r'\.\s*(?:then|assertThat)\s*\(\s*\)((?:\s*\.\s*\w+\s*\((?:[^()]|\([^()]*\))*\))*)', code):
            m_ = method_at(jf, line_of(tm.start()))
            for cm in re.finditer(r'\.\s*(statusCode|statusLine|body|header|headers|cookie|cookies|contentType|time)\s*\(((?:[^()]|\([^()]*\))*)\)', tm.group(1)):
                if m_:
                    total['http'] += 1
                    if nospace(f"{cm.group(1)}({cm.group(2)})") not in nospace(block(card(x, m_, seen), 'checkpoints:')):
                        misses[('http', 'check (checkpoints)')].append(f"{jf.rel}:{line_of(tm.start())} {cm.group(1)}")
    # -- a class JSON is mapped to or from: `as(X.class)`, an object mapper's read, `body(new X(…))`, a Jackson annotation - json-mapped
    #    on its card, its accessors reached
    for jf in x.jfiles:
        code = blank_comments(jf.code)
        named = [mm.group(1) for mm in re.finditer(r'\.\s*(?:as|getObject|getList)\s*\([^;]*?\b(\w+)(?:\[\])?\.class', code)]
        named += [mm.group(1) for mm in re.finditer(r'\b(?:readValue|convertValue|readValues|treeToValue)\s*\([^;]*?\b(\w+)(?:\[\])?\.class', code)]
        named += [mm.group(1) for mm in re.finditer(r'\.\s*body\s*\(\s*new\s+(\w+)', code)]
        if any(i.startswith('com.fasterxml.jackson.annotation') for i in jf.imports) and re.search(r'@Json\w+', code):
            named += [mm.group(1) for mm in re.finditer(r'\bclass\s+(\w+)', code)][:1]
        for nm in uniq(named):
            for c in x.by_name.get(nm, []):
                total['cards'] += 1
                if 'json-mapped' not in class_card(x, c).split('\n')[0]:
                    misses[('cards', 'json-mapped class')].append(f"{c.file}:{c.line} {c.qname}")
                for m in c.methods:
                    if re.fullmatch(r'(?:get|is|set)[A-Z]\w*', m.name) and is_unreached(m, seen):
                        misses[('cards', 'json accessor reached')].append(f"{c.file}:{m.line} {m.label}")
    # -- a test's display name, read from its annotation here: in the process inventory and on its card's heading line
    for c in x.classes:
        for m in c.methods:
            if m.role != 'test':
                continue
            for a in m.annotations:
                lits = [l for l in raw_literals(a.args) if l[0] == '"'] if a.simple == 'DisplayName' else \
                    [dm.group(1) for dm in re.finditer(r'\bdescription\s*=\s*("""(?:\\.|[^\\])*?"""|"(?:\\.|[^"\\\n])*")', a.args)] if a.simple == 'Test' else []
                for lit in lits[:1]:
                    v = java_value(lit)
                    test('cards', 'display name (heading)', f"{c.file}:{a.line} {m.label}", v, card(x, m, seen).split('\n')[0])
                    total['data'] += 1
                    if not hidden(v) and next((pp for pp in procs if pp['id'] == m.id), {}).get('displayName') != v:
                        misses[('data', 'display name (process inventory)')].append(f"{c.file}:{a.line} {m.label} {quoted(v[:60])}")
    # -- a wait or a timeout whose duration is a config-backed or computed expression: what it comes to, worked out here from the source
    #    and the properties files, on its line of the profile
    def raw_num(text, props):
        text = text.strip()
        if re.fullmatch(r'\d[\d_]*[lL]?', text):
            return float(re.sub(r'[_lL]', '', text))
        cm = re.fullmatch(r'[\w$.]+\s*\.\s*get(?:Int|Long|Double)?\s*\(\s*("(?:\\.|[^"\\\n])*")\s*(?:,\s*(\d[\d_]*)\s*)?\)', text)
        if cm:
            key = java_value(cm.group(1))
            val = props.get(key, cm.group(2))
            return float(val.replace('_', '')) if val and re.fullmatch(r'\s*\d[\d_]*(?:\.\d+)?\s*', val) else None
        return None

    def raw_dur(text, body, props, depth=0):
        text = text.strip()
        if depth > 4:
            return None
        if re.fullmatch(r'[A-Za-z_]\w*', text):
            mm = re.search(r'\b(?:final\s+)?(?:Duration|var)\s+' + re.escape(text) + r'\s*=\s*([^;]+);', body)
            return raw_dur(mm.group(1), body, props, depth + 1) if mm else None
        mm = re.fullmatch(r'Duration\s*\.\s*of(Seconds|Millis|Minutes)\s*\((.*)\)', text, re.S)
        if mm:
            n = raw_num(mm.group(2), props)
            return n * {'Seconds': 1, 'Millis': 1e-3, 'Minutes': 60}[mm.group(1)] if n is not None else None
        mm = re.fullmatch(r'(.+?)\s*\.\s*(multipliedBy|dividedBy)\s*\(\s*(\d+)\s*\)', text, re.S)
        if mm:
            base = raw_dur(mm.group(1), body, props, depth + 1)
            return None if base is None else base * int(mm.group(3)) if mm.group(2) == 'multipliedBy' else base / int(mm.group(3))
        return None
    props = {}
    for f, kv in x.props:
        for _, k, v in kv:
            props.setdefault(k, v)
    waits_text = section(prof, 'WAITS AND TIMEOUTS')
    for c in x.classes:
        for m in c.methods:
            if not m.body:
                continue
            jf = c.jfile
            body = blank_comments(jf.code[jf.toks[m.body[0]].start:jf.toks[m.body[1]].end])
            for wm in re.finditer(r'\b(?:(implicitlyWait|pageLoadTimeout|scriptTimeout|setScriptTimeout|withTimeout|pollingEvery)|new\s+(?:WebDriverWait|FluentWait\s*<[^>]*>))\s*\(', body):
                args = raw_call_args(body, wm.end() - 1)
                parts, depth_, cur = [], 0, ''
                for ch in args + ',':
                    if ch == ',' and depth_ == 0:
                        parts.append(cur)
                        cur = ''
                        continue
                    depth_ += ch in '(['
                    depth_ -= ch in ')]'
                    cur += ch
                for part in parts[0 if wm.group(1) else 1:]:
                    n = raw_dur(part, body, props)
                    if n is not None and not re.fullmatch(r'\s*Duration\s*\.\s*of\w+\s*\(\s*\d[\d_]*[lL]?\s*\)\s*', part):
                        shown = f"{int(round(n))} s" if n >= 1 and abs(n - round(n)) < 1e-9 else f"{n * 1000:g} ms"
                        test('profile', 'wait duration', f"{c.file}:{m.line} {m.label}", '= ' + shown, waits_text)
    # -- a condition a method decides on: each literal of an `if`, `else if`, `while`, `do-while`, `for` condition, ternary condition and
    #    `switch` selector, read here, on the card's conditions group; each `catch` with the exception it handles and the calls its try block makes
    nospace = lambda t: re.sub(r'\s+', '', t)
    call_name = re.compile(r'(?<![\w$@])(?<!new\s)([A-Za-z_$][\w$]*)\s*\(')
    NOT_CALLS = {'if', 'while', 'for', 'switch', 'catch', 'synchronized', 'return', 'throw', 'try', 'new', 'assert', 'else', 'case'}
    for c in x.classes:
        for m in c.methods:
            if not m.body:
                continue
            jf = c.jfile
            body = blank_comments(jf.code[jf.toks[m.body[0]].start:jf.toks[m.body[1]].end])
            blob = block(card(x, m, seen), 'conditions:')
            where = f"{c.file}:{m.line} {m.label}"
            conds = []
            for im in re.finditer(r'\b(if|while|switch)\s*\(', body):
                conds.append(raw_call_args(body, im.end() - 1))
            for fm in re.finditer(r'\bfor\s*\(', body):
                head = raw_call_args(body, fm.end() - 1)
                segs, depth_, cur = [], 0, ''
                for ch in head + ';':
                    if ch == ';' and depth_ == 0:
                        segs.append(cur)
                        cur = ''
                        continue
                    depth_ += ch in '(['
                    depth_ -= ch in ')]'
                    cur += ch
                if len(segs) == 3 and segs[1].strip():
                    conds.append(segs[1])
            quoted_spans = [(sm.start(), sm.end()) for sm in re.finditer(r'"""(?:\\.|[^\\])*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])+\'', body)]
            for qm in re.finditer(r'\?(?!\s*(?:extends|super|>))', body):
                if body[max(0, qm.start() - 1):qm.start()] == '<' or any(s_ <= qm.start() < e_ for s_, e_ in quoted_spans):  # a `?` in a literal is no ternary
                    continue
                j, depth_ = qm.start() - 1, 0
                while j >= 0:
                    ch = body[j]
                    if ch in ')]}':
                        depth_ += 1
                    elif ch in '([{':
                        if depth_ == 0:
                            break
                        depth_ -= 1
                    elif depth_ == 0 and ch in ',;=:?':
                        break
                    j -= 1
                conds.append(re.sub(r'^\s*return\b', '', body[j + 1:qm.start()]))
            for cond in conds:
                for lit in raw_literals(cond):
                    if lit[0] in '"\'':
                        test('cards', 'condition literal', where, lit, blob, source=True)
                    else:
                        total['cards'] += 1
                        if not re.search(r'(?<![\w.])' + re.escape(lit.lstrip('-')), blob):
                            misses[('cards', 'condition literal')].append(f"{where} {lit}")
            for cm in re.finditer(r'\bcatch\s*\(([^)]*)\)', body):
                total['cards'] += 1
                line = next((ln for ln in blob.split('\n') if ' catch (' in ln and nospace(ln).find(nospace(f"({cm.group(1)})")) >= 0), None)
                if line is None:
                    misses[('cards', 'catch (conditions)')].append(f"{where} ({cm.group(1)[:40]})")
                    continue
                tm = None
                for tmm in re.finditer(r'\btry\s*(?:\([^)]*\)\s*)?\{', body[:cm.start()]):
                    tm = tmm
                if tm:  # the nearest try block before this catch that closes before it: the calls it makes are on the line
                    depth_, k = 0, tm.end() - 1
                    while k < len(body):
                        depth_ += body[k] == '{'
                        depth_ -= body[k] == '}'
                        if depth_ == 0:
                            break
                        k += 1
                    for nm in uniq(g for g in call_name.findall(body[tm.end():k]) if g not in NOT_CALLS):
                        total['cards'] += 1
                        if nm not in line:
                            misses[('cards', 'catch guarded call')].append(f"{where} {nm}")
    # -- a lambda handed to forEach, map, filter, … on a collection, a map or a stream: `<name> over` on the card's control line; a
    #    parameterised locator built per element, marked on the locator's line of its method's card and in the catalog
    for c in x.classes:
        for m in c.methods:
            if not m.body:
                continue
            jf = c.jfile
            body = blank_comments(jf.code[jf.toks[m.body[0]].start:jf.toks[m.body[1]].end])
            ctext = card(x, m, seen)
            control = next((ln for ln in ctext.split('\n') if ln.startswith('  control:')), '')
            for lm in re.finditer(r'(?<![\w$])([\w$]+(?:\.[\w$]+)*)\s*\.\s*(forEach|forEachOrdered|map|filter|anyMatch|allMatch|noneMatch|flatMap|peek|removeIf)\s*\(', body):
                args = raw_call_args(body, lm.end() - 1)
                if '->' not in args or re.search(r'\bOptional\s*<[^>]*>\s+' + re.escape(lm.group(1).split('.')[0]) + r'\b', jf.code):  # an Optional's map is no iteration
                    continue
                total['cards'] += 1
                if f"{lm.group(2)} over" not in control:
                    misses[('cards', 'lambda iteration (control)')].append(f"{c.file}:{m.line} {m.label} {lm.group(2)}")
                lam = re.match(r'\s*\(?\s*([\w$]+)\s*(?:,\s*([\w$]+))?\s*\)?\s*->', args)
                if not lam or lm.group(2) != 'forEach':
                    continue
                for cn in re.finditer(r'(?<![\w$.])([A-Za-z_$][\w$]*)\s*\(', args[lam.end():]):
                    callee = [t for t in x.methods if t.name == cn.group(1) and t.body]
                    inner = raw_call_args(args[lam.end():], cn.end() - 1)
                    if len(callee) != 1 or not any(re.search(r'(?<![\w$.])' + re.escape(v) + r'(?![\w$])', inner) for v in lam.groups() if v):
                        continue
                    kind = 'entry' if lam.group(2) else 'element'
                    for occ in x.occs_by_method.get(callee[0].key, []):
                        if occ['parameterValues'] and not occ['partOf']:
                            want = f"per {kind} of {lm.group(1)}"
                            total['cards'] += 1
                            if want not in ' '.join(ln for ln in card(x, callee[0], seen).split('\n') if 'parameters=[' in ln):
                                misses[('cards', 'per-element locator (card)')].append(f"{c.file}:{m.line} {m.label} {want}")
                            total['targets'] += 1
                            if want not in tjson:
                                misses[('targets', 'per-element locator (catalog)')].append(f"{c.file}:{m.line} {m.label} {want}")
    # -- a data file a method opens by a literal path - `getResourceAsStream("/data/x.csv")`, `Paths.get("src", "test", "resources", "x.csv")`,
    #    `new File("x.csv")`, a reader utility handed the literal - on the data file's `openedBy` and `usedBy`; the test that reaches it has it
    #    as its recordset when it has no data source
    file_srcs = {v['name']: v for v in sources if str(v.get('kind', '')).startswith('data-file')}
    for jf in x.jfiles:
        code = blank_comments(jf.code)
        for c in x.classes:
            if c.jfile is not jf:
                continue
            for m in c.methods:
                if not m.body:
                    continue
                body = code[jf.toks[m.body[0]].start:jf.toks[m.body[1]].end]
                for fm in re.finditer(r'\w\s*\(|new\s+\w+\s*\(', body):
                    args = raw_call_args(body, fm.end() - 1)
                    lits = [java_value(l) for l in raw_literals(args) if l[0] == '"']
                    for cand in lits + (['/'.join(lits)] if len(lits) > 1 else []):
                        rel = next((f for f in file_srcs if f == cand.lstrip('/') or f.endswith('/' + cand.lstrip('/'))), None)
                        if rel and not re.match(r'\s*assert|log', body[max(0, fm.start() - 12):fm.start() + 6]):
                            total['data'] += 1
                            if m.id not in file_srcs[rel].get('usedBy', []) or not any(o['methodId'] == m.id for o in file_srcs[rel].get('openedBy', [])):
                                misses[('data', 'data file opened by a literal path (usedBy)')].append(f"{c.file}:{m.line} {m.label} {rel}")
                            for t in x.tests:
                                if t.key in {k.key for k in reachable(x, [t])} and m.key in {k.key for k in reachable(x, [t])} and t.id not in file_srcs[rel].get('usedBy', []):
                                    misses[('data', 'data file opened by a literal path (test)')].append(f"{t.label} {rel}")
                                if m.key in {k.key for k in reachable(x, [t])} and not data_sources_of(x, t):
                                    pp = next(p for p in procs if p['id'] == t.id)
                                    if (pp.get('recordset') or '') not in set(file_srcs) | {v['name'] for v in sources if v.get('kind') == 'runtime-file'}:
                                        misses[('data', 'data file opened by a literal path (recordset)')].append(f"{t.label} {rel}")
    # -- a file a method has a project method download or write at a path it gives, and another project method read: a runtime-file data
    #    source naming the path's literals, the producing and the reading method, and the tests that reach the method
    for c in x.classes:
        for m in c.methods:
            if not m.body:
                continue
            jf = c.jfile
            body = blank_comments(jf.code[jf.toks[m.body[0]].start:jf.toks[m.body[1]].end])
            for pm in re.finditer(r'(?:\bPath|\bFile|\bString)\s+(\w+)\s*=\s*([\w$.]+)\s*\.\s*(\w+)\s*\(', body):
                args = raw_call_args(body, pm.end() - 1)
                paths = [java_value(l) for l in raw_literals(args) if l[0] == '"' and re.search(r'\.\w{2,5}$', java_value(l))]
                prods = [t for t in x.methods if t.name == pm.group(3) and t.body and re.search(r'\.ofFile\s*\(|Files\s*\.\s*(?:copy|write)\s*\(|copyURLToFile|FileOutputStream|FileWriter',
                                                                                              blank_comments(t.cls.jfile.code[t.cls.jfile.toks[t.body[0]].start:t.cls.jfile.toks[t.body[1]].end]))]
                readers = [(t, rm) for t in x.methods if t.body and t is not m for rm in re.finditer(r'(?<![\w$])' + re.escape(t.name) + r'\s*\(\s*' + re.escape(pm.group(1)) + r'\b', body)
                           if re.search(r'newInputStream|FileInputStream|FileReader|WorkbookFactory|readAllLines|readString|newBufferedReader', blank_comments(t.cls.jfile.code[t.cls.jfile.toks[t.body[0]].start:t.cls.jfile.toks[t.body[1]].end]))]
                if len(prods) == 1 and paths and readers:
                    blobj = json.dumps([v for v in sources if v.get('kind') == 'runtime-file'], ensure_ascii=False)
                    for lit in paths:
                        total['data'] += 1
                        if not in_json(lit, blobj):
                            misses[('data', 'runtime file (path)')].append(f"{c.file}:{m.line} {m.label} {quoted(lit[:60])}")
                    for t in [prods[0]] + [r[0] for r in readers[:1]] + [m]:
                        total['data'] += 1
                        if f'"methodId": {t.id}' not in blobj and f'"calledById": {t.id}' not in blobj:
                            misses[('data', 'runtime file (method)')].append(f"{c.file}:{m.line} {m.label} {t.label}")
                    rt_src = [v for v in sources if v.get('kind') == 'runtime-file' and v['producer']['calledById'] == m.id]
                    for t in x.tests:
                        if m.key in {k.key for k in reachable(x, [t])}:
                            total['data'] += 1
                            if not rt_src or t.id not in rt_src[0]['usedBy']:
                                misses[('data', 'runtime file (usedBy)')].append(f"{t.label} {m.label}")
                            elif not data_sources_of(x, t) and not any(next(pp for pp in procs if pp['id'] == t.id).get('recordset') == v['name'] for v in file_srcs.values()):
                                total['data'] += 1
                                if next(pp for pp in procs if pp['id'] == t.id).get('recordset') != rt_src[0]['name']:
                                    misses[('data', 'runtime file (recordset)')].append(f"{t.label} {m.label}")
    # -- every project method that makes an HTTP call: on the card of each method that calls it (and is not its own caller of the same name),
    #    one `via` line with the method and its verb and path; a parameter that feeds a request value printed as `{{name}}` with its callers' values
    #    in `receives`; each status literal of a check in the profile with the method that checks it
    http_methods = [t for t in x.methods if t.body and any(e['kind'] != 'spec' and not e.get('carried') for e in http_entries(x, t))]
    for t in http_methods:
        if len([k for k in x.methods if k.name == t.name]) != 1:
            continue
        own = [e for e in http_entries(x, t) if e['kind'] != 'spec' and not e.get('carried')]
        callers = []
        for k in x.methods:
            if k is t or not k.body:
                continue
            kj = k.cls.jfile
            kbody = blank_comments(kj.code[kj.toks[k.body[0]].start:kj.toks[k.body[1]].end])
            if re.search(r'(?<![\w$])' + re.escape(t.name) + r'\s*\(', kbody) and any(tt is t for tt, _, _ in k.edges):
                callers.append(k)
        for k in callers:
            blob = block(card(x, k, seen), 'http:')
            for e in own:
                total['http'] += 1
                if f"{t.label}" not in blob or nospace(http_url(x, e)) not in nospace(blob) and '{{' not in http_url(x, e):
                    misses[('http', 'carried call (card)')].append(f"{k.cls.file}:{k.line} {k.label} via {t.label}")
    for jf in x.jfiles:
        if not any(i.startswith('io.restassured') for i in jf.imports):
            continue
        code = blank_comments(jf.code)
        for c in jf.classes:
            for m in c.methods:
                if not m.body or not m.params:
                    continue
                body = code[jf.toks[m.body[0]].start:jf.toks[m.body[1]].end]
                ctext = card(x, m, seen)
                for hm in re.finditer(r'\.\s*(?:queryParam|param|formParam|pathParam|header|cookie)\s*\(\s*"(?:\\.|[^"\\\n])*"\s*,\s*([A-Za-z_]\w*)\s*\)', body):
                    if any(p[1] == hm.group(1) for p in m.params) and not re.search(r'\b' + re.escape(hm.group(1)) + r'\s*=[^=]', body):
                        test('http', 'parameter value (card)', f"{jf.rel}:{m.line} {m.label}", '{{' + hm.group(1) + '}}', block(ctext, 'http:'))
                        if any(tt is m for k in x.methods for tt, _, _ in k.edges):
                            total['http'] += 1
                            if f"  parameter {hm.group(1)} receives " not in ctext:
                                misses[('http', 'parameter receives (card)')].append(f"{jf.rel}:{m.line} {m.label} {hm.group(1)}")
    for jf in x.jfiles:
        code = blank_comments(jf.code)
        for sm in re.finditer(r'\.\s*(?:then|assertThat)\s*\(\s*\)\s*(?:\.\s*\w+\s*\((?:[^()]|\([^()]*\))*\)\s*)*?\.\s*statusCode\s*\(\s*(\d{3})\s*\)', code):
            ln = code.count('\n', 0, sm.start()) + 1
            hits = [mm for c in jf.classes for mm in c.methods if mm.body and mm.line <= ln <= mm.end_line]
            if hits:
                owner = min(hits, key=lambda mm: mm.end_line - mm.line)
                total['http'] += 1
                if not re.search(r'\b' + sm.group(1) + r' \([^)]*' + re.escape(owner.label) + ' then', prof_http):
                    misses[('http', 'status checked by (profile)')].append(f"{jf.rel}:{ln} {sm.group(1)} {owner.label}")
        for sm in re.finditer(r'\bassert\w*\s*\(\s*(\d{3})\s*,[^;]*?\.\s*statusCode\s*\(\s*\)', code):
            ln = code.count('\n', 0, sm.start()) + 1
            hits = [mm for c in jf.classes for mm in c.methods if mm.body and mm.line <= ln <= mm.end_line]
            if hits:
                owner = min(hits, key=lambda mm: mm.end_line - mm.line)
                total['http'] += 1
                if not re.search(r'\b' + sm.group(1) + r' \([^)]*' + re.escape(owner.label) + ' assertion', prof_http):
                    misses[('http', 'status checked by (profile)')].append(f"{jf.rel}:{ln} {sm.group(1)} {owner.label}")
    # -- every method with an id on a card is in the process inventory, an interface's or an abstract one included
    proc_ids = {pp['id'] for pp in procs}
    for mid in re.findall(r'^### .*? \((\d{6})\) \S+', card_text, re.M):
        total['data'] += 1
        if int(mid) not in proc_ids:
            misses[('data', 'method id (process inventory)')].append(mid)
    # -- the call graph says what is unreached, also when nothing is
    if x.roots:
        total['profile'] += 1
        if not re.search(r'(?m)^  unreached: ', prof):
            misses[('profile', 'unreached line')].append('CALL GRAPH')
    # -- a properties key no literal of the Java sources, the suite files or the build files holds (a TestNG parameter's name is no
    #    key): marked on its line; the others not
    lits = set()
    for jf in x.jfiles:
        code = re.sub(r'@Parameters\s*\((?:[^()]|\([^()]*\))*\)', ' ', blank_comments(jf.code))
        lits.update(java_value(lit) for lit in raw_literals(code) if lit[0] == '"')
    build = '\n'.join(x.read(f) for k in ('pom', 'gradle') for f in x.kinds[k]) + '\n'.join(re.sub(r'<parameter\b[^>]*>', '', x.read(sf.rel)) for sf in x.testng)
    for f, kv in x.props:
        if FRAMEWORK_PROPERTIES.match(os.path.basename(f)):
            continue
        for line, k, v in kv:
            ref = k in lits or any(lt.startswith('-D' + k) for lt in lits) or re.search(r'(?<![\w.-])' + re.escape(k) + r'(?![\w.-])', build)
            total['profile'] += 1
            mm = re.search(r'(?m)^ +%d %s = .*$' % (line, re.escape(k)), prof)
            if not mm or (' — no literal reference' in mm.group()) == bool(ref):
                misses[('profile', 'unread property' if not ref else 'read property')].append(f"{f}:{line} {k}")
    # -- a data cell that equals the value of a credential key says which key, in the profile
    secret_cells = collections.defaultdict(list)
    for f, kv in x.props:
        for _, k, v in kv:
            if v and SENSITIVE.search(k):
                secret_cells[v].append(f"{f} {k}")
    for t in x.tables:
        for sheet, rows in t['sheets'].items():
            for r in rows[1:]:
                for cell in r:
                    if cell in secret_cells:
                        test('profile', 'data cell (config reference)', f"{t['file']} {sheet}", f"*** (= {', '.join(secret_cells[cell])})", prof)
    # -- a Java number, boolean or null of a data row, written without quotes
    for jf in x.jfiles:
        code = blank_comments(jf.code)
        for am in re.finditer(r'\bArguments\s*\.\s*of\s*\(|\barguments\s*\(', code):
            args = raw_call_args(code, am.end() - 1)
            cells, depth, cur = [], 0, ''
            for ch in args + ',':
                if ch == ',' and depth == 0:
                    cells.append(cur.strip())
                    cur = ''
                    continue
                depth += ch in '([{'
                depth -= ch in ')]}'
                cur += ch
            for cell in cells:
                if re.fullmatch(r'-?\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?[fFdDlL]?|true|false|null', cell):
                    total['data'] += 1
                    if not re.search(r'(?m)^\s+row \[.*(?<=[\[ ])' + re.escape(cell) + r'(?=[,\]])', prof):
                        misses[('data', 'row cell (typed)')].append(f"{jf.rel}:{code.count(chr(10), 0, am.start()) + 1} {cell}")
    # -- every logging configuration: each attribute and each text of an element, as the file holds it, and what a file appender does
    #    with an existing file
    logging_blob = section(prof, 'EVIDENCE')
    for rel, framework, root in x.logging:
        for e in root.iter():
            for k, v in e.attrib.items():
                test('profile', 'logging value', f"{rel} {local(e.tag)}@{local(k)}", v, logging_blob)
            if (e.text or '').strip():
                test('profile', 'logging value', f"{rel} {local(e.tag)}", e.text.strip(), logging_blob)
            if framework == 'log4j2' and local(e.tag) in FILE_APPENDERS or framework == 'logback' and e.get('class', '').endswith('FileAppender'):
                flag = e.get('append') if framework == 'log4j2' else next(((c.text or '').strip() for c in e if local(c.tag) == 'append'), None)
                test('profile', 'logging file mode', f"{rel} {e.get('name')}", ' — overwrites the file at each run' if (flag or '').lower() == 'false' else ' — appends to the file', logging_blob)
    for f, kv in x.props:
        if LOGGING_FILE.match(os.path.basename(f)):
            for line, k, v in kv:
                test('profile', 'logging value', f"{f}:{line}", k.rpartition('.')[2] if k.rpartition('.')[0] else k, logging_blob)
                if not SENSITIVE.search(k):
                    test('profile', 'logging value', f"{f}:{line} {k}", v, logging_blob)
    # -- run configuration and resource files in the profile
    for s in x.testng:
        for path, e, line in s.elements:
            total['schema'] += 1
            if schema_status(x.schema, f"TESTNG.{path}") is None:
                misses[('schema', f"undocumented path (TESTNG.{path})")].append(f"{s.rel}:{line}")
            for k, v in e.attrib.items():
                total['schema'] += 1
                if schema_status(x.schema, f"TESTNG.{path}@{k}") is None:
                    misses[('schema', f"undocumented path (TESTNG.{path}@{k})")].append(f"{s.rel}:{line}")
                test('profile', 'testng attribute', f"{s.rel}:{line} {path}@{k}", v, prof)
            if (e.text or '').strip():
                test('profile', 'testng text', f"{s.rel}:{line} {path}", e.text.strip(), prof)
    for f, kv in x.props:
        for line, k, v in kv:
            test('profile', 'property key', f"{f}:{line}", k, prof)
            if not SENSITIVE.search(k):
                test('profile', 'property value', f"{f}:{line} {k}", v, prof)
    for t in x.tables:
        for sheet, rows in t['sheets'].items():
            for r in rows:
                for cell in r:
                    test('profile', f"data file cell ({t['kind']})", f"{t['file']} {sheet}", cell or None, prof)
    for f, doc in x.jsons:
        for path, v in json_leaves(doc):
            if isinstance(v, str):
                test('profile', 'data file value (json)', f"{f} {path}", v, prof)
    # -- schema: every vocabulary member and annotation the source uses
    for m in x.methods:
        for name, line in member_calls(x, m):
            total['schema'] += 1
            if schema_status(x.schema, name) is None:
                misses[('schema', f'undocumented member ({name})')].append(f"{m.cls.file}:{line}")
    for c in x.classes:
        for owner, anns in [(c, c.annotations)] + [(c, fl.annotations) for fl in c.fields] + [(c, m.annotations) for m in c.methods]:
            for a in anns:
                if not vocab_ann(c.jfile, a):
                    continue
                fq = ann_fqn(c.jfile, a.name)
                head = f"@{fq}" if CUCUMBER_LANG.fullmatch(fq.rsplit('.', 1)[0]) else f"@{a.simple}"  # a step keyword by its language's package
                for key in [head] + [f"{head}.{k}" for k, _ in a.members()]:
                    total['schema'] += 1
                    if schema_status(x.schema, key) is None:
                        misses[('schema', f'undocumented annotation ({key})')].append(f"{c.file}:{a.line}")
    # -- recordings: every value of every command, read afresh from the file
    for p in x.sides:
        with open(os.path.join(x.root, p.rel), encoding='utf-8-sig') as fh:
            doc = json.load(fh)

        def walk(v, path):
            if isinstance(v, dict):
                for k, w in v.items():
                    yield from walk(w, f"{path}.{k}")
            elif isinstance(v, list) and path.endswith('.targets'):
                yield path, v
            elif isinstance(v, list):
                for w in v:
                    yield from walk(w, path)
            else:
                yield path, v
        for path, v in walk(doc, 'SIDE.project'):
            path = path.replace('SIDE.project.tests', 'SIDE.tests').replace('SIDE.project.suites', 'SIDE.suites')
            total['schema'] += 1
            st = schema_status(x.schema, path)
            if st is None:
                misses[('schema', f"undocumented path ({path})")].append(p.rel)
            elif st.startswith('ignored while') and json.dumps(v) not in re.findall(r'`([^`]*)`', st):
                misses[('schema', f"value outside its documented default ({path})")].append(f"{p.rel} {json.dumps(v)[:60]}")
        tmap = {t.uuid: t for t in p.tests}
        for traw in doc.get('tests') or []:
            t = tmap.get(traw.get('id'))
            if not t:
                continue
            dtext, _ = dump(x, str(t.id))
            ctext = side_card(x, t)
            for n, c in enumerate(traw.get('commands') or [], 1):
                where = f"{p.rel} {t.name} step {n}"
                name = c.get('command', '')
                total['schema'] += 1
                if schema_status(x.schema, f"COMMAND.{name.lstrip('/')}") is None:
                    misses[('schema', f"undocumented command (COMMAND.{name.lstrip('/')})")].append(where)
                if c.get('target') and isinstance(c['target'], str):
                    mm = re.match(r'^([a-zA-Z]+)=', c['target'])
                    key = f"LOCATOR.{mm.group(1)}" if mm else None
                    if key and schema_status(x.schema, key) is None and SIDE_COMMANDS.get(name, (None,))[0] == 'locator':
                        misses[('schema', f"undocumented locator prefix ({key})")].append(where)
                alts = next((c[k] for k in ALT_KEYS if c.get(k)), [])
                for tv in alts:
                    if isinstance(tv, list) and len(tv) > 1:
                        total['schema'] += 1
                        if schema_status(x.schema, f"ALTERNATIVE.{tv[1]}") is None:
                            misses[('schema', f"undocumented alternative strategy (ALTERNATIVE.{tv[1]})")].append(where)
                if c.get('value') == '' and SIDE_COMMANDS.get(name.lstrip('/'), (None, None))[1] == 'number':
                    # an empty wait budget or loop limit is printed on the command's own line in the dump and on the card
                    for surface, text, pat in (('dump', dtext or '', rf"(?m)^ *{n} .*$"), ('cards', ctext, rf"(?m)^  \w+ {n}: .*$")):
                        total[surface] += 1
                        line = re.search(pat, text)
                        if not line or ' value=""' not in line.group(0):
                            misses[(surface, 'command empty value')].append(where)
                rtext, _ = raw(x, t.uuid, commands=[n])
                vals = [(k, v) for k, v in c.items() if k != 'id' and isinstance(v, str) and v]
                vals += [('alternative', tv[0]) for tv in alts if isinstance(tv, list) and tv and isinstance(tv[0], str)]
                for k, v in vals:
                    test('dump', f"command {k}", where, v, dtext or '')
                    test('cards', f"command {k}", where, v, ctext)
                    total['raw'] += 1
                    if not hidden(v) and not in_json(v, rtext or ''):
                        misses[('raw', f"command {k}")].append(f"{where} {quoted(v[:60])}")
                if alts and isinstance(c.get('target'), str) and c['target']:
                    for v in [c['target']] + [tv[0] for tv in alts if isinstance(tv, list) and tv]:
                        if not hidden(v):
                            total['targets'] += 1
                            if not in_json(v, tjson):
                                misses[('targets', 'recorded target')].append(f"{where} {quoted(v[:60])}")
        for s in doc.get('suites') or []:
            test('profile', 'suite name', p.rel, s.get('name'), prof)
    # -- entry points, their command line, exit codes, schedules and files: read here from the source with scanners of their own - each
    #    main method, picocli command, Spring `@Scheduled` method and Quartz job in the process inventory; each option and parameter
    #    literal, each exit code, each schedule's duration, unit and cron literal in profile § ENTRY POINTS or § SCHEDULES and on the
    #    card of the method that holds it; each output path literal and sheet name, each input path literal in the data sources
    ep_blob, sch_blob = section(prof, 'ENTRY POINTS'), section(prof, 'SCHEDULES')
    eps = [pp for pp in procs if pp['kind'] == 'entry-point']
    out_json = json.dumps([v for v in sources if v.get('kind') == 'output-file'], ensure_ascii=False)
    files_json = json.dumps([v for v in sources if v.get('kind') in ('output-file', 'input-file', 'runtime-file') or str(v.get('kind', '')).startswith('data-file')], ensure_ascii=False)
    reach_keys = set().union(*[entry_closure(x, e) for e in x.entries]) if x.entries else set()
    line_of = lambda code, pos: code.count('\n', 0, pos) + 1
    for jf in x.jfiles:
        code = blank_comments(jf.code)
        mine = [pp for pp in eps if pp['file'] == jf.rel]
        mains = list(re.finditer(r'\bvoid\s+main\s*\(\s*(?:(?:final\s+)?String\s*(?:\[\s*\]|\.\.\.)\s*\w+)?\s*\)', code))
        total['data'] += 1
        if len(mains) != len([pp for pp in mine if pp['entryKind'] == 'main']):
            misses[('data', 'entry point (main)')].append(f"{jf.rel}: {len(mains)} main method(s), {len([pp for pp in mine if pp['entryKind'] == 'main'])} in the process inventory")
        named = lambda n, kind: any(pp['name'].split('.')[-1] == n and pp['entryKind'] == kind for pp in mine)
        for mm in re.finditer(r'@Scheduled\b(?:\s*\((?:[^()]|\([^()]*\))*\))?\s*(?:@\w+(?:\s*\((?:[^()]|\([^()]*\))*\))?\s*)*(?:(?:public|protected|private|static|final)\s+)*[\w<>\[\], ?]+\s+(\w+)\s*\(', code):
            total['data'] += 1
            if not named(mm.group(1), 'scheduled'):
                misses[('data', 'entry point (@Scheduled)')].append(f"{jf.rel}:{line_of(code, mm.start())} {mm.group(1)}")
        for mm in re.finditer(r'@(?:CommandLine\s*\.\s*)?Command\b(?:\s*\((?:[^()]|\([^()]*\))*\))?\s*(?:(?:public|final|abstract|static)\s+)*class\s+(\w+)\b[^{]*?\b(Callable|Runnable)\b', code):
            total['data'] += 1
            if not any(pp['class'].split('.')[-1] == mm.group(1) and pp['entryKind'] == 'command' for pp in mine):
                misses[('data', 'entry point (picocli command)')].append(f"{jf.rel}:{line_of(code, mm.start())} {mm.group(1)}")
        if 'org.quartz' in jf.code:
            for mm in re.finditer(r'\bclass\s+(\w+)\b[^{]*\bimplements\b[^{]*\bJob\b', code):
                total['data'] += 1
                if not any(pp['class'].split('.')[-1] == mm.group(1) and pp['entryKind'] == 'job' for pp in mine):
                    misses[('data', 'entry point (Quartz job)')].append(f"{jf.rel}:{line_of(code, mm.start())} {mm.group(1)}")
        # options and parameters: each string literal on the profile and on the card of each command that has the declaring class
        for mm in re.finditer(r'@(?:CommandLine\s*\.\s*)?(Option|Parameters)\s*\(', code) if 'picocli' in jf.code else []:  # TestNG has a `@Parameters` too
            ln = line_of(code, mm.start())
            owner = next((c for c in jf.classes + [i for k in jf.classes for i in k.inner] if c.line <= ln <= c.end_line), None)
            cmds = [e for e in x.entries if e.entry['kind'] == 'command' and owner and owner in x_hierarchy(x, e.cls)]
            for lit in raw_literals(raw_call_args(code, mm.end() - 1)):
                if lit[0] != '"':
                    continue
                v = java_value(lit)
                test('profile', 'option literal', f"{jf.rel}:{ln}", v, ep_blob)
                for e in cmds:
                    test('cards', 'option literal', f"{jf.rel}:{ln} {e.label}", v, card(x, e, seen))
        for mm in re.finditer(r'@(?:CommandLine\s*\.\s*)?Command\s*\(', code) if 'picocli' in jf.code else []:
            ln = line_of(code, mm.start())
            owner = next((c for c in sorted(jf.classes + [i for k in jf.classes for i in k.inner], key=lambda k: k.line) if c.line >= ln), None)
            for e in [e for e in x.entries if e.entry['kind'] == 'command' and owner and owner is e.cls]:
                for lit in raw_literals(raw_call_args(code, mm.end() - 1)):
                    if lit[0] == '"':
                        test('profile', 'command literal', f"{jf.rel}:{ln}", java_value(lit), ep_blob)
                        test('cards', 'command literal', f"{jf.rel}:{ln} {e.label}", java_value(lit), card(x, e, seen))
        # the command-line arguments a main method reads: each `args[i]` and the literal it falls back to
        for mm in re.finditer(r'\bargs\s*\[\s*(\d+)\s*\](?:\s*:\s*("(?:\\.|[^"\\\n])*"))?', code) if mains else []:
            where = f"{jf.rel}:{line_of(code, mm.start())}"
            test('profile', 'args read', where, f"args[{mm.group(1)}] line {line_of(code, mm.start())}", ep_blob)
            if mm.group(2):
                test('profile', 'args default', where, java_value(mm.group(2)), ep_blob)
        # exit codes: the line and the code on the card of its method, in profile § ENTRY POINTS when an entry point reaches it
        for mm in re.finditer(r'\bSystem\s*\.\s*exit\s*\(|\bRuntime\s*\.\s*getRuntime\s*\(\s*\)\s*\.\s*(exit|halt)\s*\(', code):
            ln = line_of(code, mm.start())
            arg = raw_call_args(code, mm.end() - 1).strip()
            api = 'System.exit' if mm.group(1) is None else f"Runtime.{mm.group(1)}"
            owner = method_at(jf, ln)
            if not owner:
                continue
            plain = re.fullmatch(r'-?\d+', arg) is not None
            want = f"line {ln} {api}({arg})" if plain else f"line {ln} {api}("
            test('cards', 'exit code', f"{jf.rel}:{ln} {owner.label}", want, card(x, owner, seen))
            if owner.key in reach_keys:
                test('profile', 'exit code', f"{jf.rel}:{ln} {owner.label}", want, ep_blob)
        # schedules: each duration literal and the unit, each cron literal and `@Scheduled` member
        for mm in re.finditer(r'(\w+)?\s*\.\s*(scheduleAtFixedRate|scheduleWithFixedDelay|schedule)\s*\(', code):
            if mm.group(2) == 'schedule' and not re.search(r'schedul|executor', mm.group(1) or '', re.I):
                continue
            parts, depth_, cur = [], 0, ''
            for ch in raw_call_args(code, mm.end() - 1) + ',':
                if ch == ',' and depth_ == 0:
                    parts.append(cur.strip())
                    cur = ''
                    continue
                depth_ += ch in '([{'
                depth_ -= ch in ')]}'
                cur += ch
            where = f"{jf.rel}:{line_of(code, mm.start())} {mm.group(2)}"
            at_line = next((l_ for l_ in sch_blob.split(chr(10)) if f"{jf.rel}:{line_of(code, mm.start())}" in l_ and 'set in' in l_), sch_blob)  # the schedule set at this line
            for part in parts[1:-1]:
                if re.fullmatch(r'\d[\d_]*[lL]?', part):
                    total['profile'] += 1
                    if not re.search(r'(?<![\w.])' + part.rstrip('lL').replace('_', '') + r'(?![\w.])', at_line):
                        misses[('profile', 'schedule duration')].append(f"{where} {part}")
            if len(parts) >= 2 and re.fullmatch(r'(?:\w+\s*\.\s*)*([A-Z]+)', parts[-1]):
                test('profile', 'schedule unit', where, parts[-1].split('.')[-1].strip(), at_line)
        for mm in re.finditer(r'\bcronSchedule\s*\(', code):
            for lit in raw_literals(raw_call_args(code, mm.end() - 1)):
                if lit[0] == '"':
                    test('profile', 'schedule cron', f"{jf.rel}:{line_of(code, mm.start())}", java_value(lit), sch_blob)
        for mm in re.finditer(r'@Scheduled\s*\(', code):
            for lit in raw_literals(raw_call_args(code, mm.end() - 1)):
                where = f"{jf.rel}:{line_of(code, mm.start())} @Scheduled"
                if lit[0] == '"':
                    test('profile', 'schedule cron', where, java_value(lit), sch_blob)
                else:
                    total['profile'] += 1
                    if not re.search(r'(?<![\w.])' + re.escape(lit.rstrip('lL').replace('_', '')) + r'(?![\w.])', sch_blob):
                        misses[('profile', 'schedule duration')].append(f"{where} {lit}")
        # output files: each string literal of the path a call writes to, and each sheet name, in the data sources; input files likewise
        for rx, sink, what in ((r'\bFiles\s*\.\s*(?:write|writeString|newBufferedWriter|newOutputStream|createFile|createDirectories|createDirectory)\s*\(', out_json, 'output path'),
                               (r'\bnew\s+(?:FileWriter|FileOutputStream)\s*\(', out_json, 'output path'),
                               (r'\bnew\s+(?:PrintWriter|PrintStream)\s*\(\s*(?=new\s+File\b|"|[A-Za-z_]\w*\s*[,)])', out_json, 'output path'),
                               (r'\bFiles\s*\.\s*(?:newBufferedReader|readAllLines|readString|readAllBytes|lines|newInputStream)\s*\(|\bnew\s+(?:FileReader|FileInputStream)\s*\(', files_json, 'input path')):
            for mm in re.finditer(rx, code):
                first = raw_call_args(code, mm.end() - 1 if code[mm.end() - 1] == '(' else code.index('(', mm.start()))
                head, depth_ = '', 0
                for ch in first:
                    if ch == ',' and depth_ == 0:
                        break
                    depth_ += ch in '([{'
                    depth_ -= ch in ')]}'
                    head += ch
                # a configuration read is a run-time part (its key and default are the profile's CONFIGURATION READS), and a `replace` rewrites its text
                head = re.sub(r'\b(?:getProperty|getenv)\s*\((?:[^()]|\([^()]*\))*\)|\.\s*replace\s*\(\s*"(?:\\.|[^"\\\n])*"', ' ', head)
                for lit in raw_literals(head):
                    if lit[0] == '"':
                        v = java_value(lit)
                        if not hidden(v):
                            total['data'] += 1
                            if not in_json(v, sink):
                                misses[('data', what)].append(f"{jf.rel}:{line_of(code, mm.start())} {quoted(v[:60])}")
                            owner = method_at(jf, line_of(code, mm.start()))
                            if what == 'output path' and owner:  # a file a method writes is on its card
                                test('cards', what, f"{jf.rel}:{line_of(code, mm.start())} {owner.label}", v, card(x, owner, seen) if owner.entry else block(card(x, owner, seen), 'writes:'))
        for mm in re.finditer(r'\.\s*createSheet\s*\(\s*("(?:\\.|[^"\\\n])*")\s*\)', code):
            v = java_value(mm.group(1))
            if out_json != '[]':
                total['data'] += 1
                if not in_json(v, out_json):
                    misses[('data', 'sheet name')].append(f"{jf.rel}:{line_of(code, mm.start())} {quoted(v[:60])}")
    # -- what an automation's code and configuration say beyond the literals, each read here from the source: the exit codes picocli returns
    #    itself, a launcher `main`, the exits of a command another entry only runs, a try-with-resources close, a schedule's worked period and
    #    first run, a wait or a loop bound that a project getter reads from a properties key, a lambda that decides, the condition a run
    #    configuration call sits under, a file an earlier run left, the file a log appender writes
    all_code = '\n'.join(blank_comments(jf.code) for jf in x.jfiles)
    getter_key = lambda g: next((gm.group(1) for gm in re.finditer(r'\b' + re.escape(g) + r'\s*\(\s*\)\s*\{\s*return\s+(?:\w+\s*\.\s*)?\w+\s*\(\s*"([^"]+)"', all_code)), None)
    files_text, run_cfg = section(prof, 'FILES'), section(prof, 'RUN CONFIGURATION')
    squash = lambda t: re.sub(r'\s+', '', t)

    def enclosing_ifs(code, pos):
        """the `if (…)` conditions whose block holds the character at pos"""
        out, depth, i = [], 0, pos
        while i > 0:
            i -= 1
            if code[i] == '}':
                depth += 1
            elif code[i] == '{':
                if depth:
                    depth -= 1
                    continue
                head = code[:i].rstrip()
                if head.endswith(')'):
                    d, j = 0, len(head) - 1
                    while j >= 0:
                        d += head[j] == ')'
                        d -= head[j] == '('
                        if d == 0:
                            break
                        j -= 1
                    if re.search(r'\bif\s*$', head[:j]):
                        out.append(head[j + 1:-1])
        return out
    for jf in x.jfiles:
        code = blank_comments(jf.code)
        for mm in re.finditer(r'@(?:CommandLine\s*\.\s*)?Command\b(\s*\((?:[^()]|\([^()]*\))*\))?\s*(?:(?:public|final|abstract|static)\s+)*class\s+(\w+)\b[^{]*?\b(Callable|Runnable)\b', code):
            ann_text_, cls_name, kind_ = mm.group(1) or '', mm.group(2), mm.group(3)
            keys = [('exitCodeOnInvalidInput', '2'), ('exitCodeOnExecutionException', '1')]
            if re.search(r'mixinStandardHelpOptions\s*=\s*true', ann_text_):
                keys += [('exitCodeOnUsageHelp', '0'), ('exitCodeOnVersionHelp', '0')]
            if kind_ == 'Runnable':
                keys.append(('exitCodeOnSuccess', '0'))
            e = next((e for e in x.entries if e.cls.name == cls_name and e.entry['kind'] == 'command'), None)
            for key, default in keys if e else []:
                am = re.search(key + r'\s*=\s*(-?\d+)\b', ann_text_)
                want = f"picocli {key} = " + (am.group(1) if am else '' if re.search(key + r'\s*=', ann_text_) else default)
                test('cards', 'picocli exit code', f"{jf.rel}:{line_of(code, mm.start())} {e.label}", want, card(x, e, seen))
                test('profile', 'picocli exit code', f"{jf.rel}:{line_of(code, mm.start())} {e.label}", want, ep_blob)
        for mm in re.finditer(r'\bvoid\s+main\s*\([^)]*\)\s*\{\s*System\s*\.\s*exit\s*\(\s*new\s+CommandLine\s*\(\s*new\s+\w+\s*\(', code):
            owner = method_at(jf, line_of(code, mm.start()))
            if owner:
                total['profile'] += 1
                if f"launched by {owner.label} (" not in ep_blob:
                    misses[('profile', 'launcher named on its command')].append(f"{jf.rel}:{line_of(code, mm.start())} {owner.label}")
                if re.search(r'(?m)^  ' + re.escape(owner.label) + r' \(', ep_blob):
                    misses[('profile', 'launcher listed as an entry point of its own')].append(f"{jf.rel}:{line_of(code, mm.start())} {owner.label}")
        for mm in re.finditer(r'\bnew\s+CommandLine\s*\(\s*new\s+(\w+)\s*\(', code):  # a command another entry runs keeps its exits unless the run's result is the exit
            head = code[max(code.rfind(c_, 0, mm.start()) for c_ in ';{}') + 1:mm.start()]
            var = re.search(r'(\w+)\s*=\s*$', head)
            used = re.search(r'System\s*\.\s*exit\s*\(\s*$|\breturn\s+$', head) or (var and re.search(r'System\s*\.\s*exit\s*\(\s*' + var.group(1) + r'\b|\breturn\s+' + var.group(1) + r'\s*;', code[mm.end():]))
            owner = method_at(jf, line_of(code, mm.start()))
            if owner and not used:
                for e in [e for e in x.entries if e is owner or e.cls is owner.cls]:
                    total['cards'] += 1
                    if re.search(r'\(in ' + re.escape(mm.group(1)) + r'\.(?:call|run)\)', card(x, e, seen)) or any(
                            c_['method'].startswith(mm.group(1) + '.') for pp in procs if pp['id'] == e.id for c_ in pp.get('exitCodes', [])):
                        misses[('cards', 'exit code of a command only run, not returned')].append(f"{jf.rel}:{line_of(code, mm.start())} {e.label} lists {mm.group(1)}'s")
        for mm in re.finditer(r'\btry\s*\(', code):  # try-with-resources: the close of a project resource runs from the method holding the try
            for part in raw_call_args(code, mm.end() - 1).split(';'):
                dm = re.match(r'\s*(?:final\s+)?([A-Z]\w*)(?:<[^>]*>)?\s+\w+\s*=', part)
                if dm and any(re.search(r'\bclass\s+' + dm.group(1) + r'\b', c2) and re.search(r'\bvoid\s+close\s*\(\s*\)\s*\{', c2) for c2 in (blank_comments(j.code) for j in x.jfiles)):
                    owner, ln = method_at(jf, line_of(code, mm.start())), line_of(code, mm.start())
                    total['profile'] += 1
                    if owner and not re.search(r'(?m)^  ' + re.escape(owner.label) + r' \(\d+\) -> .*\b' + dm.group(1) + r'\.close \(\d+\) close@' + str(ln) + r'\b', prof):
                        misses[('profile', 'try-with-resources close edge')].append(f"{jf.rel}:{ln} {owner.label} {dm.group(1)}")
        for mm in re.finditer(r'TimeUnit\s*\.\s*(\w+)\s*\.\s*to\w+\s*\(\s*(\w+)\s*\)', code):  # a period given by a command option with a default
            om = re.search(r'defaultValue\s*=\s*"(\d+)"[^;]*?\b(?:long|int|Long|Integer)\s+' + mm.group(2) + r'\s*[;=]', code)
            if om and re.search(r'schedule(?:AtFixedRate|WithFixedDelay)\s*\(', code):
                test('profile', 'schedule worked period', f"{jf.rel}:{line_of(code, mm.start())}", f"every {om.group(1)} ", sch_blob)
                test('profile', 'schedule worked period', f"{jf.rel}:{line_of(code, mm.start())}", f"default {om.group(1)}", sch_blob)
        for om in re.finditer(r'defaultValue\s*=\s*"(\d\d:\d\d)"[^;]*?\bLocalTime\s+\w+\s*;', code):
            if re.search(r'schedule(?:AtFixedRate|WithFixedDelay)\s*\(', code) and re.search(r'\.now\s*\(', code):
                test('profile', 'schedule first run', f"{jf.rel}:{line_of(code, om.start())}", f"at the next {om.group(1)} local time", sch_blob)
        for mm in re.finditer(r'\b(?:pageLoadTimeout|implicitlyWait|scriptTimeout|setScriptTimeout)\s*\(\s*\w+\s*\.\s*(\w+)\s*\(\s*\)\s*\)', code):
            key = getter_key(mm.group(1))
            if key:
                test('profile', 'wait read through a getter', f"{jf.rel}:{line_of(code, mm.start())}", f"{key} in ", waits_text)
        for mm in re.finditer(r'\bfor\s*\(\s*(?:int|long)\s+\w+\s*=\s*[^;]+;\s*\w+\s*<=?\s*(\w+)\s*;', code):
            im = re.search(r'\b(?:int|long)\s+' + mm.group(1) + r'\s*=\s*[^;]*?\b\w+\s*\.\s*(\w+)\s*\(\s*\)\s*;', code[:mm.start()])
            owner = method_at(jf, line_of(code, mm.start()))
            if im and owner and getter_key(im.group(1)):
                test('cards', 'loop bound read through a getter', f"{jf.rel}:{line_of(code, mm.start())} {owner.label}", f"{getter_key(im.group(1))} in ", block(card(x, owner, seen), 'conditions:'))
        for mm in re.finditer(r'\.\s*(filter|anyMatch|allMatch|noneMatch|removeIf|takeWhile|dropWhile|sorted|min|max|sort)\s*\(', code):
            args_ = raw_call_args(code, mm.end() - 1)
            owner = method_at(jf, line_of(code, mm.start()))
            if '->' in args_ and owner and (mm.group(1) not in ('sorted', 'min', 'max', 'sort') or args_.lstrip().startswith('(')):
                total['cards'] += 1
                if squash(args_) not in squash(block(card(x, owner, seen), 'conditions:')):
                    misses[('cards', 'lambda that decides')].append(f"{jf.rel}:{line_of(code, mm.start())} {owner.label} {quoted(args_[:60])}")
        for mm in re.finditer(r'\.\s*(addArguments|setCapability|setExperimentalOption|addPreference|setPageLoadStrategy|setAcceptInsecureCerts)\s*\(', code):
            conds_, ln = enclosing_ifs(code, mm.start()), line_of(code, mm.start())
            row = next((r_ for r_ in run_cfg.split('\n') if f"{jf.rel}:{ln} " in r_), None)
            for cond in conds_ if row else []:
                total['profile'] += 1
                if ' when ' not in row or squash(cond) not in squash(row.split(' when ', 1)[1]):
                    misses[('profile', 'condition of a run configuration call')].append(f"{jf.rel}:{ln} when {cond[:40]}")
    for f, kv in x.props:  # a file an earlier run left: named by a pattern a properties value holds, or by the name a call writes
        for line, k, v in kv:
            if re.fullmatch(r'[\w./-]*\{\w+\}[\w./{}-]*\.\w{1,5}', v) and f'"{k}"' in all_code:
                rx = re.compile(re.sub(r'\\\{\w+\\\}', '[^/]*', re.escape(v)))
                for fl in x.files:
                    if file_kind(fl) in RUN_OUTPUT_KINDS and rx.fullmatch(os.path.basename(fl)):
                        test('profile', 'run output file', f"{f}:{line} {k}", f"{fl} [run output (", files_text)
                        total['data'] += 1
                        if f'"name": {json.dumps(fl)}' in sjson:
                            misses[('data', 'run output listed as a data file')].append(fl)
    for jf in x.jfiles:
        code = blank_comments(jf.code)
        for mm in re.finditer(r'\bFiles\s*\.\s*(?:write|writeString|newBufferedWriter|newOutputStream)\s*\(', code):
            for lit in raw_literals(raw_call_args(code, mm.end() - 1)):
                v = java_value(lit) if lit[0] == '"' else ''
                if re.search(r'^[\w.-]+\.\w{1,5}$', v):
                    for fl in x.files:
                        if file_kind(fl) in RUN_OUTPUT_KINDS and os.path.basename(fl) == v:
                            test('profile', 'run output file', f"{jf.rel}:{line_of(code, mm.start())}", f"{fl} [run output (", files_text)
                            total['data'] += 1
                            if f'"name": {json.dumps(fl)}' in sjson:
                                misses[('data', 'run output listed as a data file')].append(fl)
    for fl in x.files:  # an output/ folder at the project root that no code names
        if fl.split('/')[0].lower() == 'output' and '/' in fl and file_kind(fl) in RUN_OUTPUT_KINDS and os.path.basename(fl) not in all_code                 and not any(os.path.basename(fl) in v for _, kv in x.props for _, _, v in kv):
            test('profile', 'run output file', fl, f"{fl} [run output (", files_text)
            total['data'] += 1
            if f'"name": {json.dumps(fl)}' in sjson:
                misses[('data', 'run output listed as a data file')].append(fl)
    for rel, framework, root in x.logging:  # the file a log4j 2 appender writes: its property set by the code, and the places the appender is removed
        for ap in root.iter() if framework == 'log4j2' else []:
            pm = re.search(r'\$\{sys:([^:}]+)', ap.get('fileName') or '')
            if pm and ap.get('name'):
                for jf in x.jfiles:
                    code = blank_comments(jf.code)
                    for mm in re.finditer(r'System\s*\.\s*setProperty\s*\(\s*"' + re.escape(pm.group(1)) + '"', code):
                        test('data', 'log file property', f"{jf.rel}:{line_of(code, mm.start())}", pm.group(1), out_json)
                    for mm in re.finditer(r'\.\s*removeAppender\s*\(\s*"' + re.escape(ap.get('name')) + r'"\s*\)', code):
                        total['data'] += 1
                        if f'"line": {line_of(code, mm.start())}' not in out_json:
                            misses[('data', 'log appender removal')].append(f"{jf.rel}:{line_of(code, mm.start())} {ap.get('name')}")
    L = []
    for f, err, lost in x.errors:
        L.append(f"PARSE ERROR {f}: {err} — missing from every output: {lost}")
    for (surface, what), items in sorted(misses.items()):
        L.append(f"MISS {surface} {what} ×{len(items)}: " + '; '.join(items[:6]) + (' …' if len(items) > 6 else ''))
    n = sum(len(v) for v in misses.values()) + len(x.errors)
    L.append(f"check: {sum(total.values())} values tested ({', '.join(f'{k} {v}' for k, v in sorted(total.items()))}); {n} problem(s)")
    return '\n'.join(L), n


# ------------------------------------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=['profile', 'cards', 'dump', 'raw', 'targets', 'data', 'check'])
    ap.add_argument('source')
    ap.add_argument('what', nargs='?', help='dump: a class, Class.method, a recorded test or an id; raw: a recorded test (name, UUID or id)')
    ap.add_argument('--out', help='profile/cards/targets/data: the scratch or build working folder (required - never beside the genome)')
    ap.add_argument('--scope', help='cards/targets/data: a test class (file, folder, name), a recording (file, test name) or a feature file (file, folder)')
    ap.add_argument('--command', type=int, nargs='+', dest='commands', help='raw: command numbers of the test (1-based, as dump prints them)')
    ap.add_argument('--find', help='raw: only the commands whose JSON holds this text')
    ap.add_argument('--suite', help='raw: a suite (name, id)')
    ap.add_argument('--project', help='raw: a recording file - its project-level keys')
    a = ap.parse_args()
    if a.command in ('profile', 'cards', 'targets', 'data') and not a.out:
        ap.error(f"{a.command} requires --out <DIR>: a scratch folder at extraction, the build's migration/source folder at execution - never the genome's folder")
    x = Suite(a.source)
    if a.command == 'check':
        text, n = check(x)
        print(text)
        return 1 if n else 0
    for f, err, lost in x.errors:
        print(f"PARSE ERROR {f}: {err} — missing from every output: {lost}", file=sys.stderr)
    failed = 1 if x.errors else 0
    if a.command in ('dump', 'raw'):
        if a.command == 'dump':
            if not a.what:
                ap.error('dump requires WHAT')
            text, err = dump(x, a.what)
        else:
            if not (a.what or a.suite or a.project):
                ap.error('raw requires a recorded test, --suite or --project')
            text, err = raw(x, a.what, a.commands, a.find, a.suite, a.project)
        if err:
            print(err)
            return 2
        print(text)
        return failed
    os.makedirs(a.out, exist_ok=True)

    def W(name, content):
        p = os.path.normpath(os.path.join(a.out, name))
        with open(p, 'w', encoding='utf-8') as fh:
            fh.write(content)
        print(f"written {p}")
    if a.command == 'targets':
        doc, md = targets(x, a.scope)
        W('selenium-targets.json', json.dumps(doc, indent=1, ensure_ascii=False))
        W('selenium-targets.md', md)
    elif a.command == 'data':
        pd, rs, md = data(x, a.scope)
        W('selenium-process-data.json', json.dumps(pd, indent=1, ensure_ascii=False))
        W('selenium-data-sources.json', json.dumps(rs, indent=1, ensure_ascii=False))
        W('selenium-data-sources.md', md)
    elif a.command == 'cards':
        W('selenium-cards.txt', cards(x, a.scope))
    else:
        W('selenium-profile.txt', profile(x))
    return failed


if __name__ == '__main__':
    sys.exit(main())
