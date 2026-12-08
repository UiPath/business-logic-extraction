#!/usr/bin/env python3
"""Inventory a WorkFusion Studio bot project (a Maven "machine configuration bundle": Java bot classes started by
web-harvest bot-task configurations) - for reading it at genome extraction and for deriving the migration catalogs at
genome execution.

Usage:
  wf-project-inventory.py profile <PROJECT_DIR> --out DIR    # identity, bot tasks, config tables, vault aliases, SQL, framework vocabulary, call graph, data stores
  wf-project-inventory.py cards   <PROJECT_DIR> --out DIR    # one compact card per bot task, class and method
  wf-project-inventory.py dump    <PROJECT_DIR> <WHAT>       # one bot task, class or method (`Class.method`, id), its lines verbatim, masked
  wf-project-inventory.py targets <PROJECT_DIR> --out DIR    # UI target catalog: every recorded locator with the action applied to it
  wf-project-inventory.py data    <PROJECT_DIR> --out DIR    # process inventory (bot tasks, methods with call edges) + data sources (config tables, data stores, BP inputs, vault aliases)
  wf-project-inventory.py check   <PROJECT_DIR>              # renderer completeness self-test + schema coverage; exit 1 on a miss or a file not parsed

<PROJECT_DIR> is the folder holding `pom.xml` (or any folder inside such a project - the script walks up to it).
Which mode runs which command, and where the output goes: workfusion-studio/source-guide.md in this repository (command
block at the top). Writes wf-profile.txt / wf-cards.txt / wf-targets.{json,md} / wf-process-data.json /
wf-data-sources.{json,md} into --out; dump and check print to stdout.

Source object identity: Java has no object ids and method names repeat across classes (`init`, `performFlowProcess`,
`onEHNonRetry` in every bot). A method is identified by `<file>::<Class>.<method>(<parameter types>)`, a class by
`<file>::<Class>`, a bot task by its configuration path; the script derives a stable six-digit id from that key (CRC-32
folded into 100000-999999) so Source Map rows carry `Name` (id) and the skill's check-genome.mjs resolves the step
tables' citations against the files `data` writes.

Secrets: never prints a literal assigned to a variable, field or configuration key whose name contains
password/pwd/secret/token, nor a credential embedded in a connection string or URL. A configuration value that the code
passes to the vault lookup is an alias of a vault entry - a reference, printed as it is.

The parser is a Java/Groovy tokenizer with bracket matching (strings, text blocks, chars, comments skipped); it executes
nothing and reads no dependency jar. `check` re-reads every literal of every method, bot-task configuration and data
store with independent regular expressions and fails when a rendering drops one; it also fails on a framework member
call or a bot-task configuration element that workfusion-studio/schema.md does not document. A file the script cannot
parse - a Java or Groovy source, a pom, the IDE's `.project`, a bot-task configuration, a business process, an
asset-bundle or worker document - fails every command with exit 1 and a PARSE ERROR naming the file (listed in
`profile` and `check`, printed to stderr by every command but `check`): what it holds is missing from every output,
never dropped in silence.
"""
import argparse
import base64
import collections
import csv
import io
import json
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA_FILE = os.path.normpath(os.path.join(HERE, os.pardir, 'schema.md'))
SENSITIVE = re.compile(r'passw|pwd|secret|token', re.I)
SECRET_IN_TEXT = [re.compile(p, re.I) for p in (
    r'(password|pwd|passwd)\s*[=:]\s*([^;&\s"\']+)',
    r'(client_secret|secret|token|apikey|api_key)\s*[=:]\s*([^;&\s"\']+)',
    r'(://[^:/@\s"\']+:)([^@/\s"\']+)(@)',
    r'(AKIA)([0-9A-Z]{16})',
    r'(ghp_|github_pat_|xox[bp]-)([A-Za-z0-9_\-]{10,})')]
ALIAS_KEY = re.compile(r'(alias|entry|vault|cred(ential)?s?|secretvault)$', re.I)  # a key whose value names a vault entry
ALIAS_VALUE = re.compile(r'cred|alias', re.I)
MODE_WORD = re.compile(r'^(true|false|yes|no|y|n|on|off|none|null|\d+(\.\d+)?)$', re.I)  # flags and numbers: behaviour, never a secret
NON_ASCII = re.compile(r'[^\t\n\r\x20-\x7e]')
NON_PRINTING = re.compile(r'[^\x20-\x7e]|\\(?=u[0-9A-Fa-f]{4})')  # a value's tabs and line breaks too, and a backslash that would read as \uXXXX
SKIP_DIRS = {'.git', '.settings', '.idea', 'node_modules'}
BUILD_DIRS = {'target', 'bin'}  # build output and the IDE's stale compiled output - a Java package of that name under src/ is code


def skipped_dir(parent, d):
    """a folder the inventory never walks: VCS and IDE metadata, build output outside `src/`, the IDE's local run outputs
    (`wfs-data/output`) - by its place, never by its name alone, so that a package `…/output/` stays code"""
    rel = '/' + parent.replace('\\', '/').strip('/') + '/'
    return d in SKIP_DIRS or (d in BUILD_DIRS and '/src/' not in rel) or (d == 'output' and rel.endswith('/wfs-data/'))
SQL_START = re.compile(r'^\s*(select\b.+\bfrom\b|insert\s+into\b|update\s+\S+\s+set\b|delete\s+from\b|merge\s+into\b|exec(ute)?\s+\w|'
                       r'truncate\s+table\b|create\s+table\b|drop\s+table\b|with\s+\w+\s+as\s*\()', re.I | re.S)
SQL_TABLES = re.compile(r'\b(?:from|into|update|join|table)\s+(\[?[A-Za-z_](?:[\w.\[\]]|\$\{[^}]*\})*|%s)', re.I)  # a no-code step's table name may hold `${…}` placeholders
LIFECYCLE_BEFORE = ('AfterInit', 'PrePerform', 'InitializeMethod')
LIFECYCLE_AFTER = ('AfterPerform', 'OnError')
ODF2_LIFECYCLE = ('afterConstruction', 'shouldRun', 'insteadOfRunning', 'run', 'afterRunning', 'handleException')  # an ODF 2 task's phases
TEMPLATE_METHODS = ('performFlowProcess', 'performWithExceptionHandler', 'perform', 'run', 'execute', 'process')
LOG_LEVELS = ('trace', 'debug', 'info', 'warn', 'error', 'fatal')
CONTROL = ('if', 'else', 'for', 'while', 'do', 'switch', 'case', 'default', 'try', 'catch', 'finally', 'throw', 'return', 'break', 'continue')
JAVA_KEYWORDS = set(CONTROL) | {'new', 'class', 'interface', 'enum', 'extends', 'implements', 'public', 'private', 'protected', 'static',
                                'final', 'abstract', 'synchronized', 'native', 'transient', 'volatile', 'strictfp', 'default', 'this',
                                'super', 'import', 'package', 'instanceof', 'void', 'throws', 'assert', 'var', 'record'}
CONTEXTUAL = {'record', 'var'}  # keywords only in their own position: a local may be named so
MODIFIERS = {'public', 'private', 'protected', 'static', 'final', 'abstract', 'synchronized', 'native', 'transient', 'volatile',
             'strictfp', 'default', 'sealed', 'non-sealed'}


def stable_id(key):
    return 100000 + zlib.crc32(key.encode('utf-8')) % 900000


XML_PROLOG = re.compile(r'\s*(?:<\?.*?\?>|<!--.*?-->)', re.S)


def parse_xml(data):
    """an XML document of the export parsed, refused when its prolog declares a DTD: an entity declaration can expand
    without bound, and nothing in an export needs one. Text after the root element starts (a `<!DOCTYPE html>` inside a
    script's CDATA) is content, never a declaration"""
    text = data.decode('utf-8', 'replace') if isinstance(data, bytes) else data
    pos = 0
    while True:
        m = XML_PROLOG.match(text, pos)
        if not m:
            break
        pos = m.end()
    if text[pos:].lstrip()[:9].upper() == '<!DOCTYPE':
        raise ET.ParseError('carries a DTD or entity declaration - refused')
    return ET.fromstring(data)  # bytes as read: the document's own encoding declaration decides


def is_test_path(rel):
    """a file of the project's tests: under `src/test/`, or in a test module (`<a>-test`, `<a>-tests`,
    `<a>-integration-tests`) - acceptance evidence, never bot behaviour"""
    parts = rel.replace('\\', '/').split('/')
    return '/src/test/' in '/' + '/'.join(parts) or any(re.search(r'-(test|tests)$', p) for p in parts[:-1])


PACKAGE_FOLDERS = ('business-process', 'bp-scheduler', 'datastore', 's3', 'noCodeRules', 'template', 'bot-config', 'use-case', 'automl', 'rule',
                   'artifactory-dependency', 'python-envs')  # the folders an Asset Bundle package ships under its resources root
BASE64_TEXT = re.compile(r'^[A-Za-z0-9+/\s]{16,}={0,2}$')


def decoded_text(s):
    """the text a Base64 value encodes (a no-code step keeps its SQL, schema and contract so), or None when the value is
    not Base64 or does not decode to readable text"""
    if not isinstance(s, str) or not BASE64_TEXT.match(s):
        return None
    try:
        raw = base64.b64decode(''.join(s.split()), validate=True)
        text = raw.decode('utf-8')
    except (ValueError, UnicodeDecodeError):
        return None
    return text if text.strip() and sum(ch.isprintable() or ch in '\r\n\t' for ch in text) >= 0.95 * len(text) else None


def expanded(value):
    """a JSON value with every string member that is itself JSON (a rules file kept as text) parsed in place"""
    if isinstance(value, dict):
        return {k: expanded(v) for k, v in value.items()}
    if isinstance(value, list):
        return [expanded(v) for v in value]
    if isinstance(value, str) and value[:1] in '{[':
        try:
            return expanded(json.loads(value))
        except ValueError:
            return value
    return value
PACKAGE_FILES = ('meta-info.json', 'configuration.json', 'configuration_payload.json')
FORM_HOLDERS = ('components', 'columns', 'rows')  # a Form.io component's children: components of its own, never attributes


def package_root(rel):
    """the resources root (`<module>/src/main/resources`) of the Asset Bundle package a file belongs to, by the folder it
    sits in, or None: a package is known by its place, never by the module's name; the IDE's `wfs-data` is no package"""
    parts = rel.replace('\\', '/').split('/')
    if parts[0] == 'wfs-data' or 'resources' not in parts:
        return None
    for i, p in enumerate(parts[1:], 1):
        if (p in PACKAGE_FOLDERS or p in PACKAGE_FILES) and parts[i - 1] == 'resources':
            return '/'.join(parts[:i])
    return None


def json_leaves(value, path=''):
    """(path, scalar) of every leaf of a JSON value, the path as a configuration key names it: `a.b` for a member,
    `a[0]` for a list element; an empty object or list is a leaf of its own"""
    if isinstance(value, dict) and value:
        return [x for k, v in value.items() for x in json_leaves(v, f"{path}.{k}" if path else k)]
    if isinstance(value, list) and value:
        return [x for i, v in enumerate(value) for x in json_leaves(v, f"{path}[{i}]")]
    return [(path, value)]


def form_fields(components, parent=''):
    """[(component, parent key)] of every Form.io component of a form, in document order - the ones holding others
    (a panel, a fieldset, columns, an edit grid) and the fields (`input: true`) alike"""
    out = []
    for c in components or []:
        if not isinstance(c, dict):
            continue
        out.append((c, parent))
        key = c.get('key') or parent
        out += form_fields(c.get('components'), key)
        for col in c.get('columns') if isinstance(c.get('columns'), list) else []:
            out += form_fields(col.get('components') if isinstance(col, dict) else None, key)
        for row in c.get('rows') if isinstance(c.get('rows'), list) else []:  # a table's rows of cells; a text area's `rows` is a number
            for cell in row if isinstance(row, list) else []:
                out += form_fields(cell.get('components') if isinstance(cell, dict) else None, key)
    return out


def form_holder(k, v):
    """whether a component member holds child components rather than an attribute: `components`, a list of
    `columns`, a `table`'s list of `rows` (a text area's `rows` is its height)"""
    return k in FORM_HOLDERS and isinstance(v, list)


def form_attributes(component):
    """(attribute path, value) of a component's own leaves - every leaf but the children it holds; a list of
    options keeps its index out of the path (`values.label`), so one schema row covers every option"""
    out = []
    for k, v in component.items():
        if form_holder(k, v):
            continue
        for path, leaf in json_leaves(v, k):
            out.append((re.sub(r'\[\d+\]', '', path), leaf))
    return out


def embedded_form(text):
    """the Form.io form a step-configuration template (FreeMarker) assigns to `FORMIO_FORM`, parsed from that position;
    None when the template holds none or it does not parse"""
    m = re.search(r'FORMIO_FORM\s*=\s*', text)
    if not m:
        return None
    try:
        return json.JSONDecoder().raw_decode(text, m.end())[0]
    except ValueError:
        return None


def yaml_keys(text):
    """the keys a YAML document names, one per line that starts a mapping entry (`key:` or `- key:`), without their values"""
    return [m.group(1) for ln in text.split('\n') for m in [re.match(r'^\s*(?:-\s*)?([A-Za-z_][\w.-]*)\s*:(?:\s|$)', ln)] if m]


def visible(s, value=False):
    """a text with every character a reader cannot see - private-use glyphs, format and control characters, spaces other
    than U+0020 - written as \\uXXXX: an invisible literal read as an empty one changes a rule. A value (`value`: a
    literal, an attribute, a cell) has its tabs and line breaks written so too - printed as they are, they read as
    spaces or split the rendering's line - and a backslash before `u` and four hex digits written \\u005C, so that
    every \\uXXXX shown in a value is one character; a source line keeps its own, and its \\uXXXX is Java's escape"""
    if not s:
        return s
    return (NON_PRINTING if value else NON_ASCII).sub(
        lambda m: f"\\u{ord(m.group()):04X}" if m.group() == '\\' or unicodedata.category(m.group())[0] in 'CZ' else m.group(), s)


def quoted(v, shape='python'):
    """a value as a text rendering writes it: a string in quotes as written, `visible` as a value - never repr- or
    JSON-escaped, since a reader copies what the rendering shows; a list, tuple or mapping in the shape Python or JSON
    (`shape`) prints it, member by member; anything else as Python or JSON writes it. Python's quote turns to `"`
    around a string holding `'` and no `"`, as its repr does"""
    js = shape == 'json'
    if isinstance(v, str):
        q = '"' if js or ("'" in v and '"' not in v) else "'"
        return f"{q}{visible(v, True)}{q}"
    if isinstance(v, dict):
        return '{' + ', '.join(f"{quoted(k, shape)}: {quoted(w, shape)}" for k, w in v.items()) + '}'
    if isinstance(v, list) or (js and isinstance(v, tuple)):
        return '[' + ', '.join(quoted(w, shape) for w in v) + ']'
    if isinstance(v, tuple):
        return '(' + ', '.join(quoted(w, shape) for w in v) + (',)' if len(v) == 1 else ')')
    return json.dumps(v) if js else repr(v)


def mask_text(s):
    """a text with every credential-shaped part replaced - connection-string passwords, URL user:password, known token shapes"""
    if not s:
        return s
    for rx in SECRET_IN_TEXT:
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
    """a code span as a card or the profile quotes it (a return, a call, a catch, an initialiser): on one line, as
    written otherwise - whitespace that breaks a line reads as one space, a line comment ends in ` ⏎ `, a block
    comment's line breaks read as spaces and a text block's are written \\u000A, Java's own escape of one"""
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
    minus (`x - 1`, `a[i] - 1`) leaves the literal unsigned"""
    t = T[i]
    if i < 1 or T[i - 1].kind != 'op' or T[i - 1].text != '-':
        return t.text
    before = T[i - 2] if i >= 2 else None
    if before is None or (before.kind == 'op' and before.text not in (')', ']', '++', '--')) \
            or (before.kind == 'id' and before.text in CONTROL):
        return '-' + t.text
    return t.text


def unquote(t):
    if t.kind == 'str':
        s = t.text[1:-1]
    elif t.kind == 'tb':
        s = t.text[3:-3]
    elif t.kind == 'chr':
        s = t.text[1:-1]
    else:
        return t.text
    return re.sub(r'\\(u[0-9a-fA-F]{4}|.)', lambda m: {'n': '\n', 't': '\t', 'r': '\r', '"': '"', "'": "'", '\\': '\\', 'b': '\b',
                                                          'f': '\f', '0': '\0', 's': ' ', '\n': ''}.get(m.group(1), chr(int(m.group(1)[1:], 16)) if m.group(1)[0] == 'u' else m.group(0)), s,
                  flags=re.S)  # a text block's `\s` is a space, a backslash ending its line joins the next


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
        ptypes = ','.join(p[0] for p in params)
        self.key = f"{cls.file}::{cls.qname}.{name}({ptypes})"
        self.id = stable_id(self.key)
        self.facts = None

    @property
    def label(self):
        return f"{self.cls.qname}.{self.name}"


class JClass:
    def __init__(self, file, name, kind, outer, extends, implements, mods, annotations, line, end_line):
        self.file, self.name, self.kind, self.outer = file, name, kind, outer
        self.extends, self.implements, self.mods, self.annotations = extends, implements, mods, annotations
        self.line, self.end_line = line, end_line
        self.qname = f"{outer.qname}.{name}" if outer else name
        self.key = f"{file}::{self.qname}"
        self.id = stable_id(self.key)
        self.methods, self.fields, self.enum_constants, self.inner = [], [], [], []


class Field:
    def __init__(self, cls, name, type_, mods, init, line, annotations):
        self.cls, self.name, self.type, self.mods, self.init, self.line, self.annotations = cls, name, type_, mods, init, line, annotations  # init: (i, j) token range or None


class JavaFile:
    def __init__(self, project, rel):
        self.project, self.rel = project, rel
        with open(os.path.join(project.root, rel), encoding='utf-8', errors='replace') as fh:
            self.code = fh.read().replace('\r\n', '\n')
        self.lines = self.code.split('\n')
        self.toks, self.comments = tokenize(self.code)
        end_line = len(self.lines)
        self.toks += [Tok('op', x, len(self.code), len(self.code), end_line) for x in ';};};}']  # sentinels: a scan past the end stops
        self.package, self.imports, self.classes = '', [], []
        self._parse()

    def text(self, i, j):
        return self.code[self.toks[i].start:self.toks[j - 1].end] if j > i else ''

    def _annotations(self, i):
        ann = []
        while i < len(self.toks) and self.toks[i].text == '@' and i + 1 < len(self.toks) and self.toks[i + 1].text != 'interface':
            j = i + 2
            while j + 1 < len(self.toks) and self.toks[j].text == '.':
                j += 2
            name = self.toks[i + 1].text if j == i + 2 else self.text(i + 1, j)
            args = ''
            if j < len(self.toks) and self.toks[j].text == '(':
                k = match(self.toks, j, '(', ')')
                args = self.text(j + 1, k)
                j = k + 1
            ann.append((name, args))
            i = j
        return ann, i

    def _parse(self):
        T, i = self.toks, 0
        while i < len(T):
            t = T[i]
            if t.text == 'package':
                j = i + 1
                while T[j].text != ';' and T[j].line == t.line:  # Groovy ends the statement at the line end
                    j += 1
                self.package = self.text(i + 1, j)
                i = j + 1 if T[j].text == ';' else j
                continue
            if t.text == 'import':
                j = i + 1
                while T[j].text != ';' and T[j].line == t.line:
                    j += 1
                self.imports.append(self.text(i + 1, j))
                i = j + 1 if T[j].text == ';' else j
                continue
            i = self._type_decl(i, None)

    def _type_decl(self, i, outer):
        """parse a type declaration starting at i (annotations, modifiers included); returns the index after it"""
        T = self.toks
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
        cls = JClass(self.rel, name, kind, outer, extends, implements, mods, ann, line, T[end].line)
        (outer.inner if outer else self.classes).append(cls)
        self._body(cls, j + 1, end)
        return end + 1

    def _body(self, cls, i, end):
        T = self.toks
        if cls.kind == 'enum':  # enum constants up to the first ';' at depth 0 (or the end)
            while i < end and T[i].text != ';':
                if T[i].kind == 'id':
                    ann_line, name = T[i].line, T[i].text
                    args, j = None, i + 1
                    if j < end and T[j].text == '(':
                        k = match(T, j, '(', ')')
                        args, j = (j + 1, k), k + 1
                    if j < end and T[j].text == '{':
                        k = match(T, j, '{', '}')
                        j = k + 1
                    cls.enum_constants.append((name, args, ann_line))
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
                m = Method(cls, '<init-block>', [], '', mods, ann, T[i].line, T[k].line, (i, k), 'initializer')
                cls.methods.append(m)
                i = k + 1
                continue
            # a member: scan to the first '(' or '=' or ';' at depth 0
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
                params = []
                for a, b in split_args(T, j, k, angle=True):
                    parts = [t for t in T[a:b] if t.text not in ('final',) and t.text != '@']
                    ptoks = T[a:b]
                    # drop parameter annotations
                    q, clean = 0, []
                    while q < len(ptoks):
                        if ptoks[q].text == '@':
                            q += 2
                            if q < len(ptoks) and ptoks[q].text == '(':
                                depth = 0
                                while q < len(ptoks):
                                    depth += ptoks[q].text == '('
                                    depth -= ptoks[q].text == ')'
                                    q += 1
                                    if depth == 0:
                                        break
                            continue
                        if ptoks[q].text != 'final':
                            clean.append(ptoks[q])
                        q += 1
                    if clean:
                        pname = clean[-1].text
                        ptype = ''.join(t.text for t in clean[:-1])
                        params.append((ptype, pname))
                    del parts
                q = k + 1
                while q < end and T[q].text not in ('{', ';'):
                    q += 1
                kind = 'constructor' if name == cls.name and not ret.strip() else 'method'
                if q < end and T[q].text == '{':
                    b = match(T, q, '{', '}')
                    cls.methods.append(Method(cls, name, params, ret, mods, ann, T[j - 1].line, T[b].line, (q, b), kind))
                    i = b + 1
                else:
                    cls.methods.append(Method(cls, name, params, ret, mods, ann, T[j - 1].line, T[q].line if q < end else T[j].line, None, kind))
                    i = q + 1
                continue
            # field(s): Type a = init, b;
            type_end = j - 1
            ftype = self.text(i, type_end)
            q = j - 1
            while q < end:
                name = T[q].text
                nline = T[q].line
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
                cls.fields.append(Field(cls, name, ftype, mods, init, nline, ann))
                if q < end and T[q].text == ',':
                    q += 1
                    continue
                break
            i = q + 1


# ------------------------------------------------------------------------------------------------ project

class Project:
    def __init__(self, path):
        self.root = self._find_root(os.path.abspath(path))
        self.files = []
        for dp, dns, fns in os.walk(self.root):
            dns[:] = sorted(d for d in dns if not skipped_dir(os.path.relpath(dp, self.root), d))
            for f in sorted(fns):
                self.files.append(os.path.relpath(os.path.join(dp, f), self.root).replace('\\', '/'))
        self.pom = self._pom()
        self.module_poms = [(f, self._pom(f)) for f in self.files if os.path.basename(f) == 'pom.xml' and f != 'pom.xml']
        self.generated_packages = {p for _, pm in [('pom.xml', self.pom)] + self.module_poms for p in pm.get('model_packages', [])}
        poms = [('pom.xml', self.pom)] + self.module_poms
        own = {(pm.get('groupId'), pm.get('artifactId')) for _, pm in poms}
        own_groups = {g for g, _ in own if g}
        self.model_groups = {d.get('groupId') for _, pm in poms for d in pm.get('dependencies') or []
                             if (d.get('artifactId') or '').endswith('-model') and d.get('groupId')
                             and (d.get('groupId'), d.get('artifactId')) not in own}  # another worker's contract model module, never one of this project
        self.jars = {(d.get('groupId'), d.get('artifactId')) for _, pm in poms for d in pm.get('dependencies') or []
                     if d.get('scope') != 'test' and d.get('groupId') and (d.get('groupId'), d.get('artifactId')) not in own}  # the jars the project depends on, its own modules aside
        self.org_groups = {g for g, _ in self.jars if g in own_groups}  # the project's own group id, shared by a jar it depends on: the organisation's library
        self.natures = self._natures()
        self.java, self.parse_errors = [], []
        for f in self.files:  # Java sources, and Groovy bot classes (Java-like syntax) under src/
            if f.endswith('.java') or (f.endswith('.groovy') and (f.startswith('src/') or '/src/' in f)):
                try:
                    self.java.append(JavaFile(self, f))
                except Exception as e:  # the other files still parse; this one fails every command (parse_error_line)
                    self.parse_errors.append((f, f"{type(e).__name__}: {e}"))
        self.groovy = [f for f in self.files if f.endswith('.groovy')]
        self.classes = []
        for jf in self.java:
            stack = list(jf.classes)
            while stack:
                c = stack.pop(0)
                c.jfile = jf
                self.classes.append(c)
                stack = c.inner + stack
        self.by_name = collections.defaultdict(list)
        for c in self.classes:
            self.by_name[c.name].append(c)
        self.methods = [m for c in self.classes for m in c.methods]
        self.constants = self._constants()
        self.bot_tasks = [BotTask(self, f) for f in self.files if self._is_bot_task(f)]
        self.bot_tasks += [Odf2Task(self, c) for c in self.classes if any(n.split('.')[-1] == 'BotTask' for n, _ in c.annotations)]
        for c in self.classes:  # Java Native Worker task processors; a test's own processors are no bot tasks
            if is_test_path(c.file):
                continue
            if any(n.split('.')[-1] == 'TaskProcessor' for n, _ in c.annotations):
                self.bot_tasks.append(JnwTask(self, c))
            for m in c.methods:
                if any(n.split('.')[-1] == 'AutoTaskProcessor' for n, _ in m.annotations):
                    self.bot_tasks.append(JnwTask(self, c, m))
        self.business_processes = [BusinessProcess(self, f) for f in self.files  # zipped, or exported in the clear beside its meta-info.json
                                   if '/business-process/' in '/' + f and (f.lower().endswith('.zip') or os.path.basename(f) == 'project.xml')]
        self.schedules, self.meta_infos = [], []
        for f in self.files:
            if f.lower().endswith('.json') and '/bp-scheduler/' in '/' + f:
                self.schedules.append((f, self._json(f)))
            elif os.path.basename(f) == 'meta-info.json':
                self.meta_infos.append((f, self._json(f)))
        self.packages = self._packages()
        self.workers = self._workers()
        self.contracts = {}  # a bot task's typed contract: `<file>.in-contract.yaml` / `.out-contract.yaml` beside the task configurations
        for f in self.files:
            cm = re.search(r'/configs/[^/]+/([^/]+)\.(in|out)-contract\.ya?ml$', '/' + f)
            if cm:
                self.contracts.setdefault(cm.group(1), []).append((cm.group(2), f, self.read(f)))
        self.schemas = []  # the record schema an OpenAPI generator reads (the module pom's inputSpec), or the schema files of a module that generates models
        for f, pm in [('pom.xml', self.pom)] + self.module_poms:
            mdir = os.path.dirname(f)
            for spec in pm.get('input_specs') or []:
                rel = re.sub(r'\$\{(project\.basedir|basedir)\}/?', '', spec).replace('\\', '/').lstrip('/')
                rel = f"{mdir}/{rel}" if mdir and not rel.startswith(mdir) else rel
                if rel in self.files and not any(rel == s[0] for s in self.schemas):
                    self.schemas.append((rel, pm.get('model_packages') or [], self.read(rel)))
            if pm.get('model_packages') and not pm.get('input_specs'):
                for rel in self.files:
                    if rel.startswith(mdir + '/' if mdir else '') and re.search(r'/src/main/resources/.*\.ya?ml$', '/' + rel) \
                            and not any(rel == s[0] for s in self.schemas) and '/configs/' not in rel:
                        self.schemas.append((rel, pm['model_packages'], self.read(rel)))
        self.tables = self._tables()
        self.secrets = set()
        for m in self.methods:  # first pass: the vault aliases and the literals assigned to sensitive names
            m.facts = self.facts(m)
        self.vault_keys = {k for m in self.methods for k in m.facts['vault_keys']}
        self.secrets = self._secrets()
        for m in self.methods:  # second pass: every rendered expression masked with the secrets now known
            m.facts = self.facts(m)
        self._edges()

    @staticmethod
    def _find_root(start):
        p = start if os.path.isdir(start) else os.path.dirname(start)
        while True:
            if os.path.exists(os.path.join(p, 'pom.xml')):
                return p
            parent = os.path.dirname(p)
            if parent == p:
                return start
            p = parent

    def read(self, rel):
        with open(os.path.join(self.root, rel), encoding='utf-8', errors='replace') as fh:
            return fh.read().replace('\r\n', '\n')

    def _pom(self, rel='pom.xml'):
        """a pom's coordinates, properties, dependencies, repositories and plugins; `model_packages` names the packages an
        OpenAPI generator writes the schema's model classes into - classes of the project the export does not hold"""
        if not os.path.exists(os.path.join(self.root, rel)):
            return {}
        try:
            root = parse_xml(self.read(rel).encode('utf-8'))
        except ET.ParseError as e:
            return {'error': str(e)}
        ns = re.match(r'\{[^}]*\}', root.tag)
        ns = ns.group(0) if ns else ''

        def tx(el, path):
            f = el.find('/'.join(ns + p for p in path.split('/')))
            return (f.text or '').strip() if f is not None else ''
        props = {}
        pe = root.find(ns + 'properties')
        if pe is not None:
            for c in pe:
                props[c.tag.replace(ns, '')] = (c.text or '').strip()
        parent = {k: tx(root, 'parent/' + k) for k in ('groupId', 'artifactId', 'version') if tx(root, 'parent/' + k)}
        own = {'project.groupId': tx(root, 'groupId') or parent.get('groupId', ''), 'project.artifactId': tx(root, 'artifactId'),
               'project.version': tx(root, 'version') or parent.get('version', ''), 'project.parent.groupId': parent.get('groupId', '')}

        def resolved(v):  # a coordinate written as a property: the pom's own coordinates and properties
            return re.sub(r'\$\{([^}]+)\}', lambda m: own.get(m.group(1)) or props.get(m.group(1)) or m.group(0), v)
        deps = []
        for d in root.iter(ns + 'dependency'):
            deps.append({k: resolved(tx(d, k)) for k in ('groupId', 'artifactId', 'version', 'scope', 'type', 'classifier') if tx(d, k)})
        repos = [(tx(r, 'id'), tx(r, 'url')) for r in root.iter(ns + 'repository')]
        plugins, model_packages, input_specs = [], [], []
        for pl in root.iter(ns + 'plugin'):
            plugins.append({'groupId': tx(pl, 'groupId'), 'artifactId': tx(pl, 'artifactId'), 'version': tx(pl, 'version'),
                            'files': [(f.text or '').strip() for f in pl.iter(ns + 'file')]})
            if 'openapi-generator' in tx(pl, 'artifactId'):
                model_packages += [(f.text or '').strip() for f in pl.iter(ns + 'modelPackage') if (f.text or '').strip()]
                input_specs += [(f.text or '').strip() for f in pl.iter(ns + 'inputSpec') if (f.text or '').strip()]
        return {'groupId': tx(root, 'groupId') or parent.get('groupId', ''), 'artifactId': tx(root, 'artifactId'),
                'version': tx(root, 'version') or parent.get('version', ''), 'name': tx(root, 'name'), 'packaging': tx(root, 'packaging'),
                'properties': props, 'dependencies': deps, 'parent': parent, 'repositories': repos, 'plugins': plugins,
                'model_packages': model_packages, 'input_specs': input_specs}

    def _natures(self):
        if '.project' not in self.files:
            return {}
        try:
            root = parse_xml(self.read('.project').encode('utf-8'))
        except ET.ParseError as e:
            return {'error': str(e)}
        return {'name': (root.findtext('name') or '').strip(), 'natures': [(n.text or '').strip() for n in root.iter('nature')]}

    def _json(self, rel):
        try:
            return json.loads(self.read(rel))
        except ValueError as e:
            return {'PARSE ERROR': str(e)}

    def unparsed(self):
        """(file, error, what no rendering holds) of every file the script could not parse: a Java or Groovy source, a
        pom, the IDE's `.project`, a bot-task configuration, a business process, an asset-bundle or worker document"""
        out = [(f, err, 'its classes, methods and every call edge to them') for f, err in self.parse_errors]
        out += [(f, pm['error'], 'its coordinates, properties, dependencies, repositories and plugins')
                for f, pm in [('pom.xml', self.pom)] + self.module_poms if pm.get('error')]
        if self.natures.get('error'):
            out.append(('.project', self.natures['error'], 'its project name and natures'))
        out += [(bt.rel, bt.error, 'its elements, script lines and the bot classes it runs') for bt in self.bot_tasks if bt.error]
        out += [(bp.rel, bp.error, 'its steps, fields and graph') for bp in self.business_processes if bp.error]
        docs = self.meta_infos + self.schedules + [w['env'] for w in self.workers if w['env']]
        for pk in self.packages:
            out += [(f, err, 'its values') for f, err in pk['errors']]
            docs += [(pk['form_file'], pk['form']), (pk['payload_file'], pk['payload'])] + pk['rules']
        return out + [(f, d['PARSE ERROR'], 'its values') for f, d in docs if isinstance(d, dict) and 'PARSE ERROR' in d]

    def _is_bot_task(self, rel):
        if not rel.endswith('.xml') or rel == 'pom.xml' or '/test/' in rel:
            return False
        head = self.read(rel)[:4000]
        return 'web-harvest' in head or re.search(r'<config\b', head) is not None and '<script' in self.read(rel)

    def _constants(self):
        """String and number constants of every class, by simple and qualified name: `NAME`, `Class.NAME`, `Outer.Inner.NAME`"""
        out = {}
        for c in self.classes:
            for f in c.fields:
                if f.init and f.init[1] - f.init[0] == 1:
                    t = c.jfile.toks[f.init[0]]
                    if t.kind in ('str', 'tb', 'num', 'chr'):
                        val = unquote(t)
                        for k in (f.name, f"{c.name}.{f.name}", f"{c.qname}.{f.name}"):
                            out.setdefault(k, []).append((val, c, f))
        return out

    def const(self, name, cls=None):
        """value of a constant reference as seen from cls (own class first, then outer, then project-wide unique)"""
        hits = self.constants.get(name)
        if not hits:
            return None
        if cls is not None:
            chain, c = [], cls
            while c:
                chain.append(c)
                c = c.outer
            for c in chain:
                for v, hc, _ in hits:
                    if hc is c:
                        return v
        vals = {v for v, _, _ in hits}
        return next(iter(vals)) if len(vals) == 1 else None

    def _packages(self):
        """the Asset Bundle packages of the project, one per resources root holding package files or folders: the
        configuration form (`configuration.json`, Form.io) and its payload (`configuration_payload.json`, the default
        values by key), the data-store migrations (`datastore/migrations/**`: Liquibase XML parsed element by element,
        YAML and properties kept as documents), the storage seeds (`s3/<bucket>/…`, by path and size), the rules-builder
        rules (`noCodeRules/*.json`), the step-configuration templates (`template/**/*.ftl`, the Form.io form they embed)"""
        roots = sorted({package_root(f) for f in self.files if package_root(f) is not None})
        out = []
        for root in roots:
            pk = {'root': root, 'form': None, 'form_file': None, 'payload': None, 'payload_file': None, 'migrations': [], 'storage': [],
                  'rules': [], 'templates': [], 'errors': []}
            for f in self.files:
                if not f.startswith(root + '/') or f.count('/') < root.count('/') + 1:
                    continue
                sub = f[len(root) + 1:]
                top = sub.split('/')[0]
                if sub == 'configuration.json':
                    pk['form'], pk['form_file'] = self._json(f), f
                elif sub == 'configuration_payload.json':
                    pk['payload'], pk['payload_file'] = self._json(f), f
                elif top == 'datastore' and sub.startswith('datastore/migrations/'):
                    text = self.read(f)
                    if f.lower().endswith('.xml'):
                        try:
                            pk['migrations'].append((f, 'xml', parse_xml(text.encode('utf-8')), text))
                        except ET.ParseError as e:
                            pk['errors'].append((f, str(e)))
                    elif f.lower().endswith(('.yml', '.yaml')):
                        pk['migrations'].append((f, 'yaml', None, text))
                    elif f.lower().endswith('.properties'):
                        pk['migrations'].append((f, 'properties', None, text))
                    else:
                        pk['migrations'].append((f, 'other', None, ''))
                elif top == 's3':
                    pk['storage'].append((f, sub[3:], os.path.getsize(os.path.join(self.root, f))))
                elif top == 'noCodeRules' and f.lower().endswith('.json'):
                    pk['rules'].append((f, self._json(f)))
                elif top == 'template' and f.lower().endswith('.ftl'):
                    text = self.read(f)
                    pk['templates'].append((f, embedded_form(text), text))
            out.append(pk)
        return out

    def _workers(self):
        """the Java Native Worker descriptors, one per resources root holding `META-INF/worker/worker.yml` (the worker's
        command, Java line, resources and health check), `META-INF/worker/wf-env-configuration.json` (the environment
        variables the platform sets, each named after the platform property it carries) or `application.yml` (the Spring
        Boot settings of the worker)"""
        roots = sorted({re.sub(r'/(META-INF/worker/(worker\.yml|wf-env-configuration\.json)|application\.ya?ml)$', '', '/' + f).lstrip('/')
                        for f in self.files if re.search(r'/(META-INF/worker/(worker\.yml|wf-env-configuration\.json)|application\.ya?ml)$', '/' + f)})
        out = []
        for root in roots:
            w = {'root': root, 'descriptor': None, 'env': None, 'application': None}
            for name, key in (('META-INF/worker/worker.yml', 'descriptor'), ('META-INF/worker/wf-env-configuration.json', 'env'),
                              ('application.yml', 'application'), ('application.yaml', 'application')):
                rel = f"{root}/{name}" if root else name
                if rel in self.files:
                    w[key] = (rel, self._json(rel) if key == 'env' else self.read(rel))
            out.append(w)
        return out

    def _tables(self):
        """wfs-data CSV tables: the local copies of data store tables (datastore/) and the business-process input samples (input/)"""
        out = []
        for f in self.files:
            if f.startswith('wfs-data/') and f.lower().endswith('.csv'):
                with open(os.path.join(self.root, f), encoding='utf-8', errors='replace', newline='') as fh:
                    txt = fh.read()  # as written: a line break inside a quoted cell is the cell's own, CR included
                rows = list(csv.reader(io.StringIO(txt)))
                kind = 'datastore' if '/datastore/' in f else 'input' if '/input/' in f else 'wfs-data'
                name = os.path.splitext(os.path.basename(f))[0]
                header = rows[0] if rows else []
                out.append({'file': f, 'name': name, 'kind': kind, 'header': header, 'rows': rows[1:], 'id': stable_id(f)})
        return out

    def _secrets(self):
        """literal values never printed: literals assigned to sensitive-named variables/fields/keys (not vault aliases) and
        credential-shaped parts of any literal"""
        s = set()
        for c in self.classes:
            for f in c.fields:
                if SENSITIVE.search(f.name) and f.init:
                    for t in c.jfile.toks[f.init[0]:f.init[1]]:
                        if t.kind in ('str', 'tb') and unquote(t):
                            s.add(unquote(t))
        for m in self.methods:
            for name, val in m.facts['assigned_literals']:
                if SENSITIVE.search(name) and val:
                    s.add(val)
        for t in self.tables:
            h = [x.lower() for x in t['header']]
            if 'key' in h and 'value' in h:
                ki, vi = h.index('key'), h.index('value')
                for r in t['rows']:
                    if len(r) > max(ki, vi) and SENSITIVE.search(r[ki]) and r[ki] not in self.vault_keys and r[vi] \
                            and not ALIAS_KEY.search(r[ki]) and not ALIAS_VALUE.search(r[vi]):
                        s.add(r[vi])
            for ci, col in enumerate(t['header']):
                if SENSITIVE.search(col) and not re.search(r'alias|entry|name', col, re.I):
                    for r in t['rows']:
                        if ci < len(r) and r[ci]:
                            s.add(r[ci])
        configs = [(p, a, t) for bt in self.bot_tasks if getattr(bt, 'kind', '') == 'webharvest' for p, a, t in bt.elements]
        configs += [(p, a, t) for bp in self.business_processes for _, p, a, t in bp.config_elements()]
        for p, attrs, text in configs:  # a bot-task configuration's variable or attribute named like a password holds a literal secret
            named = SENSITIVE.search(attrs.get('name', '')) and p.split('/')[-1] in ('var-def', 'var', 'var-global', 'single-column')
            for k, v in list(attrs.items()) + ([('', text)] if named else []):
                if (named and k in ('', 'value') or SENSITIVE.search(k)) and v and not v.lstrip().startswith('${'):
                    s.add(v.strip())
        for pk in self.packages:  # the package: a password field's default, a payload value under a secret-named or password-typed key
            secret_keys = set()
            for c, _ in form_fields((pk['form'] or {}).get('components') if isinstance(pk['form'], dict) else None):
                if c.get('type') == 'password' or c.get('inputType') == 'password' or (c.get('input') and SENSITIVE.search(str(c.get('key') or ''))
                                                                                        and not ALIAS_KEY.search(str(c.get('key') or ''))):
                    secret_keys.add(str(c.get('key') or ''))
                    if isinstance(c.get('defaultValue'), str) and c['defaultValue']:
                        s.add(c['defaultValue'])
            for path, v in json_leaves(pk['payload']) if isinstance(pk['payload'], (dict, list)) else []:
                leaf = re.sub(r'\[\d+\]', '', path).split('.')[-1]
                if isinstance(v, str) and v and (path in secret_keys or SENSITIVE.search(leaf) and not ALIAS_KEY.search(leaf) and not ALIAS_VALUE.search(v)):
                    s.add(v)
            for f, kind, root, text in pk['migrations']:  # a seed row of a key/value table whose key names a secret
                if kind != 'xml':
                    continue
                for ins in root.iter():
                    if ins.tag.split('}')[-1] != 'insert':
                        continue
                    cols = {c.get('name'): c.get('value') for c in ins if c.tag.split('}')[-1] == 'column'}
                    key = cols.get('name') or cols.get('key') or ''
                    if SENSITIVE.search(key) and not ALIAS_KEY.search(key) and cols.get('value') and not ALIAS_VALUE.search(cols['value']):
                        s.add(cols['value'])
                    for n, v in cols.items():
                        if n and SENSITIVE.search(n) and not re.search(r'alias|entry|name', n, re.I) and v:
                            s.add(v)
        for w in self.workers:  # a worker's YAML settings: a value under a secret-named key, unless it is a placeholder the platform fills
            for key in ('descriptor', 'application'):
                for ln in (w[key][1] if w[key] else '').split('\n'):
                    ym = re.match(r'^\s*(?:-\s*)?([A-Za-z_][\w.-]*)\s*:\s*(\S.*?)\s*$', ln)
                    if ym and SENSITIVE.search(ym.group(1)) and not ALIAS_KEY.search(ym.group(1)) and not ym.group(2).startswith('${') \
                            and not MODE_WORD.match(ym.group(2)):
                        s.add(ym.group(2).strip('\'"'))
        keys = {c['key'] for m in self.methods for c in m.facts['config'] if c['key']}
        for t in self.tables:
            h = [x.lower() for x in t['header']]
            if 'key' in h:
                keys |= {r[h.index('key')] for r in t['rows'] if len(r) > h.index('key')}
        return {x for x in s if len(x) >= 3 and x not in keys and not MODE_WORD.match(x)
                and not (SENSITIVE.search(x) and re.fullmatch(r'[A-Za-z][A-Za-z0-9]*([._\-][A-Za-z0-9]+)+', x))}  # `password_expiration` names a field  # a key's name is not its value; a flag is not a secret

    def mask(self, text):
        """`text` with its credential shapes and secret literals masked; a list, tuple or mapping member by member, so
        that a rendering quotes the masked values - a value `quoted` writes `visible` goes through `mask`, never `safe`:
        written `visible` twice, its own \\uXXXX would read as the text `\\uXXXX`"""
        if isinstance(text, dict):
            return {self.mask(k): self.mask(v) for k, v in text.items()}
        if isinstance(text, (list, tuple)):
            return type(text)(self.mask(v) for v in text)
        if not isinstance(text, str):
            return text
        text = mask_text(text)
        for sec in sorted(self.secrets, key=len, reverse=True):
            text = text.replace(sec, '***')
        return text

    def safe(self, text):
        """`text` `mask`ed, then `visible`: text a rendering prints as it is (a source line, code, a name)"""
        if isinstance(text, dict):
            return {self.safe(k): self.safe(v) for k, v in text.items()}
        if isinstance(text, (list, tuple)):
            return type(text)(self.safe(v) for v in text)
        if not isinstance(text, str):
            return text
        return visible(self.mask(text))

    # ---------------------------------------------------------------- facts per method

    def expr(self, m, a, b):
        """source text of tokens a..b of m's file, `one_line` and masked"""
        return self.safe(one_line(m.cls.jfile.text(a, b)))

    def facts(self, m):
        """what a method does, read from its body tokens: calls (with receiver and arguments), constructions, literals,
        config reads, vault reads, SQL, log lines, throws, catches, control flow, method references, fixed waits"""
        jf, T = m.cls.jfile, m.cls.jfile.toks
        f = {'calls': [], 'news': [], 'literals': [], 'config': [], 'vault': [], 'vault_keys': [], 'sql': [], 'logs': [], 'throws': [],
             'catches': [], 'control': collections.Counter(), 'control_lines': [], 'method_refs': [], 'locals': {}, 'assigned_literals': [],
             'waits': [], 'returns': [], 'format_constants': []}
        if not m.body:
            return f
        a, b = m.body
        f['config'] += self.spring_values(m.cls, m.line, T[a].line)  # a constructor parameter's @Value is a setting the worker injects
        for p in m.params:
            f['locals'][p[1]] = p[0]
        for i in range(a + 1, b):
            t = T[i]
            if t.kind in ('str', 'tb', 'chr', 'num'):
                f['literals'].append((t.line, t.kind, unquote(t) if t.kind != 'num' else signed_number(T, i)))
                if t.kind in ('str', 'tb') and SQL_START.match(unquote(t)):
                    f['sql'].append((t.line, unquote(t), None))
            elif t.kind == 'id' and t.text in ('true', 'false'):
                f['literals'].append((t.line, 'bool', t.text))
            if t.kind == 'id' and t.text in CONTROL:
                f['control'][t.text] += 1
                f['control_lines'].append((t.line, t.text))
            # local declarations: Type name = / Type name; / for (Type name :  / try (Type name =
            if t.kind == 'id' and i + 1 < b and T[i + 1].kind == 'id' and T[i + 1].text not in JAVA_KEYWORDS - CONTEXTUAL and t.text not in JAVA_KEYWORDS \
                    and T[i + 2].text in ('=', ';', ':', ',', ')'):
                f['locals'][T[i + 1].text] = t.text
            if t.text == '>' and i + 1 < b and T[i + 1].kind == 'id' and T[i + 2].text in ('=', ';', ':'):  # generic local: List<X> name =
                k = i
                depth = 0
                while k > a:
                    depth += T[k].text == '>'
                    depth -= T[k].text == '<'
                    if depth == 0:
                        break
                    k -= 1
                if T[k - 1].kind == 'id':
                    q = k - 1
                    while q - 2 > a and T[q - 1].text == '.' and T[q - 2].kind == 'id':
                        q -= 2
                    f['locals'][T[i + 1].text] = jf.text(q, k)
            if t.kind == 'id' and T[i + 1].text == '=' and i + 2 < b and T[i + 2].kind in ('str', 'tb') and T[i + 3].text in (';', ','):
                f['assigned_literals'].append((t.text, unquote(T[i + 2])))
            if t.text == ',' and i + 2 < b and T[i + 1].kind in ('str', 'tb') and T[i + 2].text == ')':
                # a literal handed as the value of a key/value call: put(Config.proxyPwd, "…"), setProperty("mail.password", "…")
                key = None
                if T[i - 1].kind in ('str', 'tb'):
                    key = unquote(T[i - 1]) if T[i - 2].text == '(' else None
                elif T[i - 1].kind == 'id':
                    q = i - 1
                    while q - 2 > a and T[q - 1].text == '.' and T[q - 2].kind == 'id':
                        q -= 2
                    key = T[i - 1].text if T[q - 1].text == '(' else None
                if key:
                    f['assigned_literals'].append((key, unquote(T[i + 1])))
            if t.text == '::' and T[i + 1].kind == 'id':
                f['method_refs'].append((t.line, T[i - 1].text, T[i + 1].text))
            if t.text == 'catch' and T[i + 1].text == '(':
                k = match(T, i + 1, '(', ')')
                f['catches'].append((t.line, one_line(jf.text(i + 2, k))))
            if t.text == 'return':
                k = i + 1
                while k < b and T[k].text != ';':
                    k += 1
                f['returns'].append((t.line, self.expr(m, i + 1, k)))
            if t.text == 'throw':
                k = i + 1
                while k < b and T[k].text != ';':
                    k += 1
                f['throws'].append((t.line, self.expr(m, i + 1, k)))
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
                    f['news'].append({'line': t.line, 'type': typ, 'args': [self.expr(m, x, y) for x, y in split_args(T, j, e)]})
            if t.text in ('this', 'super') and T[i + 1].text == '(' and T[i - 1].text != '.':  # constructor chaining
                e = match(T, i + 1, '(', ')')
                f['news'].append({'line': t.line, 'type': m.cls.name if t.text == 'this' else (m.cls.extends[0] if m.cls.extends else ''),
                                  'args': [self.expr(m, x, y) for x, y in split_args(T, i + 1, e)], 'chain': t.text})
            if t.kind == 'id' and T[i + 1].text == '(' and t.text not in JAVA_KEYWORDS and (i == 0 or T[i - 1].text != 'new'):
                e = match(T, i + 1, '(', ')')
                recv = self._receiver(T, i, a)
                args = split_args(T, i + 1, e)
                call = {'line': t.line, 'recv': jf.text(recv, i - 1) if recv is not None else '', 'name': t.text,
                        'args': [self.expr(m, x, y) for x, y in args], 'arg_toks': args, 'i': i}
                f['calls'].append(call)
                self._call_facts(m, f, call, T)
        return f

    @staticmethod
    def _receiver(T, i, a):
        """start token index of the receiver expression of the call at i (`x.y().z(` -> index of x), or None when unqualified"""
        if i - 1 <= a or T[i - 1].text != '.':
            return None
        k = i - 2
        while k > a:
            tx = T[k].text
            if tx == ')':
                depth = 0
                while k > a:
                    depth += T[k].text == ')'
                    depth -= T[k].text == '('
                    if depth == 0:
                        break
                    k -= 1
                k -= 1
                continue
            if T[k].kind in ('id', 'str') or tx in ('this', 'super'):
                if k - 1 > a and T[k - 1].text == '.':
                    k -= 2
                    continue
                return k
            return k + 1
        return k

    def _arg_value(self, m, call, n):
        """literal value of argument n: a string literal, a constant, or a config read nested in it; else None"""
        if n >= len(call['arg_toks']):
            return None
        x, y = call['arg_toks'][n]
        T = m.cls.jfile.toks
        if y - x == 1 and T[x].kind in ('str', 'tb', 'num', 'chr'):
            return unquote(T[x])
        ref = m.cls.jfile.text(x, y)
        if re.fullmatch(r'[\w$.]+', ref):
            return self.const(ref, m.cls)
        return None

    def _call_facts(self, m, f, call, T):
        name, recv = call['name'], call['recv']
        if name == 'getConfigItem':
            key = self._arg_value(m, call, 0)
            f['config'].append({'line': call['line'], 'key': key, 'keyExpr': call['args'][0] if call['args'] else '',
                                'default': call['args'][1] if len(call['args']) > 1 else None,
                                'format': call['args'][2] if len(call['args']) > 2 else None, 'recv': recv})
        if name in ('getProperty', 'getRequiredProperty', 'getArrayProperty') and re.search(r'config', recv or '', re.I) \
                and not re.match(r'\s*System\b', recv or '') and not is_test_path(m.cls.file):  # an ODF 2 or JNW configuration key; a JVM property or a test's stub is none
            key = self._arg_value(m, call, 0)
            f['config'].append({'line': call['line'], 'key': key, 'keyExpr': call['args'][0] if call['args'] else '', 'default': None,
                                'format': {'getRequiredProperty': 'required', 'getArrayProperty': 'array'}.get(name), 'recv': recv})
        if name == 'getSecureEntry' or (name in ('getSecret', 'getEntry', 'getOptionalEntry', 'exists') and re.search(r'secret|vault', recv or '', re.I)):
            arg = call['args'][0] if call['args'] else ''
            km = re.search(r'getConfigItem\(\s*([^,)]+)', arg)
            key = None
            if km:
                ref = km.group(1).strip()
                key = unquote(Tok('str', ref, 0, 0, 0)) if ref.startswith('"') else self.const(ref, m.cls)
                if key:
                    f['vault_keys'].append(key)
            alias = self._arg_value(m, call, 0) if name != 'getSecureEntry' else None  # a JNW or ODF 2 read names the alias itself
            f['vault'].append({'line': call['line'], 'arg': arg, 'configKey': key, 'alias': alias})
        if name in ('saveEntry', 'updateEntry', 'deleteEntry', 'resetEntry') and re.search(r'secret|vault', recv or '', re.I):
            f['vault'].append({'line': call['line'], 'arg': call['args'][0] if call['args'] else '', 'configKey': None, 'alias': self._arg_value(m, call, 0), 'write': name})
        if name in LOG_LEVELS and re.search(r'(getWfLogger\(\)|\blog(ger)?\b|\bLOG(GER)?\b|getLogger\(\))\s*$', recv or '', re.I):
            f['logs'].append({'line': call['line'], 'level': name, 'message': call['args'][0] if call['args'] else '', 'args': call['args'][1:]})
        if name == 'format' and recv == 'String' and call['args']:
            ref = call['args'][0]
            val = self._arg_value(m, call, 0)
            if val is not None and not ref.startswith('"'):
                f['format_constants'].append((call['line'], ref, val))
                if SQL_START.match(val):
                    f['sql'].append((call['line'], val, ref))
        if name in ('sleep', 'pause', 'wait') and recv in ('Thread', 'TimeUnit.SECONDS', 'TimeUnit.MILLISECONDS', 'RPA', '') and call['args']:
            f['waits'].append((call['line'], recv, call['args'][0]))

    def spring_values(self, cls, first, last):
        """`@Value("${key:default}")` settings of a class's lines first..last (a parameter's or a field's annotation):
        a worker setting read from its application.yml or a JVM property - a configuration read"""
        text = '\n'.join(cls.jfile.lines[first - 1:last])
        out = []
        for vm in re.finditer(r'@Value\(\s*"\$\{([^}:]+)(?::([^}]*))?\}"\s*\)', text):
            line = first + text[:vm.start()].count('\n')
            out.append({'line': line, 'key': vm.group(1).strip(), 'keyExpr': vm.group(1).strip(), 'default': vm.group(2), 'format': 'spring @Value', 'recv': ''})
        return out

    # ---------------------------------------------------------------- call graph

    def classes_named(self, name):
        return self.by_name.get(name.split('.')[-1], [])

    def hierarchy(self, cls):
        """cls and its project superclasses, nearest first"""
        out, c, seen = [], cls, set()
        while c and c.key not in seen:
            seen.add(c.key)
            out.append(c)
            sup = c.extends[0] if c.extends else None
            nxt = self.classes_named(sup) if sup else []
            c = nxt[0] if nxt else None
        return out

    def implementors(self, name):
        """project classes that implement or extend the named type, transitively"""
        out, frontier = [], {name.split('.')[-1]}
        while frontier:
            nxt = set()
            for c in self.classes:
                if c in out:
                    continue
                if any(t.split('.')[-1].split('<')[0] in frontier for t in c.extends + c.implements):
                    out.append(c)
                    nxt.add(c.name)
            frontier = nxt
        return out

    def field_type(self, cls, name):
        for c in self.hierarchy(cls):
            for fl in c.fields:
                if fl.name == name:
                    return fl.type.split('<')[0].strip()
        return None

    def field_init_type(self, cls, name):
        for c in self.hierarchy(cls):
            for fl in c.fields:
                if fl.name == name and fl.init:
                    T = c.jfile.toks
                    if T[fl.init[0]].text == 'new':
                        return T[fl.init[0] + 1].text
        return None

    def recv_type(self, m, recv):
        """the static type of a receiver expression, as far as the source declares it"""
        if not recv:
            return None
        r = recv.strip()
        if r in ('this',):
            return m.cls.name
        if r == 'super':
            return m.cls.extends[0] if m.cls.extends else None
        r = re.sub(r'^this\.', '', r)
        segs = self._segments(r)
        if len(segs) > 1 or (segs and segs[0].endswith(')')):  # a chain: type each link from the declared return or field types
            typ = None
            for n, seg in enumerate(segs):
                call = seg.endswith(')')
                name = seg.split('(', 1)[0].strip()
                if n == 0:
                    if call:
                        own = [x for c in self.hierarchy(m.cls) for x in c.methods if x.name == name]
                        typ = own[0].ret.split('<')[0].strip() if own else CHAIN_TYPES.get(name)
                    else:
                        typ = self.recv_type(m, name)
                    continue
                if not typ:
                    return None
                nxt = None
                for c in self.classes_named(typ):
                    for h in self.hierarchy(c):
                        hit = [x for x in h.methods if x.name == name] if call else [fl for fl in h.fields if fl.name == name]
                        if hit:
                            nxt = (hit[0].ret if call else hit[0].type).split('<')[0].strip()
                            break
                    if nxt:
                        break
                if not nxt and call:
                    nxt = CHAIN_TYPES.get(name)
                if not nxt and not call and self.classes_named(name):
                    nxt = name  # a nested type
                if not nxt and not call and any(name == ec[0] for c in self.classes_named(typ) for ec in c.enum_constants):
                    nxt = typ  # an enum constant is of its enum's type
                typ = nxt
            return typ
        if re.fullmatch(r'[A-Za-z_$][\w$]*', r):
            if r in m.facts['locals']:
                return m.facts['locals'][r]
            ft = self.field_type(m.cls, r)
            if ft:
                return ft
            if r[0].isupper() and not (re.fullmatch(r'[A-Z][A-Z0-9_]+', r) and not self.classes_named(r)):
                return r  # a static call on a type (a CONSTANT_NAME is a value, not a type)
        return None

    @staticmethod
    def _segments(r):
        """the links of a receiver chain split at top-level dots: `a.b(x.y).c` -> ['a', 'b(x.y)', 'c']"""
        segs, depth, cur = [], 0, ''
        for ch in r:
            depth += ch in '([{'
            depth -= ch in ')]}'
            if ch == '.' and depth == 0:
                segs.append(cur)
                cur = ''
            else:
                cur += ch
        segs.append(cur)
        return [x.strip() for x in segs if x.strip()]

    def resolve(self, m, call):
        """project methods a call can reach: [(Method, how)]"""
        name, recv = call['name'], call['recv'].strip()
        nargs = len(call['args'])
        cands = []
        if not recv or recv in ('this', 'super'):
            for c in (self.hierarchy(m.cls) if recv != 'super' else self.hierarchy(m.cls)[1:]):
                cands = [x for x in c.methods if x.name == name]
                if cands:
                    break
            # an interface default method the class inherits
            if not cands:
                for t in m.cls.implements:
                    for ic in self.classes_named(t):
                        cands += [x for x in ic.methods if x.name == name]
            if not cands and m.cls.outer:
                cands = [x for x in m.cls.outer.methods if x.name == name]
            out = [(x, 'call') for x in self._arity(cands, nargs)]
            if recv != 'super':  # a call on `this` reaches the override of every subclass (template methods of an abstract base)
                for sub in self.implementors(m.cls.name):
                    out += [(x, 'dispatch') for x in self._arity([y for y in sub.methods if y.name == name and y.body], nargs)]
            return out
        typ = self.recv_type(m, recv)
        if typ:
            out = []
            fi = None
            r = re.sub(r'^this\.', '', recv)
            if re.fullmatch(r'[\w$]+', r):
                fi = self.field_init_type(m.cls, r)
            for c in self.classes_named(fi or typ):
                for h in self.hierarchy(c):
                    hit = [x for x in h.methods if x.name == name]
                    if hit:
                        out += [(x, 'call') for x in self._arity(hit, nargs)]
                        break
                else:
                    for t in c.implements:
                        for ic in self.classes_named(t):
                            out += [(x, 'call') for x in self._arity([y for y in ic.methods if y.name == name], nargs)]
            if not fi and any(c.kind == 'interface' or 'abstract' in c.mods for c in self.classes_named(typ)):
                for impl in self.implementors(typ):
                    out += [(x, 'dispatch') for x in self._arity([y for y in impl.methods if y.name == name and y.body], nargs)]
            return out
        return []

    @staticmethod
    def _arity(cands, n):
        exact = [c for c in cands if len(c.params) == n]
        return exact or cands

    def _edges(self):
        """call edges between project methods, plus the framework's own dispatch: annotation-driven reflection, method
        references, the robot life cycle"""
        for m in self.methods:
            m.edges = []
            for c in m.facts['calls']:
                for tgt, how in self.resolve(m, c):
                    if tgt is not m or how == 'call':
                        m.edges.append((tgt, how, c['line']))
            for n in m.facts['news']:
                for cls in self.classes_named(n['type']):
                    ctors = [x for x in cls.methods if x.kind == 'constructor']
                    for ct in self._arity(ctors, len(n['args'])):
                        m.edges.append((ct, 'new', n['line']))
            for line, recv, name in m.facts['method_refs']:
                own = self.hierarchy(m.cls) if recv in ('this', m.cls.name) else self.classes_named(recv)
                for c in own:
                    for x in c.methods:
                        if x.name == name:
                            m.edges.append((x, 'method-ref', line))
        # reflection over a project annotation: getMethodsListWithAnnotation(..., Ann.class) / getMethodsWithAnnotation / isAnnotationPresent
        for m in self.methods:
            for c in m.facts['calls']:
                if c['name'] in ('getMethodsListWithAnnotation', 'getMethodsWithAnnotation', 'getAnnotatedMethods') and len(c['args']) >= 2:
                    ann = c['args'][1].replace('.class', '').strip().split('.')[-1]
                    tgt_cls = self.implementors(m.cls.name) + [m.cls] if 'this.getClass()' in c['args'][0] or 'getClass()' in c['args'][0] else []
                    hits = []
                    for x in self.methods:
                        a = [v for n, v in x.annotations if n.split('.')[-1] == ann]
                        if a and (not tgt_cls or any(x.cls in self.hierarchy(tc) or tc in self.hierarchy(x.cls) for tc in tgt_cls) or True):
                            om = re.search(r'order\s*=\s*(-?\d+)', a[0])
                            hits.append((int(om.group(1)) if om else 0, x))
                    for order, x in sorted(hits, key=lambda h: h[0]):
                        m.edges.append((x, f'reflection @{ann} order={order}', c['line']))
        self.roots = []
        for bt in self.bot_tasks:
            for cn in bt.classes:
                for c in self.classes_named(cn):
                    self.roots.append((bt, c))

    def lifecycle(self, cls, calls=()):
        """the methods the robot framework runs on a bot instance, in order: @AfterInit (and the other life-cycle
        annotations), @PrePerform, the method the bot task calls when the project defines it, else the template method a
        framework base class runs from it (performFlowProcess, performWithExceptionHandler), then @AfterPerform and
        @OnError handlers"""
        out, seen = [], set()

        def add(x, how):
            if x.key not in seen:
                seen.add(x.key)
                out.append((x, how))
        chain = list(reversed(self.hierarchy(cls)))
        if any(n.split('.')[-1] == 'BotTask' for n, _ in cls.annotations):  # ODF 2: injected constructor, then the task phases
            for x in cls.methods:
                if x.kind == 'constructor':
                    add(x, 'constructed by the framework (injection)')
            for name in ODF2_LIFECYCLE:
                for c in self.hierarchy(cls):
                    hit = [x for x in c.methods if x.name == name and x.body]
                    if hit:
                        add(hit[0], f'ODF 2 task phase {name}')
                        break
            return out
        jnw = any(n.split('.')[-1] == 'TaskProcessor' for n, _ in cls.annotations) or \
            any(n.split('.')[-1] == 'AutoTaskProcessor' for x in cls.methods for n, _ in x.annotations)
        if jnw:  # a Java Native Worker service: constructed by the worker's Spring context, then the processor entry
            for x in cls.methods:
                if x.kind == 'constructor':
                    add(x, 'constructed by the worker (injection)')
            for c in self.hierarchy(cls):
                for x in c.methods:
                    if x.name in calls and x.body:
                        add(x, 'JNW task processor entry')
            return out
        for ann in LIFECYCLE_BEFORE:
            for c in chain:
                for x in c.methods:
                    if any(n.split('.')[-1] == ann for n, _ in x.annotations):
                        add(x, 'life-cycle @' + ann)
        called = [x for c in self.hierarchy(cls) for x in c.methods if x.name in calls and x.body]
        for x in called:
            if x.name.startswith('perform'):
                add(x, 'called by the bot task')
        if not any(x.name.startswith('perform') for x in called):
            top = self.hierarchy(cls)[-1]
            base = top.extends[0].split('<')[0] if top.extends else None
            for c in self.hierarchy(cls):
                hit = [x for x in c.methods if x.name in TEMPLATE_METHODS and x.body]
                if hit:  # the bot task calls a method the project does not define: a base class outside the export runs it
                    add(hit[0], f'flow method (template of {base}, outside the export - inferred)' if base else 'flow method (framework template)')
                    break
        for x in called:  # after the flow: the getters the bot task reads for its export
            add(x, 'read by the bot task after the flow')
        for ann in LIFECYCLE_AFTER:
            for c in chain:
                for x in c.methods:
                    if any(n.split('.')[-1] == ann for n, _ in x.annotations):
                        add(x, 'life-cycle @' + ann)
        return out

    def reachable(self):
        seen, order = {}, []

        def walk(x, depth):
            if x.key in seen:
                return
            seen[x.key] = depth
            order.append(x)
            for tgt, how, _ in x.edges:
                walk(tgt, depth + 1)
        for bt, cls in self.roots:
            for x, _ in self.lifecycle(cls, bt.robot_calls):
                walk(x, 0)
            for c in self.hierarchy(cls):
                for x in c.methods:
                    if x.name in bt.robot_calls:
                        walk(x, 0)
        return seen, order


def odf2_file_name(cls_name, bot_task_file, file_name):
    """the configuration file ODF 2's annotation processor writes for a @BotTask class: @BotTask(fileName) verbatim,
    else @FileName with `.xml` ensured, else the class name without `Task`, a hyphen before each inner capital, lower
    case, `.xml`"""
    if bot_task_file:
        return bot_task_file
    if file_name:
        return file_name if file_name.endswith('.xml') else file_name + '.xml'
    return re.sub(r'\B([A-Z])', r'-\1', re.sub(r'Task\b', '', cls_name)).lower() + '.xml'


class Odf2Task:
    """an ODF 2 bot task: a class annotated @BotTask whose web-harvest configuration the build generates (into
    target/classes/configs/main/<file name>); its phases are the ODF 2 task methods, its inputs the variables it
    reads from the task input, its export the columns it sets on the result, its modules the @Requires of the class
    and its project ancestors (the generated script installs them)"""

    def __init__(self, project, cls):
        self.project, self.cls = project, cls
        self.rel = cls.file
        self.id = stable_id(f"{cls.file}::{cls.qname}@BotTask")
        ann = {n.split('.')[-1]: a for n, a in cls.annotations}
        self.attributes = dict(re.findall(r'(\w+)\s*=\s*("(?:[^"\\]|\\.)*"|[\w.]+)', ann.get('BotTask') or ''))
        fn = re.search(r'"((?:[^"\\]|\\.)*)"', ann.get('FileName') or '')
        self.file = odf2_file_name(cls.name, self.attributes.get('fileName', '').strip('"'), fn.group(1) if fn else '')
        self.name = self.file[:-4] if self.file.endswith('.xml') else self.file  # a process step binds `…:main:<name>`
        self.kind = 'odf2'
        self.text = project.read(cls.file)
        self.error = None
        self.elements, self.scripts, self.setup_tables = [], [], []
        self.classes, self.robot_calls = [cls.name], list(ODF2_LIFECYCLE)
        self.variables, self.fanouts, self.releases, self.task_starts, self.robot_sessions, self.conditions = [], [], [], [], [], []
        self.types = cls.extends + cls.implements
        self.requires, seen, todo = [], set(), [cls]
        while todo:  # @Requires of the class, its superclasses and its interfaces, as far as the project holds them
            c = todo.pop(0)
            if c.key in seen:
                continue
            seen.add(c.key)
            for n, a in c.annotations:
                if n.split('.')[-1] == 'Requires':
                    self.requires += [mm for mm in re.findall(r'([\w.]+)\.class', a or '') if mm not in self.requires]
            for t in c.extends + c.implements:
                todo += project.classes_named(t.split('<')[0])
        body = '\n'.join(project.read(cls.file).split('\n')[cls.line - 1:cls.end_line])
        self.inputs = re.findall(r'get(?:Required)?Variable\(\s*"([^"]+)"', body)
        self.exports = [{'name': n} for n in re.findall(r'(?:withColumn|withJsonColumn|setColumn)\(\s*"([^"]+)"', body)]
        self.drops = re.findall(r'withoutColumn\(\s*"([^"]+)"', body)
        builder = re.search(r'builder\(\s*RpaDriver\.(\w+)\s*\)((?:\s*\.\s*\w+\([^)]*\))*)', body)
        if builder:
            self.robot_sessions.append({'driver': builder.group(1), 'options': re.sub(r'\s+', '', builder.group(2))})
        for k, v in self.attributes.items():
            self.elements.append((f'@BotTask', {k: v.strip('"')}, ''))
        if fn:
            self.elements.append(('@FileName', {'value': fn.group(1)}, ''))
        for mod in self.requires:
            self.elements.append(('@Requires', {'module': mod}, ''))
        for a in ('Configuration', 'SendToExternalConnector'):
            if a in ann:
                self.elements.append((f'@{a}', {'args': ann[a]} if ann[a] else {}, ''))


def kebab(name):
    """the worker toolkit's file and id naming: a hyphen before every capital but the first, lower case"""
    return re.sub(r'\B[A-Z]', lambda m: '-' + m.group(), name).replace(' ', '-').lower()


JNW_TASK_XML = ('FileName', 'WorkerProfile', 'SendResultToCaller', 'Configuration', 'SplitData', 'LegacyDataFormat')  # annotations the toolkit writes into the task XML


class JnwTask:
    """a Java Native Worker task processor: a class annotated @TaskProcessor(id) whose `process` the worker runs for a
    step, or a method annotated @AutoTaskProcessor from which the worker toolkit generates such a class. The toolkit
    writes the step's configuration (`<config type="java"><worker>group:artifact:version</worker><processor>id</processor>`
    plus a tag per task-XML annotation) into configs/main/<file name>; a business-process step binds the processor by
    that id"""

    def __init__(self, project, cls, method=None):
        self.project, self.cls, self.method = project, cls, method
        self.rel = cls.file
        self.kind = 'jnw'
        anns = method.annotations if method else cls.annotations
        ann = {n.split('.')[-1]: a for n, a in anns}
        key = 'AutoTaskProcessor' if method else 'TaskProcessor'
        self.attributes = {k: v for k, v in re.findall(r'(\w+)\s*=\s*("(?:[^"\\]|\\.)*"|[\w.]+)', ann.get(key) or '')}

        def attr(k):
            v = self.attributes.get(k, '')
            return v[1:-1] if v.startswith('"') else (project.const(v, cls) or project.const(v.split('.')[-1], cls) or '') if v else ''
        fn = re.search(r'"((?:[^"\\]|\\.)*)"', ann.get('FileName') or '')
        if method:  # the toolkit's naming of a generated processor: class name, id and task XML file
            gen = attr('className') or cls.name + method.name[:1].upper() + method.name[1:]
            self.name = attr('id') or kebab(gen)
            self.file = re.sub(r'\.xml$', '', attr('fileName'), flags=re.I) or kebab(gen)
            self.entry, self.robot_calls = f"{cls.qname}.{method.name}", [method.name]
            self.inputs = [p[1] for p in method.params if p[0].split('.')[-1] not in ('JnwJsonInputData', 'JsonInputData', 'TaskInputData')]
            out = ann.get('TaskProcessorOutput') or ''
            col = re.search(r'columnName\s*=\s*("(?:[^"\\]|\\.)*"|[\w.]+)', out)
            colv = (col.group(1)[1:-1] if col.group(1).startswith('"') else project.const(col.group(1), cls) or col.group(1)) if col else 'output'
            self.output = (f"column {quoted(colv)}" if re.search(r'deconstruct\s*=\s*false', out)
                           else f"every field of {method.ret.split('<')[0].strip() or '-'} as a column")
            self.id = stable_id(f"{cls.file}::{cls.qname}.{method.name}@AutoTaskProcessor")
        else:
            self.name = attr('id')
            self.file = re.sub(r'\.xml$', '', fn.group(1), flags=re.I) if fn else kebab(cls.name)
            self.entry, self.robot_calls = f"{cls.qname}.process", ['process']
            body = '\n'.join(project.read(cls.file).split('\n')[cls.line - 1:cls.end_line])
            self.inputs = []
            for ref in re.findall(r'\.get\w*Value\(\s*("(?:[^"\\]|\\.)*"|[\w$.]+)\s*[,)]', body):  # JnwJsonInputData reads
                v = ref[1:-1] if ref.startswith('"') else project.const(ref, cls) or project.const(ref.split('.')[-1], cls) or f"<{ref}>"
                if v not in self.inputs:
                    self.inputs.append(v)
            outs = []
            for ref in re.findall(r'\.(?:putValue|put|addColumn)\(\s*("(?:[^"\\]|\\.)*"|[\w$.]+)\s*,', body):  # the output row's columns
                v = ref[1:-1] if ref.startswith('"') else project.const(ref, cls) or project.const(ref.split('.')[-1], cls) or f"<{ref}>"
                if v not in outs:
                    outs.append(v)
            self.output = f"columns {quoted(outs)}" if outs else 'the rows process() returns'
            self.id = stable_id(f"{cls.file}::{cls.qname}@TaskProcessor")
        self.file += '.xml'
        self.text = project.read(cls.file)
        self.error = None
        self.classes, self.types = [cls.name], cls.extends + cls.implements
        self.scripts, self.setup_tables, self.exports = [], [], []
        self.variables, self.fanouts, self.releases, self.task_starts, self.robot_sessions, self.conditions = [], [], [], [], [], []
        self.elements = [(f'@{key}', {k: v[1:-1] if v.startswith('"') else v}, '') for k, v in self.attributes.items()]  # as written: a constant stays its name
        for a in JNW_TASK_XML:  # on the method, else on its class
            src = ann if a in ann else {n.split('.')[-1]: v for n, v in cls.annotations} if method else {}
            if a in src:
                self.elements.append((f'@{a}', {'args': src[a]} if src[a] else {}, ''))


GRAPH_LAYOUT = ('mxGraphModel', 'root', 'mxCell', 'mxGeometry', 'mxPoint', 'mxRectangle', 'Array')  # the designer's layout, no behaviour
BP_WRAPPER = ('objectListWrapper', 'objects', 'objectContainer')
BP_DOCUMENTS = ('content', 'compositeStructureXml', 'schema', 'inContract', 'outContract', 'externalIn', 'externalOut', 'internalIn',
                'internalOut', 'paramValues')  # a field holding a document of its own: rendered line by line, never cut


def bp_key(tags):
    """the schema key of a project.xml element path: the level it belongs to - PROJECT, RUN, PROCESS (the composite
    campaign), MAP (a step's campaign map: index, position, outgoing rule), STEP (the step's campaign, nested composites
    included) - and the path below that level, `/`-joined, without sibling indexes"""
    tags = list(tags)
    while tags and tags[0] in BP_WRAPPER:
        tags.pop(0)
    level, start = 'PROJECT', 1 if tags[:1] == ['project'] else 0
    i = start
    while i < len(tags):
        t = tags[i]
        if level == 'PROJECT' and t == 'runs' and tags[i + 1:i + 2] == ['run']:
            level, start, i = 'RUN', i + 2, i + 2
            continue
        if level == 'RUN' and t == 'campaign':
            level, start = 'PROCESS', i + 1
        elif level in ('PROCESS', 'STEP') and t == 'campaignMaps' and tags[i + 1:i + 2] == ['campaignMap']:
            level, start, i = 'MAP', i + 2, i + 2
            continue
        elif level == 'MAP' and t == 'campaign':
            level, start = 'STEP', i + 1
        i += 1
    return f"BP.{level}.{'/'.join(tags[start:])}".rstrip('.')


def bp_leaves(el, tags=(), idx=''):
    """(tags, indexed path, text) of every leaf element below `el` with text, and of every document field"""
    out = []
    kids = list(el)
    if not kids or el.tag in BP_DOCUMENTS:
        t = (el.text or '').strip()
        if t:
            out.append((tags, idx, t))
        return out
    counts = collections.Counter(c.tag for c in kids)
    seen = collections.Counter()
    for c in kids:
        seen[c.tag] += 1
        step = c.tag + (f"[{seen[c.tag]}]" if counts[c.tag] > 1 else '')
        out += bp_leaves(c, tags + (c.tag,), f"{idx}/{step}" if idx else step)
    return out


class BusinessProcess:
    """an exported Control Tower business process (business-process/*.zip in a package module): project.xml holds the
    process, its steps (campaign maps: index, position, outgoing rule; each step's campaign: the bound bot task with its
    embedded configuration, parameters and contracts, or a manual task's form) and the process graph; meta-info.json the
    bundle versions. Every leaf is kept with the step that owns it (`leaves`); the profile prints those schema.md marks
    rendered"""

    def __init__(self, project, rel):
        self.project, self.rel = project, rel
        self.id = stable_id(rel)
        self.name, self.steps, self.nodes, self.links, self.meta, self.error, self.configs = os.path.basename(rel), [], [], [], {}, None, []
        self.type, self.leaves = None, []  # leaves: (schema key, owning step or None, path below its owner, text)
        self.title = self.input_type = self.signal = self.schema_type = self.schema = self.run_title = None
        self.run_options = {}
        try:
            raw, meta = self.raw()
            if meta is not None:
                self.meta = json.loads(meta.decode('utf-8', 'replace'))
            root = parse_xml(raw) if raw is not None else None
        except (zipfile.BadZipFile, ET.ParseError, ValueError, KeyError, OSError) as e:
            self.error, root = str(e), None
        if root is None:
            return
        self.name = root.findtext('.//project/name') or self.name
        self.type = root.findtext('.//run/campaign/executingType')
        run, proc = root.find('.//runs/run'), root.find('.//runs/run/campaign')
        # the process: its title, start mode, signal id, declared record schema; the run options saved with it
        if proc is not None:
            self.title, self.input_type, self.signal = proc.findtext('title'), proc.findtext('inputType'), proc.findtext('externalSignalId')
            self.schema_type, self.schema = proc.findtext('schemaType'), proc.findtext('customTypesObjectSchema/schema')
            if not self.input_type and proc.findtext('requiresData') is not None:  # an export older than 10.2.9 carries only the data switch
                self.input_type = ('INPUT_REQUIRED' if proc.findtext('requiresData') == 'true' else 'NO_DATA') + ' (derived from requiresData)'
        if run is not None:
            self.run_title = run.findtext('title')
            desc = run.find('description')
            for c in (list(desc) if desc is not None else []) + [c for c in run if c.tag.startswith('forceComplete')]:
                if not list(c):
                    self.run_options[c.tag] = (c.text or '').strip()
        owner = {}
        for cm in root.iter('campaignMap'):
            rule, camp = cm.find('businessRule'), cm.find('campaign')
            title = cm.findtext('title') or (camp.findtext('title') if camp is not None else None)
            step = {'title': title, 'stepIndex': cm.findtext('stepIndex'), 'stepPosition': cm.findtext('stepPosition'), 'uuid': cm.findtext('uuid'),
                    'deleted': cm.findtext('deleted') == 'true', 'ruleUuid': rule.findtext('uuid') if rule is not None else None,
                    'rule': rule.findtext('name') if rule is not None else None, 'ruleContent': rule.findtext('content') if rule is not None else None,
                    'ruleMode': rule.findtext('workflowRuleMode') if rule is not None else None, 'processor': None, 'worker': None}
            if camp is not None:
                step.update({'executingType': camp.findtext('executingType'), 'includeOriginalData': camp.findtext('includeOriginalData'),
                             'inputType': camp.findtext('inputType'), 'sourceType': camp.findtext('machineConfig/sourceType'),
                             'botTaskType': camp.findtext('machineConfig/botTaskType'),
                             'task': camp.findtext('machineConfig/gavc') or camp.findtext('machineConfig/inclusionCode') or camp.findtext('.//inclusionCode')})
                content = camp.findtext('machineConfig/content')
                step['content'], step['jsonParams'] = content, camp.findtext('machineConfig/jsonParams')
                if content:
                    self.configs.append((title, content))
                    pm, wm = re.search(r'<processor>\s*([^<]*?)\s*</processor>', content), re.search(r'<worker>\s*([^<]*?)\s*</worker>', content)
                    step['processor'], step['worker'] = (pm.group(1) if pm else None), (wm.group(1) if wm else None)
                    if not step['botTaskType'] and step.get('executingType') == 'MACHINE':  # an export older than 10.2.9: the kind from the configuration
                        head = content[:600]
                        kind = 'JNW' if re.search(r'<config[^>]*type="java"', head) else 'BP_CALL' if 'bp-call-event' in head else \
                            'OCR_BRIDGE' if 'bridge-ocr-' in head else 'AUTOML_BRIDGE' if 'bridge-automl-' in head else \
                            'DATASET_BRIDGE' if 'bridge-dataset-' in head else 'WEBHARVEST'
                        step['botTaskType'] = kind + ' (derived from the configuration)'
            owner[cm] = step
            if title is not None and step['stepIndex'] is not None:
                self.steps.append(step)

        def walk(el, tags, idx, own):
            kids = list(el)
            if not kids or el.tag in BP_DOCUMENTS:
                t = (el.text or '').strip()
                if t:
                    self.leaves.append((bp_key(tags), own, idx, t))
                return
            counts, seen = collections.Counter(c.tag for c in kids), collections.Counter()
            for c in kids:
                seen[c.tag] += 1
                step = c.tag + (f"[{seen[c.tag]}]" if counts[c.tag] > 1 else '')
                if c in owner:  # a step's leaves are kept with it, their paths below its campaign map
                    walk(c, tags + (c.tag,), '', owner[c])
                else:
                    walk(c, tags + (c.tag,), f"{idx}/{step}" if idx else step, own)
        walk(root, (root.tag,), '', None)
        by_uuid = {s['uuid']: s for s in owner.values() if s['uuid']}
        by_rule = {s['ruleUuid']: s for s in owner.values() if s['ruleUuid']}
        for g in root.iter('compositeStructureXml'):
            try:
                graph = parse_xml((g.text or '').encode('utf-8'))
            except ET.ParseError:
                continue
            for el in graph.iter():
                if el.tag in GRAPH_LAYOUT:
                    continue
                cell = el.find('mxCell')
                a = dict(el.attrib, tag=el.tag)
                if cell is not None:
                    a['parent'] = cell.get('parent')
                for ref, table in (('campaignMapUUID', by_uuid), ('ruleUUID', by_rule)):
                    if a.get(ref) in table:
                        hit = table[a[ref]]
                        a[ref + ' step'] = f"{hit['stepIndex']} {hit['title']}"
                if cell is not None and cell.get('edge') == '1':
                    a.update(source=cell.get('source'), target=cell.get('target'))
                    self.links.append(a)
                else:
                    self.nodes.append(a)

    def raw(self):
        """(project.xml bytes, meta-info.json bytes or None) as the export holds them: the entries of the zip, or the
        file exported in the clear with the meta-info.json beside it"""
        full = os.path.join(self.project.root, self.rel)
        if self.rel.lower().endswith('.zip'):
            z = zipfile.ZipFile(full)
            names = z.namelist()
            return (z.read('project.xml') if 'project.xml' in names else None), (z.read('meta-info.json') if 'meta-info.json' in names else None)
        with open(full, 'rb') as fh:
            raw = fh.read()
        meta = os.path.join(os.path.dirname(full), 'meta-info.json')
        if os.path.exists(meta):
            with open(meta, 'rb') as fh:
                return raw, fh.read()
        return raw, None

    def flow(self):
        """[(start kind, container, text)]: the paths the graph's links take from the process's Start, from each inline
        sub-process's start, from a trigger start and into the error branch - the order Control Tower runs the steps in;
        a branch is written `{[outcome] -> …| [outcome] -> …}` with the link's outcome id (`default` for an unconditional
        link), a node reached twice `(see above)`; an end node closes its path. A step's index is the order it was
        added in the designer, never this order"""
        names = {n.get('id'): n.get('name') or n.get('label') or n['tag'] for n in self.nodes}
        tags = {n.get('id'): n['tag'] for n in self.nodes}
        out_links = collections.defaultdict(list)
        for lk in self.links:
            label = lk.get('outcomeId') or ('default' if lk.get('conditional') == 'false' else lk.get('outcome') or '')
            out_links[lk.get('source')].append((label, lk.get('target')))

        def walk(nid, seen):
            name = quoted(self.project.mask(names.get(nid, nid)))
            if nid in seen:
                return name + ' (see above)'
            seen.add(nid)
            if tags.get(nid) in ('End', 'SubEnd'):
                return name
            nxt = out_links.get(nid, [])
            if not nxt:
                return name
            if len(nxt) == 1 and nxt[0][0] in ('', 'ApproveAll', 'default'):  # one unconditional link: a plain transition
                return f"{name} -> {walk(nxt[0][1], seen)}"
            return name + ' {' + ' | '.join(f"[{quoted(self.project.mask(lb)) if lb else 'default'}] -> {walk(t, seen)}" for lb, t in nxt) + '}'
        out = []
        for tag in ('Start', 'StartTrigger', 'SubStart', 'ErrorHandler'):
            for start in [n for n in self.nodes if n['tag'] == tag]:
                out.append((tag, names.get(start.get('parent')) if tag == 'SubStart' else None, walk(start.get('id'), set())))
        return out

    def step_json(self, step):
        """[(kind, path, value, decoded)] of a step's own parameters: `param` - the designer's `jsonParams` by key;
        `configuration` - every leaf of the JSON a JNW step's `<configuration>` holds, a member kept as JSON text
        (a rules-builder step's rules) parsed in place; `decoded` holds the text a Base64 value encodes (a no-code
        step's SQL, schema or contract)"""
        out = []
        for kind, text in (('param', step.get('jsonParams')), ):
            if text:
                try:
                    for path, leaf in json_leaves(expanded(json.loads(text))):
                        out.append((kind, path, leaf, decoded_text(leaf)))
                except ValueError:
                    out.append((kind, '', text, None))
        if step.get('content'):
            try:
                root = parse_xml(step['content'].encode('utf-8'))
            except ET.ParseError:
                return out
            for el in root.iter():
                if BotTask.local(el.tag) == 'configuration' and (el.text or '').strip():
                    try:
                        for path, leaf in json_leaves(expanded(json.loads(el.text.strip()))):
                            out.append(('configuration', path, leaf, decoded_text(leaf)))
                    except ValueError:
                        pass  # a configuration that is not JSON is rendered with the content's lines
        return out

    def config_elements(self):
        """(step title, element path, attributes, text) of every bot-task configuration embedded in a step"""
        out = []
        for title, content in self.configs:
            try:
                root = parse_xml(content.encode('utf-8'))
            except ET.ParseError:
                continue
            stack = [(root, BotTask.local(root.tag))]
            while stack:
                el, path = stack.pop(0)
                out.append((title, path, dict(el.attrib), (el.text or '').strip()))
                stack = [(c, f"{path}/{BotTask.local(c.tag)}") for c in el] + stack
        return out


class BotTask:
    """a web-harvest bot-task configuration: the Groovy script that sets up the robot framework and calls a bot class,
    and the export columns it hands back to the business process"""

    def __init__(self, project, rel):
        self.project, self.rel = project, rel
        self.text = project.read(rel)
        self.id = stable_id(rel)
        self.name = os.path.splitext(os.path.basename(rel))[0]
        self.kind = 'webharvest'
        self.error = None
        self.elements = []  # (path, attributes, text, line)
        try:
            root = parse_xml(self.text.encode('utf-8'))
        except ET.ParseError as e:
            self.error = str(e)
            root = None
        self.scripts, self.exports, self.setup_tables, self.classes, self.robot_calls, self.variables = [], [], [], [], [], []
        self.fanouts, self.releases, self.task_starts, self.robot_sessions, self.conditions = [], [], [], [], []
        if root is not None:
            self._walk(root, '')
        for s in self.scripts:
            self.setup_tables += re.findall(r'defaultSetup\(\s*binding\s*,\s*["\']([^"\']+)["\']', s)
            self.setup_tables += re.findall(r'executeRobot\(\s*binding\s*,\s*\w+\s*,\s*["\']([^"\']+)["\']', s)
            for cn in re.findall(r'\b([A-Z]\w*)\.class\b', s):
                if cn not in self.classes:
                    self.classes.append(cn)
            self.robot_calls += re.findall(r'\b(?:robot|bot|\w*[Rr]obot\w*)\s*\.\s*(\w+)\s*\(', s)
            self.robot_calls += re.findall(r'executeRobot\([^)]*?,\s*["\'](\w+)["\']\s*,', s)  # a getter the executor reads from the cached instance
            for vm in re.finditer(r'sys\.defineVariable\(', s):
                parts, depth, cur = [], 1, ''
                for ch in s[vm.end():]:
                    depth += ch in '([{'
                    depth -= ch in ')]}'
                    if depth == 0:
                        break
                    if ch == ',' and depth == 1:
                        parts.append(cur.strip())
                        cur = ''
                    else:
                        cur += ch
                parts.append(cur.strip())
                parts += ['', '']
                self.variables.append((parts[0].strip('"\''), parts[1], parts[2]))

    @staticmethod
    def local(tag):
        return tag.split('}', 1)[-1]

    def _walk(self, el, path):
        p = f"{path}/{self.local(el.tag)}" if path else self.local(el.tag)
        text = (el.text or '').strip()
        self.elements.append((p, dict(el.attrib), text))
        if self.local(el.tag) == 'script':
            self.scripts.append(el.text or '')
        tag = self.local(el.tag)
        if tag in ('single-column', 'column', 'export-column'):
            self.exports.append(dict(el.attrib))
        elif tag == 'multi-column':
            self.fanouts.append(dict(el.attrib, columns=[dict(c.attrib, kind=self.local(c.tag)) for c in el]))
        elif tag == 'release':
            self.releases.append(dict(el.attrib))
        elif tag == 'task-start':
            self.task_starts.append(dict(el.attrib))
        elif tag == 'robot':
            self.robot_sessions.append(dict(el.attrib, capabilities=[dict(c.attrib) for c in el if self.local(c.tag) == 'capability']))
        elif tag == 'if':
            self.conditions.append(dict(el.attrib))
        for c in el:
            self._walk(c, p)


# ------------------------------------------------------------------------------------------------ renderings

def fmt_call(x, c):
    r = f"{one_line(c['recv'])}." if c['recv'] else ''
    return x.safe(f"{r}{c['name']}({', '.join(c['args'])})")


def parse_error_line(x, rel, err, lost):
    """what every command says about a file the script could not parse (`Project.unparsed`): `lost` is what no rendering
    holds"""
    return (f"PARSE ERROR {rel}: {x.safe(err)} — not parsed: {lost} are missing from every rendering; "
            f"read this file directly and report it for the pack")


def profile(x: Project):
    L = []
    pr = L.append
    pom = x.pom
    pr(f"# WorkFusion project profile — {x.root}")
    pr('')
    pr('## IDENTITY')
    pr(f"  maven: {pom.get('groupId', '')}:{pom.get('artifactId', '')}:{pom.get('version', '')} name={quoted(pom.get('name', ''))} packaging={pom.get('packaging') or 'jar'}")
    if pom.get('parent'):
        pr(f"  parent: {quoted(pom['parent'])}")
    if x.natures and not x.natures.get('error'):
        pr(f"  eclipse project: {quoted(x.natures.get('name'))} natures={quoted(x.natures.get('natures'))}")
    for k, v in sorted((pom.get('properties') or {}).items()):
        pr(f"  property {k} = {x.safe(v)}")
    for d in pom.get('dependencies') or []:
        pr(f"  dependency {d.get('groupId')}:{d.get('artifactId')}:{d.get('version', '')}" + (f" scope={d['scope']}" if d.get('scope') else ''))
    for rid, url in pom.get('repositories') or []:
        pr(f"  repository {rid} {x.safe(url)}")
    for pl in pom.get('plugins') or []:
        pr(f"  plugin {pl['groupId']}:{pl['artifactId']}:{pl['version']}" + (f" files={quoted(pl['files'])}" if pl['files'] else ''))
    for f, mp in x.module_poms:
        pr(f"  module {f}: {mp.get('groupId', '')}:{mp.get('artifactId', '')}:{mp.get('version', '')} packaging={mp.get('packaging') or 'jar'}"
           + (f" generates the schema's model classes into {quoted(mp['model_packages'])}" if mp.get('model_packages') else ''))
        for d in mp.get('dependencies') or []:
            pr(f"    dependency {d.get('groupId')}:{d.get('artifactId')}:{d.get('version', '')}" + (f" scope={d['scope']}" if d.get('scope') else ''))
    pr('')
    pr('## FILES')
    kinds = collections.defaultdict(list)
    for f in x.files:
        if f.endswith('.java'):
            k = 'java (test)' if '/test/' in f else 'java'
        elif any(bt.rel == f for bt in x.bot_tasks):
            k = 'bot-task configuration'
        elif f.startswith('wfs-data/'):
            k = 'wfs-data ' + f.split('/')[1] if f.count('/') > 1 else 'wfs-data'
        elif f.startswith('.github/') or f.startswith('.gluon/'):
            k = 'ci'
        elif os.path.getsize(os.path.join(x.root, f)) == 0:
            k = 'empty (stray)'
        else:
            k = os.path.splitext(f)[1] or f
        kinds[k].append(f)
    for k in sorted(kinds):
        pr(f"  {k}: {len(kinds[k])}" + ('' if len(kinds[k]) > 12 else ' — ' + ', '.join(kinds[k])))
    pr('')
    for f, err, lost in x.unparsed():
        pr(f"  {parse_error_line(x, f, err, lost)}")
    pr('')
    rows = schema_rows() or []

    def shown(key):  # a field schema.md marks rendered, and one it does not document yet (check reports it)
        st = schema_status(rows, key) if rows else None
        return st is None or st.startswith('rendered')

    def document(label, text, indent):  # a document of its own (a configuration, a schema, a contract, a form, a changelog): line by line
        pr(f"{indent}text {label}:")
        for ln in text.split('\n'):
            if ln.strip():
                pr(f"{indent}  | {x.safe(ln.rstrip())}")

    def json_fields(value, indent, word='field'):  # every leaf of a JSON document on its own line, by the path a configuration key names it
        for path, leaf in json_leaves(value):
            pr(f"{indent}{word}{' ' + x.safe(path) if path else ''} = {quoted(x.mask(leaf), 'json')}")

    def form(doc, indent, prefix):  # a Form.io form: its components with the attributes schema.md marks rendered
        comps = form_fields(doc.get('components') if isinstance(doc, dict) else None)
        pr(f"{indent}display {quoted(x.mask(doc.get('display')), 'json') if isinstance(doc, dict) else '-'}; {sum(1 for c, _ in comps if c.get('input'))} fields of {len(comps)} components")
        for c, parent in comps:
            typ = str(c.get('type') or '-')
            pr(f"{indent}component {quoted(x.mask(str(c.get('key') or '')), 'json')} type={x.safe(typ)} in {quoted(x.mask(parent or ''), 'json')}"
               + (' field' if c.get('input') else ''))
            for path, leaf in form_attributes(c):
                if shown(f"{prefix}.{typ}@{path}"):
                    pr(f"{indent}  attr {x.safe(path)} = {quoted(x.mask(leaf), 'json')}")
    pr('## BOT TASKS')
    for bt in x.bot_tasks:
        pr(f"  {bt.name} ({bt.id}) {bt.rel}" + (f" PARSE ERROR {bt.error}" if bt.error else ''))
        pr(f"    config table: {quoted(bt.setup_tables) if bt.setup_tables else '-'}; bot classes: {bt.classes or '-'}; robot calls: {bt.robot_calls or '-'}")
        for n, e, keep in bt.variables:
            pr(f"    variable {n} = {x.safe(e)}" + (f" ({keep})" if keep else ''))
        for ex in bt.exports:
            pr(f"    export {quoted(x.mask(ex), 'json')}")
        for p, attrs, text in bt.elements:
            if p.endswith('/script'):
                continue
            pr(f"    element {p} {quoted(x.mask(attrs), 'json')}" + (f" text={quoted(x.mask(text))}" if text else ''))
        for s in bt.scripts:
            for i, ln in enumerate(s.strip('\n').split('\n')):
                if ln.strip():
                    pr(f"    groovy | {x.safe(ln.rstrip())}")
        if getattr(bt, 'kind', '') == 'odf2':
            pr(f"    ODF 2 task: file configs/main/{bt.file}; type {bt.types or '-'}; requires {bt.requires or '-'}; inputs {quoted(bt.inputs) if bt.inputs else '-'}; "
               f"robot session {quoted(bt.robot_sessions) if bt.robot_sessions else '-'}; the configuration is generated by the build")
            fam = [t.split('<')[0].split('.')[-1] for t in bt.types]
            cols = ['_sys_transaction_id', '_sys_transaction_status', '_sys_error_status', '_sys_parent_transaction_uuid', '_sys_skip_until'] \
                if any(re.search(r'Transaction', t) for t in fam) else ['_sys_repeat', '_sys_empty'] if any(t.endswith('MonitorTask') for t in fam) else []
            if cols or bt.drops:
                pr(f"    record columns the family reads and writes: {quoted(cols) if cols else '-'}; columns the task drops: {quoted(bt.drops) if bt.drops else '-'}")
        if getattr(bt, 'kind', '') == 'jnw':
            pr(f"    JNW task processor: id {quoted(bt.name)}; entry {bt.entry}; file configs/main/{bt.file}; type {bt.types or '-'}; "
               f"inputs {quoted(bt.inputs) if bt.inputs else '-'}; output {bt.output}; a step binds it as <processor>{x.safe(bt.name)}</processor> "
               f"on the worker module's coordinates; the configuration is generated by the build")
        stems = {bt.name, re.sub(r'\.xml$', '', getattr(bt, 'file', '') or '')}  # the toolkit names a contract after the task: its id or its file
        for side, f, text in [c for s in sorted(stems) for c in x.contracts.get(s, [])]:
            document(f"{side}-contract {f}", text, '    ')  # the step's typed contract (OpenAPI), beside the task configuration
    pr('')
    pr('## BUSINESS PROCESSES (exported Control Tower processes)')

    def fields(items, indent):
        for key, _, idx, text in items:
            if not shown(key):
                continue
            label = re.sub(r'^objects/objectContainer/', '', idx)
            if '\n' in text:  # a document of its own (a configuration, a schema, a contract, a form): line by line
                document(label, text, indent)
            else:
                pr(f"{indent}field {label} = {quoted(x.mask(text))}")
    names = {}
    for bt in x.bot_tasks:  # a step binds `…:main:<task>` (a configuration file without `.xml`) or a JNW processor id
        names.setdefault(('task', bt.name), bt)
        if getattr(bt, 'kind', '') == 'jnw':
            names.setdefault(('processor', bt.name), bt)
    for bp in x.business_processes:
        pr(f"  process {quoted(bp.name)} ({bp.id}) {bp.rel} type={bp.type}" + (f" PARSE ERROR {bp.error}" if bp.error else '') + (f" meta={quoted(bp.meta, 'json')}" if bp.meta else ''))
        pr(f"    title={quoted(x.mask(bp.title))} start={bp.input_type} signal={quoted(x.mask(bp.signal))} schema-type={bp.schema_type} run-title={quoted(x.mask(bp.run_title))}")
        if bp.run_options:
            pr(f"    run options {quoted(x.mask(bp.run_options), 'json')}")
        for kind, inside, text in bp.flow():
            head = {'StartTrigger': 'graph order from the trigger start', 'ErrorHandler': 'graph order of the error branch'}.get(kind, 'graph order')
            pr(f"    {head}{' of sub-process ' + quoted(x.mask(inside)) if inside else ''} (the links from its start; a step's index is the order it was added): {text}")
        fields([lf for lf in bp.leaves if lf[1] is None], '    ')
        for st in sorted(bp.steps, key=lambda s: int(s['stepIndex'] or 0)):
            pr(f"    step {st['stepIndex']} {st['stepPosition'] or ''} {quoted(st['title'])} task={st.get('task')} type={st.get('executingType')} "
               f"bot-task-type={st.get('botTaskType')} input={st.get('inputType')} source={st.get('sourceType')} "
               f"include-original-data={st.get('includeOriginalData')} rule={quoted(st['rule'])} mode={st['ruleMode']} rule-content={quoted(x.mask(st['ruleContent'] or ''))}"
               + (' DELETED (kept in the export, not in the graph)' if st['deleted'] else ''))
            bound = names.get(('processor', st['processor'])) if st['processor'] else names.get(('task', (st.get('task') or '').split(':')[-1]))
            if bound:
                pr(f"      runs bot task {bound.name} ({bound.id}) {bound.rel}" + (f" on worker {st['worker']}" if st['worker'] else ''))
            elif st['processor'] and (st.get('botTaskType') or '').startswith('TRIGGER'):
                pr(f"      trigger step: the trigger {quoted(st['processor'])} on worker {st['worker']} sends the records that start the process")
            elif st['processor']:
                pr(f"      runs JNW processor {quoted(st['processor'])} on worker {st['worker']} - not in this export")
            fields([lf for lf in bp.leaves if lf[1] is st], '      ')
            for kind, path, leaf, dec in bp.step_json(st):  # the step's own parameters and configuration, JSON members and Base64 texts decoded
                pr(f"      {kind}{' ' + x.safe(path) if path else ''} = {quoted(x.mask(leaf), 'json')}")
                if dec is not None:
                    document(f"decoded {kind} {x.safe(path)}", dec, '      ')
        for n in bp.nodes:
            pr(f"    node {n['tag']} id={n.get('id')} {quoted(n.get('name'))} type={n.get('type')} {quoted(x.mask({k: v for k, v in n.items() if k not in ('tag', 'id', 'name', 'type')}), 'json')}")
        node_names = {n.get('id'): n.get('name') or n.get('label') or n['tag'] for n in bp.nodes}
        for lk in bp.links:
            branch = lk.get('outcomeId') or ('default' if lk.get('conditional') == 'false' else '-')
            pr(f"    link {lk.get('source')} -> {lk.get('target')} outcome={quoted(lk.get('outcome'))} rule={lk.get('ruleUUID')} name={quoted(lk.get('name'))} "
               f"branch={quoted(x.mask(branch))} from {quoted(x.mask(node_names.get(lk.get('source'), '?')))} to {quoted(x.mask(node_names.get(lk.get('target'), '?')))} "
               f"{quoted(x.mask({k: v for k, v in lk.items() if k not in ('tag', 'source', 'target', 'outcome', 'ruleUUID', 'name')}), 'json')}")
    if not (x.business_processes or x.schedules):
        pr('  none in the export: the process order, schedules and triggers are in Control Tower (source-guide.md § Call Graph Rules)')
    pr('')
    pr('## ASSET BUNDLE (package resources: metadata, configuration form and payload, schedules, data-store migrations, storage seeds, rules, step templates)')
    for f, meta in x.meta_infos:
        pr(f"  meta-info {f}")
        json_fields(meta, '    ')
    for f, sch in x.schedules:
        pr(f"  schedule {f}")
        json_fields(sch, '    ')
    for pk in x.packages:
        pr(f"  package {pk['root']}")
        for f, err in pk['errors']:
            pr(f"    PARSE ERROR {f}: {err} — read this file directly")
        if pk['form'] is not None:
            pr(f"    configuration form {pk['form_file']}" + (f" PARSE ERROR {pk['form']['PARSE ERROR']}" if 'PARSE ERROR' in pk['form'] else ''))
            form(pk['form'], '      ', 'FORM')
        if pk['payload'] is not None:
            labels = {str(c.get('key')): f" (form {c.get('type')} {quoted(x.mask(str(c.get('label') or '')), 'json')})"
                      for c, _ in form_fields((pk['form'] or {}).get('components') if isinstance(pk['form'], dict) else None) if c.get('input')}
            pr(f"    configuration payload {pk['payload_file']}: {len(json_leaves(pk['payload']))} values")
            for path, leaf in json_leaves(pk['payload']):
                pr(f"      payload{' ' + x.safe(path) if path else ''} = {quoted(x.mask(leaf), 'json')}{labels.get(re.sub(r'\[\d+\]', '', path), '')}")
        for f, kind, root, text in pk['migrations']:
            pr(f"    migration {f}")
            if kind == 'xml':
                stack = [(root, root.tag.split('}')[-1])]
                while stack:  # every element with its attributes on one line, the path from the changelog root, document order
                    el, path = stack.pop(0)
                    attrs = {k.split('}')[-1]: v for k, v in el.attrib.items() if not k.startswith('{http://www.w3.org/2001/XMLSchema-instance}')}
                    t = (el.text or '').strip() if not list(el) else ''
                    pr(f"      element {path} {quoted(x.mask(attrs), 'json')}" + (f" text={quoted(x.mask(t))}" if t else ''))
                    stack = [(c, f"{path}/{c.tag.split('}')[-1]}") for c in el] + stack
            elif kind in ('yaml', 'properties'):
                document(os.path.basename(f), text, '      ')
        for f, sub, size in pk['storage']:
            pr(f"    storage seed {x.safe(sub)} ({size} bytes) {f}")
        for f, doc in pk['rules']:
            rules = doc.get('rules') if isinstance(doc, dict) and isinstance(doc.get('rules'), list) else []
            pr(f"    rules {f}: {len(rules)} rules" + (f" PARSE ERROR {doc['PARSE ERROR']}" if isinstance(doc, dict) and 'PARSE ERROR' in doc else ''))
            for r in rules:
                if isinstance(r, dict):
                    pr(f"      rule {quoted(x.mask(str(r.get('rulename') or '')), 'json')} priority={quoted(x.mask(r.get('priority')), 'json')} "
                       f"enabled={quoted(x.mask(r.get('enabled')), 'json')} decision={quoted(x.mask(r.get('decision')), 'json')}")
            json_fields(doc, '      ')
        for f, doc, text in pk['templates']:
            pr(f"    step template {f}" + (': the embedded form' if doc is not None else ': no Form.io form found - the template as written'))
            if doc is not None:
                form(doc, '      ', 'FORM')
            else:
                document(os.path.basename(f), text, '      ')
    if not (x.meta_infos or x.schedules or x.packages):
        pr('  none in the export: no Asset Bundle package module')
    pr('')
    pr('## WORKER MODULES (Java Native Worker descriptors, environment bindings, application settings, record schema modules)')
    for w in x.workers:
        pr(f"  worker {w['root'] or '.'}")
        if w['descriptor']:
            document(w['descriptor'][0], w['descriptor'][1], '    ')
        if w['env']:
            env = w['env'][1]
            pr(f"    environment {w['env'][0]}")
            for k, v in (env.items() if isinstance(env, dict) else []):
                if k == 'env' and isinstance(v, dict):
                    json_fields(v, '      ', word='env')  # a variable the platform sets, named after the platform property it carries
                else:
                    json_fields({k: v}, '      ')
        if w['application']:
            document(w['application'][0], w['application'][1], '    ')
    for f, pkgs, text in x.schemas:
        pr(f"  schema {f}" + (f" generates {quoted(pkgs)}" if pkgs else ''))
        document(os.path.basename(f), text, '    ')
    if not (x.workers or x.schemas):
        pr('  none in the export')
    pr('')
    pr('## ROBOTS (classes the bot tasks instantiate, with the framework life cycle)')
    for bt, cls in x.roots:
        pr(f"  {cls.qname} ({cls.id}) extends {cls.extends or '-'} implements {cls.implements or '-'} — started by {bt.name}")
        for m, how in x.lifecycle(cls, bt.robot_calls):
            pr(f"    {how}: {m.label} ({m.id}) line {m.line}")
        for m in cls.methods:
            if m.name.startswith('onEH') or m.name.startswith('on'):
                ret = '; '.join(r for _, r in m.facts['returns']) or 'no return'
                pr(f"    handler {m.name}({', '.join(p[0] for p in m.params)}) returns {ret}")
    pr('')
    pr('## CONFIGURATION READS (key — default — format — where)')
    reads = collections.defaultdict(list)
    for m in x.methods:
        for c in m.facts['config']:
            reads[c['key'] or f"<{c['keyExpr']}>"].append((m, c))
    for c in x.classes:  # a field's @Value: the setting is read when the worker builds the bean
        for fl in c.fields:
            for v in x.spring_values(c, fl.line, fl.line) if any(n.split('.')[-1] == 'Value' for n, _ in fl.annotations) else []:
                reads[v['key']].append((c.methods[0] if c.methods else None, v))
    payload = {re.sub(r'\[\d+\]', '', p): v for pk in x.packages if pk['payload'] is not None for p, v in json_leaves(pk['payload'])}
    for k in sorted(reads, key=str):
        vals = reads[k]
        dflt = sorted({str(c['default']) for _, c in vals if c['default'] is not None})
        fmt = sorted({str(c['format']) for _, c in vals if c['format'] is not None})
        alias = ' VAULT ALIAS' if k in x.vault_keys else ''
        where = ', '.join(sorted({f"{m.label if m else 'field'}:{c['line']}" for m, c in vals}))
        plain = re.sub(r"^\$?\.?\['([^']+)'\]$", r'\1', str(k))  # a JsonPath bracket key names the payload key inside it
        pay = f" — payload value {quoted(x.mask(payload[plain]), 'json')}" if plain in payload else ''
        pr(f"  {x.safe(k)}{alias} — default {x.safe(' | '.join(dflt)) if dflt else '-'} — format {', '.join(fmt) if fmt else '-'} — {where}{pay}")
    pr('')
    pr('## VAULT READS')
    for m in x.methods:
        for v in m.facts['vault']:
            pr(f"  {m.label}:{v['line']} {'vault ' + v['write'] + ' of' if v.get('write') else 'secure entry from'} {x.safe(v['arg'])}"
               + (f" (config key {v['configKey']})" if v['configKey'] else '') + (f" (alias {quoted(x.mask(v['alias']))})" if v.get('alias') else ''))
    pr('')
    pr('## SQL')
    for m in x.methods:
        for line, q, ref in m.facts['sql']:
            tabs = sorted(set(SQL_TABLES.findall(q)))
            pr(f"  {m.label}:{line}" + (f" via {ref}" if ref else '') + f" tables={tabs} {quoted(x.mask(q))}")
    for bp in x.business_processes:  # a no-code step's SQL, kept Base64-encoded in its parameters or configuration
        for st in bp.steps:
            for kind, path, leaf, dec in bp.step_json(st):
                if dec is not None and SQL_START.match(dec):
                    pr(f"  process {quoted(x.mask(bp.name))} step {st['stepIndex']} {quoted(x.mask(st['title']))} {kind} {x.safe(path)} tables={sorted(set(SQL_TABLES.findall(dec)))} {quoted(x.mask(dec))}")
    for c in x.classes:
        for fl in c.fields:
            v = x.const(fl.name, c)
            if isinstance(v, str) and SQL_START.match(v):
                pr(f"  constant {c.qname}.{fl.name} (line {fl.line}) {quoted(x.mask(v))}")
    pr('')
    pr('## FRAMEWORK VOCABULARY (member calls on framework and library types, with counts)')
    voc = collections.Counter()
    for m in x.methods:
        for name, _ in member_calls(x, m):
            voc[name] += 1
    for k, n in sorted(voc.items()):
        pr(f"  {k} x{n}")
    pr('')
    pr('## LOGGING')
    lv = collections.Counter(l['level'] for m in x.methods for l in m.facts['logs'])
    pr(f"  log calls by level: {dict(lv)}; methods with log calls: {sum(1 for m in x.methods if m.facts['logs'])}")
    pr('')
    pr('## EXCEPTIONS')
    for m in x.methods:
        for line, t in m.facts['throws']:
            pr(f"  {m.label}:{line} throw {t}")
        for line, t in m.facts['catches']:
            pr(f"  {m.label}:{line} catch ({t})")
    pr('')
    pr('## FIXED WAITS')
    for m in x.methods:
        for line, recv, arg in m.facts['waits']:
            pr(f"  {m.label}:{line} {recv}.sleep({arg})")
    pr('')
    pr('## CALL GRAPH (from the bot tasks; reflection and method-reference edges named)')
    seen, order = x.reachable()
    printed = set()

    def show(mm, depth, how, line):
        tag = f"{'  ' * depth}- {mm.label} ({mm.id})" + (f" [{how} at {line}]" if how else '')
        if mm.key in printed:
            pr(tag + ' (see above)')
            return
        printed.add(mm.key)
        pr(tag)
        for tgt, h, ln in mm.edges:
            show(tgt, depth + 1, h, ln)
    for bt, cls in x.roots:
        pr(f"  bot task {bt.name} ({bt.id}) -> {cls.qname}")
        for mm, how in x.lifecycle(cls, bt.robot_calls):
            show(mm, 2, how, mm.line)
    pr('')
    pr('## UNREACHED METHODS (no path from a bot task; dead code or framework entry the script does not know)')
    for m in x.methods:
        if m.key not in seen and m.body is not None:
            why = implicit_use(x, m)
            pr(f"  {m.label} ({m.id}) {m.cls.file}:{m.line}-{m.end_line}" + (f" annotations={[n for n, _ in m.annotations]}" if m.annotations else '')
               + (f" — {why}" if why else ''))
    pr('')
    pr('## WIRED INPUTS (@Wire fields: filled from the set-up parameters, the incoming record, then the config table, then the default)')
    for c in x.classes:
        for fl in c.fields:
            w = [a for n, a in fl.annotations if n.split('.')[-1] == 'Wire']
            if w:
                lit, ref = re.search(r'\bname\s*=\s*"([^"]*)"', w[0] or ''), re.search(r'\bname\s*=\s*([\w$.]+)', w[0] or '')
                if lit:
                    col = lit.group(1) or fl.name  # a blank name: the field's own name
                elif ref:  # a constant: the column is its value
                    col = x.const(ref.group(1), c) or x.const(ref.group(1).split('.')[-1], c)
                else:
                    col = fl.name
                pr(f"  {c.qname}.{fl.name} ({fl.type}) @Wire({x.safe(w[0])}) line {fl.line} — column {quoted(x.mask(col))}" if col is not None
                   else f"  {c.qname}.{fl.name} ({fl.type}) @Wire({x.safe(w[0])}) line {fl.line} — column unresolved (read the constant)")
    pr('')
    pr('## COMMENTED-OUT CODE (block or line comments holding statements)')
    for jf in x.java:
        for c in jf.comments:
            body = c.text
            if body.count(';') >= 2 or (c.kind == 'lc' and re.search(r';\s*$', body) and re.search(r'[=(]', body)):
                n = body.count('\n') + 1
                pr(f"  {jf.rel}:{c.line}-{c.line + n - 1} ({n} lines) {quoted(x.mask(body.strip()[:100]))}")
    pr('')
    pr('## DATA STORES AND INPUTS (wfs-data)')
    for t in x.tables:
        pr(f"  {t['kind']} {t['name']} ({t['id']}) {t['file']} columns={quoted(t['header'])} rows={len(t['rows'])}")
        for r in t['rows']:
            pr(f"    row {quoted(x.mask(r), 'json')}")
    pr('')
    pr('## CLASSES')
    for c in x.classes:
        pr(f"  {c.kind} {c.qname} ({c.id}) {c.file}:{c.line}-{c.end_line} extends={c.extends} implements={c.implements} methods={len(c.methods)} fields={len(c.fields)}"
           + (f" enum-constants={len(c.enum_constants)}" if c.enum_constants else ''))
    return '\n'.join(L) + '\n'


CHAIN_TYPES = {'getCfg': 'ConfigurationManager', 'getWfLogger': 'Logger', 'getSecurityUtils': 'SecurityUtils', 'getBinding': 'Binding',
               'getWebHarvestTaskItem': 'WebHarvestTaskItem', 'getRun': 'Run'}
CORE_PACKAGES = ('java.lang.', 'java.util.', 'java.io.', 'java.nio.', 'java.text.', 'java.time.', 'java.math.', 'java.net.URL')
JAVA_UTIL = {'List', 'ArrayList', 'LinkedList', 'Map', 'HashMap', 'LinkedHashMap', 'TreeMap', 'Set', 'HashSet', 'LinkedHashSet', 'TreeSet', 'Collection',
             'Collections', 'Arrays', 'Optional', 'OptionalInt', 'Formatter', 'StringJoiner', 'Iterator', 'ListIterator', 'Date', 'Calendar', 'UUID', 'Objects', 'Locale', 'Properties',
             'Scanner', 'Random', 'TimeZone', 'Stream', 'IntStream', 'Collectors', 'Matcher', 'Pattern', 'Function', 'Predicate', 'Supplier', 'Consumer', 'Entry', 'BiFunction', 'BiConsumer'}
JAVA_IO = {'File', 'InputStream', 'OutputStream', 'FileInputStream', 'FileOutputStream', 'BufferedReader', 'BufferedWriter', 'InputStreamReader',
           'OutputStreamWriter', 'PrintWriter', 'Reader', 'Writer', 'ByteArrayInputStream', 'ByteArrayOutputStream', 'IOException', 'FileNotFoundException',
           'Closeable', 'Flushable', 'Path', 'Paths', 'Files', 'SimpleDateFormat', 'DateFormat', 'DateTimeFormatter', 'LocalDate', 'LocalDateTime', 'BigDecimal'}
JAVA_LANG = {'String', 'Integer', 'Long', 'Double', 'Float', 'Boolean', 'Character', 'Byte', 'Short', 'Math', 'System', 'Thread', 'Object',
             'StringBuilder', 'StringBuffer', 'Exception', 'Process', 'ProcessBuilder', 'ClassLoader', 'ThreadLocal', 'ThreadDeath', 'StringWriter', 'RuntimeException', 'Throwable', 'Error', 'Class', 'Enum', 'Runtime', 'Number', 'Iterable', 'CharSequence', 'Runnable'}


def type_fqn(m, typ):
    """the fully qualified name of a simple type name as seen from m's file: its import, java.lang, or `?`"""
    if '.' in typ and typ.split('.')[0][:1].islower():
        return typ
    head = typ.split('.')[0]
    for imp in m.cls.jfile.imports:
        imp = imp.replace('static ', '').strip()
        if imp.endswith('.' + head):
            return imp + typ[len(head):]
    if head in JAVA_LANG or (head.endswith(('Exception', 'Error')) and head[:1].isupper() and not any(i.endswith('.' + head) for i in m.cls.jfile.imports)):
        return 'java.lang.' + typ
    if head in JAVA_UTIL:
        return 'java.util.' + typ
    if head in JAVA_IO:
        return 'java.io.' + typ  # java.io, java.nio, java.text, java.time, java.math - all core, the package is only a marker
    wild = [imp[:-1] for imp in m.cls.jfile.imports if imp.endswith('.*') and not imp.startswith('static ')]
    return (wild[0] + typ) if len(wild) == 1 else '?.' + typ


def member_calls(x, m, with_fqn=False):
    """(`Type.member`, line) for every call on a receiver the script can type as a non-project, non-core-JDK type -
    declared locals, fields, parameters, framework getter chains, static calls, and unqualified calls a bot inherits from
    its framework base class. Core JDK packages (java.lang, java.util, java.io, java.nio, java.text, java.time) are not
    vocabulary: their calls are plain code, read in the dump"""
    out = []
    own = {c.name for c in x.classes}

    def add(typ, name, line):
        if not typ or not re.fullmatch(r'[A-Z][\w$]*(\.[A-Z][\w$]*)*', typ) or len(typ) == 1:  # Groovy `def`, primitives, generic type variables
            return
        fq = type_fqn(m, typ)
        if typ in own or fq.startswith(CORE_PACKAGES):
            return
        pkg = m.cls.jfile.package if fq.startswith('?.') else '.'.join(re.match(r'((?:[a-z_$][\w$]*\.)*)', fq).group(1).split('.')[:-1])  # up to the first type: a nested enum is its model's
        if fq.startswith('?.'):  # a name several wildcard imports may supply: a model package among them supplies it
            pkgs = [pkg] + [imp[:-2] for imp in m.cls.jfile.imports if imp.endswith('.*') and not imp.startswith('static ')]
        else:
            pkgs = [pkg]
        if any(p in x.generated_packages or any(p == g or p.startswith(g + '.') for g in x.model_groups) for p in pkgs):
            return  # a model class the build generates from a schema: the project's own, or another worker's contract model
        if typ.split('.')[0] in own:
            return
        label = typ if '.' in typ and typ.split('.')[0][:1].isupper() else typ.split('.')[-1]
        out.append((f"{label}.{name}", line, fq) if with_fqn else (f"{label}.{name}", line))
    for c in m.facts['calls']:
        recv, name = c['recv'].strip(), c['name']
        typ = None
        if not recv:
            if not x.resolve(m, c):
                base = next((h.extends[0] for h in x.hierarchy(m.cls) if h.extends and h.extends[0].split('.')[-1] not in own), None)
                if base:
                    typ = base.split('.')[-1].split('<')[0]
        else:
            mm = re.search(r'(\w+)\(\)\s*$', recv)
            if mm and mm.group(1) in CHAIN_TYPES:
                typ = CHAIN_TYPES[mm.group(1)]
            else:
                typ = x.recv_type(m, recv)
                if typ:
                    typ = typ.split('<')[0].strip()
        if typ:
            add(typ, name, c['line'])
    for n in m.facts['news']:
        if n['type'] and not n.get('chain'):
            add(n['type'].split('<')[0], '<new>', n['line'])
    return out


class SchemaRows(list):
    """schema.md's rows in file order, [(patterns, status)], each pattern compiled once and each name's status kept:
    every rendering and `check` look up thousands of names against them"""

    def __init__(self, rows):
        super().__init__(rows)
        self.compiled = [([re.compile('.*'.join(re.escape(s) for s in p.split('*'))) for p in pats], status) for pats, status in rows]
        self.memo = {}


def schema_rows(path=SCHEMA_FILE):
    if not os.path.exists(path):
        return None
    rows = []
    with open(path, encoding='utf-8') as fh:
        for line in fh:
            if line.startswith('| `'):
                cells = [c.strip() for c in line.strip().strip('|').split('|')]
                pats = re.findall(r'`([^`]+)`', cells[0])
                rows.append((pats, cells[-1]))
    return SchemaRows(rows)


def schema_status(rows, name):
    """the status of the first row a pattern of which matches the whole name, None when no row does"""
    if not isinstance(rows, SchemaRows):  # an empty list where schema.md is missing
        rows = SchemaRows(rows)
    if name in rows.memo:
        return rows.memo[name]
    st = next((status for rxs, status in rows.compiled if any(rx.fullmatch(name) for rx in rxs)), None)
    rows.memo[name] = st
    return st


def implicit_use(x, m):
    """why an unreached method may still run: an enum constant's constructor, a getter a JSON serializer reads, an
    interface implementation an unresolved caller may dispatch to; empty when nothing suggests a use"""
    if m.kind == 'constructor' and m.cls.kind == 'enum':
        return 'enum constant constructor (runs when the enum loads)'
    json_cls = any(n.split('.')[-1].startswith('Json') for fl in m.cls.fields for n, _ in fl.annotations) or \
        any(n.split('.')[-1].startswith('Json') for mm in m.cls.methods for n, _ in mm.annotations)
    if json_cls and (re.match(r'(get|is|set)[A-Z]', m.name) or any(n.split('.')[-1].startswith('Json') for n, _ in m.annotations)):
        return 'serialization accessor (read or written by the JSON mapper)'
    if m.name in ('toString', 'hashCode', 'equals', 'compareTo'):
        return 'object method (called implicitly by string conversion or collections)'
    return ''


def card(x, m, seen):
    f = m.facts
    L = [f"### {m.label} ({m.id}) {m.cls.file}:{m.line}-{m.end_line} {m.kind}" + (' UNREACHED' if m.key not in seen and m.body else '')]
    if m.annotations:
        L.append(f"  annotations: {x.safe(', '.join(n + (f'({a})' if a else '') for n, a in m.annotations))}")
    L.append(f"  signature: {' '.join(m.mods)} {m.ret} {m.name}({', '.join(f'{t} {n}' for t, n in m.params)})".replace('  ', ' '))
    callers = [(o, how, ln) for o in x.methods for (t, how, ln) in o.edges if t is m]
    if callers:
        L.append(f"  callers: {'; '.join(f'{o.label} ({o.id}) {how} at {ln}' for o, how, ln in callers)}")
    if m.edges:
        L.append('  calls (project):')
        for t, how, ln in m.edges:
            L.append(f"    {ln} {how} {t.label} ({t.id})")
    fw = member_calls(x, m)
    if fw:
        L.append(f"  framework: {', '.join(f'{n}@{ln}' for n, ln in fw)}")
    if f['config']:
        L.append('  config reads:')
        for c in f['config']:
            L.append(f"    {c['line']} {x.safe(str(c['key']) if c['key'] else '<' + c['keyExpr'] + '>')}" + (f" default={x.safe(c['default'])}" if c['default'] is not None else '')
                     + (f" format={c['format']}" if c['format'] else '') + (' VAULT ALIAS' if c['key'] in x.vault_keys else ''))
    if f['vault']:
        L.append('  vault: ' + '; '.join(f"{v['line']} {x.safe(v['arg'])}" for v in f['vault']))
    if f['sql']:
        L.append('  sql:')
        for line, q, ref in f['sql']:
            L.append(f"    {line}" + (f" ({ref})" if ref else '') + f" {quoted(x.mask(q))}")
    if f['logs']:
        L.append('  logs:')
        for lg in f['logs']:
            L.append(f"    {lg['line']} {lg['level']} {x.safe(lg['message'])}" + (f" args={x.safe(', '.join(lg['args']))}" if lg['args'] else ''))
    if f['throws']:
        L.append('  throws: ' + '; '.join(f"{ln} {t}" for ln, t in f['throws']))
    if f['catches']:
        L.append('  catches: ' + '; '.join(f"{ln} ({t})" for ln, t in f['catches']))
    if f['returns']:
        L.append('  returns: ' + x.safe('; '.join(f"{ln} {t}" for ln, t in f['returns'])))
    if f['control']:
        L.append('  control: ' + ', '.join(f"{k} x{v}" for k, v in sorted(f['control'].items())))
    if f['waits']:
        L.append('  fixed waits: ' + '; '.join(f"{ln} {r}.sleep({a})" for ln, r, a in f['waits']))
    other = [(ln, k, v) for ln, k, v in f['literals']]
    if other:
        L.append('  literals:')
        for ln, k, v in other:
            if k in ('str', 'tb', 'chr') and v in x.secrets:
                v = '***'
            L.append(f"    {ln} {k} {quoted(x.mask(v), 'json')}")
    ext = [c for c in f['calls'] if not x.resolve(m, c)]
    if ext:
        L.append('  other calls: ' + '; '.join(f"{c['line']} {fmt_call(x, c)}" for c in ext))
    return '\n'.join(L)


def class_card(x, c):
    L = [f"## {c.kind} {c.qname} ({c.id}) {c.file}:{c.line}-{c.end_line}"]
    if c.extends or c.implements:
        L.append(f"  extends {c.extends} implements {c.implements}")
    if c.annotations:
        L.append(f"  annotations: {quoted(c.annotations)}")
    for fl in c.fields:
        init = x.safe(one_line(c.jfile.text(*fl.init))) if fl.init else ''  # a sensitive-named literal is in x.secrets, a config key name is not
        L.append(f"  field {' '.join(fl.mods)} {fl.type} {fl.name}".replace('  ', ' ') + (f" = {init}" if init else '') + f"  (line {fl.line})")
    for name, args, line in c.enum_constants:
        a = x.safe(one_line(c.jfile.text(*args))) if args else ''
        L.append(f"  constant {name}({a})  (line {line})")
    return '\n'.join(L)


def cards(x: Project):
    seen, _ = x.reachable()
    L = [f"# WorkFusion project cards — {x.root}", '']
    for bt in x.bot_tasks:
        L.append(f"## bot task {bt.name} ({bt.id}) {bt.rel}")
        L.append(f"  config table {quoted(bt.setup_tables)}; instantiates {bt.classes}; calls {bt.robot_calls}; variables {quoted([(n, x.mask(e)) for n, e, _ in bt.variables])}; "
                 f"exports {quoted(x.mask(bt.exports), 'json')}")
        for label, items in (('fan-out', bt.fanouts), ('release', bt.releases), ('task-start', bt.task_starts), ('robot session', bt.robot_sessions),
                             ('condition', bt.conditions)):
            for it in items:
                L.append(f"  {label} {quoted(x.mask(it), 'json')}")
        for cn in bt.classes:
            for c in x.classes_named(cn):
                L.append('  runs: ' + '; '.join(f"{m.label} ({m.id}) [{how}]" for m, how in x.lifecycle(c, bt.robot_calls)))
        L.append('')
    for c in x.classes:
        L.append(class_card(x, c))
        for m in c.methods:
            L.append(card(x, m, seen))
        L.append('')
    return '\n'.join(L) + '\n'


def lookup(x, what):
    """bot tasks, classes and methods matching WHAT: an id, a path, `Class`, `Class.method`, `Outer.Inner.method`"""
    hits = []
    for bt in x.bot_tasks:
        if what in (str(bt.id), bt.rel, bt.name, os.path.basename(bt.rel)):
            hits.append(('task', bt))
    for c in x.classes:
        if what in (str(c.id), c.name, c.qname, c.file):
            hits.append(('class', c))
        for m in c.methods:
            if what in (str(m.id), m.label, f"{c.name}.{m.name}", m.key):
                hits.append(('method', m))
    return hits


def dump(x, what):
    hits = lookup(x, what)
    if not hits:
        return None, f"nothing named {what!r} (a bot-task path or name, a class, Class.method, or an id from profile/cards)"
    if len(hits) > 1 and not what.isdigit():
        return None, 'ambiguous: ' + '; '.join(f"{k} {getattr(o, 'label', getattr(o, 'qname', getattr(o, 'rel', '')))} ({o.id})" for k, o in hits) + ' — dump by id'
    out = []
    for kind, o in hits:
        if kind == 'task':
            out.append(f"# bot task {o.name} ({o.id}) {o.rel}")
            for i, ln in enumerate(o.text.split('\n'), 1):
                if ln.strip():
                    out.append(f"{i:5d} {x.safe(ln)}")
            continue
        jf = o.jfile if kind == 'class' else o.cls.jfile
        first, last = o.line, o.end_line
        if kind == 'method':  # include annotations above the signature
            while first > 1 and jf.lines[first - 2].strip().startswith('@'):
                first -= 1
        out.append(f"# {kind} {getattr(o, 'label', getattr(o, 'qname', ''))} ({o.id}) {jf.rel}:{first}-{last}")
        for i in range(first, last + 1):
            ln = jf.lines[i - 1]
            if ln.strip():
                out.append(f"{i:5d} {x.safe(ln)}")
    return '\n'.join(out), None


# UI automation vocabulary: selenium / WorkFusion RPA recorder shapes; the corpus decides which ones occur
LOCATOR_CALLS = re.compile(r'\b(By\.(?:xpath|cssSelector|id|name|className|tagName|linkText|partialLinkText)|byXpath|byCssSelector|byId|byName|'
                           r'byClassName|byTagName|byLinkText|byPartialLinkText|byText|withText|byAttribute|by|byTitle|byValue|byImage|'
                           r'xpath|cssSelector|\$|\$\$|\$x|findElement|findElements|element|elements|exists|getElement|getElements|getElementInState|'
                           r'window|switchToWindow|switchToExistingWindow|waitAndSwitchToWindow|getWindowHandles|windowHandles|frame|'
                           r'findElementBy\w+|getElementBy\w+|sikuli\w*|imageFind\w*)$')
SELECTOR_FACTORIES = re.compile(r'^(By|UiSelectors|Selectors|Selenide|RPA)$')  # the receivers whose `byX` calls build locators; a client's `byId` is a lookup


def targets(x: Project):
    """UI targets: every locator-shaped call with its literal (or constant) argument and the call chained on it"""
    controls = []
    for m in x.methods:
        for c in m.facts['calls']:
            if LOCATOR_CALLS.search(c['name']) or LOCATOR_CALLS.search(f"{c['recv'].split('.')[-1] if c['recv'] else ''}.{c['name']}"):
                recv_head = c['recv'].strip().split('.')[-1].split('(')[0] if c['recv'].strip() else ''
                if re.match(r'^by[A-Z]|^by$|^withText$', c['name']) and recv_head and not SELECTOR_FACTORIES.match(recv_head):
                    continue  # `client.byId(x)` on a service is a lookup, not a locator
                if c['name'] == 'frame' and not c['args']:
                    continue
                if c['name'] == 'exists' and re.search(r'secret|vault', c['recv'], re.I):
                    continue  # a vault entry's existence, not an element's
                val = x._arg_value(m, c, 0) if c['args'] else None
                T = m.cls.jfile.toks
                i = c['i']
                e = match(T, i + 1, '(', ')')
                chained = []
                k = e + 1
                while k + 1 < len(T) and T[k].text == '.' and T[k + 1].kind == 'id':
                    if T[k + 2].text == '(':
                        e2 = match(T, k + 2, '(', ')')
                        chained.append(x.mask(one_line(m.cls.jfile.text(k + 1, e2 + 1))))
                        k = e2 + 1
                    else:
                        k += 2
                controls.append({'method': m.label, 'methodId': m.id, 'file': m.cls.file, 'line': c['line'], 'call': c['name'], 'receiver': one_line(c['recv']),
                                 'locator': x.mask(val) if val is not None else None, 'args': [x.safe(a) for a in c['args']], 'chained': chained})
    doc = {'project': x.pom.get('artifactId') or os.path.basename(x.root), 'controls': controls,
           'note': 'no UI automation in this project' if not controls else ''}
    md = [f"# UI targets — {doc['project']}", '', f"{len(controls)} locator calls" + (' — the project automates no UI' if not controls else ''), '']
    for e in controls:
        md.append(f"- {e['method']} ({e['methodId']}) {e['file']}:{e['line']} {e['receiver']}.{e['call']} locator={quoted(e['locator'])} then {quoted(e['chained'])}")
    return doc, '\n'.join(md) + '\n'


def data(x: Project):
    seen, _ = x.reachable()
    procs = []
    for bt in x.bot_tasks:
        calls = []
        for cn in bt.classes:
            for c in x.classes_named(cn):
                for m, how in x.lifecycle(c, bt.robot_calls):
                    calls.append({'calleeId': m.id, 'callee': m.label, 'kind': how, 'recordset': None})
        rs = bt.setup_tables[0] if bt.setup_tables else None
        procs.append({'id': bt.id, 'name': bt.name, 'kind': 'bot-task', 'file': bt.rel, 'line': 1, 'recordset': rs, 'calls': calls,
                      'configTables': bt.setup_tables, 'classes': bt.classes, 'exports': bt.exports})
    for c in x.classes:
        procs.append({'id': c.id, 'name': c.qname, 'kind': c.kind, 'file': c.file, 'line': c.line, 'recordset': None,
                      'calls': [{'calleeId': m.id, 'callee': m.label, 'kind': 'member', 'recordset': None} for m in c.methods]})
        for m in c.methods:
            procs.append({'id': m.id, 'name': m.label, 'kind': m.kind, 'file': m.cls.file, 'line': m.line, 'endLine': m.end_line, 'recordset': None,
                          'reached': m.key in seen, 'calls': [{'calleeId': t.id, 'callee': t.label, 'kind': how, 'line': ln, 'recordset': None} for t, how, ln in m.edges],
                          'configKeys': [c2['key'] for c2 in m.facts['config'] if c2['key']], 'sql': [x.safe(q) for _, q, _ in m.facts['sql']]})
    sources = []
    for bt in x.bot_tasks:
        for t in bt.setup_tables:
            local = [tb for tb in x.tables if tb['kind'] == 'datastore' and (tb['name'].lower() in t.lower() or t.lower().endswith(tb['name'].lower()))]
            sources.append({'id': stable_id('config-table:' + t), 'name': t, 'kind': 'config-table', 'drives': False, 'usedBy': [bt.name],
                            'localCopy': local[0]['file'] if local else None})
    for tb in x.tables:
        rows = [[x.safe(v) for v in r] for r in tb['rows']]
        sources.append({'id': tb['id'], 'name': tb['name'], 'kind': tb['kind'], 'drives': tb['kind'] == 'input', 'file': tb['file'],
                        'columns': tb['header'], 'rows': rows})
    keys = collections.defaultdict(list)
    for m in x.methods:
        for c in m.facts['config']:
            keys[c['key'] or '<' + c['keyExpr'] + '>'].append({'method': m.label, 'line': c['line'], 'default': x.safe(c['default']) if c['default'] else None,
                                                               'format': c['format']})
    for k, uses in sorted(keys.items(), key=lambda kv: str(kv[0])):
        sources.append({'id': stable_id('config-key:' + str(k)), 'name': x.safe(str(k)), 'kind': 'vault-alias' if k in x.vault_keys else 'config-key',
                        'drives': False, 'uses': uses})
    for m in x.methods:
        for line, q, ref in m.facts['sql']:
            sources.append({'id': stable_id(f"sql:{m.key}:{line}"), 'name': x.safe(q), 'kind': 'sql', 'drives': False, 'method': m.label, 'line': line,
                            'tables': sorted(set(SQL_TABLES.findall(q)))})
    for pk in x.packages:  # the configuration instance's default values, and the data-store tables the package's migrations create with their seed rows
        if pk['payload'] is not None:
            for path, leaf in json_leaves(pk['payload']):
                sources.append({'id': stable_id(f"configuration:{pk['payload_file']}:{path}"), 'name': x.safe(path), 'kind': 'configuration', 'drives': False,
                                'value': x.safe(leaf) if isinstance(leaf, str) else leaf, 'file': pk['payload_file']})
        tables = {}
        for f, kind, root, text in pk['migrations']:
            if kind != 'xml':
                continue
            for el in root.iter():
                tag = el.tag.split('}')[-1]
                if tag in ('createTable', 'addColumn'):
                    t = tables.setdefault(el.get('tableName'), {'id': stable_id(f"migration-table:{pk['root']}:{el.get('tableName')}"), 'name': el.get('tableName'),
                                                                'kind': 'datastore', 'drives': False, 'file': f, 'columns': [], 'rows': []})
                    t['columns'] += [c.get('name') for c in el if c.tag.split('}')[-1] == 'column' and c.get('name') not in t['columns']]
                elif tag == 'insert':
                    t = tables.setdefault(el.get('tableName'), {'id': stable_id(f"migration-table:{pk['root']}:{el.get('tableName')}"), 'name': el.get('tableName'),
                                                                'kind': 'datastore', 'drives': False, 'file': f, 'columns': [], 'rows': []})
                    t['rows'].append({c.get('name'): x.safe(c.get('value')) for c in el if c.tag.split('}')[-1] == 'column'})
                elif tag == 'dropColumn' and el.get('tableName') in tables:
                    gone = {el.get('columnName')} | {c.get('name') for c in el if c.tag.split('}')[-1] == 'column'}
                    tables[el.get('tableName')]['columns'] = [c for c in tables[el.get('tableName')]['columns'] if c not in gone]
        sources += list(tables.values())
    names = {}
    for bt in x.bot_tasks:
        names.setdefault(('task', bt.name), bt)
        if getattr(bt, 'kind', '') == 'jnw':
            names.setdefault(('processor', bt.name), bt)
    by_signal = {bp.signal: bp for bp in x.business_processes if bp.signal}
    for bp in x.business_processes:  # the orchestration: one node per process, one per step, edges to the bot task a step binds and to a called process
        step_ids = []
        for st in bp.steps:
            sid = stable_id(f"{bp.rel}::{st['uuid']}")
            step_ids.append(sid)
            calls = []
            bound = names.get(('processor', st['processor'])) if st['processor'] else names.get(('task', (st.get('task') or '').split(':')[-1]))
            if bound:
                calls.append({'calleeId': bound.id, 'callee': bound.name, 'kind': 'runs bot task', 'recordset': None})
            sig = re.search(r'<signalId>\s*([^<]+?)\s*</signalId>', st.get('content') or '')
            if sig and sig.group(1) in by_signal:
                calls.append({'calleeId': by_signal[sig.group(1)].id, 'callee': by_signal[sig.group(1)].name, 'kind': 'calls process by signal', 'recordset': None})
            procs.append({'id': sid, 'name': f"{bp.name} / {st['title']}", 'kind': 'process-step', 'file': bp.rel, 'line': 1, 'recordset': None,
                          'stepIndex': st['stepIndex'], 'stepPosition': st['stepPosition'], 'botTaskType': st.get('botTaskType'), 'calls': calls})
        procs.append({'id': bp.id, 'name': bp.name, 'kind': 'business-process', 'file': bp.rel, 'line': 1, 'recordset': None, 'start': bp.input_type,
                      'signal': bp.signal, 'calls': [{'calleeId': sid, 'callee': st['title'], 'kind': 'step', 'recordset': None} for sid, st in zip(step_ids, bp.steps)]})
    md = [f"# Data sources — {x.pom.get('artifactId') or os.path.basename(x.root)}", '']
    for s in sources:
        md.append(f"- {s['kind']} `{s['name']}` ({s['id']})" + (f" rows={len(s['rows'])} columns={quoted(s['columns'])}" if 'rows' in s else '')
                  + (f" uses={len(s['uses'])}" if 'uses' in s else ''))
    return procs, sources, '\n'.join(md) + '\n'


# ------------------------------------------------------------------------------------------------ check

RAW_LITERAL = re.compile(r'"""(?:\\.|[^\\])*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])+\'|(?<![\w$.])(?:0[xX][0-9a-fA-F_]+[lL]?|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?[fFdDlL]?)(?![\w$])|\b(?:true|false)\b')
RAW_COMMENT = re.compile(r'//[^\n]*|/\*.*?\*/', re.S)
XML_REFERENCE = re.compile(r'&(?:#x([0-9a-fA-F]+)|#([0-9]+)|(lt|gt|amp|quot|apos));')
XML_ENTITIES = {'lt': '<', 'gt': '>', 'amp': '&', 'quot': '"', 'apos': "'"}
XML_CDATA = re.compile(r'<!\[CDATA\[.*?\]\]>', re.S)


def xml_char(cp):
    """`cp` is a character XML allows"""
    return cp in (0x9, 0xA, 0xD) or 0x20 <= cp <= 0xD7FF or 0xE000 <= cp <= 0xFFFD or 0x10000 <= cp <= 0x10FFFF


def xml_references(v):
    """raw XML text with, in one pass, the references XML defines without a DTD decoded - character references and the
    five predefined entities; anything else (a bare `&`, an undeclared entity, a character XML forbids) stays as written"""
    def decoded(m):
        if m.group(3):
            return XML_ENTITIES[m.group(3)]
        cp = int(m.group(1), 16) if m.group(1) else int(m.group(2))
        return chr(cp) if xml_char(cp) else m.group(0)
    return XML_REFERENCE.sub(decoded, v)


def xml_content(v):
    """raw XML content with its references decoded outside CDATA sections, where XML keeps them as text"""
    out, pos = [], 0
    for m in XML_CDATA.finditer(v):
        out += [xml_references(v[pos:m.start()]), m.group(0)]
        pos = m.end()
    return ''.join(out) + xml_references(v[pos:])


def xml_attribute(v):
    """an attribute value as an XML parser reads it from its raw text: literal line ends, tabs and newlines normalised
    to spaces, then its references decoded"""
    return xml_references(re.sub(r'\r\n?|[\t\n]', ' ', v))


def raw_literals(code):
    """literals of a code span read with one regular expression (comments blanked first, strings kept) - shares nothing
    with the tokenizer"""
    blank = []
    pos = 0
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
        if lit[0].isdigit():  # a unary minus belongs to the literal: '-' after an operator, an opening bracket or the span start
            j = mm.start() - 1
            while j >= 0 and text[j].isspace():
                j -= 1
            if j >= 0 and text[j] == '-':
                k = j - 1
                while k >= 0 and text[k].isspace():
                    k -= 1
                head = text[:k + 1]
                if k < 0 or (text[k] in '=(,:?!<>&|+-*/%[{;~^' and not head.endswith(('++', '--'))) \
                        or re.search(r'\b(?:return|case|throw)$', head):
                    lit = '-' + lit
        lits.append(lit)
    return lits


JAVA_ESCAPE = re.compile(r'\\(?:u+([0-9a-fA-F]{4})|([0-3][0-7]{0,2}|[4-7][0-7]?)|(.))', re.S)
JAVA_ESCAPED = {'b': '\b', 't': '\t', 'n': '\n', 'f': '\f', 'r': '\r', 's': ' ', '"': '"', "'": "'", '\\': '\\', '\n': ''}


def java_value(body):
    """the value of a Java string, char or text-block literal's body, its escapes decoded here, apart from the
    tokenizer: a slip in the renderings' decoding is then a miss, not the expectation too"""
    return JAVA_ESCAPE.sub(lambda m: chr(int(m.group(1), 16)) if m.group(1) else chr(int(m.group(2), 8)) if m.group(2)
                           else JAVA_ESCAPED.get(m.group(3), m.group(0)), body)


def written(v, blob, source=False):
    """value `v` appears in a text rendering as the rendering writes it: as written, `visible` as a value; on a surface
    of source lines (`source`), as the source holds it, line by line. Never repr- or JSON-escaped: only the JSON
    outputs escape, and a reader of a text rendering copies what it shows"""
    if source:
        return all(visible(ln.strip()) in blob for ln in v.split('\n') if ln.strip())
    return visible(v, True) in blob


def present(lit, blob, decoded=False):
    """a raw literal appears in a text rendering as the rendering writes it: as written in the source (`dump`, a class
    card's initialisers), a text block line by line (a rendering prefixes each source line); or, `decoded` (a method
    card's literals), as its value"""
    if lit[0] in '"\'':
        body = lit[3:-3] if lit.startswith('"""') else lit[1:-1]
        if decoded:
            return written(java_value(body), blob)
        return written(body if lit.startswith('"""') else lit, blob, source=True)
    num = lit.rstrip('lLfFdD')
    if num in blob:
        return True  # a unary minus the source spaces from its number (`!= - 1`) is the same literal as written
    return num.startswith('-') and re.search(r'-\s+' + re.escape(num[1:]) + r'(?![\w.])', blob) is not None


def check(x: Project):
    misses = collections.defaultdict(list)
    total = collections.Counter()
    seen, _ = x.reachable()

    def test(surface, where, what, lits, blob, decoded=False):
        for lit in lits:
            inner = lit[1:-1] if lit[:1] in '"\'' else lit
            forms = (inner, java_value(inner)) if lit[:1] in '"\'' else (inner,)
            if any(sec and sec in f for f in forms for sec in x.secrets) or any(mask_text(f) != f for f in forms):
                continue  # a secret is masked, by design
            total[surface] += 1
            if not present(lit, blob, decoded):
                misses[(surface, what)].append(f"{where} {quoted(lit[:60])}")
    for m in x.methods:
        if not m.body:
            continue
        jf = m.cls.jfile
        span = jf.code[jf.toks[m.body[0]].start:jf.toks[m.body[1]].end]
        lits = raw_literals(span)
        text, _ = dump(x, str(m.id))
        test('dump', f"{m.cls.file}:{m.line}", f"method {m.label}", lits, text or '')
        test('cards', f"{m.cls.file}:{m.line}", f"method {m.label}", lits, card(x, m, seen), decoded=True)
    for c in x.classes:  # field initialisers and enum constants on the class card
        jf = c.jfile
        blob = class_card(x, c)
        for fl in c.fields:
            if fl.init:
                test('cards', f"{c.file}:{fl.line}", f"field {c.qname}.{fl.name}", raw_literals(jf.text(*fl.init)), blob)
        for name, args, line in c.enum_constants:
            if args:
                test('cards', f"{c.file}:{line}", f"enum constant {c.qname}.{name}", raw_literals(jf.text(*args)), blob)
    prof = profile(x)
    card_text = cards(x)
    _, sources, _ = data(x)
    src_text = json.dumps(sources, ensure_ascii=False)

    def json_walk(v, path=''):  # the check's own traversal of a JSON document, apart from the renderer's
        if isinstance(v, dict) and v:
            for k, w in v.items():
                yield from json_walk(w, f"{path}.{k}" if path else k)
        elif isinstance(v, list) and v:
            for i, w in enumerate(v):
                yield from json_walk(w, f"{path}[{i}]")
        else:
            yield path, v

    def json_text(v):  # a JSON leaf as a text rendering writes it: a string as written, in double quotes; the rest as JSON
        return f'"{visible(v, True)}"' if isinstance(v, str) else json.dumps(v)

    def hidden(v):  # a value masked by design
        return isinstance(v, str) and (v in x.secrets or mask_text(v) != v or any(sec in v for sec in x.secrets))

    def leaf_lines(where, value, word, prefix, rows_, suffix=''):
        """every leaf of a JSON document on its own `<word> <path> = <value>` line of the profile (`suffix`: a pattern
        the line may end with), each path held to its schema.md row `<prefix>.<path>` (list indexes dropped from the row key)"""
        for path, v in json_walk(value):
            key = f"{prefix}.{re.sub(r'\[\d+\]', '', path)}" if path else prefix
            total['schema'] += 1
            st = schema_status(rows_, key)
            if st is None:
                misses[('schema', f'undocumented path ({key})')].append(where)
                continue
            if hidden(v):
                continue
            if st.startswith('ignored while'):
                if json_text(v).strip('"') not in re.findall(r'`([^`]*)`', st):
                    misses[('schema', f'value outside its documented default ({key})')].append(f"{where} {quoted(json_text(v)[:60])}")
            elif st.startswith('rendered'):
                total['profile'] += 1
                if re.search(r'^\s*' + re.escape(f"{word}{' ' + visible(path, True) if path else ''} = {json_text(v)}") + suffix + '$', prof, re.M) is None:
                    misses[('profile', where)].append(f"{path or word} {quoted(json_text(v)[:60])}")

    def lines_present(where, text):  # a document rendered line by line: every non-blank line, as written
        for ln in text.split('\n'):
            if ln.strip() and not hidden(ln):
                total['profile'] += 1
                if not written(ln.strip(), prof, source=True):
                    misses[('profile', where)].append(quoted(ln.strip()[:60]))

    def form_check(where, doc, prefix='FORM'):  # every component's own leaves, held to `FORM.<type>@<attribute path>`
        def comps(items, parent):
            for c in items or []:
                if isinstance(c, dict):
                    yield c, parent
                    key = c.get('key') or parent
                    yield from comps(c.get('components'), key)
                    for col in (c.get('columns') if isinstance(c.get('columns'), list) else []):
                        yield from comps(col.get('components') if isinstance(col, dict) else None, key)
                    for row in (c.get('rows') if isinstance(c.get('rows'), list) else []):
                        for cell in (row if isinstance(row, list) else []):
                            yield from comps(cell.get('components') if isinstance(cell, dict) else None, key)
        for c, _ in comps(doc.get('components') if isinstance(doc, dict) else None, ''):
            typ = str(c.get('type') or '-')
            for k, v in c.items():
                if k in FORM_HOLDERS and isinstance(v, list):
                    continue
                for path, leaf in json_walk(v, k):
                    apath = re.sub(r'\[\d+\]', '', path)
                    key = f"{prefix}.{typ}@{apath}"
                    total['schema'] += 1
                    st = schema_status(bp_rows, key)
                    if st is None:
                        misses[('schema', f'undocumented path ({key})')].append(where)
                        continue
                    if hidden(leaf):
                        continue
                    if st.startswith('ignored while'):
                        if json_text(leaf).strip('"') not in re.findall(r'`([^`]*)`', st):
                            misses[('schema', f'value outside its documented default ({key})')].append(f"{where} {quoted(json_text(leaf)[:60])}")
                    elif st.startswith('rendered'):
                        total['profile'] += 1
                        if re.search(r'^\s*attr ' + re.escape(f"{visible(apath, True)} = {json_text(leaf)}") + '$', prof, re.M) is None:
                            misses[('profile', where)].append(f"{typ} {apath} {quoted(json_text(leaf)[:60])}")
    for bt in x.bot_tasks:  # every attribute value and text token of a bot-task configuration
        vals = []  # (value, whether it is a script line: a source line in every rendering)
        for p, attrs, text in bt.elements:
            vals += [(v, False) for v in attrs.values() if v]
            if text and not p.endswith('/script'):
                vals.append((text, False))
        for s in bt.scripts:
            vals += [(ln.strip(), True) for ln in s.split('\n') if ln.strip()]
        text, _ = dump(x, str(bt.id))
        decoded = visible(xml_content(text or ''))  # the dump prints the configuration's source lines: their references read as XML reads them
        for v, script in vals:
            if hidden(v):
                continue
            for surface, blob in (('profile', prof), ('dump', decoded)):
                total[surface] += 1
                if not written(v, blob, source=script or surface == 'dump'):
                    misses[(surface, f"bot task {bt.name}")].append(f"{bt.rel} {quoted(v[:60])}")
        for surface, blob in (('cards', card_text),):
            for v in bt.setup_tables + bt.classes:
                total[surface] += 1
                if not written(v, blob):
                    misses[(surface, f"bot task {bt.name}")].append(f"{bt.rel} {quoted(v[:60])}")
    bp_rows = schema_rows() or []
    for bp in x.business_processes:  # every leaf of the raw project.xml and every graph attribute, held to its schema.md status
        try:
            raw, _ = bp.raw()
            doc = parse_xml(raw) if raw is not None else None
            if doc is None:
                raise KeyError('project.xml')
        except (zipfile.BadZipFile, KeyError, ET.ParseError, OSError) as e:
            misses[('profile', f"business process {bp.rel}")].append(str(e))
            continue
        where = f"business process {bp.name}"
        found = []

        def leaf_walk(el, tags, label):  # label: the path the profile names the field by, below its step's campaign map
            kids = list(el)
            if kids and el.tag not in BP_DOCUMENTS:
                n, i = collections.Counter(c.tag for c in kids), collections.Counter()
                for c in kids:
                    i[c.tag] += 1
                    part = c.tag if n[c.tag] == 1 else f"{c.tag}[{i[c.tag]}]"
                    leaf_walk(c, tags + (c.tag,), '' if c.tag == 'campaignMap' else f"{label}/{part}".lstrip('/'))
            elif (el.text or '').strip():
                found.append((bp_key(tags), el.text.strip(), re.sub(r'^objects/objectContainer/', '', label)))
        leaf_walk(doc, (doc.tag,), '')
        graph_lines = [ln for ln in prof.split('\n') if ln.startswith(('    node ', '    link '))]
        for g in doc.iter('compositeStructureXml'):  # the graph, read with a pattern of its own: element names and attributes
            for tag, attrs in re.findall(r'<([A-Za-z]\w*)\b((?:\s+[\w:-]+="[^"]*")*)\s*/?>', g.text or ''):
                found.append((f"GRAPH.{tag}", None, None))
                shown_values = []
                for a, v in re.findall(r'([\w:-]+)="([^"]*)"', attrs):
                    v = xml_attribute(v)
                    found.append((f"GRAPH.{tag}@{a}", v, None))
                    if v and (schema_status(bp_rows, f"GRAPH.{tag}@{a}") or '').startswith('rendered') and mask_text(v) == v:
                        shown_values.append(v)
                if shown_values:  # a node or link shows every rendered attribute on its own line
                    total['profile'] += 1
                    if not any(all(visible(v, True) in ln for v in shown_values) for ln in graph_lines):
                        misses[('profile', where)].append(f"{bp.rel} graph {tag} {quoted(' '.join(shown_values)[:60])}")
        def expand_local(v):  # the check's own expansion of JSON kept as text inside a JSON member
            if isinstance(v, dict):
                return {k: expand_local(w) for k, w in v.items()}
            if isinstance(v, list):
                return [expand_local(w) for w in v]
            if isinstance(v, str) and v[:1] in '{[':
                try:
                    return expand_local(json.loads(v))
                except ValueError:
                    return v
            return v

        def step_values(kind, text, title):  # a step's `jsonParams` or a JNW `<configuration>`: every leaf on its own line, Base64 texts decoded
            try:
                value = expand_local(json.loads(text))
            except ValueError:
                return
            for path, v in walk_json(value):
                bare = re.sub(r'\[\d+\]', '', path)
                rules_at = re.search(r'(?:^|\.)rules(?=\.|$)', bare)
                key = f"RULES.{bare[rules_at.start():].lstrip('.')}" if rules_at else f"{'STEPPARAM' if kind == 'param' else 'STEPCONFIG'}.{bare}"  # rules kept in a step are the rules file's shape
                total['schema'] += 1
                st_ = schema_status(bp_rows, key)
                if st_ is None:
                    misses[('schema', f'undocumented path ({key})')].append(f"{bp.rel} step {quoted(title)}")
                    continue
                if hidden(v) or not st_.startswith('rendered'):
                    continue
                total['profile'] += 1
                if re.search(r'^\s*' + re.escape(f"{kind}{' ' + visible(path, True) if path else ''} = {json_text(v)}") + '$', prof, re.M) is None:
                    misses[('profile', where)].append(f"step {quoted(title)} {kind} {path} {quoted(json_text(v)[:60])}")
                if isinstance(v, str) and BASE64_TEXT.match(v):
                    try:
                        dec = base64.b64decode(''.join(v.split()), validate=True).decode('utf-8')
                    except (ValueError, UnicodeDecodeError):
                        dec = ''
                    if dec.strip() and sum(ch.isprintable() or ch in '\r\n\t' for ch in dec) >= 0.95 * len(dec):
                        total['profile'] += 1  # the decoded text under its own heading, beneath the step
                        if f"text decoded {kind} {visible(path, True)}:" not in prof:
                            misses[('profile', where)].append(f"step {quoted(title)} decoded {kind} {path}")
                        lines_present(where, dec)

        def walk_json(v, path=''):
            if isinstance(v, dict) and v:
                for k, w in v.items():
                    yield from walk_json(w, f"{path}.{k}" if path else k)
            elif isinstance(v, list) and v:
                for i, w in enumerate(v):
                    yield from walk_json(w, f"{path}[{i}]")
            else:
                yield path, v
        for camp in doc.iter('campaign'):
            title = camp.findtext('title') or ''
            jp = camp.findtext('machineConfig/jsonParams')
            if jp and jp.strip():
                step_values('param', jp, title)
            content = camp.findtext('machineConfig/content')
            if content:
                for cm in re.finditer(r'<configuration\b[^>]*>(.*?)</configuration>', content, re.S):
                    body = re.sub(r'^\s*<!\[CDATA\[|\]\]>\s*$', '', cm.group(1).strip(), flags=re.S).strip()
                    if body[:1] in '{[':
                        step_values('configuration', body, title)
        for key, text, label in found:
            total['schema'] += 1
            st = schema_status(bp_rows, key)
            if st is None:
                misses[('schema', f'undocumented business-process path ({key})')].append(bp.rel)
                continue
            if text is None or mask_text(text) != text or any(sec in text for sec in x.secrets):
                continue
            if st.startswith('ignored while'):
                allowed = re.findall(r'`([^`]*)`', st)
                if text not in allowed:
                    misses[('schema', f'value outside its documented default ({key})')].append(f"{bp.rel} {quoted(text[:60])}")
            elif st.startswith('rendered'):
                total['profile'] += 1
                if label is None:  # a graph attribute: on its node's or link's line
                    ok = written(text, prof)
                elif '\n' in text:  # a document: its own heading, then every line
                    ok = f"text {label}:" in prof and written(text, prof, source=True)
                else:  # a field on its own line, under its own path
                    ok = re.search(re.escape(f"field {label} = ") + '["\']' + re.escape(visible(text, True)) + '["\']$', prof, re.M) is not None
                if not ok:
                    misses[('profile', where)].append(f"{bp.rel} {label or key} {quoted(text[:60])}")
    for f, _ in x.meta_infos:  # the bundle metadata, every key held to META.<key>
        try:
            leaf_lines(f"meta-info {f}", json.loads(x.read(f)), 'field', 'META', bp_rows)
        except ValueError as e:
            misses[('profile', f"meta-info {f}")].append(f"PARSE ERROR {e}")
    for f, _ in x.schedules:  # a schedule's fields, held to SCHEDULE.<key>
        try:
            leaf_lines(f"schedule {f}", json.loads(x.read(f)), 'field', 'SCHEDULE', bp_rows)
        except ValueError as e:
            misses[('profile', f"schedule {f}")].append(f"PARSE ERROR {e}")
    XML_TAG = re.compile(r'<(/?)([A-Za-z_][\w.-]*)((?:\s+[\w:.-]+\s*=\s*"[^"]*")*)\s*(/?)>|<\?.*?\?>|<!--.*?-->', re.S)
    for pk in x.packages:
        where = f"asset bundle {pk['root']}"
        if pk['form_file']:
            try:
                form_check(where, json.loads(x.read(pk['form_file'])))
            except ValueError as e:
                misses[('profile', where)].append(f"PARSE ERROR {pk['form_file']} {e}")
        if pk['payload_file']:
            try:
                payload = json.loads(x.read(pk['payload_file']))
            except ValueError as e:
                payload = None
                misses[('profile', where)].append(f"PARSE ERROR {pk['payload_file']} {e}")
            leaf_lines(where, payload, 'payload', 'PAYLOAD', bp_rows, suffix=r'(?: \(form .*\))?')
            for path, v in json_walk(payload):  # the data catalog carries every value too
                if isinstance(v, str) and v and not hidden(v):
                    total['data'] += 1
                    if not (v in src_text or json.dumps(v, ensure_ascii=False)[1:-1] in src_text):
                        misses[('data', where)].append(f"{pk['payload_file']} {quoted(v[:60])}")
        for f, kind, _, _ in pk['migrations']:
            text = x.read(f)
            if kind == 'xml':  # the changelog's elements scanned with a pattern of their own: path from the root, attributes, text
                stack, element_lines = [], [ln for ln in prof.split('\n') if ln.lstrip().startswith('element ')]
                pos = 0
                for mt in XML_TAG.finditer(text):
                    if mt.group(0).startswith('<?') or mt.group(0).startswith('<!--'):
                        continue
                    closing, tag, attrs, selfclose = mt.group(1), mt.group(2), mt.group(3), mt.group(4)
                    if closing:
                        if stack:
                            stack.pop()
                        continue
                    stack.append(tag)
                    path = '/'.join(stack)
                    pairs = [(a, v) for a, v in re.findall(r'([\w:.-]+)\s*=\s*"([^"]*)"', attrs) if not a.startswith(('xmlns', 'xsi:'))]
                    for key in [f"MIGRATION.{path}"] + [f"MIGRATION.{path}@{a}" for a, _ in pairs]:
                        total['schema'] += 1
                        if schema_status(bp_rows, key) is None:
                            misses[('schema', f'undocumented path ({key})')].append(f)
                    vals = [xml_attribute(v) for _, v in pairs]
                    body = xml_references(re.match(r'([^<]*)', text[mt.end():]).group(1).strip()) if not selfclose else ''  # as the profile prints it
                    vals += [body] if body and not hidden(body) else []
                    if body:
                        total['schema'] += 1
                        if schema_status(bp_rows, f"MIGRATION.{path} (text)") is None:
                            misses[('schema', f'undocumented path (MIGRATION.{path} (text))')].append(f)
                    vals = [v for v in vals if not hidden(v)]
                    total['profile'] += 1  # the element's own line, holding every attribute value and its text
                    if not any(ln.lstrip().startswith(f"element {path} ") and all(visible(v, True) in ln for v in vals) for ln in element_lines):
                        misses[('profile', where)].append(f"{f} {path} {quoted(' '.join(vals)[:60])}")
                    if selfclose:
                        stack.pop()
            elif kind in ('yaml', 'properties'):
                lines_present(where, text)
                for k in (yaml_keys(text) if kind == 'yaml' else re.findall(r'^\s*([\w.-]+)\s*=', text, re.M)):
                    key = f"MIGRATION.{'YAML' if kind == 'yaml' else 'PROPS'}.{k}"
                    total['schema'] += 1
                    if schema_status(bp_rows, key) is None:
                        misses[('schema', f'undocumented path ({key})')].append(f)
        for f in x.files:
            if f.startswith(pk['root'] + '/s3/'):
                total['profile'] += 1
                if f"storage seed {visible(f[len(pk['root']) + 4:], True)} (" not in prof:
                    misses[('profile', where)].append(f)
        for f, _ in pk['rules']:
            try:
                leaf_lines(where, json.loads(x.read(f)), 'field', 'RULES', bp_rows)
            except ValueError as e:
                misses[('profile', where)].append(f"PARSE ERROR {f} {e}")
        for f, _, _ in pk['templates']:  # the form the template assigns, decoded here from the assignment's position
            text = x.read(f)
            fm = re.search(r'FORMIO_FORM\s*=\s*', text)
            try:
                doc = json.JSONDecoder().raw_decode(text, fm.end())[0] if fm else None
            except ValueError:
                doc = None
            if doc is not None:
                form_check(where, doc)
            else:
                lines_present(where, text)
    for w in x.workers:
        where = f"worker {w['root'] or '.'}"
        if w['descriptor']:
            text = x.read(w['descriptor'][0])
            lines_present(where, text)
            for k in yaml_keys(text):
                total['schema'] += 1
                if schema_status(bp_rows, f"WORKER.yml.{k}") is None:
                    misses[('schema', f'undocumented path (WORKER.yml.{k})')].append(w['descriptor'][0])
        if w['env']:
            try:
                env = json.loads(x.read(w['env'][0]))
            except ValueError as e:
                env = {}
                misses[('profile', where)].append(f"PARSE ERROR {w['env'][0]} {e}")
            for k, v in (env.items() if isinstance(env, dict) else []):
                if k == 'env' and isinstance(v, dict):
                    for var, val in v.items():
                        key = f"WORKER.env@{var}"
                        total['schema'] += 1
                        st = schema_status(bp_rows, key)
                        if st is None:
                            misses[('schema', f'undocumented path ({key})')].append(w['env'][0])
                        elif st.startswith('rendered') and not hidden(val):
                            total['profile'] += 1
                            if re.search(r'^\s*env ' + re.escape(f"{visible(var, True)} = {json_text(val)}") + '$', prof, re.M) is None:
                                misses[('profile', where)].append(f"{var} {quoted(json_text(val)[:60])}")
                else:
                    leaf_lines(where, {k: v}, 'field', 'WORKER.env', bp_rows)
        if w['application']:
            text = x.read(w['application'][0])
            lines_present(where, text)
            for k in re.findall(r'^([A-Za-z_][\w.-]*)\s*:', text, re.M):
                total['schema'] += 1
                if schema_status(bp_rows, f"WORKER.application.{k}") is None:
                    misses[('schema', f'undocumented path (WORKER.application.{k})')].append(w['application'][0])
    for stem, items in x.contracts.items():
        for side, f, _ in items:
            total['profile'] += 1
            if f"text {side}-contract {f}:" not in prof:
                misses[('profile', f"contract {f}")].append('heading')
            lines_present(f"contract {f}", x.read(f))
    for f, _, _ in x.schemas:
        total['profile'] += 1
        if f"schema {f}" not in prof:
            misses[('profile', f"schema {f}")].append('heading')
        lines_present(f"schema {f}", x.read(f))
    read = {jf.rel for jf in x.java} | {f for f, _ in x.parse_errors}  # a file not parsed is a finding of its own, below
    for dp, dns, fns in os.walk(x.root):  # every Java source under src/ is read: a folder skipped by its name alone hides code
        dns[:] = [d for d in dns if d not in ('.git', 'node_modules')]
        for fn in fns:
            rel = os.path.relpath(os.path.join(dp, fn), x.root).replace(os.sep, '/')
            parts = rel.split('/')
            above = parts[:parts.index('src')] if 'src' in parts else None  # the folders above the source root: build output when one is target/ or bin/
            if fn.endswith('.java') and above is not None and not {'target', 'bin'} & set(above) and rel not in read:
                total['profile'] += 1
                misses[('profile', 'source file not read')].append(rel)
    for f in [f for f in x.files if os.path.basename(f) == 'pom.xml']:  # every dependency of every pom, read with a pattern of its own
        for g, a in re.findall(r'<dependency>\s*<groupId>([^<]+)</groupId>\s*<artifactId>([^<]+)</artifactId>', re.sub(r'<!--.*?-->', '', x.read(f), flags=re.S)):  # a commented-out dependency is none
            if '${' in g + a:
                continue
            total['profile'] += 1
            if f"{g.strip()}:{a.strip()}:" not in prof:
                misses[('profile', f"pom {f}")].append(f"{g.strip()}:{a.strip()}")
    for tb in x.tables:  # every cell of the wfs-data tables, from the raw file
        with open(os.path.join(x.root, tb['file']), encoding='utf-8', errors='replace', newline='') as fh:
            raw = fh.read()
        cells = [c for c in re.findall(r'"((?:[^"]|"")*)"|([^,\r\n]+)', raw) for c in c if c]
        for cell in cells:
            cell = cell.replace('""', '"')
            if cell in x.secrets or mask_text(cell) != cell:
                continue
            in_json = cell in src_text or json.dumps(cell, ensure_ascii=False)[1:-1] in src_text  # the data catalog is a JSON output
            for surface, found in (('profile', written(cell, prof)), ('data', in_json)):
                total[surface] += 1
                if not found:
                    misses[(surface, f"table {tb['name']}")].append(f"{tb['file']} {quoted(cell[:60])}")
    rows = schema_rows()
    if rows is None:
        misses[('schema', 'schema.md')].append(f"{SCHEMA_FILE} not found")
    else:
        platform = []  # a type under the group of a platform or framework row is never the organisation's, declared by the project or not; a trailing `*` is a prefix
        for pats, status in rows:
            for g in [p[len('DEPENDENCY.'):].split(':')[0] for p in pats if p.startswith('DEPENDENCY.')] if status.startswith('structure — Detection') else []:
                platform.append(re.compile('.*'.join(re.escape(s) for s in g.split('*')) + ('' if g.endswith('*') else r'\.')))
        for m in x.methods:
            if is_test_path(m.cls.file):  # a test's mocks and harness calls are not the bot's vocabulary
                continue
            for name, ln, fq in member_calls(x, m, with_fqn=True):
                total['schema'] += 1
                if schema_status(rows, name) is not None:
                    continue
                pkg = '.'.join(re.match(r'((?:[a-z_$][\w$]*\.)*)', fq).group(1).split('.')[:-1])
                org = not fq.startswith('?.') \
                    and any(fq.startswith(g + '.') for g in x.org_groups) \
                    and not any(rx.match(fq) for rx in platform) \
                    and pkg not in x.generated_packages \
                    and not any(pkg == g or pkg.startswith(g + '.') for g in x.model_groups)  # an imported type of the organisation's own library, never a generated model
                if not org or schema_status(rows, f"ORG.{name}") is None:
                    misses[('schema', f'undocumented member ({name})')].append(f"{m.cls.file}:{ln}")
        for bt in x.bot_tasks:
            for p, attrs, _ in ([] if getattr(bt, 'kind', '') in ('odf2', 'jnw') else bt.elements):  # an annotation-built task has no configuration of its own
                for key in [f"CONFIG.{p}"] + [f"CONFIG.{p}@{a}" for a in attrs]:
                    total['schema'] += 1
                    if schema_status(rows, key) is None:
                        misses[('schema', f'undocumented configuration path ({key})')].append(bt.rel)
        for bp in x.business_processes:  # the bot-task configurations embedded in the process steps
            for title, path, attrs, _ in bp.config_elements():
                for key in [f"CONFIG.{path}"] + [f"CONFIG.{path}@{a}" for a in attrs]:
                    total['schema'] += 1
                    if schema_status(rows, key) is None:
                        misses[('schema', f'undocumented configuration path ({key})')].append(f"{bp.rel} step {quoted(title)}")
        for bt in x.bot_tasks:
            pre, ann = ('BOTTASK', '@BotTask') if bt.kind == 'odf2' else ('AUTOPROCESSOR', '@AutoTaskProcessor') if getattr(bt, 'method', None) \
                else ('PROCESSOR', '@TaskProcessor')
            for a in getattr(bt, 'attributes', {}):
                total['schema'] += 1
                if schema_status(rows, f"{pre}@{a}") is None:
                    misses[('schema', f'undocumented {ann} attribute ({pre}@{a})')].append(bt.rel)
        modules = {(pm.get('groupId'), pm.get('artifactId')) for _, pm in [('pom.xml', x.pom)] + x.module_poms}
        for f, pm in [('pom.xml', x.pom)] + x.module_poms:
            if is_test_path(f):
                continue
            for d in pm.get('dependencies') or []:
                if d.get('scope') == 'test' or (d.get('groupId'), d.get('artifactId')) in modules:  # a module of this project is its own code
                    continue
                key = f"DEPENDENCY.{d.get('groupId')}:{d.get('artifactId')}"
                total['schema'] += 1
                if schema_status(rows, key) is None:
                    misses[('schema', f'undocumented dependency ({key})')].append(f)
    n, unparsed = sum(len(v) for v in misses.values()), x.unparsed()
    L = [f"# Renderer completeness check — {len(x.methods)} methods, {len(x.bot_tasks)} bot tasks, {len(x.tables)} tables; "
         + ', '.join(f"{s} {total[s]}" for s in ('dump', 'cards', 'profile', 'data', 'schema')) + f" values checked, {n} not rendered"
         + (f", {len(unparsed)} files not parsed" if unparsed else ''), '']
    L += [f"- {parse_error_line(x, f, err, lost)}" for f, err, lost in unparsed]
    for (surface, what), items in sorted(misses.items(), key=lambda kv: -len(kv[1])):
        L.append(f"- {surface} {what}: {len(items)} — e.g. {'; '.join(items[:3])}")
    return '\n'.join(L), n + len(unparsed)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=['profile', 'cards', 'dump', 'targets', 'data', 'check'])
    ap.add_argument('project_dir')
    ap.add_argument('what', nargs='?', help='dump: a bot-task path or name, a class, Class.method, or an id (a repeated name prints every copy with its id)')
    ap.add_argument('--out', help='profile/cards/targets/data: the scratch or build working folder (required - never beside the genome)')
    a = ap.parse_args()
    if a.command not in ('dump', 'check') and not a.out:
        ap.error(f"{a.command} requires --out <DIR>: a scratch folder at extraction, the build's migration/source folder at execution - never the genome's folder")
    x = Project(a.project_dir)
    if a.command == 'check':
        text, n = check(x)
        print(text)
        return 1 if n else 0
    unparsed = x.unparsed()
    for f, err, lost in unparsed:  # the output below lacks what this file holds: the command says so and exits 1
        print(parse_error_line(x, f, err, lost), file=sys.stderr)
    failed = 1 if unparsed else 0
    if a.command == 'dump':
        if not a.what:
            ap.error('dump requires WHAT')
        text, err = dump(x, a.what)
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
        doc, md = targets(x)
        W('wf-targets.json', json.dumps(doc, indent=1, ensure_ascii=False))
        W('wf-targets.md', md)
    elif a.command == 'data':
        pd, rs, md = data(x)
        W('wf-process-data.json', json.dumps(pd, indent=1, ensure_ascii=False))
        W('wf-data-sources.json', json.dumps(rs, indent=1, ensure_ascii=False))
        W('wf-data-sources.md', md)
    else:
        W(f"wf-{a.command}.txt", profile(x) if a.command == 'profile' else cards(x))
    return failed


if __name__ == '__main__':
    sys.exit(main())
