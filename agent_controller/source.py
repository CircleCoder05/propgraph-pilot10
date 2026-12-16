"""AST-aware, whitespace-tolerant source index for GRAPH-v4.

Fixes three v3 limitations:
1. Removes the 4-line-per-file postings truncation and deprioritizes docs/changelogs.
2. Adds Python AST scope/line-span mapping alongside C-family regex fallback.
3. Supports exact-first, whitespace-tolerant witness matching and hunk-level diffing.
"""
import ast
import difflib
import re
from collections import defaultdict
from pathlib import PurePosixPath


IDENTIFIER = re.compile(r'[a-zA-Z_$][a-zA-Z_0-9$]{2,}')
QUALIFIER = re.compile(r'::|\.')
MEMBER = re.compile(r'(?:(?<!\.)\.|->[ \t]*)([a-zA-Z_$][a-zA-Z_0-9$]{2,})\b')
CALL = re.compile(r'\b([a-zA-Z_$][a-zA-Z_0-9$]{2,})\s*\(')
C_METHOD_DEF = re.compile(
    r'^[ \t]*(?:(?:public|protected|private|static|final|inline|virtual|override|async)[ \t]+)*'
    r'[A-Za-z_][\w:<>, \t*&]*?[ \t]+([A-Za-z_]\w*)[ \t]*\([^()\n]*\)[ \t]*(?:const[ \t]*)?\{',
    re.MULTILINE,
)
PY_DEF = re.compile(r'^[ \t]*(?:async[ \t]+)?def[ \t]+([A-Za-z_]\w*)[ \t]*\(', re.MULTILINE)

DOC_PARTS = {'doc', 'docs', 'examples', 'example', 'benchmarks'}
TEST_PARTS = {'test', 'tests', 'testing'}
DOC_EXTENSIONS = {'.md', '.rst', '.txt', '.adoc', '.html'}
GENERIC_TOKENS = frozenset({
    'self', 'cls', 'None', 'True', 'False', 'str', 'int', 'float', 'bool', 'dict', 'list',
    'set', 'tuple', 'bytes', 'object', 'type', 'any', 'Any', 'Optional', 'Union', 'List',
    'Dict', 'Set', 'Tuple', 'Callable', 'Mapping', 'Sequence', 'Iterable', 'Iterator',
    'return', 'raise', 'assert', 'import', 'from', 'class', 'def', 'async', 'await',
    'len', 'get', 'pop', 'copy', 'update', 'items', 'keys', 'values', 'append', 'extend',
    'encode', 'decode', 'strip', 'split', 'join', 'lower', 'upper', 'format', 'isinstance',
    'getattr', 'setattr', 'hasattr', 'super', 'init', '__init__', 'repr', 'name', 'value',
    'args', 'kwargs', 'data', 'result', 'item', 'items', 'key', 'path', 'text', 'line',
})


def normalize_line_endings(text):
    return text.replace('\r\n', '\n')


def is_doc_path(path):
    p = PurePosixPath(path)
    if p.suffix.lower() in DOC_EXTENSIONS:
        return True
    if any(part.lower() in DOC_PARTS for part in p.parts):
        return True
    stem = p.stem.lower()
    return stem in {'changelog', 'changes', 'history', 'readme', 'license', 'authors', 'contributing'}


def is_test_path(path):
    parts = {part.lower() for part in PurePosixPath(path).parts}
    name = PurePosixPath(path).name.lower()
    return bool(parts & TEST_PARTS) or name.startswith('test_') or name.endswith('_test.py')


def changed_line_ranges(before, after):
    """Return 1-based inclusive (start, end) line ranges in `after` modified vs `before`."""
    b_lines = normalize_line_endings(before or '').splitlines()
    a_lines = normalize_line_endings(after or '').splitlines()
    if b_lines == a_lines:
        return []
    sm = difflib.SequenceMatcher(None, b_lines, a_lines, autojunk=False)
    ranges = []
    for tag, _i1, _i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        if j1 == j2:
            # Pure deletion: anchor at surrounding line in `after`
            anchor = max(1, min(len(a_lines), j1))
            ranges.append((anchor, anchor))
        else:
            ranges.append((j1 + 1, j2))
    return ranges


def _extract_python_scopes(content):
    """Return list of scope dicts {qualname, name, class_name, start, end} for a Python file."""
    try:
        tree = ast.parse(content)
    except (SyntaxError, ValueError):
        return []
    scopes = []

    def visit(node, parents):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                visit(child, (*parents, child.name))
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qual = '.'.join((*parents, child.name))
                start = getattr(child, 'lineno', 1)
                end = getattr(child, 'end_lineno', start)
                scopes.append({
                    'qualname': qual,
                    'name': child.name,
                    'class_name': parents[-1] if parents else None,
                    'start': start,
                    'end': end,
                })
                visit(child, (*parents, child.name))

    visit(tree, ())
    return scopes


class SourceIndex:
    def __init__(self, read, paths):
        self.read = read
        self.files = {}
        self.postings = defaultdict(dict)
        self.def_postings = defaultdict(dict)
        self.scopes_by_path = {}
        for path in sorted(paths)[:12000]:
            content = read(path)
            if content is None:
                continue
            content = normalize_line_endings(content)
            self.files[path] = content
            if path.endswith('.py') and not is_doc_path(path):
                scopes = _extract_python_scopes(content)
                self.scopes_by_path[path] = scopes
                for sc in scopes:
                    self.def_postings[sc['name']].setdefault(path, []).append(sc['start'])
                    if sc['class_name']:
                        self.def_postings[sc['class_name']].setdefault(path, []).append(sc['start'])
            elif not is_doc_path(path):
                for m in C_METHOD_DEF.finditer(content):
                    ln = content.count('\n', 0, m.start()) + 1
                    self.def_postings[m.group(1)].setdefault(path, []).append(ln)
            for line_number, line in enumerate(content.splitlines(), 1):
                for token in set(IDENTIFIER.findall(line)):
                    hits = self.postings[token].setdefault(path, [])
                    if len(hits) < 40:
                        hits.append(line_number)

    def scope_at(self, path, line_no):
        """Return innermost enclosing scope qualname for (path, line_no), or None."""
        scopes = self.scopes_by_path.get(path)
        if not scopes:
            return None
        best = None
        for sc in scopes:
            if sc['start'] <= line_no <= sc['end']:
                if best is None or (sc['end'] - sc['start']) < (best['end'] - best['start']):
                    best = sc
        return best['qualname'] if best else None

    def scopes_overlapping(self, path, line_ranges):
        """Return set of scope qualnames in `path` overlapping any (start, end) range."""
        scopes = self.scopes_by_path.get(path)
        if not scopes or not line_ranges:
            return set()
        hit = set()
        for sc in scopes:
            for lo, hi in line_ranges:
                if sc['start'] <= hi and lo <= sc['end']:
                    hit.add(sc['qualname'])
                    break
        return hit

    def search(self, symbols, limit=18):
        hits = {}
        weights = {}
        for symbol in symbols:
            parts = QUALIFIER.split(symbol)
            token = parts[-1]
            postings = self.postings.get(token, {})
            defs = self.def_postings.get(token, {})
            if len(parts) > 1:
                owner = set(parts[:-1])
                inline = re.compile(r'\b' + re.escape(parts[-2]) + r'\s*(?:::|\.)\s*' + re.escape(token) + r'\b')
                scoped = {}
                for path, lines in postings.items():
                    if is_doc_path(path):
                        continue
                    stem = PurePosixPath(path).stem
                    # Match either class/scope ownership in Python AST or filename/inline qualifier
                    ast_match = [
                        sc['start'] for sc in self.scopes_by_path.get(path, ())
                        if sc['name'] == token and sc['class_name'] in owner
                    ]
                    if ast_match:
                        scoped[path] = ast_match
                    elif stem == token or any(stem == name or stem.startswith(name + '-') for name in owner):
                        scoped[path] = defs.get(path) or lines
                    else:
                        source_lines = self.files[path].splitlines()
                        matching = [ln for ln in lines if inline.search(source_lines[ln - 1])]
                        if matching:
                            scoped[path] = matching
                if scoped:
                    postings = scoped
            # Filter out doc/changelog files unless nothing else exists
            non_doc = {p: ls for p, ls in postings.items() if not is_doc_path(p)}
            if non_doc:
                postings = non_doc
            weights[symbol] = 1 / max(1, len(postings))
            ranked_paths = sorted(
                postings,
                key=lambda path: (is_doc_path(path), is_test_path(path), path not in defs, path),
            )
            for path in ranked_paths[:limit]:
                preferred = defs.get(path) or postings[path]
                for ln in preferred[:2]:
                    hits.setdefault((path, ln), []).append(symbol)
        ranked = sorted(
            hits,
            key=lambda p: (
                is_doc_path(p[0]),
                is_test_path(p[0]),
                -sum(weights[s] for s in hits[p]),
                p,
            ),
        )
        out = []
        for path, ln in ranked[:limit]:
            row = {
                'path': path,
                'line': ln,
                'symbols': hits[path, ln],
                'source': self.files[path].splitlines()[ln - 1].strip()[:200],
            }
            if sc := self.scope_at(path, ln):
                row['scope'] = sc
            out.append(row)
        return out

    def resolve_witness(self, witness):
        """Return (canonical_quote, start_line, end_line, scope) or None if missing.

        Tries exact match first; falls back to stripped-line whitespace-tolerant match.
        """
        path = witness.get('path')
        content = self.files.get(path)
        if content is None:
            return None
        quote = normalize_line_endings(witness.get('quote', ''))
        if not quote.strip():
            return None
        idx = content.find(quote)
        if idx >= 0:
            start_line = content.count('\n', 0, idx) + 1
            end_line = start_line + quote.rstrip('\n').count('\n')
            scope = self.scope_at(path, start_line) or self.scope_at(path, end_line)
            return quote, start_line, end_line, scope

        # Whitespace-tolerant line-by-line match (strips leading/trailing whitespace & ignores blank lines)
        q_lines = [ln.strip() for ln in quote.strip().splitlines() if ln.strip()]
        if not q_lines:
            return None
        f_lines = content.splitlines()
        nonblank = [(i + 1, ln.strip()) for i, ln in enumerate(f_lines) if ln.strip()]
        m = len(q_lines)
        for idx_nb in range(len(nonblank) - m + 1):
            if [text for _, text in nonblank[idx_nb:idx_nb + m]] == q_lines:
                start_line = nonblank[idx_nb][0]
                end_line = nonblank[idx_nb + m - 1][0]
                canonical = '\n'.join(f_lines[start_line - 1:end_line])
                scope = self.scope_at(path, start_line) or self.scope_at(path, end_line)
                return canonical, start_line, end_line, scope
        return None

    def witness_exists(self, witness):
        return self.resolve_witness(witness) is not None

    def witness_line_range(self, witness):
        resolved = self.resolve_witness(witness)
        if resolved is None:
            return None
        return resolved[1], resolved[2]

    def witness_overlaps_ranges(self, witness, ranges):
        if not ranges:
            return False
        lr = self.witness_line_range(witness)
        if lr is None:
            return False
        lo1, hi1 = lr
        return any(lo1 <= hi2 and lo2 <= hi1 for lo2, hi2 in ranges)
