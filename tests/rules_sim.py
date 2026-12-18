"""Minimal Firebase RTDB rules simulator for the expression subset used in database.rules.json.
Semantics: write granted if any .write on the path (root..target) is true (cascade, shallow wins);
.validate evaluated for every non-null node on the path and in the written subtree; '$other' catch-all;
multi-path update = each path checked independently against the same pre-state (atomic all-or-nothing).
"""
import copy, json, re, sys, time

NOW = int(time.time() * 1000)


class Snap:
    def __init__(self, tree, path):
        self.tree, self.path = tree, list(path)

    def _get(self):
        node = self.tree
        for p in self.path:
            if not isinstance(node, dict) or p not in node:
                return None
            node = node[p]
        return node

    def child(self, p):
        return Snap(self.tree, self.path + [s for s in str(p).split('/') if s])

    def parent(self):
        return Snap(self.tree, self.path[:-1])

    def val(self):
        v = self._get()
        return S(v) if isinstance(v, str) else v

    def exists(self):
        return self._get() is not None

    def isString(self):
        return isinstance(self._get(), str)

    def isNumber(self):
        v = self._get()
        return isinstance(v, (int, float)) and not isinstance(v, bool)

    def isBoolean(self):
        return isinstance(self._get(), bool)

    def hasChildren(self, keys):
        v = self._get()
        return isinstance(v, dict) and all(k in v for k in keys)


class S(str):
    @property
    def length(self):
        return len(self)


class Auth:
    def __init__(self, uid):
        self.uid = uid


def compile_expr(expr):
    e = expr.replace('===', '==').replace('!==', '!=')
    e = e.replace('&&', ' and ').replace('||', ' or ')
    e = re.sub(r'!(?!=)', ' not ', e)
    e = re.sub(r'\bnull\b', 'None', e)
    e = re.sub(r'\btrue\b', 'True', e)
    e = re.sub(r'\bfalse\b', 'False', e)
    e = re.sub(r'\$(\w+)', r'V_\1', e)
    return e


def ev(expr, env):
    if isinstance(expr, bool):
        return expr
    try:
        r = eval(compile_expr(expr), {}, env)
    except Exception:
        return False  # errors in rules evaluate to false
    return r is True


def norm(v):
    if isinstance(v, list):
        v = {str(i): x for i, x in enumerate(v) if x is not None}
    if isinstance(v, dict):
        out = {k: norm(x) for k, x in v.items() if x is not None}
        out = {k: x for k, x in out.items() if x is not None}
        return out or None
    return v


def set_at(tree, path, value):
    tree = copy.deepcopy(tree) or {}
    if not path:
        return norm(value) or {}
    node = tree
    for p in path[:-1]:
        if not isinstance(node.get(p), dict):
            node[p] = {}
        node = node[p]
    if value is None:
        node.pop(path[-1], None)
    else:
        node[path[-1]] = norm(value)
    return norm(tree) or {}


def rule_children(rule, key):
    """returns (child_rule, wildcard_binding)"""
    if not isinstance(rule, dict):
        return None, None
    if key in rule:
        return rule[key], None
    for k in rule:
        if k.startswith('$'):
            return rule[k], (k[1:], key)
    return None, None


def env_for(auth, root, new_root, path, binds):
    env = {'auth': auth, 'root': Snap(root, []), 'data': Snap(root, path),
           'newData': Snap(new_root, path), 'now': NOW}
    for k, v in binds.items():
        env['V_' + k] = S(v)
    return env


def can_read(rules, root, uid, path):
    auth = Auth(uid) if uid else None
    rule, binds = rules['rules'], {}
    for i in range(len(path) + 1):
        if isinstance(rule, dict) and '.read' in rule and ev(rule['.read'], env_for(auth, root, root, path[:i], binds)):
            return True
        if i == len(path):
            break
        rule, b = rule_children(rule, path[i])
        if b:
            binds[b[0]] = b[1]
        if rule is None:
            return False
    return False


def write_ok(rules, root, new_root, uid, path):
    auth = Auth(uid) if uid else None
    rule, binds = rules['rules'], {}
    granted = False
    # grant: any .write from root down to target
    for i in range(len(path) + 1):
        if isinstance(rule, dict) and '.write' in rule and ev(rule['.write'], env_for(auth, root, new_root, path[:i], binds)):
            granted = True
            break
        if i == len(path):
            break
        rule, b = rule_children(rule, path[i])
        if b:
            binds[b[0]] = b[1]
        if rule is None:
            break
    if not granted:
        return False, 'write denied'
    # validate: ancestors on path
    rule, binds = rules['rules'], {}
    for i in range(len(path) + 1):
        p = path[:i]
        if isinstance(rule, dict) and '.validate' in rule and Snap(new_root, p).exists():
            if not ev(rule['.validate'], env_for(auth, root, new_root, p, binds)):
                return False, 'validate failed at /' + '/'.join(p)
        if i == len(path):
            break
        rule, b = rule_children(rule, path[i])
        if b:
            binds[b[0]] = b[1]
        if rule is None:
            return True, 'ok'
    # validate descendants
    def walk(rule, p, binds):
        node = Snap(new_root, p)._get()
        if not isinstance(node, dict):
            return None
        for k in node:
            r, b = rule_children(rule, k)
            nb = dict(binds)
            if b:
                nb[b[0]] = b[1]
            if r is None:
                continue
            cp = p + [k]
            if isinstance(r, dict) and '.validate' in r and not ev(r['.validate'], env_for(auth, root, new_root, cp, nb)):
                return 'validate failed at /' + '/'.join(cp)
            err = walk(r, cp, nb)
            if err:
                return err
        return None
    err = walk(rule, path, binds)
    return (False, err) if err else (True, 'ok')


def apply(rules, root, uid, updates):
    """updates: dict path->value (multi-path). Returns (ok, reason, new_root)."""
    new_root = root
    for p, v in updates.items():
        new_root = set_at(new_root, [s for s in p.split('/') if s], v)
    for p in updates:
        ok, why = write_ok(rules, root, new_root, uid, [s for s in p.split('/') if s])
        if not ok:
            return False, f'{p}: {why}', root
    return True, 'ok', new_root
