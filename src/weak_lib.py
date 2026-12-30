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


def _eval(node, env):
    kind = node[0]
    if kind == 'const':
        return node[1]
    if kind == 'atom':
        return env[node[1]]
    if kind == 'not':
        return not _eval(node[1], env)
    if kind == 'and':
        return all(_eval(c, env) for c in node[1:])
    if kind == 'or':
        return any(_eval(c, env) for c in node[1:])
    if kind == 'without':
        return _eval(node[1], env) and not _eval(node[2], env)
    if kind == 'implies':
        return (not _eval(node[1], env)) or _eval(node[2], env)
    if kind == 'unless':
        return _eval(node[2], env) or _eval(node[1], env)
    if kind == 'ite':
        return _eval(node[2], env) if _eval(node[1], env) \
            else _eval(node[3], env)
    raise ValueError(kind)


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


def _can_be(node, universe, value, extra_live=frozenset()):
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
    if not value:
        node = ('not', node)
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
    return _can_be(_simplify(ast), universe, True,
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
        op = kind if not neg else ('or' if kind == 'and' else 'and')
        return (op, _nnf(node[1], neg), _nnf(node[2], neg))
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


def _cond_cubes(node, neg=False):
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
        a, b = _cond_cubes(node[1], neg), _cond_cubes(node[2], neg)
        if a is None or b is None:
            return None
        if op == 'or':
            cubes = a + b
        else:
            cubes = []
            for ca in a:
                for cb in b:
                    if all(ca.get(k, v) == v for k, v in cb.items()):
                        cubes.append({**ca, **cb})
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


def _ite_dnf(node, universe=frozenset()):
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
        env = {a: False for c in rest for a in _atoms(c)
               if a not in universe}
        if _sat_specialized(('and', *rest), env):
            return None
        return frozenset(dead)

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
                        flipped_cubes = [
                            {**c, a: not c[a]} if a in c else c
                            for c in group_cubes]
                        invariant[a] = union_covers(
                            group_cubes, flipped_cubes)
                    if invariant[a]:
                        return None
                    if has_pos_context and not all(
                            a in c for c in group_cubes) \
                            and union_covers(group_cubes,
                                             [cube]):
                        return None
    return cond, rests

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
                recorded = set()
                calls = [0]

                def grow(current, frontier, excluded):
                    calls[0] += 1
                    if calls[0] > 8000 \
                            or len(recorded) >= 800:
                        return
                    if len(current) >= 5:
                        recorded.add(frozenset(current))
                        if len(current) == 6:
                            return
                    for a in sorted(
                            frontier,
                            key=lambda x: (len(adj[x]), x)):
                        grow(current | {a},
                             (frontier | adj[a]) - current
                             - {a} - excluded,
                             excluded)
                        excluded = excluded | {a}
                        if calls[0] > 8000 \
                                or len(recorded) >= 800:
                            return

                for seed in sorted(
                        cand_sorted,
                        key=lambda x: (len(adj[x]), x)):
                    grow({seed}, set(adj[seed]), set())
                    if calls[0] > 8000 \
                            or len(recorded) >= 800:
                        break
                cand_atom_sets += [set(a) for a in recorded]
            for aset in cand_atom_sets:
                for sub in (
                        tuple(i for i in range(len(branches))
                              if aset & branch_atoms[i]),
                        tuple(i for i in range(len(branches))
                              if mention_sets[i]
                              and mention_sets[i] <= aset)):
                    if 1 < len(sub) < len(branches) \
                            and sub not in seen_subsets:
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
        subsets = sorted(dict.fromkeys(subsets),
                         key=len, reverse=True)
        both_pol = set()
        pol_all = {}
        for b in branches:
            for c in _branch_conjuncts(b):
                for cube in _cond_cubes(c) or []:
                    for a, pp in cube.items():
                        pol_all.setdefault(a, set()).add(pp)
        both_pol = {a for a, ps in pol_all.items()
                    if len(ps) == 2}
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
            if any(any(a in rest_atoms and a not in universe
                       and is_plain(a) for a in _atoms(b))
                   and both_pol & set(_atoms(b))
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
        _roles(node[1], polarity, in_cond, acc, universe)
        _roles(node[2], polarity, in_cond, acc, universe)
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
            counted = []
            for comp in comps.values():
                node = comp[0] if len(comp) == 1 else ('and', *comp)
                # Every component must be revival-satisfiable
                # (dead plain atoms free to revive, other dead
                # atoms False), else no global witness exists.
                env = {a: False for a in set(_atoms(node))
                       if a not in universe and not is_plain(a)}
                if not _sat_specialized(node, env):
                    return []
                counted.extend(_conditional_ast(node, universe))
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


def _conditional_ast(ast, universe):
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
    monotone = {a for a in available
                if not roles.get(a, [False, False, False])[1] and not roles.get(a, [False, False, False])[2]}
    mixed = available - monotone
    revival_atoms = [a for a in all_atoms
                     if a not in universe and is_plain(a)
                     and roles.get(a, [False, False, False])[0]]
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
    if len(revival_atoms) + len(mixed) >= 20:
        from itertools import combinations as _combos
        from itertools import product as _product
        ast_freq = {}
        for a in _atoms(ast):
            ast_freq[a] = ast_freq.get(a, 0) + 1
        guards = sorted(
            (a for a in scenario_atoms if a not in available),
            key=lambda a: (-ast_freq.get(a, 0), a))[:8]
        hard = set(revival_atoms) | mixed
        for size in range(1, min(4, len(guards)) + 1):
            for subset in _combos(guards, size):
                plans = []
                ok = True
                for bits in _product((True, False),
                                     repeat=size):
                    spec = _subst_const_fold(
                        ast, dict(zip(subset, bits)))
                    if spec[0] == 'const':
                        plans.append([])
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
                    plans.append(nodes)
                if not ok:
                    continue
                counted = []
                for nodes in plans:
                    if any(not _sat_specialized(
                            n, {a: False
                                for a in set(_atoms(n))
                                if a not in universe
                                and not is_plain(a)})
                           for n in nodes):
                        continue
                    for n in nodes:
                        counted.extend(
                            _conditional_ast(n, universe))
                return [a for a in all_atoms
                        if a in set(counted)]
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
        free = []
        for a in all_atoms:
            if a not in universe and is_plain(a):
                env[a] = False
            elif a in monotone:
                env[a] = True
            elif a in mixed:
                if assign.get(('s', a)):
                    env[a] = True
                elif freq.get(a):
                    free.append(a)
            elif ('s', a) in assign:
                env[a] = assign[('s', a)]
            elif a in scenario_atoms:
                if free_non_avail and freq.get(a):
                    free.append(a)
                else:
                    env[a] = False
            else:
                env[a] = False

        # r24: specialized component SAT, not free-atom
        # subset enumeration (mixed mutual-subset explosion).
        return _sat_specialized(masked_ast, env)

    def record(true_revived):
        # Per-scenario minimal record (r21): shrink to a
        # fixpoint under this scenario (revival atoms occur
        # negatively too, so one greedy pass can leave an atom
        # that later drops made inessential), then count the
        # shrunk set's atoms directly. No global subset
        # suppression: minimality is per scenario -- {dead1}
        # minimal under not-bar must not suppress
        # {dead1, dead2} minimal under bar, which is the only
        # witness counting dead2. Sound under a partial
        # scenario: reality False / revival True are
        # three-valued robust, a kept atom's trial is not
        # True so some completion makes it essential, and the
        # install check that gated this record explored a
        # superset of that completion's install options.
        def trial_suffices(trial):
            # Trial revival plus installable alternatives:
            # monotone alternatives installed, mixed ones free
            # to install, unassigned scenario atoms free. A
            # dead atom covered by an installable alternative
            # ((deadpkg or foo) and dead2) if bar, foo absent
            # in the scenario but installable) is not essential
            # even though trial revival alone is only unknown
            # under the partial scenario.
            env, free = {}, []
            for a in all_atoms:
                if a not in universe and is_plain(a):
                    env[a] = a in trial
                elif a in monotone:
                    env[a] = True
                elif a in mixed:
                    # r22: a mixed alternative already present
                    # in the scenario cannot be uninstalled;
                    # freeing it let trial_suffices shrink away
                    # a dead atom essential only because the
                    # mixed atom is present (trial mixed
                    # installed). Absent/unassigned mixed atoms
                    # are free to install or not.
                    if assign.get(('s', a)):
                        env[a] = True
                    else:
                        free.append(a)
                elif ('s', a) in assign:
                    env[a] = assign[('s', a)]
                elif a in scenario_atoms:
                    free.append(a)
                else:
                    env[a] = False

            return _sat_specialized(masked_ast, env)

        shrunk = set(true_revived)
        changed = True
        while changed:
            changed = False
            for a in sorted(shrunk, key=lambda x: freq.get(x, 0)):
                trial = shrunk - {a}
                if trial and trial_suffices(trial):
                    shrunk = trial
                    changed = True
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
