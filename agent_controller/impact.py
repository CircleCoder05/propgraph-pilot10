"""AST call-graph reachability, shared-state coupling, and re-entry detection for GRAPH-v4."""
import ast
import re
from collections import defaultdict
from pathlib import PurePosixPath

from .source import GENERIC_TOKENS, IDENTIFIER, is_doc_path, is_test_path


REENTRY_KEYWORDS = (
    'redirect', 'retry', 'retries', 'mount', 'subapp', 'subclient', 'transaction',
    'savepoint', 'rollback', 'recurse', 'nested', 'hop', 'loop', 'walk', 'traverse',
    'dispatch', 'pipeline', 'chain', 'interceptor', 'middleware', 'hook', 'urlopen',
    'clone', 'copy', 'fork', 'merge', 'cascade', 'inherit', 'fallback', 'delegate',
)

GENERIC_ATTRS = frozenset({
    'get', 'set', 'pop', 'copy', 'update', 'clear', 'items', 'keys', 'values',
    'append', 'extend', 'insert', 'remove', 'add', 'discard', 'strip', 'split',
    'join', 'lower', 'upper', 'encode', 'decode', 'format', 'startswith', 'endswith',
    'replace', 'find', 'index', 'count', 'sort', 'reverse', 'read', 'write', 'close',
})


def _python_tree(path, text):
    if not path.endswith('.py') or is_doc_path(path) or is_test_path(path):
        return None
    try:
        return ast.parse(text)
    except (SyntaxError, ValueError):
        return None


class ASTCallGraph:
    """Lightweight per-snapshot Python AST call graph + attribute dataflow + loop detector."""

    def __init__(self, source):
        self.source = source
        self.scope_nodes = {}          # (path, qualname) -> {name, class_name, start, end}
        self.by_name = defaultdict(set)  # method/func short name -> {(path, qualname)}
        self.callees = defaultdict(set)  # (path, qualname) -> {callee_short_name}
        self.attr_reads = defaultdict(set)   # (path, qualname) -> {self.<attr>}
        self.attr_writes = defaultdict(set)  # (path, qualname) -> {self.<attr>}
        self.loops = defaultdict(list)       # (path, qualname) -> [{line, kind, detail}]

        for path, text in source.files.items():
            tree = _python_tree(path, text)
            if tree is None:
                continue
            self._index_file(path, tree)

        # Build resolved forward & reverse scope-to-scope edges
        self.fwd_edges = defaultdict(set)  # (path, qual) -> {(path2, qual2)}
        self.rev_edges = defaultdict(set)  # (path2, qual2) -> {(path, qual)}
        for src_key, names in self.callees.items():
            src_path, src_qual = src_key
            src_cls = self.scope_nodes[src_key]['class_name']
            for callee_name in names:
                targets = self.by_name.get(callee_name)
                if not targets:
                    continue
                # Prefer same-file / same-class matches when available, else all unique definitions (<= 6)
                same_cls = {t for t in targets if t[0] == src_path and self.scope_nodes[t]['class_name'] == src_cls}
                same_file = {t for t in targets if t[0] == src_path}
                resolved = same_cls or same_file or (targets if len(targets) <= 6 else set())
                for dst_key in resolved:
                    if dst_key != src_key:
                        self.fwd_edges[src_key].add(dst_key)
                        self.rev_edges[dst_key].add(src_key)

    def _index_file(self, path, tree):
        def visit_scope(node, parents):
            if isinstance(node, ast.ClassDef):
                for child in node.body:
                    visit_scope(child, (*parents, node.name))
                return
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return
            qual = '.'.join((*parents, node.name))
            key = (path, qual)
            cls_name = parents[-1] if parents else None
            self.scope_nodes[key] = {
                'name': node.name,
                'class_name': cls_name,
                'start': getattr(node, 'lineno', 1),
                'end': getattr(node, 'end_lineno', getattr(node, 'lineno', 1)),
            }
            self.by_name[node.name].add(key)
            first_arg = node.args.args[0].arg if node.args.args else None
            self_names = {first_arg} if first_arg in {'self', 'cls'} else set()

            # Walk body without descending into nested defs/classes
            stack = list(node.body)
            is_recursive = False
            while stack:
                cur = stack.pop()
                if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    visit_scope(cur, (*parents, node.name))
                    continue
                if isinstance(cur, (ast.While, ast.For, ast.AsyncFor)):
                    kind = 'while' if isinstance(cur, ast.While) else 'for'
                    self.loops[key].append({'line': getattr(cur, 'lineno', 1), 'kind': kind})
                elif isinstance(cur, ast.Call):
                    cname = None
                    if isinstance(cur.func, ast.Name):
                        cname = cur.func.id
                    elif isinstance(cur.func, ast.Attribute):
                        cname = cur.func.attr
                    if cname and cname not in GENERIC_ATTRS and len(cname) >= 3:
                        self.callees[key].add(cname)
                        if cname == node.name:
                            is_recursive = True
                elif isinstance(cur, ast.Attribute) and isinstance(cur.value, ast.Name) and cur.value.id in self_names:
                    attr = cur.attr
                    if attr not in GENERIC_ATTRS and len(attr) >= 3:
                        if isinstance(cur.ctx, (ast.Store, ast.Del)):
                            self.attr_writes[key].add(attr)
                        else:
                            self.attr_reads[key].add(attr)
                stack.extend(ast.iter_child_nodes(cur))

            if is_recursive:
                self.loops[key].append({'line': getattr(node, 'lineno', 1), 'kind': 'recursion'})

        for top in tree.body:
            visit_scope(top, ())

    def reachable_scopes(self, seed_scopes, max_hops=2):
        """Return dict {(path, qual): (hops, direction, via)} for callers & callees up to max_hops."""
        seeds = {s for s in seed_scopes if s in self.scope_nodes}
        found = {}
        frontier = [(s, 0, 'self', None) for s in seeds]
        visited = set(seeds)
        while frontier:
            cur, depth, direction, _ = frontier.pop(0)
            if depth >= max_hops:
                continue
            for nxt in self.fwd_edges.get(cur, ()):
                if nxt not in visited:
                    visited.add(nxt)
                    found[nxt] = (depth + 1, 'callee', cur)
                    frontier.append((nxt, depth + 1, 'callee', cur))
            for nxt in self.rev_edges.get(cur, ()):
                if nxt not in visited:
                    visited.add(nxt)
                    found[nxt] = (depth + 1, 'caller', cur)
                    frontier.append((nxt, depth + 1, 'caller', cur))
        return found

    def shared_state_scopes(self, seed_scopes):
        """Return dict {(path, qual): sorted(shared_attrs)} for scopes sharing self.<attr> with seeds."""
        seed_attrs = set()
        seed_classes = set()
        for s in seed_scopes:
            seed_attrs |= self.attr_reads.get(s, set()) | self.attr_writes.get(s, set())
            if s in self.scope_nodes and self.scope_nodes[s]['class_name']:
                seed_classes.add((s[0], self.scope_nodes[s]['class_name']))
        if not seed_attrs:
            return {}
        out = {}
        for key, info in self.scope_nodes.items():
            if key in seed_scopes:
                continue
            attrs = (self.attr_reads.get(key, set()) | self.attr_writes.get(key, set())) & seed_attrs
            if attrs:
                # Prefer same class/file or private state attributes
                if (key[0], info['class_name']) in seed_classes or any(a.startswith('_') for a in attrs):
                    out[key] = sorted(attrs)
        return out


def witness_scopes(source, witnesses):
    """Map a list of witness dicts to {(path, scope_qualname)}."""
    out = set()
    for w in witnesses:
        resolved = source.resolve_witness(w)
        if resolved and resolved[3]:
            out.add((w['path'], resolved[3]))
        elif w.get('path') and w.get('scope'):
            out.add((w['path'], w['scope']))
    return out


def rank_interaction_hypotheses(source, call_graph, current_witnesses, historical_obligations, max_results=3):
    """Rank historical obligations by AST call-graph & shared-state reachability (top K=3)."""
    cur_scopes = witness_scopes(source, current_witnesses)
    cur_paths = {w['path'] for w in current_witnesses if w.get('path')}
    cur_tokens = set()
    for w in current_witnesses:
        cur_tokens |= {t for t in IDENTIFIER.findall(w.get('quote', '')) if t not in GENERIC_TOKENS}

    reachable = call_graph.reachable_scopes(cur_scopes, max_hops=2) if cur_scopes else {}
    shared_state = call_graph.shared_state_scopes(cur_scopes) if cur_scopes else {}

    scored = []
    for oid, record in historical_obligations.items():
        hist_witnesses = record.get('witnesses', ())
        hist_scopes = witness_scopes(source, hist_witnesses)
        score = 0
        reasons = []
        sites = []

        # 1. Exact same scope overlap (strongest signal)
        same = cur_scopes & hist_scopes
        if same:
            score += 24
            for p, sc in sorted(same):
                reasons.append(f'same-scope:{p}:{sc}')

        # 2. Direct / 2-hop AST call-graph reachability (intra-file AND cross-file)
        for hs in sorted(hist_scopes):
            if hs in reachable:
                hops, direction, via = reachable[hs]
                score += 16 if hops == 1 else 9
                reasons.append(f'call-{direction}-{hops}hop:{via[1]}->{hs[1]} ({hs[0]})')
                info = call_graph.scope_nodes.get(hs)
                if info:
                    sites.append({'path': hs[0], 'scope': hs[1], 'line': info['start']})

        # 3. Shared self.<attr> state coupling (bounded below direct 1-hop call edges)
        for hs in sorted(hist_scopes):
            if hs in shared_state:
                attrs = shared_state[hs]
                score += 6 + min(3, len(attrs))
                reasons.append(f'shared-state:self.{",".join(attrs[:3])} ({hs[1]})')
                info = call_graph.scope_nodes.get(hs)
                if info:
                    sites.append({'path': hs[0], 'scope': hs[1], 'line': info['start']})

        # 4. Rare non-generic domain identifier fallback (for non-Python or module-level code)
        hist_tokens = set()
        for w in hist_witnesses:
            hist_tokens |= {t for t in IDENTIFIER.findall(w.get('quote', '')) if t not in GENERIC_TOKENS}
        overlap = sorted(cur_tokens & hist_tokens, key=lambda t: len(source.postings.get(t, {})))
        rare = [t for t in overlap if 1 <= len(source.postings.get(t, {})) <= 12]
        if rare and (not cur_scopes or any(w.get('path') in cur_paths for w in hist_witnesses) or len(rare) >= 2):
            score += min(6, 2 * len(rare))
            reasons.append(f'domain-symbols:{",".join(rare[:3])}')

        if score >= 6 and reasons:
            # Deduplicate sites
            uniq_sites = list({(s['path'], s['line']): s for s in sites}.values())[:4]
            m_round = re.match(r'^R(\d+):', oid)
            round_num = int(m_round.group(1)) if m_round else 0
            scored.append((
                -score,
                -round_num,
                oid,
                {
                    'score': score,
                    'reasons': list(dict.fromkeys(reasons))[:5],
                    'consumer_sites': uniq_sites,
                    'record': record,
                },
            ))

    scored.sort(key=lambda x: (x[0], x[1], x[2]))
    return {oid: info for _, _, oid, info in scored[:max_results]}


def detect_reentry_paths(source, call_graph, target_scopes, limit=3):
    """Detect loops, recursion, and lifecycle re-entry drivers around target scopes."""
    candidates = []
    seen = set()

    def consider(key, relation, target_name):
        if key in seen or key not in call_graph.scope_nodes:
            return
        info = call_graph.scope_nodes[key]
        loops = call_graph.loops.get(key, [])
        lname = info['name'].lower()
        kw_hits = [kw for kw in REENTRY_KEYWORDS if kw in lname]
        if not loops and not kw_hits:
            return
        seen.add(key)
        priority = (2 if loops else 0) + (2 if kw_hits else 0) + (1 if relation == 'caller' else 0)
        kind = loops[0]['kind'] if loops else f'lifecycle:{kw_hits[0]}'
        line = loops[0]['line'] if loops else info['start']
        candidates.append((
            -priority,
            key[0],
            line,
            {
                'path': key[0],
                'scope': key[1],
                'line': line,
                'kind': kind,
                'relation': relation,
                'target': target_name,
                'probe': (
                    f'Exercise {key[1]} across >=2 iterations/hops/nested levels so that state '
                    f'introduced by {target_name} is re-evaluated on the second transition.'
                ),
            },
        ))

    for ts in sorted(target_scopes):
        if ts not in call_graph.scope_nodes:
            continue
        tname = call_graph.scope_nodes[ts]['name']
        consider(ts, 'self', tname)
        for caller in sorted(call_graph.rev_edges.get(ts, ())):
            consider(caller, 'caller', tname)
        for callee in sorted(call_graph.fwd_edges.get(ts, ())):
            consider(callee, 'callee', tname)

    candidates.sort(key=lambda x: (x[0], x[1], x[2]))
    return {f'REENTRY{i}': row for i, (_, _, _, row) in enumerate(candidates[:limit], 1)}


def reverse_callers(source, symbols, limit=6):
    """Find Python calls omitting an optional None-defaulted parameter guarded in callee."""
    names = {re.split(r'::|\.', symbol)[-1] for symbol in symbols}
    candidates = []
    for name in sorted(names):
        if (name.startswith('__') and name.endswith('__')) or name in GENERIC_ATTRS:
            continue
        postings = source.postings.get(name, {})
        if len(postings) > 120:
            continue
        trees = {}
        for path in sorted(postings):
            tree = _python_tree(path, source.files[path])
            if tree is not None:
                trees[path] = tree
        guarded = defaultdict(set)
        for tree in trees.values():
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name != name:
                    continue
                args = node.args.posonlyargs + node.args.args
                defaults = zip(args[len(args) - len(node.args.defaults):], node.args.defaults)
                optional = {arg.arg: pos for pos, arg in enumerate(args) if arg.arg not in {'self', 'cls'}}
                for arg, default in defaults:
                    if arg.arg not in optional or not isinstance(default, ast.Constant) or default.value is not None:
                        continue
                    pos = optional[arg.arg] - int(bool(args) and args[0].arg in {'self', 'cls'})
                    for branch in node.body:
                        if isinstance(branch, ast.If) and any(
                            isinstance(part, ast.Name) and part.id == arg.arg for part in ast.walk(branch.test)
                        ):
                            guarded[arg.arg, pos].add(arg.arg)
        if not guarded:
            continue
        for path, tree in trees.items():
            lines = source.files[path].splitlines()
            for scope in ast.walk(tree):
                if not isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                for node in ast.walk(scope):
                    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute) or node.func.attr != name:
                        continue
                    for (parameter, pos), _ in sorted(guarded.items()):
                        if len(node.args) > pos or any(k.arg in {parameter, None} for k in node.keywords):
                            continue
                        candidates.append({
                            'path': path,
                            'line': node.lineno,
                            'scope': scope.name,
                            'source': lines[node.lineno - 1].strip()[:180],
                            'method': name,
                            'omitted_parameter': parameter,
                        })
    uniq = {}
    for row in sorted(candidates, key=lambda x: (x['path'], x['line'], x['scope'])):
        uniq.setdefault((row['path'], row['line']), row)
    return {f'CALL{i}': row for i, row in enumerate(list(uniq.values())[:limit], 1)}
