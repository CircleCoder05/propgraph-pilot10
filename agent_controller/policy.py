"""IOI v4 agent policy: scope-incremental diffing, auto-replay, AST call/state recall, re-entry probes, and budget guard."""
import copy
import json
import re

from .graph import ObligationGraph
from .impact import (
    ASTCallGraph,
    detect_reentry_paths,
    rank_interaction_hypotheses,
    reverse_callers,
    witness_scopes,
)
from .source import SourceIndex, changed_line_ranges, is_doc_path, is_test_path, normalize_line_endings


INSTRUCTIONS = '''Use the `ioi` tool (or `ioi VERB {JSON}`) for controller actions and `bash` for inspection, edits, tests, and submission.
1. Read the current issue and relevant code, then call `ioi seed` with {"clauses":[{"text":"atomic requirement","quote":"verbatim current issue excerpt","supersedes":["optional old clause ID"]}],"symbols":["key code symbols"]}. Use `ioi memory {}` or `ioi memory {"ids":["R1:O1"]}` to inspect prior obligations.
2. Call `ioi plan` with {"contracts":[{"id":"C1","text":"existing contract","witness":{"path":"rel/path.py","quote":"code excerpt"}}],"items":[{"id":"O1","behavior":"concrete trigger and observable result","supports":[["R2:Q1","R1:Q1","C1"]],"witnesses":[{"path":"rel/path.py","quote":"code excerpt"}]}],"review":{"old_id":"keep|revise|retire"}}. Cover all current clauses and required reviews. Combine current and historical premises whenever an interaction exists.
3. Implement the change and write focused executable checks (in /tmp). Call `ioi diff {}` to see pending items. Historical regressions with saved checks are replayed automatically by the controller; only failed replays, current items, and targeted interaction hypotheses need `ioi verify {"id":"...","witnesses":[{"path":"...","quote":"..."}],"observation":"...","counterexample":"incorrect behavior and assertion that rejects it","command":"..."}` (or batched `{"command":"...","items":[...]}`). Use `ioi extend` to add newly discovered interactions, or `ioi unresolved` for concrete blockers. Then submit.'''

GRAPH_V4_IMPACT_INSTRUCTIONS = '''
GRAPH-v4.1 Interaction & Re-Entry Protocol (MANDATORY):
- `plan` returns up to 3 high-signal `interaction_hypotheses` ranked by AST call-graph and shared-state reachability, plus `reentry_probes` identifying loops/recursion/multi-hop lifecycle drivers (redirects, retries, mounts, transactions, subclients, hooks).
- BEFORE editing code: for each `interaction_hypothesis` and `reentry_probe`, derive the semantic composition invariant ("When the new round's feature AND this historical rule both trigger in the same call/request/nested-object/re-entry hop, which rule applies, what state must propagate or be stripped/isolated, and what ordering/precedence must hold?"). Design your implementation for that joint composition first!
- ANTI-RUBBER-STAMP VERIFY RULE: You CANNOT clear an `interaction_hypothesis` by reusing an old single-round test script OR by reusing a current-round-only test script. You MUST write a dedicated JOINT test script (e.g., `/tmp/test_joint_interaction.py`) that triggers BOTH the new round's feature AND the historical obligation together in a SINGLE execution (with depth/hop >= 2 through the `reentry_probe` when applicable), and pass `interaction={"clause":"R{t}:Q{k}","scenario":"<joint composition invariant and multi-hop scenario>"}` in `ioi verify`.
- Tip: You may verify a current-round obligation and its linked `interaction_hypothesis` together in ONE batched `ioi verify` call using that dedicated joint test script.'''


class IOIController:
    def __init__(self, mode, round_id, issue, workspace, state, emit, *, budget_fn=None, auto_replay=True):
        if mode not in {'FLAT', 'GRAPH', 'GRAPH_V4'}:
            raise ValueError(mode)
        self.mode = 'GRAPH' if mode == 'GRAPH_V4' else mode
        self.round_id = round_id
        self.issue = issue
        self.issue_passages = {
            number: block
            for number, block in enumerate(re.split(r'\n[ \t]*\n', issue.strip()), 1)
            if any(line.strip() and not line.lstrip().startswith('#') for line in block.splitlines())
        }
        self.workspace = workspace
        self.graph = ObligationGraph(copy.deepcopy(state))
        self.emit = emit
        self.budget_fn = budget_fn or (lambda: 0.0)
        self.auto_replay = auto_replay

        self.seeded = False
        self.planned = False
        self.required = {}
        self.current = set()
        self.plan_ids = set()
        self.mutated_plan_ids = set()
        self.interaction_hypotheses = {}  # oid -> {score, reasons, consumer_sites}
        self.reentry_probes = {}          # REENTRY1 -> {...}
        self.caller_candidates = {}
        self.review_tree = None
        self.prev_review_files = None
        self.pending = set()
        self.verified_in_round = set()    # incremental verification cache for current round
        self.failed_replays = set()       # historical obligations whose auto-replay failed
        self.auto_replayed = {}           # oid -> {passed, command}
        self.regression_net_tree = None   # snapshot where full pre-submit regression net already passed
        self.current_only_commands = set()
        self.prior_receipt_commands = {
            (rec.get('receipt') or {}).get('command', '').strip()
            for rec in self.graph.active_historical(round_id).values()
            if (rec.get('receipt') or {}).get('command', '').strip()
        }

        self.source = self.index()
        self.baseline_files = dict(self.source.files)
        self.source_tree = workspace.base
        self.call_graph = ASTCallGraph(self.source) if self.mode == 'GRAPH' else None

    def index(self):
        return SourceIndex(self.workspace.read, self.workspace.paths())

    def refresh_source(self, tree):
        if tree != self.source_tree:
            self.source = self.index()
            self.source_tree = tree
            if self.mode == 'GRAPH':
                self.call_graph = ASTCallGraph(self.source)

    def _enrich_witness(self, row):
        path, quote = row['path'], row['quote']
        if not isinstance(quote, str) or not (5 <= len(quote) <= 1200):
            raise ValueError('use a literal source excerpt of 5-1200 characters')
        resolved = self.source.resolve_witness(row)
        if resolved is None:
            raise ValueError(
                f'literal witness missing from {path}. Copy lines from the current file '
                '(indentation-normalized matching is supported).'
            )
        canonical, start_line, end_line, scope = resolved
        out = {'path': path, 'quote': canonical, 'start_line': start_line, 'end_line': end_line}
        if scope:
            out['scope'] = scope
        return out

    def memory(self, data):
        state = self.graph.snapshot()
        clauses, obligations = state['clauses'], state['obligations']
        if 'ids' not in data:
            return {
                'clauses': {
                    cid: {'text': rec['text'][:160], 'active': not rec.get('superseded_by')}
                    for cid, rec in clauses.items()
                    if rec['kind'] == 'issue'
                },
                'obligations': {
                    oid: {
                        'behavior': rec['behavior'][:200],
                        'status': 'retired' if rec.get('retired') else rec['status'],
                    }
                    for oid, rec in obligations.items()
                },
            }
        ids = data['ids']
        if not isinstance(ids, list) or not ids or not all(isinstance(x, str) for x in ids):
            raise ValueError('memory.ids must be a nonempty list of IDs')
        unknown = set(ids) - clauses.keys() - obligations.keys()
        if unknown:
            raise ValueError(f'unknown memory IDs: {sorted(unknown)}')
        selected = {
            oid: {k: v for k, v in obligations[oid].items() if k != 'receipt' or data.get('include_checks')}
            for oid in ids
            if oid in obligations
        }
        support_ids = {cid for ob in selected.values() for edge in ob['supports'] for cid in edge}
        return {
            'obligations': selected,
            'clauses': {
                cid: {k: v for k, v in clauses[cid].items() if not k.startswith('anchor_')}
                for cid in sorted((set(ids) & clauses.keys()) | support_ids)
            },
        }

    def search(self, data):
        self.refresh_source(self.workspace.snapshot()[0])
        return self.source.search(data['symbols'])

    def seed(self, data):
        if self.seeded:
            raise ValueError('already seeded')
        clauses = data['clauses']
        if not isinstance(clauses, list) or not 1 <= len(clauses) <= 20:
            raise ValueError('supply 1-20 current issue clauses')
        updates, overrides = {}, {}
        for i, clause in enumerate(clauses, 1):
            cid = f'{self.round_id}:Q{i}'
            quote = clause['quote']
            if not quote.strip() or quote not in self.issue:
                raise ValueError('quote must be a verbatim excerpt of the current issue')
            for old in clause.get('supersedes', []):
                if (
                    old not in self.graph.clauses
                    or old in overrides
                    or self.graph.clauses[old]['kind'] == 'context'
                    or self.graph.clauses[old].get('superseded_by')
                ):
                    raise ValueError(f'invalid or repeated overridden premise {old}')
                overrides[old] = cid
            updates[cid] = {'text': clause['text'], 'quote': quote, 'kind': 'issue', 'round': self.round_id}

        passages = self.issue_passages
        context = {}
        for decision in data.get('context', []):
            paragraph, reason = decision['paragraph'], decision['reason'].strip()
            if paragraph not in passages or not reason:
                raise ValueError(f'invalid context paragraph {paragraph}')
            context[paragraph] = reason
        quotes = [c['quote'] for c in updates.values()]
        unaccounted = {
            i: block for i, block in passages.items()
            if i not in context and not any(q in block or block in q for q in quotes)
        }
        if unaccounted:
            raise ValueError(f'Unaccounted issue paragraphs: {list(unaccounted)}. Seed them or explain context.')

        symbols = list(data.get('symbols', []))
        hits = self.search({'symbols': symbols}) if symbols else []
        hit_scopes = {(h['path'], h['scope']) for h in hits if h.get('scope')}
        for clause in updates.values():
            clause.update(anchor_symbols=sorted(set(symbols)), anchor_scopes=sorted(hit_scopes))

        advisory = {}
        self.required = {}
        if self.mode == 'GRAPH':
            # Required reviews ONLY for superseded premises or exact scope/line overlap (no whole-file flood)
            self.required = self.graph.affected(overrides.keys(), scopes=hit_scopes)
            # Top-5 structural advisory reviews via AST call-graph & shared state
            history = self.graph.active_historical(self.round_id)
            pseudo_witnesses = [
                {'path': h['path'], 'quote': h['source'], 'scope': h.get('scope')}
                for h in hits if not is_doc_path(h['path']) and not is_test_path(h['path'])
            ]
            ranked = rank_interaction_hypotheses(
                self.source, self.call_graph, pseudo_witnesses, history, max_results=5
            )
            for oid, info in ranked.items():
                if oid not in self.required:
                    advisory[oid] = {'reasons': info['reasons'], 'score': info['score'], 'record': info['record']}
            historical = {
                src for oid in (set(self.required) | set(advisory))
                for edge in self.graph.obligations[oid]['supports'] for src in edge
            }
            self.caller_candidates = reverse_callers(self.source, symbols)
        else:
            historical = {cid for cid, cl in self.graph.clauses.items() if cl['kind'] != 'context'}

        for old, new in overrides.items():
            self.graph.clauses[old]['superseded_by'] = new
        self.graph.clauses.update(updates)
        self.current = set(updates)
        self.seeded = True
        result = {
            'new_clauses': updates,
            'source_candidates': hits,
            'context': context,
            'historical_premises_to_consider': {cid: self.graph.clauses[cid] for cid in sorted(historical)},
            'required_old_reviews': {
                oid: {'reasons': reasons, 'record': self.graph.obligations[oid]}
                for oid, reasons in self.required.items()
            },
        }
        if self.mode == 'GRAPH':
            result['advisory_old_reviews'] = advisory
            if self.caller_candidates:
                result['caller_candidates'] = self.caller_candidates
        self.emit('seed', result)
        return result

    def plan(self, data):
        if not self.seeded or self.planned:
            raise ValueError('call seed once before plan')
        self.refresh_source(self.workspace.snapshot()[0])
        return self.apply_plan(data, self.required, set())

    def extend(self, data):
        if not self.planned:
            raise ValueError('call plan before extending it')
        self.diff({})
        return self.apply_plan(data, {}, self.plan_ids)

    def apply_plan(self, data, required, prior_plan):
        graph = ObligationGraph(copy.deepcopy(self.graph.snapshot()))
        new_clauses = {}
        round_quotes = [
            c['quote'] for c in graph.clauses.values()
            if c['round'] == self.round_id and c['kind'] in {'issue', 'context'}
        ]
        quoted = set(round_quotes)
        for index, clause in enumerate(data.get('current_clauses', []), len(round_quotes) + 1):
            quote, desc = clause['quote'], clause['text']
            if not quote.strip() or quote not in self.issue or not desc.strip():
                raise ValueError('new clauses need a verbatim current issue quote and description')
            if quote in quoted:
                raise ValueError('reuse existing clause ID for already quoted requirement')
            quoted.add(quote)
            new_clauses[f'{self.round_id}:Q{index}'] = {
                'text': desc, 'quote': quote, 'kind': 'issue', 'round': self.round_id,
            }
        graph.clauses.update(new_clauses)
        current = self.current | new_clauses.keys()

        for contract in data.get('contracts', []):
            short = contract['id']
            if not re.fullmatch(r'C[1-9]\d*', short):
                raise ValueError('use C1, C2, ... for contract IDs')
            cid = self.round_id + ':' + short
            if cid in graph.clauses:
                raise ValueError(f'duplicate contract {cid}')
            graph.clauses[cid] = {
                'kind': 'source',
                'text': contract['text'],
                'round': self.round_id,
                'witness': self._enrich_witness(contract['witness']),
            }

        submitted_reviews = data.get('review', {})
        if missing := sorted(set(required) - submitted_reviews.keys()):
            raise ValueError(f'missing reviews: {missing}. Map each to keep, revise, or retire.')
        review = {}
        for oid, value in submitted_reviews.items():
            decision = value.partition(':')[0].strip()
            if decision not in {'keep', 'revise', 'retire'}:
                raise ValueError(f'{oid}: use keep, revise, or retire')
            review[oid] = decision

        revised, added = set(), set()
        for item in data['items']:
            oid = item['id']
            previous = oid in self.graph.obligations and not self.graph.obligations[oid].get('retired')
            if not previous:
                if not re.fullmatch(r'O[1-9]\d*', oid):
                    raise ValueError('use O1, O2, ... for new obligation IDs')
                oid = self.round_id + ':' + oid
            if oid in revised | added or (not previous and oid in graph.obligations):
                raise ValueError(f'duplicate obligation {oid}')
            supports = []
            for edge in item['supports']:
                if not isinstance(edge, list) or not edge:
                    raise ValueError('each support must be a nonempty list')
                resolved = sorted({self.round_id + ':' + p if re.fullmatch(r'C[1-9]\d*', p) else p for p in edge})
                if any(
                    p not in graph.clauses or graph.clauses[p]['kind'] == 'context'
                    or graph.clauses[p].get('superseded_by')
                    for p in resolved
                ):
                    raise ValueError(f'invalid or superseded premise in {resolved}')
                if resolved not in supports:
                    supports.append(resolved)
            if not supports or (not previous and not any(current.intersection(e) for e in supports)):
                raise ValueError(f'{oid} needs active support involving a current premise')
            witnesses = [self._enrich_witness(w) for w in item['witnesses']]
            if not witnesses or not item['behavior'].strip():
                raise ValueError(f'{oid} needs behavior and source witnesses')
            graph.put(oid, {
                'behavior': item['behavior'],
                'supports': supports,
                'witnesses': witnesses,
                'status': 'planned',
                'reviewed_round': self.round_id,
            })
            (revised if previous else added).add(oid)

        if not added and not revised:
            raise ValueError('plan at least one obligation implementing this round')
        for oid, decision in review.items():
            if oid not in self.graph.obligations or self.graph.obligations[oid].get('retired'):
                raise ValueError(f'unknown active prior obligation {oid}')
            ob = graph.obligations[oid]
            if (decision == 'revise') != (oid in revised):
                raise ValueError(f'{oid}: revise requires an updated item with the old ID')
            live = graph.live_supports(ob)
            if decision == 'keep' and not live:
                raise ValueError(f'{oid} has no live support; revise or retire')
            if decision == 'retire':
                if live:
                    raise ValueError(f'{oid} still has an independent live support')
                graph.put(oid, {**ob, 'retired': True, 'reviewed_round': self.round_id})
        if revised - review.keys():
            raise ValueError('every revised item needs a review decision')

        planned = (prior_plan | added | review.keys()) - {oid for oid, act in review.items() if act == 'retire'}
        covered = set().union(*(
            current.intersection(edge) for oid in planned for edge in graph.live_supports(graph.obligations[oid])
        ))
        if missing := current - covered:
            raise ValueError(f'No planned behavior for current issue clauses: {sorted(missing)}')

        self.graph = graph
        self.current = current
        self.plan_ids = planned
        self.mutated_plan_ids |= (added | revised)
        self.planned = True
        self.review_tree = None

        result = {'verify_after_edits': sorted(self.plan_ids), 'review': review}
        joint_supports = {oid: edges for oid in sorted(self.plan_ids) if (edges := graph.joint_issue_supports(oid))}
        if joint_supports:
            result['joint_issue_supports'] = joint_supports

        if self.mode == 'GRAPH':
            cur_witnesses = [
                w for oid in (added | revised) for w in graph.obligations[oid]['witnesses']
            ] + [
                cl['witness'] for cl in graph.clauses.values()
                if cl['round'] == self.round_id and cl['kind'] == 'source'
            ]
            history = graph.active_historical(self.round_id)
            ranked = rank_interaction_hypotheses(
                self.source, self.call_graph, cur_witnesses, history, max_results=3
            )
            self.interaction_hypotheses = ranked
            cur_scopes = witness_scopes(self.source, cur_witnesses)
            self.reentry_probes = detect_reentry_paths(self.source, self.call_graph, cur_scopes, limit=3)
            if ranked:
                result['verify_after_edits'] = sorted(self.plan_ids | ranked.keys())
                result['interaction_hypotheses'] = {
                    oid: {
                        'score': info['score'],
                        'reasons': info['reasons'],
                        'behavior': info['record']['behavior'][:220],
                        'consumer_sites': info['consumer_sites'],
                        'supporting_issue_quotes': {
                            cid: graph.clauses[cid]['quote']
                            for edge in graph.live_supports(info['record'])
                            for cid in edge
                            if graph.clauses[cid]['kind'] == 'issue'
                        },
                    }
                    for oid, info in ranked.items()
                }
            if self.reentry_probes:
                result['reentry_probes'] = self.reentry_probes

        self.emit('plan', {**result, 'state': graph.snapshot()})
        return result

    def _compute_changed_scopes(self, base_files, new_files, paths):
        """Return (ranges_by_path, changed_scopes) for non-doc/non-test changed files."""
        ranges_by_path = {}
        changed_scopes = set()
        for path in paths:
            if is_doc_path(path) or is_test_path(path):
                continue
            ranges = changed_line_ranges(base_files.get(path, ''), new_files.get(path, ''))
            if ranges:
                ranges_by_path[path] = ranges
                for sc in self.source.scopes_overlapping(path, ranges):
                    changed_scopes.add((path, sc))
        return ranges_by_path, changed_scopes

    def _scope_affected_history(self, ranges_by_path, changed_scopes):
        """Return dict {oid: [reasons]} of historical obligations genuinely impacted by the diff."""
        affected = {}
        history = self.graph.active_historical(self.round_id)
        reachable = self.call_graph.reachable_scopes(changed_scopes, max_hops=1) if (self.call_graph and changed_scopes) else {}
        shared_state = self.call_graph.shared_state_scopes(changed_scopes) if (self.call_graph and changed_scopes) else {}

        for oid, record in history.items():
            reasons = []
            h_scopes = witness_scopes(self.source, record.get('witnesses', ()))
            for w in record.get('witnesses', ()):
                p = w.get('path')
                if p in ranges_by_path:
                    if not self.source.witness_exists(w):
                        reasons.append(f'stale-witness:{p}')
                    elif self.source.witness_overlaps_ranges(w, ranges_by_path[p]):
                        reasons.append(f'hunk-overlap:{p}')
            for hs in sorted(h_scopes):
                if hs in changed_scopes:
                    reasons.append(f'changed-scope:{hs[0]}:{hs[1]}')
                elif hs in reachable:
                    hops, direction, via = reachable[hs]
                    reasons.append(f'call-{direction}-{hops}hop:{via[1]}->{hs[1]}')
                elif hs in shared_state:
                    reasons.append(f'shared-state:self.{",".join(shared_state[hs][:2])}')
            if oid in self.interaction_hypotheses:
                reasons.extend(self.interaction_hypotheses[oid]['reasons'])
            if reasons:
                affected[oid] = list(dict.fromkeys(reasons))
        return affected

    def _run_auto_replay(self, candidate_ids, tree):
        """Automatically replay saved regression commands for non-hypothesis historical items."""
        replayed = {}
        cleared = set()
        failed = set()
        for oid in sorted(candidate_ids):
            if len(replayed) >= 10:
                break
            if oid in self.mutated_plan_ids or oid in self.interaction_hypotheses:
                continue
            rec = self.graph.obligations.get(oid, {})
            cmd = (rec.get('receipt') or {}).get('command')
            if not cmd:
                continue
            try:
                res = self.workspace.check(cmd)
                after_tree, _ = self.workspace.snapshot()
                ok = res.get('returncode') == 0 and after_tree == tree
                rc = res.get('returncode')
            except Exception:
                ok = False
                rc = -1
            replayed[oid] = {'passed': ok, 'returncode': rc, 'command': cmd}
            if ok:
                cleared.add(oid)
                self.graph.put(oid, {**rec, 'status': 'public_check_passed', 'reviewed_round': self.round_id})
            else:
                failed.add(oid)
        return replayed, cleared, failed

    def diff(self, _):
        if not self.planned:
            raise ValueError('patch review needs an accepted plan.')
        tree, paths = self.workspace.snapshot()
        if tree != self.review_tree:
            prev_files = self.prev_review_files
            self.refresh_source(tree)
            self.review_tree = tree
            self.prev_review_files = dict(self.source.files)

            ranges_by_path, changed_scopes = self._compute_changed_scopes(
                self.baseline_files, self.source.files, paths
            )

            # Incremental invalidation: if we already verified some obligations in this round,
            # only invalidate those whose scopes changed since the previous diff snapshot!
            if prev_files is not None and self.verified_in_round:
                inc_ranges, inc_scopes = self._compute_changed_scopes(prev_files, self.source.files, paths)
                inc_reach = self.call_graph.reachable_scopes(inc_scopes, max_hops=1) if (self.call_graph and inc_scopes) else {}
                still_valid = set()
                for oid in self.verified_in_round:
                    ob = self.graph.obligations.get(oid, {})
                    o_scopes = witness_scopes(self.source, ob.get('witnesses', ()))
                    touched = any(
                        w.get('path') in inc_ranges and (
                            not self.source.witness_exists(w)
                            or self.source.witness_overlaps_ranges(w, inc_ranges[w['path']])
                        )
                        for w in ob.get('witnesses', ())
                    ) or bool(o_scopes & inc_scopes) or bool(o_scopes & inc_reach.keys())
                    if not touched:
                        still_valid.add(oid)
                self.verified_in_round = still_valid

            affected = {}
            reentry = {}
            if self.mode == 'GRAPH':
                affected = self._scope_affected_history(ranges_by_path, changed_scopes)
                # Keep interaction_hypotheses strictly bounded to top 3 by score
                if not self.interaction_hypotheses:
                    cur_witnesses = [
                        w for oid in self.plan_ids for w in self.graph.obligations[oid]['witnesses']
                    ]
                    history = self.graph.active_historical(self.round_id)
                    self.interaction_hypotheses = rank_interaction_hypotheses(
                        self.source, self.call_graph, cur_witnesses, history, max_results=3
                    )
                for oid, info in self.interaction_hypotheses.items():
                    affected.setdefault(oid, []).extend(info['reasons'])
                reentry = detect_reentry_paths(self.source, self.call_graph, changed_scopes, limit=3)
                if reentry:
                    self.reentry_probes = reentry

            all_due = (set(self.plan_ids) | set(affected)) - self.verified_in_round

            # Auto-replay pure historical regression checks (zero LLM turns!)
            self.auto_replayed = {}
            self.failed_replays = set()
            if self.mode == 'GRAPH' and self.auto_replay:
                replayed, cleared, failed = self._run_auto_replay(all_due, tree)
                self.auto_replayed = replayed
                self.failed_replays = failed
                all_due -= cleared
                self.verified_in_round |= cleared

            self.pending = all_due
            result = {
                'snapshot': tree,
                'changed_paths': paths,
                'changed_scopes': [f'{p}:{s}' for p, s in sorted(changed_scopes)],
                'graph_triggers': affected,
                'auto_replayed': self.auto_replayed,
                'failed_replays': sorted(self.failed_replays),
                'pending': {oid: self.graph.obligations[oid] for oid in sorted(self.pending)},
            }
            if self.reentry_probes:
                result['reentry_probes'] = self.reentry_probes
            hyp_quotes = {
                oid: {
                    cid: self.graph.clauses[cid]['quote']
                    for edge in self.graph.live_supports(self.graph.obligations[oid])
                    for cid in edge
                    if cid in self.graph.clauses and self.graph.clauses[cid]['kind'] == 'issue'
                }
                for oid in sorted(self.pending)
                if oid in self.interaction_hypotheses
            }
            if hyp_quotes:
                result['interaction_issue_quotes'] = hyp_quotes
            self.emit('patch_review', result)
            return result
        return {'snapshot': tree, 'changed_paths': paths, 'pending': sorted(self.pending)}

    def verify(self, data):
        before = self.diff({})
        command = data['command']
        control_command = data.get('control_command')
        marker = data.get('control_failure_marker')
        if not command.strip() or (control_command is not None and not control_command.strip()):
            raise ValueError('provide a runnable check')
        if marker is not None and (control_command is None or not isinstance(marker, str) or not marker.strip()):
            raise ValueError('control_failure_marker requires a control_command and nonempty assertion text')
        batched = 'items' in data
        items = data['items'] if batched else [data]
        if not isinstance(items, list) or not items:
            raise ValueError('provide a nonempty list of verification items')
        ids = [item['id'] for item in items]
        if len(set(ids)) != len(ids):
            raise ValueError('each behavior may appear only once in a check')

        records = []
        for item in items:
            oid = item['id']
            if oid not in self.pending:
                raise ValueError(f'{oid} is not awaiting review')
            witnesses = [self._enrich_witness(w) for w in item['witnesses']]
            if not witnesses or not item['observation'].strip():
                raise ValueError('provide witnesses and causal observation')
            counterexample = item.get('counterexample', '').strip()
            if not counterexample:
                raise ValueError('provide counterexample')
            interaction = None
            if oid in self.interaction_hypotheses:
                inter = item.get('interaction', {})
                clause = inter.get('clause')
                scenario = inter.get('scenario', '').strip()
                if clause not in self.current or not scenario:
                    raise ValueError('interaction_hypothesis requires interaction.clause and interaction.scenario')
                if self.mode == 'GRAPH' and float(self.budget_fn() or 0.0) < 0.70:
                    cmd_norm = command.strip()
                    probe_names = [p.get('scope', '') for p in (self.reentry_probes or {}).values() if p.get('scope')]
                    probe_hint = ', '.join(probe_names[:3]) if probe_names else 'shared call/lifecycle path'
                    if cmd_norm in self.prior_receipt_commands:
                        raise ValueError(
                            f'{oid} is an interaction hypothesis: do NOT reuse prior-round check {cmd_norm!r}. '
                            f'Write a NEW joint test script combining the current round feature AND {oid} together '
                            f'(exercising {probe_hint} with depth/hop >= 2) and run it via ioi verify.'
                        )
                    if cmd_norm in self.current_only_commands:
                        raise ValueError(
                            f'{oid} is an interaction hypothesis and cannot be rubber-stamped by reusing '
                            f'current-round-only check {cmd_norm!r}. Write a dedicated JOINT test script '
                            f'(e.g. /tmp/test_joint_interaction.py) that exercises BOTH this round\'s new feature '
                            f'AND {oid}\'s historical contract together across {probe_hint} (depth/hop >= 2).'
                        )
                interaction = {'clause': clause, 'scenario': scenario}
            records.append((witnesses, counterexample, interaction))

        result = self.workspace.check(command)
        result = {**result, 'output': result['output'][-4000:]}
        tree, paths = self.workspace.snapshot()
        passed = result['returncode'] == 0 and tree == self.review_tree
        control = None
        if passed and control_command is not None:
            ctrl_res = self.workspace.check(control_command)
            control = {'command': control_command, 'result': {**ctrl_res, 'output': ctrl_res['output'][-4000:]}}
            tree, paths = self.workspace.snapshot()
            passed = tree == self.review_tree
            if marker is not None:
                matched = ctrl_res['returncode'] > 0 and marker in ctrl_res['output']
                control.update(expected_failure_marker=marker, matched_failure=matched)
                passed = passed and matched

        receipts = []
        for item, (witnesses, counterexample, interaction) in zip(items, records):
            oid = item['id']
            receipt = {
                'id': oid,
                'snapshot': tree,
                'passed': passed,
                'command': command,
                'observation': item['observation'],
                'counterexample': counterexample,
                'result': result,
            }
            if interaction is not None:
                receipt['interaction'] = interaction
            if control is not None:
                receipt['control'] = control
            if passed:
                ob = self.graph.obligations[oid]
                surviving = [w for w in ob['witnesses'] if self.source.witness_exists(w)]
                evidence = list({(w['path'], w['quote']): w for w in surviving + witnesses}.values())
                self.graph.put(oid, {
                    **ob,
                    'witnesses': evidence,
                    'status': 'public_check_passed',
                    'reviewed_round': self.round_id,
                    'receipt': receipt,
                })
                self.pending.discard(oid)
                self.failed_replays.discard(oid)
                self.verified_in_round.add(oid)
            self.emit('verify', receipt)
            receipts.append(receipt)
        if passed and all(oid.startswith(self.round_id + ':') for oid in ids):
            self.current_only_commands.add(command.strip())
        if not batched:
            return receipts[0]
        return {
            'snapshot': tree,
            'passed': passed,
            'result': result,
            'receipts': [{'id': r['id'], 'passed': r['passed']} for r in receipts],
        }

    def unresolved(self, data):
        self.diff({})
        oid, reason = data['id'], data['reason']
        if oid not in self.pending or not reason.strip():
            raise ValueError('select a pending obligation and provide a concrete blocker')
        rec = self.graph.obligations[oid]
        self.graph.put(oid, {
            **rec,
            'status': 'unresolved',
            'reviewed_round': self.round_id,
            'receipt': {'snapshot': self.review_tree, 'reason': reason},
        })
        self.pending.discard(oid)
        self.failed_replays.discard(oid)
        self.verified_in_round.add(oid)
        self.emit('unresolved', data)
        return {'recorded': oid}

    def command(self, content):
        verb, _, raw = content.partition(' ')
        if verb == 'invalid_payload':
            raise ValueError(json.loads(raw or '{}').get('reason', 'Send a JSON object in payload.'))
        if verb not in {'memory', 'search', 'seed', 'plan', 'extend', 'diff', 'verify', 'unresolved'}:
            raise ValueError('unknown controller command')
        return getattr(self, verb)(json.loads(raw or '{}'))

    def _run_pre_submit_regression_net(self, tree):
        """0-turn safety net: replay up to 10 unique historical receipt commands across all prior rounds."""
        history = self.graph.active_historical(self.round_id)
        cmd_to_oids = {}
        for oid, rec in sorted(history.items()):
            if oid in self.verified_in_round or oid in self.auto_replayed:
                continue
            cmd = ((rec.get('receipt') or {}).get('command') or '').strip()
            if not cmd:
                continue
            cmd_to_oids.setdefault(cmd, []).append(oid)
        failed_oids = []
        failed_details = {}
        for cmd, oids in list(cmd_to_oids.items())[:10]:
            try:
                res = self.workspace.check(cmd)
                after_tree, _ = self.workspace.snapshot()
                ok = res.get('returncode') == 0 and after_tree == tree
                out = (res.get('output') or '')[-600:]
            except Exception as exc:
                ok = False
                out = str(exc)[:300]
            if not ok:
                for oid in oids:
                    failed_oids.append(oid)
                    self.pending.add(oid)
                    self.failed_replays.add(oid)
                failed_details[cmd] = {'oids': oids, 'output': out}
            else:
                for oid in oids:
                    self.verified_in_round.add(oid)
        self.regression_net_tree = tree
        if failed_oids:
            self.emit('regression_net_caught', {'failed_oids': sorted(failed_oids), 'details': failed_details})
        return sorted(failed_oids)

    def submission_blocker(self):
        if not self.planned:
            return 'Complete the seed and plan phases before submitting.'
        self.diff({})
        elapsed_frac = float(self.budget_fn() or 0.0)
        if not self.pending:
            if (
                self.mode == 'GRAPH'
                and self.auto_replay
                and elapsed_frac < 0.80
                and self.regression_net_tree != self.review_tree
            ):
                caught = self._run_pre_submit_regression_net(self.review_tree)
                if caught:
                    return (
                        f'Pre-submit regression net caught broken historical check(s): {caught}. '
                        'Fix the regression and re-verify before submitting.'
                    )
            return None
        # Budget-aware guard: after 75% budget elapsed, waive non-critical historical items
        # so the agent can cleanly submit current-round work + any failed replays!
        if elapsed_frac >= 0.75:
            critical = {
                oid for oid in self.pending
                if oid.startswith(self.round_id + ':') or oid in self.failed_replays
            }
            waived = sorted(self.pending - critical)
            if waived:
                self.emit('budget_waiver', {'elapsed_fraction': round(elapsed_frac, 3), 'waived': waived})
            if not critical:
                return None
            return f'Critical patch review pending for {sorted(critical)} (budget guard active).'
        return f'Patch review pending for {sorted(self.pending)}. Run ioi diff and verify or report a blocker.'
