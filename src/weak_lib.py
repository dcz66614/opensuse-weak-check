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


def _as_implies(node):
    """(not B or A) / (A or not B) is B -> A (r10): recognise the
    DeMorgan writing of a conditional branch. Returns
    (cond, branch) or None."""
    if node[0] != 'or':
        return None
    for neg_side, branch in ((node[1], node[2]), (node[2], node[1])):
        if neg_side[0] == 'not':
            return neg_side[1], branch
    return None


def _cond_branch_atoms(node):
    """Dead-target position atoms of a conditional node (implies /
    unless / ite / DeMorgan or-form), else empty set. Used to tell
    a same-target sibling branch from a masking alternative."""
    imp = _as_implies(node)
    if imp:
        return set(_atoms(imp[1]))
    if node[0] == 'implies':
        return set(_atoms(node[2]))
    if node[0] == 'unless':
        return set(_atoms(node[1]))
    if node[0] == 'ite':
        return set(_atoms(node[2])) | set(_atoms(node[3]))
    return set()


def conditional_dead_plain(expr, universe):
    """Dead plain atoms in a triggered branch of if/unless/else
    (or its DeMorgan equivalent) whose trigger is reachable:
    satisfiable entry, silently dead target when the condition
    holds. Reported separately from the headline."""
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

    def collect(branch, context):
        # Two-assignment minimal-subset check (r9), sharing one
        # live/non-plain assignment: (1) context holds in reality
        # (dead plain False; dead non-plain free only if solver-
        # native modalias, or packageand with every component
        # live -- r10: packageand(foo:dead) can never fire),
        # so a shared branch/trigger conjunction cannot fire its
        # own trigger, but an alternative live trigger path can;
        # (2) branch+context is not already satisfiable in reality
        # (masked by a live alternative); (3) a minimal revival set
        # of branch dead plain atoms makes branch and context hold
        # together under that same assignment, so tautology
        # triggers count only when genuinely required and negated
        # self-implication (dead if not dead) never counts.
        # Context entries are (node, want, origin); a sibling
        # conditional branch whose target contains a candidate
        # dead plain atom is dropped (r10 same-trigger duplicate:
        # ((dead if foo) or (dead if foo)) -- the sibling is the
        # same conditional, not a masking alternative; a sibling
        # like (not dead) is kept and still masks).
        plain = [a for a in dict.fromkeys(_atoms(branch))
                 if a not in universe and is_plain(a)]
        if not plain:
            return
        plain_set = set(plain)
        # r11: a sibling conditional whose branch contains any
        # dead plain atom is a co-requirement, not a masking
        # alternative: ((dead1 if foo) and (dead2 if foo)) counts
        # both (the sibling is satisfied by reviving dead2, or by
        # the trigger not firing -- neither masks dead1 when foo
        # fires). A sibling whose branch is negated, e.g.
        # (not deadpkg or not foo), is kept and still masks.
        def _sibling_co_requirement(node):
            imp = _as_implies(node)
            branch = imp[1] if imp else (
                node[2] if node[0] == 'implies' else
                node[1] if node[0] == 'unless' else None)
            if branch is None:
                return False
            # positive dead plain atoms only: walk without
            # descending into `not`.
            stack = [branch]
            while stack:
                n = stack.pop()
                if n[0] == 'atom':
                    if n[1] not in universe and is_plain(n[1]):
                        return True
                elif n[0] != 'not':
                    stack.extend(n[1:])
            return False
        context = [(node, want, origin) for node, want, origin in context
                   if not (origin == 'sibling'
                           and _sibling_co_requirement(node))]
        context_atoms = {a for node, _, _ in context
                         for a in _atoms(node)}
        all_atoms = list(dict.fromkeys(
            _atoms(branch) + [a for node, _, _ in context
                              for a in _atoms(node)]))

        def reachable(a):
            # Dead non-plain atom free only if solver-native:
            # modalias hardware match, or packageand whose every
            # component is live (r10). In branch position the same
            # rule applies, so packageand(foo:dead) cannot mask.
            if atom_kind(a) == 'modalias':
                return True
            if atom_kind(a) == 'packageand':
                return all(c in universe
                           for c in packageand_components(a))
            return a not in context_atoms

        # Variables: revival bits for branch plain atoms, plus one
        # shared bit per live / reachable non-plain atom. Other
        # dead plain atoms are False in both assignments.
        trigger_atoms = {a for node, _, origin in context
                         if origin == 'trigger'
                         for a in _atoms(node)}
        shared = []
        available = []
        for a in all_atoms:
            if a in plain_set:
                continue
            if a not in universe and is_plain(a):
                continue
            if a not in universe and not reachable(a):
                continue  # dead non-native/unreachable atom: False
            if a in trigger_atoms or a not in universe:
                shared.append(a)
            else:
                # r11: a live atom outside trigger position is
                # available to install, so it masks in every
                # writing: ((dead if foo) or bar) and
                # (dead or bar or not foo) agree (both masked by
                # bar), instead of forcing the sibling False.
                available.append(a)
        variables = plain + shared
        minimal = []
        assign = {}

        def envs():
            reality, revival = {}, {}
            for a in all_atoms:
                if a in plain_set:
                    reality[a] = False
                    revival[a] = assign.get(a)
                elif a in available:
                    reality[a] = revival[a] = True
                elif a in assign:
                    reality[a] = revival[a] = assign[a]
                elif a not in universe and a not in shared:
                    reality[a] = revival[a] = False
            return reality, revival

        def decided(env, constraints):
            vals = [_eval3(node, env) for node, _ in constraints]
            bad = any(v is not None and v != want
                      for v, (_, want) in zip(vals, constraints))
            done = all(v == want
                       for v, (_, want) in zip(vals, constraints))
            return bad, done

        # (2) masked check: branch+context satisfiable in reality?
        def masked(i):
            reality, _ = envs()
            bad, done = decided(reality,
                                [(branch, True)] + [(n, w) for n, w, _ in context])
            if done:
                return True
            if bad or i == len(shared):
                return False
            a = shared[i]
            for bit in (True, False):
                assign[a] = bit
                if masked(i + 1):
                    del assign[a]
                    return True
                del assign[a]
            return False

        if masked(0):
            return
        assign.clear()

        def search(i):
            true_plain = {a for a in plain if assign.get(a) is True}
            if any(m <= true_plain for m in minimal):
                return
            reality, revival = envs()
            bad_r, done_r = decided(reality, [(n, w) for n, w, o in context if o == 'trigger'])
            bad_v, done_v = decided(
                revival, [(branch, True)] + [(n, w) for n, w, _ in context])
            if bad_r or bad_v:
                return
            if done_r and done_v:
                if true_plain:
                    minimal[:] = [m for m in minimal
                                  if not true_plain < m]
                    minimal.append(true_plain)
                return
            if i == len(variables):
                return
            a = variables[i]
            for bit in (True, False):
                assign[a] = bit
                search(i + 1)
                del assign[a]

        search(0)
        out.extend(a for a in plain
                   if any(a in m for m in minimal))

    def visit(node, context=(), required=True):
        # required: this subexpression must take that value for the
        # entry to be satisfied in the scenario being traced.
        # Condition subexpressions are not visited: a dead atom in
        # condition position is not a conditional target.
        imp = _as_implies(node) if required else None
        if imp:
            cond, branch = imp
            ctx = context + ((cond, True, 'trigger'),)
            collect(branch, ctx)
            visit(branch, ctx, True)
            return
        kind = node[0]
        if kind == 'implies':
            if required:
                ctx = context + ((node[1], True, 'trigger'),)
                collect(node[2], ctx)
                visit(node[2], ctx, True)
        elif kind == 'unless':
            if required:
                ctx = context + ((node[2], False, 'trigger'),)
                collect(node[1], ctx)
                visit(node[1], ctx, True)
        elif kind == 'ite':
            if required:
                ctx_t = context + ((node[1], True, 'trigger'),)
                ctx_f = context + ((node[1], False, 'trigger'),)
                collect(node[2], ctx_t)
                collect(node[3], ctx_f)
                visit(node[2], ctx_t, True)
                visit(node[3], ctx_f, True)
        elif kind == 'and':
            if required:
                visit(node[1],
                      context + ((node[2], True, 'sibling'),), True)
                visit(node[2],
                      context + ((node[1], True, 'sibling'),), True)
            else:
                visit(node[1], context, False)
                visit(node[2], context, False)
        elif kind == 'or':
            if required:
                visit(node[1],
                      context + ((node[2], False, 'sibling'),), True)
                visit(node[2],
                      context + ((node[1], False, 'sibling'),), True)
            else:
                visit(node[1],
                      context + ((node[2], False, 'sibling'),), False)
                visit(node[2],
                      context + ((node[1], False, 'sibling'),), False)
        elif kind == 'not':
            visit(node[1], context, not required)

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
