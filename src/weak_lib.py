"""Rich-dependency existence evaluator for openSUSE weak deps (P196).

Semantics (PROTOCOL.md, corrected at r1 review): dead atoms (absent from
the resolution universe) are forced False, live atoms are free; an entry
is satisfiable iff some assignment makes it true.

Operators (RPM rich dependencies):
  and / with    = AND
  or            = OR
  without       = AND NOT
  not           = NOT
  A if B        = B -> A
  A if B else C = (B and A) or ((not B) and C)
  A unless B    = (not B) -> A  (= A or B)
  A unless B else C = (B and C) or ((not B) and A)

r1 fixes: `if` was approximated as AND, which is stricter than
implication (conservative toward UNSAT, inflating F -- the opposite of
the protocol's stated direction). `unless` was missing and fell into
the malformed fallback. Version constraints inside rich expressions
(`(foo >= 1.0 and bar)`, `(foo = 7.1 and bar)`) broke the parse and
also fell into the fallback, masking dead atoms; comparator+version
tokens are now stripped (versions ignored for existence, per protocol).
Capability atoms with parenthesised suffixes (`libfoo.so.1()(64bit)`,
`foo(x86-64)`, `modalias(pci:...)`) are single atoms; previously
`libfoo.so.1()(64bit)` split into `libfoo.so.1()` + `(64bit)`, and the
dead plain atom `64bit` wrongly counted as genuine.

Conditional rot: a dead plain target in the triggered branch of
`A if B` / `A unless B` / `A if B else C` / `A unless B else C`
leaves the entry satisfiable (the condition can be avoided) yet the
target silently never arrives when the condition holds. Reported
separately via conditional_dead_plain(), not folded into the
preregistered unsatisfiable-entry headline. r2: a dead plain atom
masked by a live alternative in the same branch (`(dead or foo) if
bar`) is not conditional rot; dead OR alternatives with no live
cover count both (minimal-subset check, r6). Version
constraints may also be written unspaced (`foo>=1.0`); comparator+version is stripped either
way (versions ignored for existence), so a version marker never
becomes part of a dead plain atom.

No eval(): recursive-descent parser, AST evaluated exactly by
backtracking search (r3: the old >16-atom guard and malformed-parse
fallback both returned bool(live), which can mask an unsatisfiable
entry; neither shortcut remains). Comparator stripping only removes a
comparator at parenthesis depth 0 following an atom, so a capability
atom such as foo(bar>=1) is never truncated to foo(bar, and a suffix
after a capability (user(nobody)-32bit) stays attached instead of
leaking a plain -32bit atom (r3).

r5 fail-closed hardening: every expression goes through the parser
(no single-atom shortcut, so unbalanced parentheses around one atom
fail closed); a leading/operator-adjacent spaced comparator never
eats the following atom; comparator residue (bare spaced comparator,
double unspaced comparator) is malformed, fails closed, and is never
reported as a dead plain atom.

r6: comparator-like residue also covers ==, <>, !, ~>, split
comparators (> =), attached residue (>=1 after an operator, ==1,
foo>=1<2, foo<>bar) and the stranded atom/version token after any
residue; none of those leak as dead plain atoms, and a juxtaposed
atom after a stripped version constraint is likewise stranded.
Conditional masked check uses minimal plain subsets: a dead plain
atom counts iff it belongs to some minimal set of dead plain atoms
whose revival (with non-plain dead atoms free, since modalias/
namespace/file atoms may resolve in the solver) makes the triggered
branch satisfiable. That keeps (dead or foo) masked, while
(dead or dead2) and (dead and dead2) both count both atoms; the
r5 per-atom test wrongly masked every OR alternative by assuming
all other dead atoms live at once.

r8: empty comparator RHS (foo>=, foo>=!) and attached ! residue
(foo!, !foo) fail closed without leaking plain atoms; a comparator
after a boolean group ((foo or bar) >= 1) is residue, only a single
(parenthesised) atom may carry a version constraint. Conditional
trigger reachability: a dead atom shared between branch and trigger
conjunction cannot be revived to make its own trigger fire, and a
dead non-plain trigger counts only for solver-native modalias/
packageand atoms, not file/soname/namespace triggers.

r9: conditional collect is a two-assignment check sharing one
live/non-plain assignment: the context must hold in reality (dead
plain atoms False, so a shared branch/trigger conjunction such as
(dead if (dead and foo)) cannot fire, while (dead if ((dead and
foo) or bar)) can via bar), the branch must not already be
satisfiable in reality under the context (masked), and a minimal
revival set must make branch and context hold together (so a
tautology trigger counts only in a genuinely required branch, and
(dead if not dead) never counts: revival breaks its own trigger).
Spaced comparator RHS with embedded comparator residue
(foo >= 1<2) fails closed; mixed spacing foo>= 1 is one valid
version constraint. Modalias/packageand atoms are excluded from
the genuine headline, but a dead modalias/packageand trigger is
solver-native reachable for conditional rot; file/soname/namespace
dead triggers are not.

r10: conditional detection is syntax-invariant under DeMorgan /
implication rewriting (not (foo and not dead) == (not foo or dead)
== (dead if foo)), and a same-trigger duplicate branch
((dead if foo) or (dead if foo), likewise and) counts: a sibling
conditional branch containing the same dead plain target is not a
masking alternative. Packageand framing: packageand(a:b) is a
conjunction trigger, not a dead atom -- it is reachable only when
every component is live; a dead component (packageand(foo:dead))
makes the trigger unreachable, in context and as a branch mask.

r12: conditional detection is a root-pivotal witness (trigger
holds in reality and revival, root entry False in reality and
True after a minimal dead-plain revival, and no subset of the
available positive alternatives can be installed instead to
satisfy the root under the trigger). This replaces the
branch/context sibling heuristics: tautology self-masking
((dead if foo) or ((dead or foo) if bar)) no longer counts,
compound DeMorgan conditions ((not foo and not bar) or dead)
count, without/not siblings no longer block via forced-available
atoms, sibling search is root-wide, and OR/ite conditional
siblings count jointly while live OR/ite alternatives mask.

r13: syntax invariance also covers the DNF ite expansion
((foo and dead) or ((not foo) and bar)) == (dead if foo else
bar) in either OR order, negated-without DeMorgan writings
(not (foo without dead) == (dead if foo)), and OR commutativity
of the negative condition side. Non-plain branch atoms: only
solver-native modalias / all-live packageand are free in a
branch (they mask an OR alternative and do not block an AND
branch); dead file/soname/namespace branch atoms are False
(they neither mask nor satisfy), matching trigger reachability.

r15: != is not an RPM comparator anywhere (evaluator as well as
is_strict_token): foo!=1 / foo != 1 is comparator residue and
fails closed (0 entry occurrences in frame). packageand must be
well-formed packageand(comp(:comp)*) with non-empty components;
a truncated/empty packageand( / packageand() is not solver-native
reachable by vacuous all([]). Conditional available alternatives
are live/native atoms with a positive outside-condition
occurrence, even if they also occur negatively or in a condition
elsewhere (a redundant (baz if foo) conjunct no longer unmasks
((dead or foo) if bar)); monotone alternatives (positive only)
are all-installed, mixed-role alternatives get an exact subset
installation check. Role-changing rewrites still differ by
design: (dead unless foo) / (dead if not foo) counts, the same
truth function written (foo or dead) masks, because in the first
foo is the observed condition and in the second an installable
target. envs3 pruning: non-candidate dead plain atoms are False
in the revival environment too (they were left unassigned, which
defeated three-valued pruning), the search AST is simplified
(tautology/contradiction/absorption), and an all-False revival
branch is pruned immediately.

r7: a chained comparator (foo >= 1 <= 2, in any spacing, including
after a parenthesised versioned atom) is residue and fails closed;
only the first comparator+version is stripped. Conditional masked
checks are context-aware: shared atoms and nested conditionals are
evaluated under the trigger/sibling constraints that must hold for
the branch to be required, so ((dead or not foo) if foo) counts,
while ((dead and not foo) if foo), ((dead if not foo) if foo) and
((dead if foo) or foo) do not. Dead atoms in condition position
are not conditional targets.
"""
import re

OPS = {'and', 'or', 'not', 'with', 'without', 'if', 'else', 'unless'}
COMPARATORS = {'>=', '<=', '>', '<', '='}
_TOKEN_RE = re.compile(r'\(|\)|[^\s()]+(?:\([^()]*\)[^\s()]*)*')


_VALID_ATTACHED = re.compile(r'^(?:>=|<=|>|<|=)[^<>=!]+$')
_COMPARATOR_LIKE = re.compile(r'^[<>=!~]+(?:[^<>=!~].*)?$')


def _is_comparator_like(tok):
    """Standalone comparator/residue token: >=, ==, <>, !, ~>, >=1,
    ==1. A comparator inside capability parentheses is not depth 0
    and never reaches here as a standalone token."""
    if tok.startswith('!'):
        return True
    return bool(_COMPARATOR_LIKE.match(tok)) and (
        any(c in tok for c in '<>=') or tok in ('!', '~'))


def _rhs_embedded_residue(tok):
    """Version RHS token carrying embedded comparator residue at
    parenthesis depth 0 (1<2, 1<=2, a=b, !1): not a version."""
    depth = 0
    for ch in tok:
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        elif depth == 0 and ch in '<>=!':
            return True
    return False


def _split_unspaced_version(tok):
    """Split an unspaced version constraint (foo>=1.0) only when the
    comparator sits at parenthesis depth 0 after a non-empty atom.
    Capability atoms containing a comparator inside parentheses
    (foo(bar>=1), modalias(...)) are single atoms, never truncated.
    A valid single comparator (empty or non-numeric RHS included,
    foo>= / foo=de) is stripped; invalid residue (foo>=1<2,
    foo==1, foo<>bar) stays as a separate residue token after the
    atom, so the atom is kept and the residue fails closed without
    leaking a dead plain atom."""
    depth = 0
    for i, ch in enumerate(tok):
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        elif depth == 0 and (ch in '<>='
                             or (ch == '~' and tok[i + 1:i + 2] == '>')):
            if i == 0:
                return [tok]  # standalone residue, handled by caller
            rest = tok[i:]
            if _VALID_ATTACHED.match(rest):
                return [tok[:i]]
            return [tok[:i], rest]
        elif depth == 0 and ch == '!':
            if i == 0:
                return [tok]
            return [tok[:i], tok[i:]]
    return [tok]


def parts_of(expr):
    """Tokenize, keeping capability suffixes attached to their atom and
    stripping version constraints (comparator + version) inside rich
    expressions. Versions are ignored for existence (protocol)."""
    toks = _TOKEN_RE.findall(expr)
    out = []
    i = 0
    # r7 chained comparators: after one comparator+version has been
    # stripped, an immediately following comparator (any spacing) is
    # residue, not a second version constraint. closed_version does
    # the same after a parenthesised group that contained a stripped
    # version constraint: ((foo >= 1) <= 2) fails closed, while the
    # single constraint in (foo) >= 1.0 stays valid.
    just_version = False
    closed_version = False
    closed_boolean = False
    paren_stack = []
    last_close = False
    while i < len(toks):
        tok = toks[i]
        prev_atom = bool(out) and out[-1] not in OPS \
            and out[-1] != '(' and not _is_comparator_like(out[-1])
        chained = just_version or closed_version or closed_boolean
        if tok == '(':
            out.append(tok)
            paren_stack.append([False, False])
            just_version = closed_version = closed_boolean = False
            last_close = False
            i += 1
            continue
        if tok == ')':
            out.append(tok)
            popped = paren_stack.pop() if paren_stack else [False, False]
            closed_version = popped[0] or (closed_version and last_close)
            closed_boolean = popped[1] or (closed_boolean and last_close)
            if paren_stack:
                paren_stack[-1][0] = paren_stack[-1][0] or popped[0]
                paren_stack[-1][1] = paren_stack[-1][1] or popped[1]
            just_version = False
            last_close = True
            i += 1
            continue
        if tok in COMPARATORS:
            # Strip comparator+version only after an atom/')' and
            # only if a version token (numeric or named, e.g.
            # pattern() = x11) follows. A leading, operator-adjacent,
            # bare or trailing comparator (>= foo, foo >=, foo >= and
            # bar) stays as residue, so the parser fails closed
            # instead of the comparator eating the next operator/atom.
            if (prev_atom and not chained
                    and i + 1 < len(toks) and toks[i + 1] not in OPS
                    and toks[i + 1] not in ('(', ')')
                    and not _is_comparator_like(toks[i + 1])
                    and not _rhs_embedded_residue(toks[i + 1])):
                just_version = True
                closed_version = closed_boolean = last_close = False
                if paren_stack:
                    paren_stack[-1][0] = True
                i += 2
                continue
            out.append(tok)
            just_version = closed_version = closed_boolean = False
            last_close = False
            i += 1
            continue
        if _is_comparator_like(tok):
            # Attached comparator+version after an atom (foo >=1.0)
            # is a valid version constraint; anything else (==, <>,
            # !, ~>, leading >=1) is residue.
            if (prev_atom and not chained
                    and _VALID_ATTACHED.match(tok) and len(tok) > 1):
                just_version = True
                closed_version = closed_boolean = last_close = False
                if paren_stack:
                    paren_stack[-1][0] = True
                i += 1
                continue
            out.append(tok)
            just_version = closed_version = closed_boolean = False
            last_close = False
            i += 1
            continue
        if tok in OPS and paren_stack:
            paren_stack[-1][1] = True
        split = _split_unspaced_version(tok)
        # Mixed spacing foo>= 1: comparator attached to the atom,
        # version spaced. One valid constraint, stripped whole;
        # embedded residue in the spaced RHS (foo>= 1<2) or a
        # juxtaposed atom (foo bar>= 1) stays residue.
        if (len(split) == 2 and split[1] in COMPARATORS
                and not chained
                and (not out or out[-1] in OPS or out[-1] == '(')
                and i + 1 < len(toks) and toks[i + 1] not in OPS
                and toks[i + 1] not in ('(', ')')
                and not _is_comparator_like(toks[i + 1])
                and not _rhs_embedded_residue(toks[i + 1])):
            out.append(split[0])
            just_version = True
            if paren_stack:
                paren_stack[-1][0] = True
            closed_version = closed_boolean = last_close = False
            i += 2
            continue
        out.extend(split)
        # foo>=1.0 split to [foo]: a version constraint was stripped,
        # so a following comparator is chained residue (foo>=1 <= 2).
        just_version = len(split) == 1 and split[0] != tok
        if just_version and paren_stack:
            paren_stack[-1][0] = True
        closed_version = closed_boolean = last_close = False
        i += 1
    return out


class _Parser:
    def __init__(self, toks):
        self.toks = toks
        self.i = 0

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else None

    def take(self):
        t = self.peek()
        self.i += 1
        return t

    def parse(self):
        node = self.parse_cond()
        if self.i != len(self.toks):
            raise ValueError('trailing tokens')
        return node

    def parse_cond(self):
        node = self.parse_or()
        if self.peek() == 'if':
            self.take()
            cond = self.parse_or()
            if self.peek() == 'else':
                self.take()
                return ('ite', cond, node, self.parse_cond())
            return ('implies', cond, node)
        if self.peek() == 'unless':
            self.take()
            cond = self.parse_or()
            if self.peek() == 'else':
                self.take()
                # A unless B else C: B -> C, (not B) -> A.
                return ('ite', cond, self.parse_cond(), node)
            return ('unless', node, cond)
        return node

    def parse_or(self):
        node = self.parse_and()
        while self.peek() == 'or':
            self.take()
            node = ('or', node, self.parse_and())
        return node

    def parse_and(self):
        node = self.parse_unary()
        while self.peek() in ('and', 'with', 'without'):
            op = self.take()
            rhs = self.parse_unary()
            # r23: keep `without` as its own AST node. Expanding
            # it to and/not at parse time erased the target role
            # in not (cond without dead), which then flattened
            # to a role-changing OR-writing and masked dead.
            node = ('without', node, rhs) if op == 'without' \
                else ('and', node, rhs)
        return node

    def parse_unary(self):
        t = self.peek()
        if t == 'not':
            self.take()
            return ('not', self.parse_unary())
        if t == '(':
            self.take()
            node = self.parse_cond()
            if self.take() != ')':
                raise ValueError('missing )')
            return node
        if t is None or t in OPS or t == ')':
            raise ValueError(f'unexpected {t!r}')
        self.take()
        return ('atom', t)


def _atoms(node, acc=None):
    if acc is None:
        acc = []
    if node[0] == 'atom':
        acc.append(node[1])
    elif node[0] == 'const':
        pass
    else:
        for child in node[1:]:
            _atoms(child, acc)
    return acc


def _eval3(node, env):
    """Three-valued evaluation: True/False if decided under the
    partial assignment env, else None."""
    kind = node[0]
    if kind == 'const':
        return node[1]
    if kind == 'atom':
        return env.get(node[1])
    if kind == 'not':
        v = _eval3(node[1], env)
        return None if v is None else not v
    if kind == 'and':
        vals = [_eval3(c, env) for c in node[1:]]
        if any(v is False for v in vals):
            return False
        return True if all(vals) else None
    if kind == 'or':
        vals = [_eval3(c, env) for c in node[1:]]
        if any(vals):
            return True
        return False if all(v is False for v in vals) else None
    if kind == 'without':
        return _eval3(('and', node[1], ('not', node[2])), env)
    if kind == 'implies':
        return _eval3(('or', ('not', node[1]), node[2]), env)
    if kind == 'unless':
        return _eval3(('or', node[2], node[1]), env)
    if kind == 'ite':
        c = _eval3(node[1], env)
        if c is True:
            return _eval3(node[2], env)
        if c is False:
            return _eval3(node[3], env)
        a, b = _eval3(node[2], env), _eval3(node[3], env)
        return a if a is not None and a == b else None
    raise ValueError(kind)


def _can_be(node, universe, extra_live=frozenset()):
    """Exact satisfiability; dead atoms are forced False.
    No atom-count guard: expressions of any width are
    decided exactly. r28: decided by the specialized SAT
    (branch specialization, component decomposition,
    pure-literal elimination, OR-disjunct SAT), not naive
    free-atom backtracking -- many distinct mixed atoms
    under a shared guard made backtracking enumerate
    2^24 assignments in eval_expr before conditional
    search even started."""
    atoms = list(dict.fromkeys(_atoms(node)))
    env = {a: False for a in atoms
           if a not in universe and a not in extra_live}
    return _sat_specialized(node, env)

def _sat_specialized(node, env):
    """Exact SAT of node under partial env (atoms absent from
    env free), by branch specialization + component
    decomposition (r24 mixed explosion): substitute env and
    simplify first -- a mixed atom whose negative occurrences
    sit in branches the current assignment satisfies becomes
    positive-only in the specialized AST and its dead pair
    vanishes -- then split top-level AND conjuncts into
    atom-connected components and solve each independently
    (mutual-subset checks over many independent mixed pairs
    no longer enumerate the product of subsets), branching
    on the most frequent remaining atom."""
    def subst(n):
        if n[0] == 'atom':
            return (('const', env[n[1]]) if n[1] in env else n)
        if n[0] == 'const':
            return n
        return (n[0], *[subst(c) for c in n[1:]])

    def solve(n):
        n = _simplify(n)
        if n[0] == 'const':
            return n[1]
        if n[0] == 'or':
            # r27: SAT of a disjunction is SAT of any
            # disjunct; branching over atoms shared across
            # independent disjuncts enumerated their product.
            return any(solve(c) for c in n[1:])
        if n[0] == 'and':
            # Component decomposition over conjuncts.
            children = list(n[1:])
            parent = list(range(len(children)))

            def find(v):
                while parent[v] != v:
                    parent[v] = parent[parent[v]]
                    v = parent[v]
                return v

            seen = {}
            for i, c in enumerate(children):
                for a in set(_atoms(c)):
                    if a in seen:
                        parent[find(i)] = find(seen[a])
                    else:
                        seen[a] = i
            comps = {}
            for i, c in enumerate(children):
                comps.setdefault(find(i), []).append(c)
            if len(comps) > 1:
                return all(solve(c[0] if len(c) == 1
                                 else ('and', *c))
                           for c in comps.values())
        # Pure-literal elimination (r25): an atom occurring
        # only positively/negatively in the specialized AST
        # can be fixed to satisfy those occurrences; without
        # it a top-level OR of independent mixed pairs still
        # branched over every pair.
        pol = {}
        def collect(m, neg=False):
            if m[0] == 'atom':
                pol.setdefault(m[1], set()).add(not neg)
            elif m[0] == 'not':
                collect(m[1], not neg)
            elif m[0] != 'const':
                for c in m[1:]:
                    collect(c, neg)
        collect(n)
        pure = {a: next(iter(ps)) for a, ps in pol.items()
                if len(ps) == 1}
        if pure:
            for a, bit in pure.items():
                n = subst_atom(n, a, bit)
            return solve(n)
        freq = {}
        for a in _atoms(n):
            freq[a] = freq.get(a, 0) + 1
        if not freq:
            return False
        a = max(freq, key=lambda x: (freq[x], x))
        for bit in (True, False):
            sub = _simplify(subst_atom(n, a, bit))
            if solve(sub):
                return True
        return False

    def subst_atom(n, atom, bit):
        if n[0] == 'atom':
            return ('const', bit) if n[1] == atom else n
        if n[0] == 'const':
            return n
        return (n[0], *[subst_atom(c, atom, bit)
                        for c in n[1:]])

    return solve(subst(node))


def _has_comparator_residue(parts):
    return any(_is_comparator_like(tok) for tok in parts)


def _atoms_of_parts(parts):
    """Atoms in target position only. Comparator residue and the
    stranded token/group after it (a version token, or an atom the
    residue would otherwise leak as dead plain, e.g. >= deadpkg,
    foo == deadpkg, foo > = deadpkg, foo >= (1)) are excluded, as
    is a juxtaposed atom after an atom/')' with no operator
    (foo >=1 deadpkg, foo deadpkg): malformed expressions fail
    closed for satisfiability without manufacturing genuine atoms.
    A real dead atom before the residue (deadpkg >=, deadpkg>=1<2)
    is kept."""
    atoms = []
    prev = None
    stranded = False
    skip_depth = 0
    for tok in parts:
        if skip_depth:
            if tok == '(':
                skip_depth += 1
            elif tok == ')':
                skip_depth -= 1
                if not skip_depth:
                    prev = ')'
            continue
        if _is_comparator_like(tok):
            stranded = True
            prev = 'residue'
            continue
        if tok in OPS:
            stranded = False
            prev = 'op'
            continue
        if tok == '(':
            if stranded:
                skip_depth = 1
                stranded = False
            else:
                prev = '('
            continue
        if tok == ')':
            stranded = False
            prev = ')'
            continue
        if stranded or prev in ('atom', ')'):
            stranded = False
            prev = 'stranded'
            continue
        atoms.append(tok)
        prev = 'atom'
    return atoms


def eval_expr(expr, universe, extra_live=frozenset()):
    """Return (satisfiable, dead_atoms, live_atoms). extra_live atoms
    are treated as live (pivotal-atom sensitivity checks)."""
    if expr in universe or expr in extra_live:
        return True, [], [expr]
    parts = parts_of(expr)
    atoms = _atoms_of_parts(parts)
    live = [a for a in atoms if a in universe or a in extra_live]
    dead = [a for a in atoms if a not in universe and a not in extra_live]
    if _has_comparator_residue(parts):
        # Comparator residue is malformed, not a dead plain atom.
        return False, dead, live
    try:
        ast = _Parser(parts).parse()
    except ValueError:
        # Fail closed: a malformed expression (including unbalanced
        # parentheses around a single atom) must not mask dead atoms
        # behind a live alternative. Zero occurrences in frame.
        return False, dead, live
    return _can_be(_simplify(ast), universe,
                   extra_live), dead, live


_MODALIAS_RE = re.compile(r'modalias\([^()\s]+\)')
_PACKAGEAND_RE = re.compile(
    r'packageand\(([A-Za-z0-9][A-Za-z0-9._+\-]*'
    r'(?::[A-Za-z0-9][A-Za-z0-9._+\-]*)*)\)')


def packageand_components(a):
    """Components of a well-formed packageand(a:b) conjunction
    trigger, else []. Truncated/empty forms (packageand(,
    packageand(), packageand(foo:), packageand(foo)extra) are
    not packageand triggers and never reachable by vacuous
    all([]) (r15)."""
    m = _PACKAGEAND_RE.fullmatch(a)
    return m.group(1).split(':') if m else []


def _nnf(node, neg=False):
    """Negation normal form (r10 DeMorgan): push `not` through
    and/or/implies/unless/ite so equivalent writings of a
    conditional -- (dead if foo), (not foo or dead),
    not (foo and not dead) -- reach visit() in the same shape."""
    kind = node[0]
    if kind == 'atom':
        return ('not', node) if neg else node
    if kind == 'not':
        return _nnf(node[1], not neg)
    if kind in ('and', 'or'):
        # r33: n-ary flat nodes (disjoint/guard-cut
        # component construction, _simplify) must not
        # drop children past the second.
        op = kind if not neg else ('or' if kind == 'and' else 'and')
        return (op, *[_nnf(c, neg) for c in node[1:]])
    if kind == 'without':  # lhs without rhs == lhs and not rhs
        if not neg:
            return ('without', _nnf(node[1]), _nnf(node[2]))
        # not (cond without target) == cond -> target: cond is
        # the observed condition, target the positive branch
        # (r23 negated-without AST; the DeMorgan OR-writing
        # not ((cond) and not target) stays role-changing).
        return ('implies', _nnf(node[1]), _nnf(node[2]))
    if kind == 'implies':  # cond -> branch
        if not neg:
            return ('implies', _nnf(node[1]), _nnf(node[2]))
        return ('and', _nnf(node[1]), _nnf(node[2], True))
    if kind == 'unless':  # branch unless cond == (not cond) -> branch
        if not neg:
            return ('unless', _nnf(node[1]), _nnf(node[2]))
        return ('and', _nnf(node[2], True), _nnf(node[1], True))
    if kind == 'ite':
        if not neg:
            return ('ite', _nnf(node[1]), _nnf(node[2]), _nnf(node[3]))
        return ('or',
                ('and', _nnf(node[1]), _nnf(node[2], True)),
                ('and', _nnf(node[1], True), _nnf(node[3], True)))
    raise ValueError(kind)


def _flatten(node, kind):
    if node[0] != kind:
        return [node]
    out = []
    for c in node[1:]:
        out.extend(_flatten(c, kind))
    return out


def _literal(node):
    """(atom, polarity) if node is an atom or negated atom."""
    if node[0] == 'atom':
        return node[1], True
    if node[0] == 'not' and node[1][0] == 'atom':
        return node[1][1], False
    return None


_COND_CUBES_CACHE = {}


def _cond_cubes(node, neg=False):
    key = (node, neg)
    if key in _COND_CUBES_CACHE:
        return _COND_CUBES_CACHE[key]
    result = _cond_cubes_impl(node, neg)
    if len(_COND_CUBES_CACHE) > 20000:
        _COND_CUBES_CACHE.clear()
    _COND_CUBES_CACHE[key] = result
    return result


def _cond_cubes_impl(node, neg=False):
    """DNF cubes of a literal-only condition expression, else
    None (r23). Handles and/or/not/without/implies/unless/ite
    over literal leaves, so a partition branch condition
    written (foo without bar), not (foo without bar) (an
    implies node after _nnf) or a compound without/implies
    is recognised by the same cube machinery as literal /
    DeMorgan-disjunction conditions. Capped: a condition
    whose DNF exceeds 64 cubes is not normalised."""
    kind = node[0]
    if kind == 'atom':
        return [{node[1]: not neg}]
    if kind == 'not':
        return _cond_cubes(node[1], not neg)
    if kind in ('and', 'or'):
        op = kind if not neg else ('or' if kind == 'and' else 'and')
        parts = [_cond_cubes(c, neg) for c in node[1:]]
        if any(x is None for x in parts):
            return None
        if op == 'or':
            cubes = [c for part in parts for c in part]
        else:
            cubes = [{}]
            for part in parts:
                cubes = [{**ca, **cb} for ca in cubes
                         for cb in part
                         if all(ca.get(k, v) == v
                                for k, v in cb.items())]
                if len(cubes) > 64:
                    return None
        return cubes if cubes and len(cubes) <= 64 else None
    if kind == 'without':  # lhs and not rhs; neg: lhs -> rhs
        if neg:
            return _cond_cubes(('implies', node[1], node[2]))
        a = _cond_cubes(node[1])
        b = _cond_cubes(node[2], True)
        if a is None or b is None:
            return None
        cubes = [{**ca, **cb} for ca in a for cb in b
                 if all(ca.get(k, v) == v for k, v in cb.items())]
        return cubes if cubes and len(cubes) <= 64 else None
    if kind == 'implies':  # not lhs or rhs; neg: lhs and not rhs
        if neg:
            return _cond_cubes(('without', node[1], node[2]))
        a = _cond_cubes(node[1], True)
        b = _cond_cubes(node[2])
        if a is None or b is None:
            return None
        cubes = a + b
        return cubes if len(cubes) <= 64 else None
    if kind == 'unless':  # branch or cond
        return _cond_cubes(('or', node[1], node[2]), neg)
    if kind == 'ite':
        return _cond_cubes(
            ('or', ('and', node[1], node[2]),
             ('and', ('not', node[1]), node[3])), neg)
    return None


def _branch_conjuncts(b):
    """Conjuncts of a partition-DNF branch (r24/r25): a
    branch written ((foo and dead) without bar) is the
    conjunction foo and dead and not bar, and a compound
    without rhs is negated in NNF (((foo and dead) without
    (bar and baz)) == foo and dead and (not bar or not
    baz); ((foo and dead) without (bar without baz)) ==
    foo and dead and (bar -> baz)), so the condition
    conjunct reaches the cube machinery in the same shape
    as its DeMorgan writing. Shared by _ite_dnf and the
    _roles >12-branch candidate scan, which previously
    flattened only 'and' and missed without branches."""
    if b[0] == 'and':
        out = []
        for c in b[1:]:
            out.extend(_branch_conjuncts(c))
        return out
    if b[0] == 'without':
        # r26 without-NNF flatten: the negated rhs is itself
        # flattened as conjuncts -- ((foo and dead1) without
        # (bar or dead2)) is foo and dead1 and not bar and
        # not dead2, so not bar reaches the condition cubes
        # and not dead2 the rest; leaving (not bar and not
        # dead2) as one conjunct made it a rest mentioning a
        # condition atom and the hijack guard rejected the
        # partition. Same for negated implies/unless rhs,
        # whose NNF is a conjunction.
        return _branch_conjuncts(b[1]) + \
            _branch_conjuncts(_nnf(b[2], True))
    return [b]


_ITE_DNF_CACHE = {}


def _ite_dnf(node, universe=frozenset()):
    # r29: _roles() re-runs the partition-subset search on
    # overlapping sub-ASTs (masked AST, rests); caching by
    # node + universe avoids repeating thousands of
    # _ite_dnf attempts on wide ORs.
    key = (node, frozenset(universe))
    if key in _ITE_DNF_CACHE:
        return _ITE_DNF_CACHE[key]
    result = _ite_dnf_impl(node, universe)
    if len(_ITE_DNF_CACHE) > 20000:
        _ITE_DNF_CACHE.clear()
    _ITE_DNF_CACHE[key] = result
    return result


def _ite_dnf_impl(node, universe=frozenset()):
    """Partition-DNF writing of a (possibly nested/compound)
    ite, else None (r17, generalised r21). Returns
    (condition_atoms, rests): rests[i] is branch i's
    non-condition conjuncts.

    Recognised, in any OR/conjunct order: binary ite DNF with
    extra branch conjuncts ((foo and baz and x) or (not foo
    and dead)); compound conditions, where one branch carries
    the condition atoms as conjuncts and the other carries
    their DeMorgan disjunction as a conjunct (((foo and bar)
    and baz) or ((not foo or not bar) and dead)), and the dual
    (((foo or bar) and baz) or (not foo and not bar and
    dead))); nested/ternary decision-tree DNF; shared-condition
    branches grouped by condition cube ((foo and dead1) or
    (foo and dead2) or (not foo and baz), and overlapping
    exhaustive writings such as ((foo without bar) and dead)
    or (not foo and baz) or (bar and qux)); and negated-without
    complementary disjunctions whose disjuncts are literal
    conjunctions (((not foo or (bar without baz)) and dead)
    or ((foo and not (bar without baz)) and qux)) (r21
    comp_or). Each branch is a condition cube set (cross
    product of its literal / DNF-of-literals condition
    conjuncts) plus a non-empty rest mentioning no condition
    atom; branch cubes must jointly cover every assignment of
    the condition atoms (overlap = shared condition, rests
    group as alternatives under that condition), and each
    condition atom must occur in both polarities. Incomplete
    DNF (some condition assignment uncovered) is NOT
    normalised: its both-polarity atoms are ordinary
    installable targets. Arbitrary equivalent DNF outside
    this form is NOT normalised (role-changing; see docs)."""
    branches = _flatten(node, 'or')
    if len(branches) < 2:
        return None

    conj = [_branch_conjuncts(b) for b in branches]

    def dnf_cubes(c):
        """Cubes of a literal-only condition conjunct (r23:
        without/implies/compound forms included), else None."""
        return _cond_cubes(c)

    # Candidate condition atoms: literal in both polarities
    # anywhere in a branch conjunct or its DNF disjuncts.
    pol = {}
    for cs in conj:
        for c in cs:
            cubes = dnf_cubes(c)
            if cubes:
                for cube in cubes:
                    for a, p in cube.items():
                        pol.setdefault(a, set()).add(p)
    cond = {a for a, ps in pol.items() if len(ps) == 2}
    if not cond:
        return None
    rests, branch_cubes = [], []
    for cs in conj:
        rest, cubes, seen_cond = [], [{}], False
        for c in cs:
            options = dnf_cubes(c)
            if options and all(a in cond for cube in options
                               for a in cube):
                seen_cond = True
                cubes = [{**cube, **opt} for cube in cubes
                         for opt in options
                         if all(cube.get(a, p) == p
                                for a, p in opt.items())]
                continue
            rest.append(c)
        if not seen_cond or not cubes or len(cubes) > 256:
            # No condition, contradictory branch, or a branch
            # whose condition DNF cross product explodes
            # (r26 shared-guard explosion): not normalised.
            return None
        # Hijack guard (r18): a condition atom occurring again
        # inside a branch rest (e.g. (not foo and (bar or foo)))
        # is a target there, not a pure observed condition.
        if any(a in cond for c in rest for a in _atoms(c)):
            return None
        if not rest:
            # Empty-rest hijack (r19): a branch that is a pure
            # condition literal, e.g. (foo or (not foo and dead)),
            # is the ordinary OR (foo or dead) with foo an
            # installable alternative, not an ite writing.
            return None
        rests.append(rest)
        branch_cubes.append(cubes)
    # Each condition atom must actually partition: both
    # polarities across the branch cubes.
    cube_pol = {}
    for cubes in branch_cubes:
        for cube in cubes:
            for a, p in cube.items():
                cube_pol.setdefault(a, set()).add(p)
    if any(len(cube_pol.get(a, set())) < 2 for a in cond):
        return None
    # Coverage-volume prune (r29): exhaustive cubes cover
    # the condition assignment space, so their volumes
    # (2^-|cube| each) must sum to at least 1. Wide
    # extra-branch subsets past 16 candidates failed this
    # only after the recursive cover check, thousands of
    # times per _roles call.
    if sum(2.0 ** -len(cube) for cubes in branch_cubes
           for cube in cubes) < 1.0 - 1e-12:
        return None
    # Jointly exhaustive (r21 shared-condition grouping):
    # every assignment of the condition atoms hits at least
    # one branch cube. Overlap is shared condition (rests
    # group under it), not a hijack; an uncovered assignment
    # is incomplete DNF and stays ordinary. Recursive cover
    # check with pruning, no 2^n enumeration cap.
    all_cubes = [cube for cubes in branch_cubes for cube in cubes]

    def covered(cubes, atoms=()):
        # r26 shared-guard explosion: branch only on an atom
        # some cube mentions (atoms no cube mentions cannot
        # affect coverage; recursing over every condition
        # atom made union_covers exponential in unrelated
        # condition atoms), prune the empty cube set at
        # once, and memoise on the cube-set signature.
        cubes = [dict(c) for c in
                 {tuple(sorted(c.items())) for c in cubes}]
        memo = {}

        def rec(cs):
            if not cs:
                return False
            if any(not c for c in cs):
                return True
            key = frozenset(tuple(sorted(c.items()))
                            for c in cs)
            if key in memo:
                return memo[key]
            freq = {}
            for c in cs:
                for a in c:
                    freq[a] = freq.get(a, 0) + 1
            a = max(freq, key=lambda x: (freq[x], x))
            ok = True
            for bit in (True, False):
                sub = [{k: v for k, v in c.items() if k != a}
                       for c in cs if c.get(a, bit) == bit]
                if not rec(sub):
                    ok = False
                    break
            memo[key] = ok
            return ok

        return rec(cubes)

    if not covered(all_cubes, sorted(cond)):
        return None
    # Nested-cube hijack guard (r23): a branch cube strictly
    # containing another branch's cube ((foo and bar and x)
    # or (foo and dead) or (not foo and not bar and y) or
    # (not foo and z)) is ordinary DNF -- bar is an
    # installable alternative in the more specific branch
    # and masks dead -- not a decision tree. Identical
    # cubes (shared condition, rests as alternatives) and
    # merely overlapping cubes ((foo without bar) / not foo
    # / bar) still group; strictly nested cubes do not
    # normalise (role-changing, see docs).
    cube_branches = {}
    for i, cubes in enumerate(branch_cubes):
        for c in cubes:
            cube_branches.setdefault(
                tuple(sorted(c.items())), set()).add(i)
    distinct_cubes = [dict(c) for c in cube_branches]
    for ci in distinct_cubes:
        for cj in distinct_cubes:
            if len(ci) < len(cj) and all(
                    cj.get(a) == p for a, p in ci.items()) \
                    and any(i != j
                            for i in cube_branches[
                                tuple(sorted(ci.items()))]
                            for j in cube_branches[
                                tuple(sorted(cj.items()))]):
                return None
    # Equal-length bypass (r24): padding the shorter cube
    # to equal length -- (foo and (bar or not bar) and dead)
    # beside (foo and bar and x) -- evaded the per-cube
    # length check while bar still masks dead. Compare
    # branch cube-set unions as assignment sets: if one
    # branch's union strictly contains another's, the
    # contained branch is ordinary DNF (its extra condition
    # literals are installable alternatives), not a
    # decision-tree leaf. Identical unions (shared
    # condition) and merely overlapping unions still group.
    def union_covers(cubes_big, cubes_small):
        for cj in cubes_small:
            sub = []
            for ci in cubes_big:
                if all(ci.get(a, p) == p for a, p in cj.items()):
                    sub.append({k: v for k, v in ci.items()
                                if k not in cj})
            if not covered(sub, [a for a in sorted(cond)
                                 if a not in cj]):
                return False
        return True

    cube_sets = []
    seen_sig = set()
    for cubes in branch_cubes:
        sig = frozenset(tuple(sorted(c.items())) for c in cubes)
        if sig not in seen_sig:
            seen_sig.add(sig)
            cube_sets.append(cubes)
    for cubes_i in cube_sets:
        for cubes_j in cube_sets:
            if cubes_i is not cubes_j \
                    and union_covers(cubes_i, cubes_j) \
                    and not union_covers(cubes_j, cubes_i):
                return None
    # Distributive-split bypass (r25-r27, generalised r28):
    # splitting a padded dead branch by distributivity --
    # (foo and (bar or not bar) and dead1) into (foo bar
    # dead1) / (foo not-bar dead1) beside (foo bar x), three-
    # way and compound splits, cross-variable splits, and
    # the same split written inside one branch as a compound
    # condition ((foo not-bar (baz or not baz) dead1) beside
    # (foo bar x)) -- hijacked bar as a condition atom
    # although installing it reaches the live branch and
    # masks dead1. r28 signature, by dead-rest group: rests
    # are grouped by their dead plain atom set when the rest
    # is unsatisfiable without reviving those atoms (so
    # (dead1 and z) / (dead1 and w) group, (dead1 or z) does
    # not), a group with at least two distinct cubes and a
    # live positive common literal (the present context)
    # does not normalise when a different-rest cube is
    # reachable from a group cube by installing condition
    # atoms only (flipping False to True, never uninstalling
    # a present atom, several flips allowed) and at least
    # one flipped atom is split evidence: common-negative
    # in the group, group-union invariant under flipping it,
    # or the reached cube is contained in the group union
    # mentioning an atom absent from some group cube
    # (compound split). Only dead-rest groups are guarded:
    # a fully expanded decision tree repeats live rests
    # under many leaves, and guarding those rejected the
    # partition and masked the dead leaf (r28 common-guard
    # false negative); a dead rest split with no live
    # positive common literal ((not bar baz dead) /
    # (not bar not-baz dead) / (bar x)) is the expanded
    # else branch of a genuine ite and still counts.
    def rest_group_key(rest):
        dead = {a for c in rest for a in _atoms(c)
                if a not in universe and is_plain(a)}
        if not dead:
            return None
        # r29: solver-native modalias / all-live packageand
        # atoms are free in a rest, not forced False -- a
        # rest (dead1 or modalias(...)) is satisfiable
        # without revival and is not a dead rest, and rests
        # differing in their native atoms do not group as
        # the same dead rest for split evidence.
        def _native(a):
            if atom_kind(a) == 'modalias':
                return True
            if atom_kind(a) == 'packageand':
                comps = packageand_components(a)
                return bool(comps) and all(
                    c in universe for c in comps)
            return False
        env = {a: False for c in rest for a in _atoms(c)
               if a not in universe and not _native(a)}
        if _sat_specialized(('and', *rest), env):
            return None
        native = {a for c in rest for a in _atoms(c)
                  if a not in universe and _native(a)}
        return (frozenset(dead), frozenset(native))

    group_keys = [rest_group_key(rest) for rest in rests]
    groups = {}
    for i, key in enumerate(group_keys):
        if key is not None:
            groups.setdefault(key, []).append(i)
    for key, idxs in groups.items():
        group_cubes = [dict(c) for c in
                       {tuple(sorted(c.items()))
                        for i in idxs for c in branch_cubes[i]}]
        if len(idxs) < 2 and len(group_cubes) < 2:
            continue
        common = dict(group_cubes[0])
        for c in group_cubes[1:]:
            common = {a: v for a, v in common.items()
                      if c.get(a) == v}
        # Positive context may sit in the rest, not the
        # cube: a subset partition omitting the not-foo
        # branch makes foo a common positive rest literal
        # of the dead group, and the split is still a
        # hijack (r28 subset stealing).
        pos_context = None
        for i in idxs:
            lits = {lit[0] for lit in
                    (_literal(c) for c in
                     _branch_conjuncts(branches[i]))
                    if lit and lit[1]}
            lits |= {a for cube in branch_cubes[i]
                     for a, v in cube.items() if v}
            pos_context = lits if pos_context is None \
                else pos_context & lits
        has_pos_context = any(a in universe
                              for a in pos_context)
        diff_cubes = [cube for i, cubes in
                      enumerate(branch_cubes)
                      if i not in idxs for cube in cubes]
        invariant = {}
        for g in group_cubes:
            for cube in diff_cubes:
                if any(g.get(a) is True and not v
                       for a, v in cube.items()):
                    continue
                flipped = [a for a, v in cube.items()
                           if v and g.get(a) is not True]
                if not flipped:
                    continue
                for a in flipped:
                    if has_pos_context and all(
                            c.get(a) is False
                            for c in group_cubes):
                        return None
                    if a not in invariant:
                        # r29: an atom no group cube mentions
                        # flips to the identical cube set, so
                        # union_covers was trivially True and
                        # every exact decision tree whose dead
                        # leaves split on another atom beside a
                        # live branch mentioning a further atom
                        # was rejected. Absence is not split
                        # evidence; invariance requires the
                        # atom to occur in the group.
                        flipped_cubes = [
                            {**c, a: not c[a]} if a in c else c
                            for c in group_cubes]
                        invariant[a] = (
                            any(a in c for c in group_cubes)
                            and union_covers(
                                group_cubes, flipped_cubes))
                    # r31: invariance alone is not split
                    # evidence -- an exact decision tree
                    # whose dead leaves split on a secondary
                    # variable the live leaves also mention
                    # ((not foo baz dead1) / (not foo not-baz
                    # dead1) / (foo baz x) / (foo not-baz y))
                    # has a group union invariant under
                    # flipping baz, yet no live cube is
                    # reachable by installing baz from a dead
                    # leaf. The distributive-split hijack's
                    # live cube is contained in the dead
                    # group union ((foo bar x) inside the
                    # foo union of the split dead leaves);
                    # require that containment.
                    if invariant[a] and union_covers(
                            group_cubes, [cube]):
                        return None
                    if has_pos_context and not all(
                            a in c for c in group_cubes) \
                            and union_covers(group_cubes,
                                             [cube]):
                        return None
    return cond, rests

def _connected_candidate_sets(adj, cand_sorted, cap=800,
                              call_cap=32000):
    """Connected candidate atom sets of three to six atoms
    in the co-mention graph, low-degree atoms first
    (bridging extras hang off high-degree rest atoms),
    capped at `cap` recorded sets per size and `call_cap`
    grow() calls. r31: each set is recorded once, by its
    earliest seed in seed order -- later seeds exclude all
    earlier seeds, so cross-seed duplicates no longer
    consume the per-size cap or the call cap (a dense
    clique re-recorded the same sets from every seed and
    starved later seeds)."""
    recorded = set()
    recorded_by_size = {}
    calls = [0]

    def _full():
        return all(recorded_by_size.get(k, 0) >= cap
                   for k in (3, 4, 5, 6))

    def grow(current, frontier, excluded):
        calls[0] += 1
        if calls[0] > call_cap or _full():
            return
        if len(current) >= 3:
            fs = frozenset(current)
            if fs not in recorded and \
                    recorded_by_size.get(len(current), 0) < cap:
                recorded.add(fs)
                recorded_by_size[len(current)] = \
                    recorded_by_size.get(len(current), 0) + 1
            if len(current) == 6:
                return
        for a in sorted(frontier,
                        key=lambda x: (len(adj[x]), x)):
            grow(current | {a},
                 (frontier | adj[a]) - current - {a} - excluded,
                 excluded)
            excluded = excluded | {a}
            if calls[0] > call_cap or _full():
                return

    seed_order = sorted(cand_sorted,
                        key=lambda x: (len(adj[x]), x))
    earlier = set()
    for seed in seed_order:
        grow({seed}, set(adj[seed]) - earlier, set(earlier))
        earlier.add(seed)
        if calls[0] > call_cap or _full():
            break
    return recorded

def _roles(node, polarity=True, in_cond=False, acc=None,
           universe=frozenset()):
    """Per-atom occurrence roles: [positive-outside-condition,
    negative-outside-condition, in-condition]. Condition atoms
    (if/unless/else condition subtrees) are observed scenario
    variables, not installable alternatives; an atom occurring
    both positively and negatively outside a condition (the DNF
    writing of a conditional, ((foo and dead) or (not foo and
    bar))) is a mixed-role atom: installable (r15), but its
    installation is subset-checked, not all-installed, since
    installing it can toggle a condition."""
    if acc is None:
        acc = {}
    kind = node[0]
    if kind == 'atom':
        r = acc.setdefault(node[1], [False, False, False])
        if in_cond:
            r[2] = True
        elif polarity:
            r[0] = True
        else:
            r[1] = True
    elif kind == 'not':
        _roles(node[1], not polarity, in_cond, acc, universe)
    elif kind == 'or' and not in_cond:
        # Partition-DNF writing of an ite (r16 binary, r17
        # compound/ternary): condition atoms are observed, as
        # in (X if A else Y), not installable alternatives.
        # r20: the partition may be a subset of a wider OR
        # disjunction in any association/order -- left-assoc
        # ((extra or branch1) or branch2) hid the partition
        # that ((branch1 or branch2) or extra) exposed. A
        # subset counts only if no branch outside it mentions
        # a condition atom (the r18 overlapping-DNF hijack
        # ((foo and dead) or (not foo and bar) or (foo and
        # baz)) stays ordinary DNF).
        branches = _flatten(node, 'or')
        handled = [False] * len(branches)
        from itertools import combinations
        # r21 >12 branches: exhaustive subset search is
        # capped at 12 branches; wider ORs try targeted
        # subsets only -- the whole disjunction, and the
        # branches mentioning a both-polarity literal atom
        # (candidate condition atoms), which is where a
        # partition subset can live when extra branches do
        # not mention the condition. Shared-condition
        # branches group inside _ite_dnf itself.
        if len(branches) <= 12:
            subsets = [idxs for size in range(
                len(branches), 1, -1)
                for idxs in combinations(
                    range(len(branches)), size)]
        else:
            pol = {}
            for b in branches:
                for c in _branch_conjuncts(b):
                    for cube in _cond_cubes(c) or []:
                        for a, pp in cube.items():
                            pol.setdefault(a, set()).add(pp)
            cand = {a for a, ps in pol.items() if len(ps) == 2}
            subsets = [tuple(range(len(branches)))]
            mention = tuple(
                i for i, b in enumerate(branches)
                if cand & set(_atoms(b)))
            if 1 < len(mention) < len(branches):
                subsets.append(mention)
            # r22: extras carrying their own both-polarity atoms
            # poisoned the all-candidate mention subset (the
            # partition branches plus every extra mentioning any
            # candidate), so a >12-branch partition was missed
            # and its condition atom leaked as installable.
            # Try per-candidate-atom and per-pair mention
            # subsets: a partition's branches are exactly those
            # mentioning its condition atom(s) when extras do
            # not mention them (outside-mention guard below
            # still rejects hijacks).
            # r23 connected components: branches sharing a
            # candidate condition atom form a component; a
            # partition subset is a union of whole components
            # (its condition atoms link its branches, extras
            # mentioning none of them lie elsewhere), so try
            # each component and each union of components
            # sharing no candidate atom with the rest. This
            # reaches partitions whose condition atoms number
            # three or more, which per-atom/per-pair mention
            # subsets miss when some branch mentions only the
            # third condition atom.
            mention_sets = [cand & set(_atoms(b)) for b in branches]
            parent = list(range(len(branches)))

            def find(v):
                while parent[v] != v:
                    parent[v] = parent[parent[v]]
                    v = parent[v]
                return v

            for i in range(len(branches)):
                for j in range(i + 1, len(branches)):
                    if mention_sets[i] & mention_sets[j]:
                        parent[find(i)] = find(j)
            comps = {}
            for i in range(len(branches)):
                if mention_sets[i]:
                    comps.setdefault(find(i), []).append(i)
            for comp in comps.values():
                sub = tuple(sorted(comp))
                if 1 < len(sub) < len(branches) \
                        and sub not in subsets:
                    subsets.append(sub)
            cand_sorted = sorted(cand)
            # r24 3D graph: a three-condition-atom partition
            # in a >12-branch OR whose extras bridge the
            # branch-candidate graph (extras mentioning a
            # candidate atom join the partition's component)
            # was missed by per-atom/per-pair mention subsets
            # and by whole components. Try triple mention
            # subsets, unions of whole components, and
            # branches whose candidate mention is contained
            # in a candidate set (the partition branches
            # mention only its condition atoms; extras
            # mentioning other candidates fall outside).
            # r26 >16 candidate atoms: the size-4 mention
            # subsets were dropped once extras pushed the
            # candidate count past 16, and size-3 combinations
            # over dozens of candidates exploded the subset
            # list. Derive candidate atom sets from the
            # branches themselves instead: each branch's
            # mention set and unions of intersecting mention
            # sets (a partition's condition atoms are linked
            # branch to branch, so their union is reached by
            # intersecting unions however many unrelated
            # candidate atoms the extras carry), capped at
            # eight atoms. Combinations are kept only where
            # they are cheap: sizes 1-4 up to 16 candidates,
            # sizes 1-2 beyond that.
            atom_sets = {frozenset(m) for m in mention_sets if m}
            for _ in range(2):
                if len(atom_sets) > 200:
                    break
                grown = set(atom_sets)
                sets_list = list(atom_sets)
                for i in range(len(sets_list)):
                    for j in range(i + 1, len(sets_list)):
                        union = sets_list[i] | sets_list[j]
                        if sets_list[i] & sets_list[j] \
                                and len(union) <= 8:
                            grown.add(union)
                if grown == atom_sets:
                    break
                atom_sets = grown
            branch_atoms = [set(_atoms(b)) for b in branches]
            seen_subsets = set(subsets)
            sizes = (1, 2, 3, 4) if len(cand_sorted) <= 16 \
                else (1, 2)
            cand_atom_sets = [set(atoms) for size in sizes
                              for atoms in combinations(
                                  cand_sorted, size)]
            cand_atom_sets += [set(a) for a in atom_sets]
            if len(cand_sorted) > 16:
                # r28 >16 candidates, six condition atoms: a
                # six-atom decision chain (a / a-b / b-c /
                # c-d / d-e / e-f / f branches) beside extras
                # carrying 13 further candidate atoms was
                # missed -- exhaustive combinations stop at
                # size 2 past 16 candidates and mention-set
                # union growth (capped at 200 sets, 8 atoms)
                # does not reach the six-atom set. A
                # partition's condition atoms are linked
                # branch to branch, so also try connected
                # candidate atom sets of five and six atoms
                # in the co-mention graph, low-degree atoms
                # first (bridging extras hang off high-degree
                # rest atoms), capped at 800 recorded sets.
                adj = {a: set() for a in cand_sorted}
                for m in mention_sets:
                    for a in m:
                        adj[a] |= m - {a}
                # r29: record connected sets of three and
                # four atoms too -- past 16 candidates the
                # exhaustive combinations stop at size 2 and
                # grow() recorded only 5/6 sets, so a 3D/4D
                # partition whose extras bridge the mention
                # graph was missed (its condition set is a
                # connected 3/4 set, never tried). Per-size
                # caps keep 3/4 sets from starving 5/6.
                recorded = _connected_candidate_sets(
                    adj, cand_sorted)
                cand_atom_sets += [set(a) for a in recorded]
            subset_aset = {tuple(range(len(branches))): 99}
            for aset in cand_atom_sets:
                for sub in (
                        tuple(i for i in range(len(branches))
                              if aset & branch_atoms[i]),
                        tuple(i for i in range(len(branches))
                              if mention_sets[i]
                              and mention_sets[i] <= aset)):
                    if 1 < len(sub) < len(branches):
                        subset_aset[sub] = max(
                            subset_aset.get(sub, 0), len(aset))
                        if sub not in seen_subsets:
                            seen_subsets.add(sub)
                            subsets.append(sub)
            comp_list = [tuple(sorted(c)) for c in comps.values()]
            if len(comp_list) <= 10:
                for r in range(2, len(comp_list) + 1):
                    for combo in combinations(comp_list, r):
                        sub = tuple(sorted(
                            i for c in combo for i in c))
                        if 1 < len(sub) < len(branches) \
                                and sub not in subsets:
                            subsets.append(sub)
        # Largest subsets first (r26): a proper subset of a
        # partition's branches can itself form a partition
        # with fewer condition atoms (the first branches of
        # a decision chain), stealing branches and turning
        # a later condition atom into an installable
        # alternative that masks the dead leaf. The full
        # partition subset is larger, so it is tried first.
        # r31: subset size is the primary key, as
        # largest-first requires -- the r29 key put
        # dead-containing and larger-candidate-set subsets
        # before larger subsets, so a smaller dead subset
        # could steal branches from a larger partition
        # ((a not-x) / (not-a b not-y) / (not-b z) /
        # (not-z dead1): the size-2 z-partition stole the
        # not-b branch from the size-3 a/b partition,
        # turning a/b into installable alternatives and
        # z into an observed condition).
        # Within one size, more both-polarity candidate
        # condition atoms first (a same-size subset with
        # fewer condition atoms can steal branches from
        # the fuller partition), then dead-containing,
        # then larger candidate atom set.
        _aset_sizes = locals().get('subset_aset', {})
        _dead_branch = [
            any(a not in universe and is_plain(a)
                for a in _atoms(b)) for b in branches]
        pol_all = {}
        for b in branches:
            for c in _branch_conjuncts(b):
                for cube in _cond_cubes(c) or []:
                    for a, pp in cube.items():
                        pol_all.setdefault(a, set()).add(pp)
        both_pol = {a for a, ps in pol_all.items()
                    if len(ps) == 2}
        _branch_cond = [both_pol & set(_atoms(b))
                        for b in branches]
        subsets = sorted(
            dict.fromkeys(subsets),
            key=lambda sub: (
                -len(sub),
                -len(set().union(
                    *[_branch_cond[i] for i in sub])),
                -any(_dead_branch[i] for i in sub),
                -_aset_sizes.get(sub, 0)))
        for idxs in subsets:
            if any(handled[i] for i in idxs):
                continue
            sub = branches[idxs[0]]
            for i in idxs[1:]:
                sub = ('or', sub, branches[i])
            part = _ite_dnf(sub, universe)
            if not part:
                continue
            cond, rests = part
            if any(a in cond
                   for i, b in enumerate(branches)
                   if i not in idxs
                   for a in _atoms(b)):
                continue
            # r26 split-cube subset stealing, narrowed r27
            # and r28: a subset partition whose dead rest
            # also occurs in an outside branch ((foo bar x)
            # / (foo bar dead1) / (foo not-bar not-baz qux)
            # accepted as a bar-partition, leaving (foo baz
            # dead1) outside) hides the split dead group
            # across the subset boundary and hijacks bar.
            # The hidden split branch mentions a condition
            # atom of the wider partition, so it mentions a
            # both-polarity atom of the full OR (foo, baz);
            # a genuine partition plus an unrelated outside
            # dead branch shares only single-polarity atoms
            # with it, however many rest atoms it shares
            # ((foo bar) / (not-foo dead1) / (baz dead1 bar)
            # and ((foo bar) / (not-foo (dead1 or dead2)) /
            # (baz dead1 dead2)) both count, r28 dual-atom).
            rest_atoms = {a for rest in rests for c in rest
                          for a in _atoms(c)}
            # r29 narrowing: the both-polarity atom in the
            # outside branch must occur in every subset
            # branch (the hidden split branch shares the
            # wider partition's common context atom, e.g.
            # foo in (foo baz dead1) beside foo-branches).
            # An outside dead branch mentioning a
            # both-polarity rest atom of one subset branch
            # ((foo bar) / (not foo dead1) /
            # (baz dead1 bar) / (not bar dead2)) is a
            # genuine partition plus an unrelated branch
            # and still counts.
            common_atoms = set(_atoms(branches[idxs[0]]))
            for i in idxs[1:]:
                common_atoms &= set(_atoms(branches[i]))
            if any(any(a in rest_atoms and a not in universe
                       and is_plain(a) for a in _atoms(b))
                   and both_pol & common_atoms
                   & set(_atoms(b))
                   for i, b in enumerate(branches)
                   if i not in idxs):
                continue
            for a in cond:
                _roles(('atom', a), True, True, acc,
                       universe)
            for rest in rests:
                for child in rest:
                    _roles(child, polarity, in_cond,
                           acc, universe)
            for i in idxs:
                handled[i] = True
        for i, b in enumerate(branches):
            if not handled[i]:
                _roles(b, polarity, in_cond, acc, universe)
    elif kind in ('and', 'or'):
        # r33: flat n-ary nodes from disjoint/guard-cut
        # decomposition -- binary-only traversal dropped
        # every child past the second, erasing negative/
        # condition roles (mixed atoms became monotone,
        # guard atoms vanished) and leaking witnesses.
        for child in node[1:]:
            _roles(child, polarity, in_cond, acc, universe)
    elif kind == 'without':
        _roles(node[1], polarity, in_cond, acc, universe)
        _roles(node[2], not polarity, in_cond, acc, universe)
    elif kind == 'implies':
        _roles(node[1], True, True, acc, universe)
        _roles(node[2], polarity, in_cond, acc, universe)
    elif kind == 'unless':
        _roles(node[1], polarity, in_cond, acc, universe)
        _roles(node[2], True, True, acc, universe)
    elif kind == 'ite':
        _roles(node[1], True, True, acc, universe)
        _roles(node[2], polarity, in_cond, acc, universe)
        _roles(node[3], polarity, in_cond, acc, universe)
    return acc


def _simplify(node):
    """Semantics-preserving simplification for the conditional
    search (r15 envs3 pruning): implies/unless/ite expanded to
    and/or/not, constant folding, idempotence, complement
    (a or not a / a and not a) and absorption. Without this,
    irrelevant tautology conjuncts ((live or not live) and ...)
    defeat three-valued pruning and the search is exponential
    in atoms that cannot affect the witness."""
    kind = node[0]
    if kind in ('atom', 'const'):
        return node
    if kind == 'not':
        child = _simplify(node[1])
        if child[0] == 'const':
            return ('const', not child[1])
        if child[0] == 'not':
            return child[1]
        return ('not', child)
    if kind == 'without':
        return _simplify(('and', node[1], ('not', node[2])))
    if kind == 'implies':
        return _simplify(('or', ('not', node[1]), node[2]))
    if kind == 'unless':
        return _simplify(('or', node[2], node[1]))
    if kind == 'ite':
        return _simplify(('or', ('and', node[1], node[2]),
                          ('and', ('not', node[1]), node[3])))
    # and / or, flattened
    children = []
    for child in node[1:]:
        c = _simplify(child)
        if c[0] == kind:
            children.extend(c[1:])
        else:
            children.append(c)
    absorbing = kind == 'and'  # and: False absorbs; or: True
    if ('const', not absorbing) in children:
        return ('const', not absorbing)
    children = [c for c in dict.fromkeys(children)
                if c != ('const', absorbing)]
    if not children:
        return ('const', absorbing)
    for c in children:
        if ('not', c) in children:
            return ('const', not absorbing)
    dual = 'or' if kind == 'and' else 'and'
    # Factoring complementary dual children (r17 tautology
    # explosion): (A and X...) or (not A and X...) == X...,
    # and dual (A or X...) and (not A or X...) == X...; also
    # (A and X) or (not A and Y) with X==Y covered. Without
    # this, conjuncts ((live and x) or (not live and x)) each
    # equal x but defeat pruning exponentially in live atoms.
    changed = True
    while changed:
        changed = False
        for i in range(len(children)):
            for j in range(i + 1, len(children)):
                a, b = children[i], children[j]
                if a[0] != dual or b[0] != dual:
                    continue
                sa, sb = set(a[1:]), set(b[1:])
                diff_a, diff_b = sa - sb, sb - sa
                if len(diff_a) == 1 and len(diff_b) == 1:
                    da, db = next(iter(diff_a)), next(iter(diff_b))
                    if da == ('not', db) or db == ('not', da):
                        common = [c for c in a[1:] if c in sb]
                        if not common:
                            return ('const', not absorbing)
                        merged = common[0] if len(common) == 1 \
                            else (dual, *common)
                        children = [c for k, c in enumerate(children)
                                    if k not in (i, j)] + [merged]
                        changed = True
                        break
            if changed:
                break
    children = list(dict.fromkeys(children))
    if ('const', not absorbing) in children:
        return ('const', not absorbing)
    for c in children:
        if ('not', c) in children:
            return ('const', not absorbing)

    children = [c for c in children
                if not (c[0] == dual
                        and any(d in children for d in c[1:]))]
    if len(children) == 1:
        return children[0]
    # r27 commutative rest: canonical child order, so
    # (dead1 or dead2) and (dead2 or dead1) rests compare
    # equal in the split-cube guard.
    children.sort(key=repr)
    return (kind, *children)


def _native_reachable(a, universe):
    """Solver-native atom free in a scenario: modalias, or
    well-formed packageand with every component live."""
    if atom_kind(a) == 'modalias':
        return True
    if atom_kind(a) == 'packageand':
        comps = packageand_components(a)
        return bool(comps) and all(c in universe for c in comps)
    return False


def _revival_sat(node, universe, revival_cap=None):
    """Node satisfiable with dead plain atoms free to revive
    and solver-native atoms free; other dead atoms False.
    r29: modalias/packageand were forced False here, so a
    guard-cut component ((dead0 and modalias(...)) if not
    bar) was judged revival-unsatisfiable and its witness
    assignment discarded (false negative). r32: when
    revival_cap is given, only capped dead plain atoms may
    revive -- a condition-only dead atom of the whole
    entry ((not bar unless dead0) folding to dead0 under
    bar) is not a revival candidate, so a guard-cut plan
    needing its revival is not a witness plan."""
    env = {a: False for a in set(_atoms(node))
           if a not in universe
           and ((not is_plain(a)
                 and not _native_reachable(a, universe))
                or (revival_cap is not None
                    and is_plain(a)
                    and a not in revival_cap))}
    return _sat_specialized(node, env)


def conditional_dead_plain(expr, universe):
    """Dead plain atoms that are conditional rot, reported
    separately from the headline.

    Semantic root witness: a candidate counts iff it belongs to
    a minimal revival set R of dead plain atoms for which some
    scenario assignment (live atoms and solver-native modalias /
    well-formed all-components-live packageand atoms free; dead
    plain atoms False in reality, exactly R True after revival;
    other dead non-plain atoms False) makes the whole entry
    False in reality and True after revival, the entry is
    satisfiable in reality (headline F is not double-counted),
    and no subset of the available alternatives absent in that
    scenario can be installed instead to satisfy the entry.
    Available alternatives are live/native atoms with a positive
    outside-condition occurrence (r15: even if they also occur
    negatively or in a condition elsewhere, so a redundant
    (baz if foo) conjunct cannot unmask ((dead or foo) if bar)).
    Monotone alternatives (positive only, never negative or in
    a condition) are all-installed; mixed-role alternatives are
    subset-checked exactly, since installing one can toggle a
    condition. Condition-only atoms are observed scenario
    variables, not installable targets: role-changing rewrites
    differ by design -- (dead unless foo) / (dead if not foo)
    counts, the same truth function written (foo or dead)
    masks. Rewrites preserving atom roles (association,
    cross-if, negated without, unless/unless-else, compound
    DNF, ite) are judged by the same truth function and roles.
    Search: simplified AST, three-valued pruning, revival
    variables first, all-False revival pruned, non-candidate
    dead plain atoms False in every environment (r15)."""
    if expr in universe:
        return []
    if not eval_expr(expr, universe)[0]:
        return []
    parts = parts_of(expr)
    try:
        ast = _nnf(_Parser(parts).parse())
    except ValueError:
        return []
    # Atom-disjoint AND-component decomposition (r25 mixed
    # explosion): a conjunction of components sharing no
    # atom at all (scenario, revival and installable atoms
    # all disjoint) counts the union of its components'
    # counted atoms -- a witness in one component extends
    # to the whole entry by reviving each other component
    # to satisfiable (checked below), reality is already
    # False from the witness component, and install-unsat
    # of the witness component alone blocks every global
    # installation subset. Without this, 24 independent
    # mixed-masked pairs beside one conditional atom made
    # the variable search enumerate 2^24 mixed assignments
    # although each pair is decided locally. Components are
    # taken from the NNF AST, not the simplified AST (r26
    # component role regression): simplification expands
    # (dead1 unless foo) to (foo or dead1), turning the
    # observed condition foo into a monotone installable
    # alternative that masked dead1 whenever a disjoint
    # conjunct triggered decomposition, although the same
    # component alone counted it.
    conjuncts = _flatten(ast, 'and')
    if len(conjuncts) > 1:
        parent = list(range(len(conjuncts)))
        def find(v):
            while parent[v] != v:
                parent[v] = parent[parent[v]]
                v = parent[v]
            return v
        seen = {}
        for i, c in enumerate(conjuncts):
            for a in set(_atoms(c)):
                if a in seen:
                    parent[find(i)] = find(seen[a])
                else:
                    seen[a] = i
        comps = {}
        for i, c in enumerate(conjuncts):
            comps.setdefault(find(i), []).append(c)
        if len(comps) > 1:
            # Revival eligibility is a whole-entry property
            # (r32 revival_cap): a dead plain atom that is
            # condition/negative-only in the whole entry is
            # not a revival candidate in any component, and
            # a component satisfiable only by reviving it
            # blocks every global witness.
            whole_roles = _roles(ast, universe=universe)
            revival_cap = {
                a for a in dict.fromkeys(_atoms(ast))
                if a not in universe and is_plain(a)
                and whole_roles.get(
                    a, [False, False, False])[0]}
            counted = []
            for comp in comps.values():
                node = comp[0] if len(comp) == 1 else ('and', *comp)
                # Every component must be revival-satisfiable
                # (capped dead plain atoms free to revive,
                # other dead atoms False), else no global
                # witness exists.
                if not _revival_sat(node, universe,
                                    revival_cap):
                    return []
                # No inherited_revival here: disjoint AND
                # components share no atom, so a revival
                # candidate from another component cannot
                # witness this one (r33 r23 regression).
                counted.extend(_conditional_ast(
                    node, universe, revival_cap=revival_cap))
            order = list(dict.fromkeys(_atoms(ast)))
            return [a for a in order if a in set(counted)]
    return _conditional_ast(ast, universe)


def _subst_const_fold(node, env):
    """Substitute env atoms as constants and fold, preserving
    node kinds (r28 guard-cut decomposition): unlike
    _simplify, implies/unless/ite/without keep their roles,
    so an observed condition in a component does not become
    an installable alternative (r26 component regression)."""
    kind = node[0]
    if kind == 'atom':
        return ('const', env[node[1]]) if node[1] in env else node
    if kind == 'const':
        return node
    if kind == 'not':
        child = _subst_const_fold(node[1], env)
        if child[0] == 'const':
            return ('const', not child[1])
        return ('not', child)
    if kind in ('and', 'or'):
        children = [_subst_const_fold(c, env) for c in node[1:]]
        absorbing = kind == 'and'
        if ('const', not absorbing) in children:
            return ('const', not absorbing)
        children = [c for c in children
                    if c != ('const', absorbing)]
        if not children:
            return ('const', absorbing)
        return children[0] if len(children) == 1 \
            else (kind, *children)
    if kind == 'without':
        lhs = _subst_const_fold(node[1], env)
        rhs = _subst_const_fold(node[2], env)
        if lhs == ('const', False) or rhs == ('const', True):
            return ('const', False)
        if lhs == ('const', True):
            return _subst_const_fold(('not', rhs), {})
        if rhs == ('const', False):
            return lhs
        return ('without', lhs, rhs)
    if kind == 'implies':
        cond = _subst_const_fold(node[1], env)
        branch = _subst_const_fold(node[2], env)
        if cond == ('const', False) or branch == ('const', True):
            return ('const', True)
        if cond == ('const', True):
            return branch
        if branch == ('const', False):
            return _subst_const_fold(('not', cond), {})
        return ('implies', cond, branch)
    if kind == 'unless':
        branch = _subst_const_fold(node[1], env)
        cond = _subst_const_fold(node[2], env)
        if branch == ('const', True) or cond == ('const', True):
            return ('const', True)
        if cond == ('const', False):
            return branch
        if branch == ('const', False):
            return cond
        return ('unless', branch, cond)
    if kind == 'ite':
        cond = _subst_const_fold(node[1], env)
        then = _subst_const_fold(node[2], env)
        otherwise = _subst_const_fold(node[3], env)
        if cond == ('const', True):
            return then
        if cond == ('const', False):
            return otherwise
        if then == otherwise:
            return then
        return ('ite', cond, then, otherwise)
    raise ValueError(kind)



class _Cnf:
    """Tseitin CNF builder for the CEGIS witness search."""

    def __init__(self):
        self.clauses = []
        self.next_var = 1
        self.true_var = self.new_var()
        self.clauses.append((self.true_var,))

    def new_var(self):
        v = self.next_var
        self.next_var += 1
        return v

    def encode(self, node, atom_lit):
        kind = node[0]
        if kind == 'const':
            return self.true_var if node[1] else -self.true_var
        if kind == 'atom':
            return atom_lit(node[1])
        if kind == 'not':
            return -self.encode(node[1], atom_lit)
        if kind == 'without':
            return self.encode(
                ('and', node[1], ('not', node[2])), atom_lit)
        if kind == 'implies':
            return self.encode(
                ('or', ('not', node[1]), node[2]), atom_lit)
        if kind == 'unless':
            return self.encode(
                ('or', node[2], node[1]), atom_lit)
        if kind == 'ite':
            c = self.encode(node[1], atom_lit)
            t = self.encode(node[2], atom_lit)
            e = self.encode(node[3], atom_lit)
            y = self.new_var()
            self.clauses += [(-y, -c, t), (-y, c, e),
                             (-c, -t, y), (c, -e, y)]
            return y
        if kind in ('and', 'or'):
            lits = [self.encode(c, atom_lit) for c in node[1:]]
            y = self.new_var()
            if kind == 'and':
                for lit in lits:
                    self.clauses.append((-y, lit))
                self.clauses.append(
                    tuple([y] + [-lit for lit in lits]))
            else:
                for lit in lits:
                    self.clauses.append((y, -lit))
                self.clauses.append(tuple([-y] + lits))
            return y
        raise ValueError(kind)


def _dpll(clauses, branch_vars=None, pref=None):
    """Exact DPLL with unit propagation over occurrence
    lists; returns a model dict {var: bool} or None.
    Variables absent from the model are don't-cares
    (callers read them as False, which is sound for the
    blocking clauses built from the model: a don't-care
    read as False only widens the set of scenarios the
    counterexample blocks, and the clause literals are
    chosen so every scenario it blocks really is
    masked/inessential). Branching is restricted to
    branch_vars when given: only definitional Tseitin
    variables then remain unassigned, and evaluating
    subformulas satisfies their clauses."""
    clauses = [tuple(c) for c in clauses]
    occ = {}
    for i, clause in enumerate(clauses):
        for lit in clause:
            occ.setdefault(abs(lit), []).append(i)

    def solve(assign, sat_cnt, unass_cnt, queue):
        assign = dict(assign)
        sat_cnt = list(sat_cnt)
        unass_cnt = list(unass_cnt)
        queue = list(queue)
        while queue:
            var = queue.pop()
            bit = assign[var]
            for i in occ.get(var, ()):
                unass_cnt[i] -= 1
                clause = clauses[i]
                if any(abs(lit) == var and (lit > 0) == bit
                       for lit in clause):
                    sat_cnt[i] += 1
                if sat_cnt[i] == 0:
                    if unass_cnt[i] == 0:
                        return None
                    if unass_cnt[i] == 1:
                        for lit in clause:
                            if abs(lit) not in assign:
                                assign[abs(lit)] = lit > 0
                                queue.append(abs(lit))
                                break
        freq = {}
        for i, clause in enumerate(clauses):
            if sat_cnt[i]:
                continue
            for lit in clause:
                if abs(lit) not in assign and (
                        branch_vars is None
                        or abs(lit) in branch_vars):
                    freq[abs(lit)] = freq.get(abs(lit), 0) + 1
        if not freq:
            # r33: no branch variable left in an unsatisfied
            # clause does not mean satisfied -- Tseitin
            # variables outside branch_vars can still be
            # unassigned in unsatisfied clauses (flat
            # n-ary AND encoding exposed this: CEGIS
            # returned bogus models / [] for a satisfiable
            # witness). Branch on those variables too;
            # only return when every clause is satisfied.
            if all(sat_cnt):
                return assign
            for i, clause in enumerate(clauses):
                if sat_cnt[i]:
                    continue
                for lit in clause:
                    if abs(lit) not in assign:
                        freq[abs(lit)] = \
                            freq.get(abs(lit), 0) + 1
            if not freq:
                return None
        var = max(freq, key=lambda v: (freq[v], -v))
        first = (pref or {}).get(var, True)
        for bit in (first, not first):
            assign[var] = bit
            model = solve(assign, sat_cnt, unass_cnt, [var])
            if model is not None:
                return model
            del assign[var]
        return None

    assign, queue = {}, []
    for clause in clauses:
        if len(clause) == 1:
            lit = clause[0]
            if assign.get(abs(lit), lit > 0) != (lit > 0):
                return None
            if abs(lit) not in assign:
                assign[abs(lit)] = lit > 0
                queue.append(abs(lit))
        elif not clause:
            return None
    return solve(assign, [0] * len(clauses),
                 [len(c) for c in clauses], queue)


_CEGIS_MAX_ROUNDS = 100000


def _subset_minimal_revival(ast, subset_atoms, fixed,
                            free_atoms):
    """Subset-minimal subset of subset_atoms whose revival
    (subset atoms True, other subset atoms False, fixed
    atoms as given, free_atoms free to install/observe,
    everything else False) satisfies ast, or None if even
    the full set does not satisfy it (r32).

    Greedy single-atom deletion is not subset-minimal:
    ((dead0 and ((not dead1 and not dead2) or
    (dead1 and dead2))) if foo) has the unique minimal
    revival set {dead0}, but deleting either dead1 or
    dead2 alone from {dead0, dead1, dead2} breaks the
    entry, so a deletion fixpoint kept and counted all
    three. Instead SAT-search for a satisfying proper
    subset of the current set (subset-inclusion variables
    plus free install/scenario variables) and repeat;
    each round strictly shrinks the set, so at most
    len(subset_atoms) + 1 solves, and the result has no
    satisfying proper subset -- every atom in it is
    essential under this scenario/install semantics."""
    subset_set = set(subset_atoms)
    current = set(subset_atoms)
    first = True
    while True:
        cnf = _Cnf()
        sub_var = {a: cnf.new_var() for a in current}
        free_var = {}

        def lit(a):
            if a in subset_set:
                return (sub_var[a] if a in current
                        else -cnf.true_var)
            if a in fixed:
                return (cnf.true_var if fixed[a]
                        else -cnf.true_var)
            if a in free_atoms:
                if a not in free_var:
                    free_var[a] = cnf.new_var()
                return free_var[a]
            return -cnf.true_var

        clauses = cnf.clauses + [(cnf.encode(ast, lit),)]
        if first:
            first = False
            # First round also decides whether the full
            # set satisfies at all.
            model = _dpll(
                clauses,
                set(sub_var.values()) | set(free_var.values()),
                {**{v: False for v in sub_var.values()},
                 **{v: True for v in free_var.values()}})
            if model is None:
                return None
            current = {a for a in current
                       if model.get(sub_var[a], False)}
            if not current:
                return current
            continue
        if not current:
            return current
        # A satisfying proper subset must exclude at
        # least one atom of the current set.
        clauses.append(tuple(-sub_var[a]
                             for a in sorted(current)))
        model = _dpll(
            clauses,
            set(sub_var.values()) | set(free_var.values()),
            {**{v: False for v in sub_var.values()},
             **{v: True for v in free_var.values()}})
        if model is None:
            return current
        current = {a for a in current
                   if model.get(sub_var[a], False)}


def _conditional_cegis(ast, universe, available, monotone,
                       mixed, revival_atoms, scenario_atoms,
                       all_atoms, candidates=None, roles=None,
                       pref_hints=None):
    """Exact witness search by counterexample-guided
    blocking (r29 shared mixed guard explosion): a single
    connected component with many mixed alternatives under
    an available shared guard defeats exact guard-cut
    (the guard is installable, so cutting it only gives a
    counted superset) and made the variable search
    enumerate 2^24 mixed assignments. SAT over scenario +
    revival variables (reality False, revival True) with
    blocking clauses from install-subset and essentiality
    counterexamples: an install counterexample t blocks
    every scenario agreeing on non-available atoms with
    absent available atoms only where t installs them, a
    single clause over scenario literals, shared across
    candidates; an essentiality counterexample (trial
    revival without the candidate plus installs satisfies
    the entry) blocks likewise over scenario + revival
    literals, per candidate. Same witness semantics as
    the variable search: minimal revival set containing
    the candidate, no install subset of absent available
    alternatives satisfies the entry. Install
    counterexamples are subset-minimised for stronger
    blocking clauses, and one witness counts every
    revival atom essential under it."""
    scenario = set(scenario_atoms)
    revival = set(revival_atoms)
    cnf = _Cnf()
    s_var = {a: cnf.new_var() for a in scenario_atoms}
    r_var = {a: cnf.new_var() for a in revival_atoms}

    def reality_lit(a):
        return s_var[a] if a in scenario else -cnf.true_var

    def revival_lit(a):
        if a in scenario:
            return s_var[a]
        if a in revival:
            return r_var[a]
        return -cnf.true_var

    base = [(-cnf.encode(ast, reality_lit),),
            (cnf.encode(ast, revival_lit),)]
    base += cnf.clauses
    pref = {}
    for a, v in s_var.items():
        # Condition-role scenario atoms absent and other
        # scenario atoms present is the usual witness
        # shape; revival atoms absent except the candidate.
        pref[v] = not (roles and roles.get(
            a, [False, False, False])[2])
    for v in r_var.values():
        pref[v] = False
    branch = set(s_var.values()) | set(r_var.values())
    non_avail = [a for a in scenario_atoms
                 if a not in available]
    install_blocking = []
    ess_blocking = {}
    counted = set()
    remaining = list(candidates if candidates is not None
                     else revival_atoms)

    def install_model(s_val, revived):
        icnf = _Cnf()
        t_var = {}

        def lit(a):
            if a in monotone:
                return icnf.true_var
            if a in mixed:
                if s_val.get(a):
                    return icnf.true_var
                if a not in t_var:
                    t_var[a] = icnf.new_var()
                return t_var[a]
            if a in scenario:
                return (icnf.true_var if s_val[a]
                        else -icnf.true_var)
            if a in revived:
                return icnf.true_var
            return -icnf.true_var

        clauses = icnf.clauses + [(icnf.encode(ast, lit),)]
        imodel = _dpll(clauses, set(t_var.values()))
        if imodel is None:
            return None
        t_val = {a: imodel.get(v, False)
                 for a, v in t_var.items()}
        for a in sorted(t_val):
            if not t_val[a]:
                continue
            trial = clauses + [(-t_var[b],) for b in t_val
                               if not t_val[b] or b == a]
            if _dpll(trial, set(t_var.values())) is not None:
                t_val[a] = False
        return t_val

    def blocking(s_val, t_val, extra=()):
        clause = [-s_var[a] if s_val[a] else s_var[a]
                  for a in non_avail]
        clause += [s_var[a] for a, bit in t_val.items()
                   if not bit]
        clause.extend(extra)
        return tuple(dict.fromkeys(clause))

    seen_clauses = set()

    def add_blocking(scope, clauses, clause):
        # Progress guarantee (r31): every round must add a
        # blocking clause not seen before in its scope
        # (install clauses are shared, essentiality clauses
        # are per candidate); a repeat means the same
        # counterexample would recur forever.
        if (scope, clause) in seen_clauses:
            raise RuntimeError(
                'CEGIS blocking made no progress')
        seen_clauses.add((scope, clause))
        clauses.append(clause)

    while remaining:
        cand = remaining[0]
        for _round in range(_CEGIS_MAX_ROUNDS):
            cand_pref = dict(pref)
            for a, bit in (pref_hints or {}).get(
                    cand, {}).items():
                if a in s_var:
                    cand_pref[s_var[a]] = bit
            model = _dpll(
                base + install_blocking
                + ess_blocking.get(cand, [])
                + [(r_var[cand],)], branch, cand_pref)
            if model is None:
                remaining.remove(cand)
                break
            s_val = {a: model.get(s_var[a], False)
                     for a in scenario_atoms}
            r_set = {a for a in revival_atoms
                     if model.get(r_var[a], False)}
            t_val = install_model(s_val, frozenset())
            if t_val is not None:
                clause = blocking(s_val, t_val)
                if not clause:
                    return [a for a in revival_atoms
                            if a in counted]
                add_blocking('install', install_blocking, clause)
                continue
            # Shrink to a subset-minimal revival set before
            # judging essentiality (r31, subset-minimal by
            # SAT at r32): single-atom deletion from a
            # bloated model set counts atoms that are in
            # no minimal set -- a negative revival atom
            # forced True in the trial blocks the smaller
            # subset that would suffice without the
            # candidate ((dead0 and (dead1 or baz) and
            # (not dead1 or dead2)) if foo counted dead2
            # from {dead0, dead1, dead2}, although the only
            # minimal set is {dead0}), and even a deletion
            # fixpoint keeps jointly-inessential atoms
            # ((dead0 and ((not dead1 and not dead2) or
            # (dead1 and dead2))) if foo counted all
            # three). The subset SAT need not keep cand:
            # a subset-minimal set without cand is itself
            # the essentiality counterexample, and a
            # subset-minimal set with cand counts all its
            # atoms (each is essential in it).
            fixed = {a: s_val[a] for a in scenario_atoms
                     if a not in mixed or s_val.get(a)}
            for a in monotone:
                fixed[a] = True
            shrunk = _subset_minimal_revival(
                ast, sorted(r_set), fixed,
                {a for a in mixed if not s_val.get(a)})
            if shrunk is None:
                # The model revival set plus installs does
                # not satisfy the entry (monotone installs
                # break it): no witness from this model,
                # and no install counterexample to block
                # with. Fail closed rather than count or
                # loop on the same model.
                raise RuntimeError(
                    'CEGIS model revival set does not '
                    'satisfy with installs')
            t_val = install_model(s_val, shrunk - {cand})
            if t_val is None and cand in shrunk:
                counted.update(shrunk)
                remaining = [a for a in remaining
                             if a not in counted]
                break
            if t_val is None:
                # Subset-minimal set without cand, yet
                # installs alone (trial = shrunk) do not
                # satisfy: contradicts subset-minimality
                # under the same install semantics.
                raise RuntimeError(
                    'CEGIS subset-minimal set does not '
                    'satisfy with installs')
            # Block the exact shrunk set (cand inessential
            # there) and the exact bloated model set (not
            # minimal, since shrunk-cand plus installs
            # already suffices): the shrunk clause alone
            # does not block the generating model, whose
            # extra revival atoms satisfy it. Progress
            # (r32): the shrunk clause may repeat an
            # earlier round's (a different bloated model
            # shrinking to the same set), so dedup alone
            # is not a progress guarantee -- at least one
            # new essentiality clause must be added this
            # round (the exact model-set clause is
            # falsified by the generating model, so it
            # cannot already be present), else fail
            # closed instead of recurring forever.
            exact_sets = []
            for exact in (shrunk, r_set):
                if exact not in exact_sets:
                    exact_sets.append(exact)
            added = 0
            for exact in exact_sets:
                extra = [-r_var[a] for a in exact - {cand}]
                extra += [r_var[a] for a in revival_atoms
                          if a not in exact and a != cand]
                clause = blocking(s_val, t_val, extra)
                if not clause:
                    remaining.remove(cand)
                    break
                if (cand, clause) in seen_clauses:
                    continue
                add_blocking(
                    cand,
                    ess_blocking.setdefault(cand, []),
                    clause)
                added += 1
            else:
                if added == 0:
                    raise RuntimeError(
                        'CEGIS essentiality blocking made '
                        'no progress')
                continue
            break
        else:
            # Fail closed (r31): exhausting the inner round
            # cap must not restart the same candidate in
            # the outer loop forever.
            raise RuntimeError(
                'CEGIS round limit exhausted for %r' % (cand,))
    return [a for a in revival_atoms if a in counted]


def _conditional_ast(ast, universe,
                     inherited_available=frozenset(),
                     available_cap=None,
                     revival_cap=None,
                     inherited_revival=frozenset(),
                     _guard_depth=0):
    all_atoms = list(dict.fromkeys(_atoms(ast)))

    def native_reachable(a):
        if atom_kind(a) == 'modalias':
            return True
        if atom_kind(a) == 'packageand':
            comps = packageand_components(a)
            return bool(comps) and all(c in universe for c in comps)
        return False

    roles = _roles(ast, universe=universe)
    available = {a for a in all_atoms
                 if ((a in universe or native_reachable(a))
                     and roles.get(a, [False, False, False])[0])}
    # r29 guard-cut inheritance: an atom available in the
    # whole entry (positive outside-condition occurrence in
    # a part the guard assignment folded away) stays an
    # installable substitute inside a component even when
    # its local occurrences are condition/negative only --
    # recomputing _roles() locally erased that eligibility
    # and counted dead atoms installing it would mask
    # (false positive). Local monotone/mixed classification
    # below still governs how it is installed.
    available |= {a for a in inherited_available
                  if a in all_atoms
                  and (a in universe or native_reachable(a))}
    if available_cap is not None:
        # r31 guard-cut cap: _subst_const_fold can turn a
        # pure condition atom into a positive
        # outside-condition atom inside a component
        # (((dead1 and not g) unless a) folds to a under
        # g), and the local _roles() recompute then
        # promoted it to an installable substitute,
        # masking dead atoms in the component (false
        # negative) and breaking the counted-superset
        # invariant CEGIS verification relies on.
        # Availability is a whole-entry property: a
        # component's available set is capped at the
        # whole entry's, so folding can only remove
        # install options, never invent them.
        available &= set(available_cap)
    monotone = {a for a in available
                if not roles.get(a, [False, False, False])[1] and not roles.get(a, [False, False, False])[2]}
    mixed = available - monotone
    revival_atoms = [a for a in all_atoms
                     if a not in universe and is_plain(a)
                     and roles.get(a, [False, False, False])[0]]
    # r33 inherited_revival (symmetric to r29
    # inherited_available): revival eligibility is a
    # whole-entry property in both directions. Folding
    # can remove the positive outside-condition
    # occurrence that made a dead atom revival-eligible
    # in the whole entry, leaving it condition/negative
    # only inside a component whose witness revives it
    # (e.g. (y unless dead0) after (dead0 or bar) folds
    # away under bar); recomputing _roles() locally then
    # dropped it from the component revival set, a
    # false negative that also breaks the counted-
    # superset invariant CEGIS verification relies on
    # (candidates are drawn from the counted set).
    # Inherited atoms stay revival candidates in the
    # component; revival_cap below still bounds them
    # at the whole entry's set, so folding can neither
    # invent nor erase revival eligibility.
    for a in all_atoms:
        if a in inherited_revival and a not in revival_atoms \
                and a not in universe and is_plain(a):
            revival_atoms.append(a)
    revival_atoms = [a for a in all_atoms
                     if a in set(revival_atoms)]
    if revival_cap is not None:
        # r32 guard-cut revival_cap: _subst_const_fold can
        # turn a pure condition dead atom into a positive
        # outside-condition atom inside a component
        # ((not bar unless dead0) folds to dead0 under
        # bar), and the local _roles() recompute then
        # promoted it to a revival candidate, counting it
        # (and, via the plan revival-satisfiability check,
        # its sibling components) although the whole entry
        # has no witness reviving it. Revival eligibility
        # is a whole-entry property, like availability:
        # a component's revival set is capped at the whole
        # entry's, so folding can only remove revival
        # candidates, never invent them.
        revival_atoms = [a for a in revival_atoms
                         if a in revival_cap]
    if not revival_atoms:
        return []
    scenario_atoms = [a for a in all_atoms
                      if a in universe or native_reachable(a)]
    # Guard-cut decomposition (r28 multi-mixed explosion):
    # many distinct mixed alternatives in one component
    # under a shared guard -- (((dead0 if foo) and
    # and_i (dead_i or m_i)) if not bar) and
    # and_i (not m_i if bar) -- made the variable search
    # enumerate 2^24 mixed assignments although fixing the
    # non-available guard atoms (foo, bar) disconnects the
    # entry into atom-disjoint components decided locally,
    # as in the r25 AND-component decomposition. Guard
    # atoms are observed scenario variables an installation
    # subset cannot change, so per guard assignment the
    # components are independent: counted atoms union over
    # assignments and components, an assignment contributes
    # only when every component is revival-satisfiable.
    # Only for large problems (revival + mixed >= 20), guard
    # subsets of up to four of the eight most frequent
    # non-available atoms, and only when every assignment
    # decomposes into strictly smaller components (one
    # large component may remain; recursion on it is
    # strictly smaller and its own promotion/decomposition
    # decides it).
    if len(revival_atoms) + len(mixed) >= 20 \
            and _guard_depth == 0:
        from itertools import combinations as _combos
        from itertools import product as _product
        ast_freq = {}
        for a in _atoms(ast):
            ast_freq[a] = ast_freq.get(a, 0) + 1
        # r29: guard pool also includes available atoms
        # (shared mixed guard): cutting an installable
        # guard makes the plan counted set a superset of
        # the truth (component install checks cannot
        # install the folded guard), so those atoms are
        # verified exactly by CEGIS below. Non-available
        # guards are tried first (exact, no verification).
        guards = sorted(
            (a for a in scenario_atoms if a not in available),
            key=lambda a: (-ast_freq.get(a, 0), a))[:8]
        guards += [a for a in sorted(
            (a for a in scenario_atoms if a in available),
            key=lambda a: (-ast_freq.get(a, 0), a))
            if a not in guards][:8]
        hard = set(revival_atoms) | mixed
        subsets = [subset
                   for size in range(1, min(4, len(guards)) + 1)
                   for subset in _combos(guards, size)]
        subsets.sort(key=lambda subset: (
            any(a in available for a in subset), len(subset)))
        for subset in subsets:
            if True:
                plans = []
                ok = True
                for bits in _product((True, False),
                                     repeat=len(subset)):
                    spec = _subst_const_fold(
                        ast, dict(zip(subset, bits)))
                    if spec[0] == 'const':
                        plans.append((bits, []))
                        continue
                    conjuncts = _flatten(spec, 'and')
                    parent = list(range(len(conjuncts)))

                    def find(v):
                        while parent[v] != v:
                            parent[v] = parent[parent[v]]
                            v = parent[v]
                        return v

                    seen = {}
                    for i, c in enumerate(conjuncts):
                        for a in set(_atoms(c)):
                            if a in seen:
                                parent[find(i)] = find(seen[a])
                            else:
                                seen[a] = i
                    comps = {}
                    for i, c in enumerate(conjuncts):
                        comps.setdefault(find(i), []).append(c)
                    nodes = [c[0] if len(c) == 1
                             else ('and', *c)
                             for c in comps.values()]
                    if max(
                            len(hard & set(_atoms(n)))
                            for n in nodes) >= len(hard) \
                            or max(len(set(_atoms(n)))
                                   for n in nodes) \
                            >= len(all_atoms):
                        ok = False
                        break
                    plans.append((bits, nodes))
                if not ok:
                    continue
                counted = []
                counted_hints = {}
                for bits, nodes in plans:
                    if any(not _revival_sat(
                            n, universe,
                            revival_cap=set(revival_atoms))
                           for n in nodes):
                        continue
                    for n in nodes:
                        for a in _conditional_ast(
                                n, universe,
                                inherited_available=available,
                                available_cap=available,
                                revival_cap=set(revival_atoms),
                                inherited_revival=set(
                                    revival_atoms),
                                _guard_depth=_guard_depth + 1):
                            counted.append(a)
                            counted_hints.setdefault(
                                a, dict(zip(subset, bits)))
                counted_set = [a for a in all_atoms
                               if a in set(counted)]
                if any(a in available for a in subset):
                    counted_set = _conditional_cegis(
                        ast, universe, available, monotone,
                        mixed, revival_atoms, scenario_atoms,
                        all_atoms,
                        candidates=[a for a in counted_set
                                    if a in revival_atoms],
                        roles=roles,
                        pref_hints=counted_hints)
                return counted_set
    if len(revival_atoms) + len(mixed) >= 20:
        # Guard-cut did not decompose this entry (single
        # connected component / available shared guard):
        # exact CEGIS instead of 2^n variable search.
        return _conditional_cegis(
            ast, universe, available, monotone, mixed,
            revival_atoms, scenario_atoms, all_atoms,
            roles=roles)
    search_ast = _simplify(ast)
    # Monotone substitution (r22 masked explosion): monotone
    # alternatives are installed in every masked/trial check,
    # so substitute them True and simplify once. Dead atoms
    # covered only by a monotone alternative ((dead_i or
    # live_i) conjuncts) vanish from the masked AST; without
    # this the search enumerated revival subsets of masked
    # pairs because the all-installed state still mentioned
    # an unassigned condition atom and never pruned.
    def _subst_true(node, atoms):
        if node[0] == 'atom':
            return ('const', True) if node[1] in atoms else node
        if node[0] == 'const':
            return node
        return (node[0], *[_subst_true(c, atoms)
                           for c in node[1:]])
    masked_ast = _simplify(_subst_true(search_ast, monotone))
    # Fixed-point roles (r23 mixed masked explosion): a
    # mixed-role alternative whose negative/condition
    # occurrences all sit in branches the monotone
    # substitution satisfied ((dead_i or live_i) and
    # (not live_i or baz_i), baz_i monotone) occurs only
    # positively in the masked AST, so installing it can
    # only help satisfy the entry -- it is monotone for
    # every masked/trial check. Substitute such atoms True
    # and iterate: each round can expose the next atom in a
    # chain ((not live_i or live_{i+1}) links) as
    # positive-only. Without the fixed point the search
    # enumerated revival subsets of mixed-masked pairs
    # exactly as it once did for monotone pairs.
    promoted = set()
    while True:
        masked_roles = _roles(masked_ast, universe=universe)
        newly = {a for a in available - monotone - promoted
                 if a in masked_roles and masked_roles.get(a, [False, False, False])[0]
                 and not masked_roles[a][1]
                 and not masked_roles[a][2]}
        if not newly:
            break
        promoted |= newly
        masked_ast = _simplify(_subst_true(masked_ast, newly))
    if promoted:
        monotone = monotone | promoted
        mixed = mixed - promoted
    masked_freq = {}
    for a in _atoms(masked_ast):
        masked_freq[a] = masked_freq.get(a, 0) + 1
    freq = {}
    for a in _atoms(search_ast):
        freq[a] = freq.get(a, 0) + 1
    # Revival variables by descending frequency (r18): a
    # high-frequency dead atom decided late made the subset
    # search enumerate combinations of low-frequency atoms
    # first (revival-frequency explosion).
    revival_atoms.sort(key=lambda a: -freq.get(a, 0))
    # Freq-0 filter (r19): dead atoms simplified out of the
    # search AST (tautology/factored conjuncts) cannot affect
    # any witness and are never in a minimal revival set;
    # branching on them exploded the search when no witness
    # covered them (coverage early-stop never fired).
    revival_atoms = [a for a in revival_atoms
                     if freq.get(a) and masked_freq.get(a)]
    # Atoms simplified away (tautology/factored conjuncts, r17)
    # cannot affect the witness: never branch on them, even
    # though _roles marked them condition atoms.
    non_avail = sorted((a for a in scenario_atoms
                        if a not in available and freq.get(a)),
                       key=lambda a: -freq.get(a, 0))
    avail_scen = sorted((a for a in scenario_atoms
                         if a in available and freq.get(a)),
                        key=lambda a: -freq.get(a, 0))
    # Non-available scenario first: fixing the trigger makes
    # revival False prune at the first dead atom of a wide AND
    # branch instead of enumerating revival subsets (r15).
    # Branch specialization (r24 mixed explosion): mixed
    # available scenario atoms are assigned before revival
    # branching, so a mixed atom present in the scenario is
    # fixed installed (and absent ones are known absent)
    # when revival subsets are explored; branching revival
    # first enumerated subsets of mixed-masked pairs whose
    # masking depended on the unassigned mixed atom.
    variables = ([('s', a) for a in non_avail]
                 + [('s', a) for a in avail_scen if a in mixed]
                 + [('r', a) for a in revival_atoms]
                 + [('s', a) for a in avail_scen
                    if a not in mixed])
    counted = set()
    assign = {}

    def envs3():
        # Reality, revival, and installed-partial (monotone
        # alternatives installed, mixed alternatives unknown
        # unless already present in the scenario, dead plain
        # atoms absent). Non-candidate dead plain atoms are
        # False in revival too: they are never revived, and
        # leaving them unassigned defeated pruning (r15).
        reality, revival, installed = {}, {}, {}
        for a in all_atoms:
            if a not in universe and is_plain(a):
                reality[a] = installed[a] = False
                revival[a] = (assign.get(('r', a))
                              if a in revival_atoms else False)
            elif a in monotone:
                reality[a] = revival[a] = assign.get(('s', a))
                installed[a] = True
            elif a in mixed:
                reality[a] = revival[a] = assign.get(('s', a))
                installed[a] = (True if assign.get(('s', a))
                                else None)
            elif ('s', a) in assign:
                reality[a] = revival[a] = installed[a] = \
                    assign[('s', a)]
            elif a not in universe and not native_reachable(a):
                reality[a] = revival[a] = installed[a] = False
        return reality, revival, installed

    def install_sat(free_non_avail):
        """Exists an installation subset of mixed alternatives
        (monotone all installed, dead plain absent) satisfying
        the entry? free_non_avail: unassigned non-available
        scenario atoms are free (partial node; a False answer
        means no completion is masked) rather than fixed by a
        completion that sets available scenario atoms absent."""
        env = {}
        for a in all_atoms:
            if a not in universe and is_plain(a):
                env[a] = False
            elif a in monotone:
                env[a] = True
            elif a in mixed:
                if assign.get(('s', a)):
                    env[a] = True
                # absent mixed atoms stay free in env:
                # the SAT decides install-or-not.
            elif ('s', a) in assign:
                env[a] = assign[('s', a)]
            elif a in scenario_atoms:
                if not (free_non_avail and freq.get(a)):
                    env[a] = False
            else:
                env[a] = False

        # r24: specialized component SAT, not free-atom
        # subset enumeration (mixed mutual-subset explosion).
        return _sat_specialized(masked_ast, env)

    def record(true_revived):
        # Per-scenario subset-minimal record (r21, subset-
        # minimal by SAT at r32): shrink true_revived to a
        # subset-minimal set under this scenario (trial
        # revival plus installable alternatives: monotone
        # installed, mixed free to install unless already
        # present in the scenario -- a present mixed atom
        # cannot be uninstalled, r22 -- unassigned scenario
        # atoms free), then count the shrunk set's atoms
        # directly. Greedy single-atom deletion to a
        # fixpoint is not subset-minimal: ((dead0 and
        # ((not dead1 and not dead2) or (dead1 and dead2)))
        # if foo) counted all three although the only
        # minimal set is {dead0}. No global subset
        # suppression: minimality is per scenario --
        # {dead1} minimal under not-bar must not suppress
        # {dead1, dead2} minimal under bar, which is the
        # only witness counting dead2. Sound under a
        # partial scenario: reality False / revival True
        # are three-valued robust, no proper subset of the
        # shrunk set satisfies under any completion of the
        # free atoms plus installs, so some completion
        # makes each kept atom essential, and the install
        # check that gated this record explored a superset
        # of that completion's install options.
        fixed = {}
        free_atoms = set()
        for a in all_atoms:
            if a not in universe and is_plain(a):
                continue  # subset atoms / other dead: False
            elif a in monotone:
                fixed[a] = True
            elif a in mixed:
                if assign.get(('s', a)):
                    fixed[a] = True
                else:
                    free_atoms.add(a)
            elif ('s', a) in assign:
                fixed[a] = assign[('s', a)]
            elif a in scenario_atoms:
                free_atoms.add(a)
            else:
                fixed[a] = False
        shrunk = _subset_minimal_revival(
            masked_ast, sorted(true_revived), fixed,
            free_atoms)
        if shrunk is None:
            # True-revived plus installs/free completions
            # does not satisfy the masked entry: count
            # nothing from this node rather than the
            # unshrunk set.
            return set()
        counted.update(shrunk)
        return shrunk

    all_inst_cache = {}

    def search(i):
        # Coexisting-witness early stop (r21): once every
        # revival candidate is counted by some per-scenario
        # minimal record, no further witness can add an atom,
        # however many minimal sets coexist (AND of OR pairs
        # has 2^n). Counted records are sound per scenario
        # (see record), so no verified-only restriction.
        if len(counted) == len(revival_atoms):
            return
        # Uncounted-subtree prune: atoms countable in this
        # subtree are revived-True or still unassigned; if
        # every uncounted atom is already assigned False here,
        # exploring completions cannot count anything new.
        uncounted = [a for a in revival_atoms if a not in counted]
        if uncounted and all(assign.get(('r', a)) is False
                             for a in uncounted):
            return
        # All-installed masked prune (r20 freq>0 masked
        # explosion): installing every absent available
        # alternative reaches the all-available-True state
        # from any scenario, so if that state satisfies the
        # entry (dead plain absent, non-available scenario
        # atoms as assigned/unknown), every completion is
        # masked. Cached (r21): the state depends only on
        # assigned non-available atoms, so revival/available
        # branching reuses it instead of re-substituting and
        # re-simplifying the whole AST at every node
        # (coexisting-witness explosion).
        cache_key = tuple((a, assign[('s', a)]) for a in non_avail
                          if ('s', a) in assign)
        masked_all = all_inst_cache.get(cache_key)
        if masked_all is None:
            all_inst = {}
            for a in all_atoms:
                if a in available:
                    all_inst[a] = True
                elif a not in universe and is_plain(a):
                    all_inst[a] = False
                elif ('s', a) in assign:
                    all_inst[a] = assign[('s', a)]
                elif a not in universe and not native_reachable(a):
                    all_inst[a] = False
            def subst(node):
                if node[0] == 'atom':
                    return (('const', all_inst[node[1]])
                            if node[1] in all_inst else node)
                if node[0] == 'const':
                    return node
                return (node[0], *[subst(c) for c in node[1:]])
            # Substitute + simplify, not just three-valued eval:
            # (live and True) or (not live and True) is True for
            # every observed live, which _eval3 leaves unknown.
            masked_all = _simplify(subst(masked_ast)) == \
                ('const', True)
            all_inst_cache[cache_key] = masked_all
        if masked_all:
            return
        true_revived = {a for a in revival_atoms
                        if assign.get(('r', a)) is True}
        # No subset-coverage prune (r19/r21): a recorded
        # per-scenario minimal set does not make this subtree
        # useless -- under the opposite scenario polarity the
        # same revival superset can shrink to a different
        # minimal set counting different atoms. Only the
        # counted-union stop and uncounted-subtree prune
        # above are sound.
        revival_assigned = sum(1 for a in revival_atoms
                               if ('r', a) in assign)
        if revival_assigned == len(revival_atoms) \
                and not true_revived:
            return
        reality, revival, installed = envs3()
        r_val = _eval3(search_ast, reality)
        if r_val is True:
            return
        v_val = _eval3(search_ast, revival)
        if v_val is False:
            return
        if _eval3(search_ast, installed) is True:
            return  # masked under every completion
        if r_val is False and v_val is True and true_revived:
            # Witness at a partial node (r16, relaxed r21):
            # record the per-scenario minimal shrink of
            # true_revived (unassigned revival atoms False in
            # the witness completion) as soon as it can count
            # an uncounted atom, but return only once every
            # revival variable is assigned -- returning earlier
            # pruned smaller or different minimal sets in
            # sibling subtrees (search early-return false
            # negatives). With revival fully assigned every
            # completion below shares this revival set, so
            # returning is sound and keeps irrelevant scenario
            # atoms (tautology conjuncts) from enumerating 2^n
            # completions. A masked verdict is exact only once
            # non-available scenario atoms are all assigned;
            # otherwise fall through and branch.
            if all(('s', a) in assign for a in non_avail):
                masked = install_sat(free_non_avail=False)
                if not masked:
                    shrunk = record(true_revived) \
                        if true_revived - counted else true_revived
                    # r22 early return: returning with revival
                    # fully assigned pruned other available-
                    # scenario completions whose per-scenario
                    # minimal set counts atoms this scenario's
                    # shrink dropped. Return only when every
                    # revived atom was counted here.
                    if revival_assigned == len(revival_atoms) \
                            and shrunk == true_revived:
                        return
                # Masked under installable-unassigned-mixed is
                # not exact while available scenario atoms are
                # unassigned: a completion where a mixed atom is
                # present (cannot be uninstalled) may be
                # unmasked. Only prune a masked node when every
                # available scenario atom is assigned, or the
                # unassigned ones no longer occur in the
                # simplified AST (tautology conjuncts), else
                # fall through. An unmasked partial-revival node
                # never returns here: sibling revival supersets
                # under this scenario can count other atoms.
                elif all(('s', a) in assign or not freq.get(a)
                         for a in avail_scen):
                    return
            elif not install_sat(free_non_avail=True):
                shrunk = record(true_revived) \
                    if true_revived - counted else true_revived
                if revival_assigned == len(revival_atoms) \
                        and shrunk == true_revived:
                    return
        if i == len(variables):
            return
        var = variables[i]
        bits = (False, True) if var[0] == 'r' else (True, False)
        # Unit propagation (r27 mixed single-component
        # explosion): a bit making reality True or revival
        # False can never witness, and a revival bit whose
        # reality/revival/installed three-valued outcomes
        # match the other bit is irrelevant here (minimal
        # sets take False). Without this, a shared-guard
        # mixed component enumerated revival subsets
        # although each dead atom was forced by its pair.
        # Absence prune (r27): if the variable's atom no
        # longer occurs in the AST specialized by the
        # current assignment (its pair already satisfied
        # by a present mixed atom), truth and install
        # checks are independent of it; one bit suffices.
        spec_env = {}
        for (kind_v, a), bit_v in assign.items():
            spec_env[a] = bit_v
        for a in all_atoms:
            if a not in universe and not native_reachable(a) \
                    and a not in revival_atoms:
                spec_env.setdefault(a, False)
        def _subst_env(node):
            if node[0] == 'atom':
                return (('const', spec_env[node[1]])
                        if node[1] in spec_env else node)
            if node[0] == 'const':
                return node
            return (node[0], *[_subst_env(c)
                               for c in node[1:]])
        absent = var[1] not in _atoms(
            _simplify(_subst_env(search_ast)))
        viable = []
        for bit in bits:
            assign[var] = bit
            reality, revival, installed = envs3()
            outcome = (_eval3(search_ast, reality),
                       _eval3(search_ast, revival),
                       _eval3(search_ast, installed))
            del assign[var]
            if outcome[0] is not True and outcome[1] is not False:
                viable.append((bit, outcome))
        if absent and viable:
            viable = viable[:1]
        for bit, _outcome in viable:
            assign[var] = bit
            search(i + 1)
            del assign[var]

    search(0)
    return [a for a in revival_atoms if a in counted]

def atom_kind(a):
    if a.startswith('/'):
        return 'file-path'
    # Solver-native Supplements triggers are their own kinds (r2):
    # modalias(...) hardware matches and packageand(a:b) conjunctions
    # must not be lumped into generic namespace counts.
    if _MODALIAS_RE.fullmatch(a):
        return 'modalias'
    if _PACKAGEAND_RE.fullmatch(a):
        return 'packageand'
    if '.so' in a:
        return 'soname'
    # r3: one namespace kind for every capability namespace, whether
    # written prefix(...) (perl(Foo), rubygem(foo), autoyast(add-on),
    # filesystem(btrfs), product(openSUSE), foo(x86-64)) or with a
    # colon (pattern:base, perl(Foo::Bar)). The old colon-based split
    # into namespace/paren-capability classified the same namespace
    # differently depending on its argument (autoyast(add-on) vs
    # autoyast(files:...)), which docs and code disagreed on.
    if '(' in a or ':' in a:
        return 'namespace'
    return 'plain-name'


def is_plain(a):
    return atom_kind(a) == 'plain-name'
