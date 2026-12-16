"""Language-neutral, versioned support hypergraph with scope-aware indexing (v4)."""
from collections import defaultdict


class ObligationGraph:
    def __init__(self, state=None):
        state = state or {}
        self.clauses = dict(state.get('clauses', {}))
        self.obligations = dict(state.get('obligations', {}))
        self.by_clause = defaultdict(set)
        self.by_path = defaultdict(set)
        self.by_scope = defaultdict(set)
        for oid, obligation in self.obligations.items():
            self.index(oid, obligation)

    def index(self, oid, obligation):
        if obligation.get('retired'):
            return
        for support in obligation.get('supports', ()):
            for source in support:
                self.by_clause[source].add(oid)
        for witness in obligation.get('witnesses', ()):
            path = witness.get('path')
            if path:
                self.by_path[path].add(oid)
                scope = witness.get('scope')
                if scope:
                    self.by_scope[(path, scope)].add(oid)

    def live_supports(self, obligation):
        return [
            edge for edge in obligation.get('supports', ())
            if all(
                source in self.clauses and not self.clauses[source].get('superseded_by')
                for source in edge
            )
        ]

    def joint_issue_supports(self, oid):
        return [
            edge for edge in self.live_supports(self.obligations[oid])
            if len({
                self.clauses[source]['round']
                for source in edge
                if self.clauses[source]['kind'] == 'issue'
            }) > 1
        ]

    def active_historical(self, round_id):
        prefix = round_id + ':'
        return {
            oid: record for oid, record in self.obligations.items()
            if not oid.startswith(prefix)
            and not record.get('retired')
            and self.live_supports(record)
        }

    def affected(self, sources, paths=(), scopes=()):
        """Return obligations triggered by premises, scopes (preferred), or file paths."""
        selected = defaultdict(list)
        for source in sorted(set(sources)):
            for oid in sorted(self.by_clause.get(source, ())):
                selected[oid].append(f'premise:{source}')
        for path, scope in sorted(set(scopes)):
            for oid in sorted(self.by_scope.get((path, scope), ())):
                selected[oid].append(f'scope:{path}:{scope}')
        for path in sorted(set(paths)):
            for oid in sorted(self.by_path.get(path, ())):
                selected[oid].append(f'witness:{path}')
        return dict(selected)

    def put(self, oid, obligation):
        if oid in self.obligations:
            for ids in self.by_clause.values():
                ids.discard(oid)
            for ids in self.by_path.values():
                ids.discard(oid)
            for ids in self.by_scope.values():
                ids.discard(oid)
        self.obligations[oid] = obligation
        self.index(oid, obligation)

    def snapshot(self):
        return {'clauses': self.clauses, 'obligations': self.obligations}
