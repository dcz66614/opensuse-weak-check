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
COMPARATORS = {'>=', '<=', '!=', '>', '<', '='}
_TOKEN_RE = re.compile(r'\(|\)|[^\s()]+(?:\([^()]*\)[^\s()]*)*')


_VALID_ATTACHED = re.compile(r'^(?:>=|<=|!=|>|<|=)[^<>=!]+$')
_COMPARATOR_LIKE = re.compile(r'^[<>=!~]+(?:[^<>=!~].*)?$')


def _is_comparator_like(tok):
    """Standalone comparator/residue token: >=, ==, <>, !, ~>, >=1,
    ==1. A comparator inside capability parentheses is not depth 0
    and never reaches here as a standalone token."""
    if tok.startswith('!') and not tok.startswith('!='):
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
                             or (ch == '!' and tok[i + 1:i + 2] == '=')
                             or (ch == '~' and tok[i + 1:i + 2] == '>')):
            if i == 0:
                return [tok]  # standalone residue, handled by caller
            rest = tok[i:]
            if _VALID_ATTACHED.match(rest):
                return [tok[:i]]
            return [tok[:i], rest]
        elif depth == 0 and ch == '!' and tok[i + 1:i + 2] != '=':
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
            node = ('and', node, ('not', rhs) if op == 'without' else rhs)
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
    if kind == 'atom':
        return env[node[1]]
    if kind == 'not':
        return not _eval(node[1], env)
    if kind == 'and':
        return _eval(node[1], env) and _eval(node[2], env)
    if kind == 'or':
        return _eval(node[1], env) or _eval(node[2], env)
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
    else:
        for child in node[1:]:
            _atoms(child, acc)
    return acc


def _eval3(node, env):
    """Three-valued evaluation: True/False if decided under the
    partial assignment env, else None."""
    kind = node[0]
    if kind == 'atom':
        return env.get(node[1])
    if kind == 'not':
        v = _eval3(node[1], env)
        return None if v is None else not v
    if kind == 'and':
        a, b = _eval3(node[1], env), _eval3(node[2], env)
        if a is False or b is False:
            return False
        return True if a and b else None
    if kind == 'or':
        a, b = _eval3(node[1], env), _eval3(node[2], env)
        if a or b:
            return True
        return False if a is False and b is False else None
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
    """Exact satisfiability by backtracking with three-valued
    pruning; dead atoms are forced False. No atom-count guard:
    expressions of any width are decided exactly."""
    atoms = list(dict.fromkeys(_atoms(node)))
    env = {a: False for a in atoms
           if a not in universe and a not in extra_live}
    free = [a for a in atoms if a not in env]

    def search(i):
        v = _eval3(node, env)
        if v is not None:
            return v == value
        if i == len(free):
            return False
        a = free[i]
        for bit in (True, False):
            env[a] = bit
            if search(i + 1):
                del env[a]
                return True
            del env[a]
        return False

    return search(0)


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
    return _can_be(ast, universe, True, extra_live), dead, live


def packageand_components(a):
    """Components of a packageand(a:b) conjunction trigger, else []."""
    if a.startswith('packageand(') and a.endswith(')'):
        return a[len('packageand('):-1].split(':')
    return []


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


def _negative_form(node):
    """All literals negative (not foo, and(not foo, not bar),
    or(not foo, not bar)): the DeMorgan writing of a condition.
    A plain live alternative (dead or foo) has no negative side
    and is not a conditional (r12)."""
    if node[0] == 'not':
        return node[1][0] == 'atom'
    if node[0] in ('and', 'or'):
        return _negative_form(node[1]) and _negative_form(node[2])
    return False


def _as_implies(node):
    """(not B or A) is B -> A, including compound B written in
    DeMorgan form: ((not foo and not bar) or dead) is
    (dead if (foo or bar)) (r12). Returns (cond, branch) or None.
    Either side may be the negative (condition) side."""
    if node[0] != 'or':
        return None
    for neg_side, branch in ((node[1], node[2]), (node[2], node[1])):
        if _negative_form(neg_side):
            return _nnf(neg_side, True), branch
    return None


def _positive_atoms(node, polarity=True, in_cond=False):
    """Atoms with a positive literal occurrence outside condition
    position. Condition atoms are scenario variables, not
    installable alternatives; branch/sibling positive atoms are
    available to install (r12)."""
    kind = node[0]
    if kind == 'atom':
        return {node[1]} if polarity and not in_cond else set()
    if kind == 'not':
        return _positive_atoms(node[1], not polarity, in_cond)
    if kind in ('and', 'or'):
        return (_positive_atoms(node[1], polarity, in_cond)
                | _positive_atoms(node[2], polarity, in_cond))
    if kind == 'implies':
        return (_positive_atoms(node[1], polarity, True)
                | _positive_atoms(node[2], polarity, in_cond))
    if kind == 'unless':
        return (_positive_atoms(node[1], polarity, in_cond)
                | _positive_atoms(node[2], polarity, True))
    if kind == 'ite':
        return (_positive_atoms(node[1], polarity, True)
                | _positive_atoms(node[2], polarity, in_cond)
                | _positive_atoms(node[3], polarity, in_cond))
    return set()


def _flatten(node, op):
    if node[0] == op:
        return _flatten(node[1], op) + _flatten(node[2], op)
    return [node]


def _is_negation(a, b):
    return _nnf(a, True) == _nnf(b)


def _as_ite_expansion(node):
    """DNF conditional ((X and B) or ((not X) and C)) ==
    (B if X else C), either OR order, X any subexpression (r13).
    Returns (cond, then_branch, else_branch) or None."""
    if node[0] != 'or':
        return None
    sides = _flatten(node, 'or')
    if len(sides) != 2 or any(s[0] != 'and' for s in sides):
        return None
    for first, second in ((sides[0], sides[1]), (sides[1], sides[0])):
        for cond in _flatten(first, 'and'):
            for other in _flatten(second, 'and'):
                if _is_negation(cond, other):
                    then_b = [x for x in _flatten(first, 'and')
                              if x != cond]
                    else_b = [x for x in _flatten(second, 'and')
                              if x != other]
                    def join(xs):
                        out = xs[0]
                        for x in xs[1:]:
                            out = ('and', out, x)
                        return out
                    if then_b and else_b:
                        return cond, join(then_b), join(else_b)
    return None


def conditional_dead_plain(expr, universe):
    """Dead plain atoms in a triggered branch of if/unless/else
    (or its DeMorgan equivalent) whose trigger is reachable:
    satisfiable entry, silently dead target when the condition
    holds. Reported separately from the headline.

    r12 root-pivotal witness: a candidate counts iff it belongs
    to a minimal revival set R of dead plain atoms for which
    some scenario assignment (live atoms free, dead plain atoms
    False in reality, dead non-plain atoms free only if
    solver-native modalias / all-components-live packageand,
    other dead non-plain atoms False) makes the trigger hold in
    both reality and revival, the whole entry False in reality
    and True after reviving R, and no subset of the available
    positive alternatives (live/native atoms occurring positively
    outside condition position) can be installed instead to
    satisfy the entry under the trigger. Sibling constraints
    need no special casing: they are part of the root entry, so
    without/not siblings, OR/ite siblings and same-trigger
    conjunctions are all judged by the same witness. A live OR
    sibling masks because installing it satisfies the root; a
    without sibling does not block because the scenario leaves
    it absent and installing it would not satisfy the root."""
    if expr in universe:
        return []
    # Conditional rot is separate from the headline: an entry that
    # is already unsatisfiable is F, not conditional (r4 sat guard;
    # e.g. (dead unless alsodead) must not double-count).
    if not eval_expr(expr, universe)[0]:
        return []
    parts = parts_of(expr)
    try:
        ast = _nnf(_Parser(parts).parse())
    except ValueError:
        return []
    out = []
    all_atoms = list(dict.fromkeys(_atoms(ast)))

    def native_reachable(a):
        if atom_kind(a) == 'modalias':
            return True
        if atom_kind(a) == 'packageand':
            return all(c in universe
                       for c in packageand_components(a))
        return False

    positive = _positive_atoms(ast)
    available = {a for a in positive
                 if a in universe or native_reachable(a)}
    revival_atoms = [a for a in all_atoms
                     if a not in universe and is_plain(a)
                     and a in positive]
    scenario_atoms = [a for a in all_atoms
                      if a in universe or native_reachable(a)]

    def collect(branch, triggers):
        candidates = [a for a in dict.fromkeys(_atoms(branch))
                      if a in revival_atoms
                      and a in _positive_atoms(branch)]
        if not candidates:
            return
        minimal = []
        variables = ([('s', a) for a in scenario_atoms]
                     + [('r', a) for a in revival_atoms])
        assign = {}

        def envs(completed=False):
            reality, revival = {}, {}
            for a in all_atoms:
                if a not in universe and is_plain(a):
                    reality[a] = False
                    revival[a] = assign.get(('r', a),
                                           False if completed else None)
                elif ('s', a) in assign:
                    reality[a] = revival[a] = assign[('s', a)]
                elif completed:
                    reality[a] = revival[a] = a in available
                elif a not in universe and not native_reachable(a):
                    reality[a] = revival[a] = False
            return reality, revival

        def masked_by_available(reality):
            # Installing some subset of the available alternatives
            # currently absent satisfies entry+trigger in reality:
            # the dead target is masked, witness invalid.
            absent = [a for a in available if not reality.get(a)]
            for mask in range(1, 1 << len(absent)):
                env = dict(reality)
                for i, a in enumerate(absent):
                    if mask >> i & 1:
                        env[a] = True
                if (all(_eval(node, env) == want
                        for node, want in triggers)
                        and _eval(ast, env)):
                    return True
            return False

        def search(i):
            true_revived = {a for a in revival_atoms
                            if assign.get(('r', a)) is True}
            if any(m <= true_revived for m in minimal):
                return
            reality, revival = envs()
            for node, want in triggers:
                for env in (reality, revival):
                    v = _eval3(node, env)
                    if v is not None and v != want:
                        return
            if _eval3(ast, reality) is True:
                return
            if _eval3(ast, revival) is False:
                return
            decided = (
                _eval3(ast, reality) is False
                and _eval3(ast, revival) is True
                and all(_eval3(node, env) == want
                        for node, want in triggers
                        for env in (reality, revival)))
            if decided or i == len(variables):
                if not true_revived:
                    return
                reality, revival = envs(completed=True)
                if not (all(_eval(node, env) == want
                            for node, want in triggers
                            for env in (reality, revival))
                        and not _eval(ast, reality)
                        and _eval(ast, revival)):
                    return
                if masked_by_available(reality):
                    return
                minimal[:] = [m for m in minimal
                              if not true_revived < m]
                minimal.append(true_revived)
                return
            var = variables[i]
            for bit in (True, False):
                assign[var] = bit
                search(i + 1)
                del assign[var]

        search(0)
        out.extend(a for a in candidates
                   if any(a in m for m in minimal))

    def visit(node, triggers=()):
        # Condition subexpressions are not visited: a dead atom in
        # condition position is not a conditional target. Sibling
        # subexpressions are visited with the same triggers; the
        # root-pivotal witness in collect() judges siblings.
        ite = _as_ite_expansion(node)
        if ite:
            cond, then_b, else_b = ite
            ctx_t = triggers + ((cond, True),)
            ctx_f = triggers + ((cond, False),)
            collect(then_b, ctx_t)
            collect(else_b, ctx_f)
            visit(then_b, ctx_t)
            visit(else_b, ctx_f)
            return
        imp = _as_implies(node)
        if imp:
            cond, branch = imp
            ctx = triggers + ((cond, True),)
            collect(branch, ctx)
            visit(branch, ctx)
            return
        kind = node[0]
        if kind == 'implies':
            ctx = triggers + ((node[1], True),)
            collect(node[2], ctx)
            visit(node[2], ctx)
        elif kind == 'unless':
            ctx = triggers + ((node[2], False),)
            collect(node[1], ctx)
            visit(node[1], ctx)
        elif kind == 'ite':
            ctx_t = triggers + ((node[1], True),)
            ctx_f = triggers + ((node[1], False),)
            collect(node[2], ctx_t)
            collect(node[3], ctx_f)
            visit(node[2], ctx_t)
            visit(node[3], ctx_f)
        elif kind in ('and', 'or'):
            visit(node[1], triggers)
            visit(node[2], triggers)
        # 'not' only wraps atoms after NNF; nothing to visit.

    visit(ast)
    return list(dict.fromkeys(out))


def atom_kind(a):
    if a.startswith('/'):
        return 'file-path'
    # Solver-native Supplements triggers are their own kinds (r2):
    # modalias(...) hardware matches and packageand(a:b) conjunctions
    # must not be lumped into generic namespace counts.
    if a.startswith('modalias('):
        return 'modalias'
    if a.startswith('packageand('):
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
