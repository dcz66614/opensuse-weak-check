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

No eval(): recursive-descent parser, AST evaluated per assignment.
"""
import re
import itertools

OPS = {'and', 'or', 'not', 'with', 'without', 'if', 'else', 'unless'}
COMPARATORS = {'>=', '<=', '!=', '>', '<', '='}
_TOKEN_RE = re.compile(r'\(|\)|[^\s()]+(?:\([^()]*\))*')


def parts_of(expr):
    """Tokenize, keeping capability suffixes attached to their atom and
    stripping version constraints (comparator + version) inside rich
    expressions. Versions are ignored for existence (protocol)."""
    toks = _TOKEN_RE.findall(expr)
    out = []
    i = 0
    while i < len(toks):
        if toks[i] in COMPARATORS:
            i += 2
            continue
        m = re.match(r'^(.+?)(>=|<=|!=|=|>|<)(.+)$', toks[i])
        # Unspaced version constraint (foo>=1.0, foo(x86-64)=1.0):
        # keep only the atom. Plain names never contain comparators.
        out.append(m.group(1) if m else toks[i])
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


def _assignments(atoms, universe, extra_live=frozenset()):
    uniq = list(dict.fromkeys(atoms))
    dead = [a for a in uniq if a not in universe and a not in extra_live]
    for bits in itertools.product([False, True], repeat=len(uniq)):
        env = dict(zip(uniq, bits))
        for d in dead:
            env[d] = False
        yield env


def eval_expr(expr, universe, extra_live=frozenset()):
    """Return (satisfiable, dead_atoms, live_atoms). extra_live atoms
    are treated as live (pivotal-atom sensitivity checks)."""
    if expr in universe or expr in extra_live:
        return True, [], [expr]
    parts = parts_of(expr)
    atoms = [p for p in parts if p not in OPS and p not in ('(', ')')]
    if len(atoms) <= 1 and not any(p in OPS for p in parts):
        return False, atoms, []
    live = [a for a in atoms if a in universe or a in extra_live]
    dead = [a for a in atoms if a not in universe and a not in extra_live]
    uniq = list(dict.fromkeys(atoms))
    if len(uniq) > 16:
        return bool(live), dead, live
    try:
        ast = _Parser(parts).parse()
    except ValueError:
        return bool(live), dead, live
    for env in _assignments(uniq, universe, extra_live):
        if _eval(ast, env):
            return True, dead, live
    return False, dead, live


def _can_be(node, universe, value):
    atoms = _atoms(node)
    if len(set(atoms)) > 16:
        return True
    return any(_eval(node, env) == value
               for env in _assignments(atoms, universe))


def conditional_dead_plain(expr, universe):
    """Dead plain atoms in a triggered branch of if/unless/else whose
    trigger is reachable: satisfiable entry, silently dead target when
    the condition holds. Reported separately from the headline."""
    if expr in universe:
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
        # Masked dead atoms do not count: if the triggered branch is
        # still satisfiable via a live alternative, nothing is lost.
        if _can_be(branch, universe, True):
            return
        out.extend(a for a in _atoms(branch)
                   if a not in universe and is_plain(a))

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
    # must not be lumped into generic namespace/paren counts, and the
    # remaining namespace atoms (perl(...), rubygem(...), autoyast(...))
    # are ordinary capability namespaces, not triggers.
    if a.startswith('modalias('):
        return 'modalias'
    if a.startswith('packageand('):
        return 'packageand'
    if '.so' in a:
        return 'soname'
    if ':' in a:
        return 'namespace'
    if '(' in a:
        return 'paren-capability'
    return 'plain-name'


def is_plain(a):
    return atom_kind(a) == 'plain-name'
