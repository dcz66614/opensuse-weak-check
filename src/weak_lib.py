"""Rich-dependency existence evaluator for openSUSE weak deps (P196).

Semantics (PROTOCOL.md): dead atoms (absent from the resolution universe)
are forced False, live atoms are free; an entry is satisfiable iff some
assignment makes it true. Operators: and/with/if = AND (if approximated
as AND, conservative toward satisfiable), or/else = OR, without =
AND NOT, not = NOT. No eval(): a small recursive-descent parser builds
an AST, evaluated per assignment.
"""
import re
import itertools

OPS = {'and', 'or', 'not', 'with', 'without', 'if', 'else'}


def parts_of(expr):
    return re.findall(r'\(|\)|[^\s()]+(?:\([^)]*\))?', expr)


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
        node = self.parse_or()
        if self.i != len(self.toks):
            raise ValueError('trailing tokens')
        return node

    def parse_or(self):
        node = self.parse_and()
        while self.peek() in ('or', 'else'):
            self.take()
            node = ('or', node, self.parse_and())
        return node

    def parse_and(self):
        node = self.parse_unary()
        while self.peek() in ('and', 'with', 'if', 'without'):
            op = self.take()
            rhs = self.parse_unary()
            if op == 'without':
                node = ('and', node, ('not', rhs))
            else:
                node = ('and', node, rhs)
        return node

    def parse_unary(self):
        t = self.peek()
        if t == 'not':
            self.take()
            return ('not', self.parse_unary())
        if t == '(':
            self.take()
            node = self.parse_or()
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
    return _eval(node[1], env) or _eval(node[2], env)


def eval_expr(expr, universe):
    """Return (satisfiable, dead_atoms, live_atoms)."""
    if expr in universe:
        return True, [], [expr]
    parts = parts_of(expr)
    atoms = [p for p in parts if p not in OPS and p not in ('(', ')')]
    if len(atoms) <= 1 and not any(p in OPS for p in parts):
        return False, atoms, []
    live = [a for a in atoms if a in universe]
    dead = [a for a in atoms if a not in universe]
    uniq = list(dict.fromkeys(atoms))
    if len(uniq) > 16:
        return bool(live), dead, live
    try:
        ast = _Parser(parts).parse()
    except ValueError:
        return bool(live), dead, live
    for bits in itertools.product([False, True], repeat=len(uniq)):
        env = dict(zip(uniq, bits))
        for d in dead:
            env[d] = False
        if _eval(ast, env):
            return True, dead, live
    return False, dead, live


def atom_kind(a):
    if a.startswith('/'):
        return 'file-path'
    if ':' in a:
        return 'namespace'
    if '(' in a:
        return 'paren-capability'
    if '.so' in a:
        return 'soname'
    return 'plain-name'


def is_plain(a):
    return atom_kind(a) == 'plain-name'
