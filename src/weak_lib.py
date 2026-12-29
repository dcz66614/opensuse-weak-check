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
bar`) is not conditional rot -- the branch must itself be
unsatisfiable with dead atoms false. Version constraints may also be
written unspaced (`foo>=1.0`); comparator+version is stripped either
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
reported as a dead plain atom. Conditional masked check is per-atom:
a dead plain atom masked by a live alternative inside an otherwise
unsatisfiable branch does not count, while jointly dead atoms do.
"""
import re

OPS = {'and', 'or', 'not', 'with', 'without', 'if', 'else', 'unless'}
COMPARATORS = {'>=', '<=', '!=', '>', '<', '='}
_TOKEN_RE = re.compile(r'\(|\)|[^\s()]+(?:\([^()]*\)[^\s()]*)*')


def _strip_unspaced_version(tok):
    """Strip an unspaced version constraint (foo>=1.0) only when the
    comparator sits at parenthesis depth 0 after a non-empty atom.
    Capability atoms containing a comparator inside parentheses
    (foo(bar>=1), modalias(...)) are single atoms, never truncated."""
    depth = 0
    for i, ch in enumerate(tok):
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        elif depth == 0:
            for comp in ('>=', '<=', '!=', '=', '>', '<'):
                if tok.startswith(comp, i):
                    if i == 0:
                        return tok  # residue, no atom: malformed
                    rhs = tok[i + len(comp):]
                    if any(c in rhs for c in '<>='):
                        return tok  # double comparator residue
                    # Depth-0 comparator is never part of a package
                    # name: strip it with any RHS, including empty
                    # (foo>=) or non-numeric (foo=de) version text.
                    return tok[:i]
    return tok


def parts_of(expr):
    """Tokenize, keeping capability suffixes attached to their atom and
    stripping version constraints (comparator + version) inside rich
    expressions. Versions are ignored for existence (protocol)."""
    toks = _TOKEN_RE.findall(expr)
    out = []
    i = 0
    while i < len(toks):
        if toks[i] in COMPARATORS:
            # Strip comparator+version only after an atom/')' and
            # only if a version token (numeric or named, e.g.
            # pattern() = x11) follows. A leading, operator-adjacent,
            # bare or trailing comparator (>= foo, foo >=, foo >= and
            # bar) stays as residue, so the parser fails closed
            # instead of the comparator eating the next operator/atom.
            if (out and out[-1] not in OPS and out[-1] != '('
                    and out[-1] not in COMPARATORS
                    and i + 1 < len(toks) and toks[i + 1] not in OPS
                    and toks[i + 1] not in ('(', ')')
                    and toks[i + 1] not in COMPARATORS):
                i += 2
                continue
            out.append(toks[i])
            i += 1
            continue
        out.append(_strip_unspaced_version(toks[i]))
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
    for tok in parts:
        if tok in COMPARATORS:
            return True
        depth = 0
        for ch in tok:
            if ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
            elif depth == 0 and ch in '<>=':
                return True
    return False


def eval_expr(expr, universe, extra_live=frozenset()):
    """Return (satisfiable, dead_atoms, live_atoms). extra_live atoms
    are treated as live (pivotal-atom sensitivity checks)."""
    if expr in universe or expr in extra_live:
        return True, [], [expr]
    parts = parts_of(expr)
    atoms = [p for i, p in enumerate(parts)
             if p not in OPS and p not in ('(', ')')
             and p not in COMPARATORS
             and not _has_comparator_residue([p])
             # Version token stranded after comparator residue
             # (foo >= >= 1) is residue, not a dead plain atom.
             and not (i and parts[i - 1] in COMPARATORS
                      and p[0].isdigit())]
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


def conditional_dead_plain(expr, universe):
    """Dead plain atoms in a triggered branch of if/unless/else whose
    trigger is reachable: satisfiable entry, silently dead target when
    the condition holds. Reported separately from the headline."""
    if expr in universe:
        return []
    # Conditional rot is separate from the headline: an entry that
    # is already unsatisfiable is F, not conditional (r4 sat guard;
    # e.g. (dead unless alsodead) must not double-count).
    if not eval_expr(expr, universe)[0]:
        return []
    parts = parts_of(expr)
    if not any(p in ('if', 'unless') for p in parts):
        return []
    try:
        ast = _Parser(parts).parse()
    except ValueError:
        return []
    out = []

    def collect(branch):
        # Masked dead atoms do not count, per atom: a is masked if
        # the branch is satisfiable with a dead and every other dead
        # atom live (a live alternative covers it, e.g. the dead in
        # ((dead or foo) and dead2) if bar). Jointly dead atoms
        # ((dead and dead2) if bar) are not masked and both count.
        if _can_be(branch, universe, True):
            return
        dead_atoms = {a for a in _atoms(branch) if a not in universe}
        for a in dict.fromkeys(_atoms(branch)):
            if a in universe or not is_plain(a):
                continue
            if not _can_be(branch, universe, True,
                           extra_live=dead_atoms - {a}):
                out.append(a)

    def visit(node):
        kind = node[0]
        if kind == 'implies':
            if _can_be(node[1], universe, True):
                collect(node[2])
            visit(node[1])
            visit(node[2])
        elif kind == 'unless':
            if _can_be(node[2], universe, False):
                collect(node[1])
            visit(node[1])
            visit(node[2])
        elif kind == 'ite':
            if _can_be(node[1], universe, True):
                collect(node[2])
            if _can_be(node[1], universe, False):
                collect(node[3])
            visit(node[1])
            visit(node[2])
            visit(node[3])
        elif kind != 'atom':
            for child in node[1:]:
                visit(child)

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
