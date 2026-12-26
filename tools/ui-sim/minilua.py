"""A small Lua 5.1 interpreter in plain Python, for running interface files outside the game.

It covers what World of Warcraft's interface code uses: the language, metatables, setfenv, the string,
table, math and bit libraries (with the client's extra names, such as strsplit's relatives), and string
patterns. Strings are Python str with one character per byte (latin-1), numbers are int or float, tables are
Table. It is a test tool: slow, and without coroutines' full semantics (they run on threads).

    lua = Lua()
    lua.run(source, "name.lua")          -> list of returned values
    lua.call(function, *args)            -> list of returned values
"""

import math
import re
import sys
import threading
import time as _time

sys.setrecursionlimit(200000)


class LuaError(Exception):
    def __init__(self, value, traceback=""):
        Exception.__init__(self, value)
        self.value = value
        self.traceback = traceback


class _True:
    pass


# Python says True == 1; Lua does not. Booleans get their own keys inside tables.
_KTRUE, _KFALSE = _True(), _True()


def _key(k):
    if k is True:
        return _KTRUE
    if k is False:
        return _KFALSE
    return k


def _unkey(k):
    if k is _KTRUE:
        return True
    if k is _KFALSE:
        return False
    return k


class Table:
    __slots__ = ("d", "meta", "n", "order", "pos", "w", "__weakref__")

    def __init__(self, d=None):
        self.d = d if d is not None else {}
        self.meta = None
        self.n = 0
        self.order = None
        self.pos = None
        self.w = None

    def get(self, k):
        if k is True or k is False:
            k = _key(k)
        return self.d.get(k)

    def set(self, k, v):
        if k is True or k is False:
            k = _key(k)
        d = self.d
        if v is None:
            if k in d:
                del d[k]
        else:
            if k not in d:
                self.order = None
            d[k] = v

    def length(self):
        d, n = self.d, self.n
        while n + 1 in d:
            n += 1
        while n > 0 and n not in d:
            n -= 1
        self.n = n
        return n

    def next(self, k):
        d = self.d
        if k is None and self.order is not None:
            i = 0   # nothing added since the last walk: keep its order, as a walk that is still running may
                    # stand on a key that was removed meanwhile (Lua allows that)
        elif k is None:
            n = self.length()
            order = list(range(1, n + 1))
            order.extend(x for x in d if not (type(x) is int and 1 <= x <= n) and
                         not (type(x) is float and x.is_integer() and 1 <= x <= n))
            self.order = order
            self.pos = {key: i for i, key in enumerate(order)}
            i = 0
        else:
            if self.pos is None:
                self.next(None)
            order = self.order_snapshot()
            i = self.pos.get(_key(k))
            if i is None:
                raise LuaError("invalid key to 'next'")
            i += 1
        order = self.order_snapshot()
        while i < len(order):
            v = d.get(order[i])
            if v is not None:
                return [_unkey(order[i]), v]
            i += 1
        return [None]

    def order_snapshot(self):
        if self.order is None:          # a key was added while iterating: keep the old order, append the new
            old = sorted(self.pos, key=self.pos.get) if self.pos else []
            seen = set(old)
            old.extend(x for x in self.d if x not in seen)
            self.order = old
            self.pos = {key: i for i, key in enumerate(old)}
        return self.order


class Function:
    __slots__ = ("proto", "up", "env", "name", "__weakref__")

    def __init__(self, proto, up, env):
        self.proto = proto
        self.up = up
        self.env = env


class Proto:
    __slots__ = ("nparams", "vararg", "nslots", "body", "updesc", "chunk", "line", "name")


class Frame:
    __slots__ = ("R", "U", "V", "env", "line", "proto", "name")


# ---------------------------------------------------------------------------------------------- lexer
KEYWORDS = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "if", "in", "local",
            "nil", "not", "or", "repeat", "return", "then", "true", "until", "while"}
TOKEN = re.compile(r"""
    (?P<ws>[ \t\r\f\v]+)|(?P<nl>\n)
   |(?P<lcomment>--\[(?P<ceq>=*)\[)|(?P<comment>--[^\n]*)
   |(?P<lstring>\[(?P<seq>=*)\[)
   |(?P<number>0[xX][0-9a-fA-F]+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)
   |(?P<name>[A-Za-z_][A-Za-z0-9_]*)
   |(?P<string>"(?:\\(?:.|\n)|[^"\\\n])*"|'(?:\\(?:.|\n)|[^'\\\n])*')
   |(?P<op>\.\.\.|\.\.|==|~=|<=|>=|[-+*/%^\#<>=(){}\[\];:,.])
""", re.X)
ESC = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v", "\\": "\\", '"': '"',
       "'": "'", "\n": "\n"}


def _unescape(s):
    return re.sub(r"\\(\d{1,3}|(?s:.))",
                  lambda m: chr(int(m.group(1)) & 255) if m.group(1).isdigit() else ESC.get(m.group(1), m.group(1)), s)


def tokenize(src, chunk):
    out, at, line, size = [], 0, 1, len(src)
    while at < size:
        m = TOKEN.match(src, at)
        if not m:
            raise LuaError(f"{chunk}:{line}: unexpected symbol near '{src[at]}'")
        kind, text, at = m.lastgroup, m.group(), m.end()
        if kind == "ceq":
            kind = "lcomment"
        elif kind == "seq":
            kind = "lstring"
        if kind == "nl":
            line += 1
        elif kind in ("ws", "comment"):
            pass
        elif kind in ("lcomment", "lstring"):
            eq = m.group("ceq") if kind == "lcomment" else m.group("seq")
            stop = src.find("]" + eq + "]", at)
            if stop < 0:
                raise LuaError(f"{chunk}:{line}: unfinished long string/comment")
            body = src[at:stop]
            if kind == "lstring":
                out.append(("string", body[1:] if body[:1] == "\n" else body[2:] if body[:2] == "\r\n" else body, line))
            line += body.count("\n")
            at = stop + len(eq) + 2
        elif kind == "number":
            v = int(text, 16) if text[:2] in ("0x", "0X") else float(text)
            if type(v) is float and v.is_integer() and abs(v) < 1e15:
                v = int(v)
            out.append(("number", v, line))
        elif kind == "string":
            out.append(("string", _unescape(text[1:-1]), line))
            line += text.count("\n")
        elif kind == "name":
            out.append((text if text in KEYWORDS else "name", text, line))
        else:
            out.append((text, text, line))
    out.append(("<eof>", "<eof>", line))
    return out


# ------------------------------------------------------------------------------------- values and operators
def typename(v):
    if v is None:
        return "nil"
    if v is True or v is False:
        return "boolean"
    t = type(v)
    if t is int or t is float:
        return "number"
    if t is str:
        return "string"
    if t is Table:
        return "table"
    if t is Function or callable(v):
        return "function"
    return "thread" if isinstance(v, Coroutine) else "userdata"


def tonum(v):
    t = type(v)
    if t is int or t is float:
        return v
    if t is str:
        s = v.strip(" \t\r\n\f\v")
        try:
            if re.fullmatch(r"[-+]?0[xX][0-9a-fA-F]+", s):
                return int(s, 16)
            if not re.fullmatch(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?", s):
                return None
            f = float(s)
            return int(f) if f.is_integer() and abs(f) < 1e15 else f
        except ValueError:
            return None
    return None


def numstr(v):
    if type(v) is int:
        return str(v) if abs(v) < 10 ** 14 else "%.14g" % v
    if v != v:
        return "-1.#IND"
    if v in (math.inf, -math.inf):
        return "1.#INF" if v > 0 else "-1.#INF"
    return "%.14g" % v


def _norm(f):
    return int(f) if type(f) is float and f.is_integer() and abs(f) < 1e15 else f


class Coroutine:
    def __init__(self, lua, fn):
        self.lua, self.fn, self.status = lua, fn, "suspended"
        self.resume_ev, self.yield_ev = threading.Semaphore(0), threading.Semaphore(0)
        self.transfer, self.error, self.thread = None, None, None

    def _main(self):
        self.resume_ev.acquire()
        try:
            self.transfer = self.lua.callv(self.fn, self.transfer)
        except LuaError as e:
            self.error = e
        self.status = "dead"
        self.yield_ev.release()

    def resume(self, args):
        if self.status == "dead":
            return [False, "cannot resume dead coroutine"]
        lua, prev, stack = self.lua, self.lua.co, self.lua.stack
        self.transfer, self.status, lua.co, lua.stack = args, "running", self, []
        if self.thread is None:
            self.thread = threading.Thread(target=self._main, daemon=True)
            self.thread.start()
        self.resume_ev.release()
        self.yield_ev.acquire()
        lua.co, lua.stack = prev, stack
        if self.error:
            err, self.error = self.error, None
            return [False, err.value]
        return [True] + list(self.transfer or [])

    def yield_(self, args):
        self.transfer, self.status = args, "suspended"
        self.yield_ev.release()
        self.resume_ev.acquire()
        return self.transfer


BREAK = object()
BINPREC = {"or": (1, 1), "and": (2, 2), "<": (3, 3), ">": (3, 3), "<=": (3, 3), ">=": (3, 3), "~=": (3, 3),
           "==": (3, 3), "..": (5, 4), "+": (6, 6), "-": (6, 6), "*": (7, 7), "/": (7, 7), "%": (7, 7),
           "^": (10, 9)}
UNPREC = 8


class Scope:
    def __init__(self, fs, parent):
        self.fs, self.parent, self.names = fs, parent, {}


class FuncState:
    def __init__(self, parent):
        self.parent, self.scope, self.nslots, self.updesc, self.upnames = parent, None, 0, [], {}
        self.vararg = False


class Compiler:
    """Parses a chunk straight into Python closures taking the running Frame."""

    def __init__(self, lua, src, chunk):
        self.lua, self.chunk = lua, chunk
        self.toks, self.i = tokenize(src, chunk), 0
        self.fs = None

    # tokens
    def peek(self):
        return self.toks[self.i][0]

    def line(self):
        return self.toks[self.i][2]

    def take(self, kind=None):
        tok = self.toks[self.i]
        if kind is not None and tok[0] != kind:
            raise LuaError(f"{self.chunk}:{tok[2]}: '{kind}' expected near '{tok[1]}'")
        self.i += 1
        return tok[1]

    def accept(self, kind):
        if self.toks[self.i][0] == kind:
            self.i += 1
            return True
        return False

    # scopes
    def open(self):
        self.fs.scope = Scope(self.fs, self.fs.scope)

    def close(self):
        self.fs.scope = self.fs.scope.parent

    def declare(self, name):
        slot = self.fs.nslots
        self.fs.nslots += 1
        self.fs.scope.names[name] = slot
        return slot

    @staticmethod
    def find(fs, name):
        scope = fs.scope
        while scope:
            if name in scope.names:
                return ("local", scope.names[name])
            scope = scope.parent
        if name in fs.upnames:
            return ("up", fs.upnames[name])
        if fs.parent is None:
            return None
        found = Compiler.find(fs.parent, name)
        if found is None:
            return None
        fs.updesc.append(found)
        fs.upnames[name] = len(fs.updesc) - 1
        return ("up", fs.upnames[name])

    # functions
    def chunk_proto(self):
        self.fs = FuncState(None)
        self.fs.vararg = True
        self.open()
        body = self.block()
        self.take("<eof>")
        return self.proto(self.fs, 0, body, 0, "main chunk")

    def proto(self, fs, nparams, body, line, name):
        p = Proto()
        p.nparams, p.vararg, p.nslots, p.body = nparams, fs.vararg, fs.nslots, body
        p.updesc, p.chunk, p.line, p.name = list(fs.updesc), self.chunk, line, name
        return p

    def funcbody(self, name, is_method=False):
        line = self.line()
        fs = FuncState(self.fs)
        self.fs = fs
        self.open()
        nparams = 0
        if is_method:
            self.declare("self")
            nparams = 1
        self.take("(")
        while self.peek() != ")":
            if self.accept("..."):
                fs.vararg = True
                break
            self.declare(self.take("name"))
            nparams += 1
            if not self.accept(","):
                break
        self.take(")")
        body = self.block()
        self.take("end")
        self.fs = fs.parent
        p = self.proto(fs, nparams, body, line, name)
        updesc = p.updesc

        def make(fr):
            up = [fr.R[i] if kind == "local" else fr.U[i] for kind, i in updesc]
            return Function(p, up, fr.env)
        return make

    # statements
    def block(self):
        stats = []
        self.open()
        while self.peek() not in ("end", "else", "elseif", "until", "<eof>"):
            last = self.peek() in ("return", "break")
            st = self.statement()
            if st:
                stats.append(st)
            self.accept(";")
            if last:
                break
        self.close()
        stats = tuple(stats)
        if len(stats) == 1:
            return stats[0]

        def run(fr):
            for s in stats:
                r = s(fr)
                if r is not None:
                    return r
        return run

    def statement(self):
        k, line, lua = self.peek(), self.line(), self.lua
        if k == ";":
            self.take()
            return None
        if k == "if":
            return self.if_()
        if k == "while":
            self.take()
            cond = self.expr()
            self.take("do")
            body = self.block()
            self.take("end")

            def run(fr):
                while True:
                    c = cond(fr)
                    if c is None or c is False:
                        return None
                    r = body(fr)
                    if r is not None:
                        if r is BREAK:
                            return None
                        return r
                    lua.tick()
            return run
        if k == "do":
            self.take()
            body = self.block()
            self.take("end")
            return body
        if k == "for":
            return self.for_()
        if k == "repeat":
            self.take()
            self.open()
            stats = []
            while self.peek() != "until":
                last = self.peek() in ("return", "break")
                st = self.statement()
                if st:
                    stats.append(st)
                self.accept(";")
                if last:
                    break
            self.take("until")
            cond = self.expr()
            self.close()

            def run(fr):
                while True:
                    for s in stats:
                        r = s(fr)
                        if r is not None:
                            if r is BREAK:
                                return None
                            return r
                    c = cond(fr)
                    if not (c is None or c is False):
                        return None
                    lua.tick()
            return run
        if k == "function":
            self.take()
            name = self.take("name")
            target, full, method = self.var(name, line), name, False
            while self.peek() in (".", ":"):
                method = self.take() == ":"
                key = self.take("name")
                full += (":" if method else ".") + key
                target = ("index", target[1], self.const(key), line, full)
                target = (target[0], self.index_get(target[1], target[2], line, full), target[1], target[2], line, full)
                if method:
                    break
            fn = self.funcbody(full, method)
            store = self.store(target)
            return lambda fr: store(fr, fn(fr))
        if k == "local":
            self.take()
            if self.accept("function"):
                name = self.take("name")
                slot = self.declare(name)
                fn = self.funcbody(name)

                def run(fr):
                    cell = [None]
                    fr.R[slot] = cell
                    cell[0] = fn(fr)
                return run
            names = [self.take("name")]
            while self.accept(","):
                names.append(self.take("name"))
            if self.accept("="):
                exprs = self.exprlist()
            else:
                exprs = []
            slots = [self.declare(n) for n in names]
            if len(slots) == 1 and len(exprs) == 1:
                slot, e = slots[0], self.single(exprs[0])

                def run(fr):
                    fr.R[slot] = [e(fr)]
                return run
            values = self.multi(exprs)

            def run(fr):
                vals = values(fr)
                n = len(vals)
                for i, slot in enumerate(slots):
                    fr.R[slot] = [vals[i] if i < n else None]
            return run
        if k == "return":
            self.take()
            if self.peek() in ("end", "else", "elseif", "until", "<eof>", ";"):
                return lambda fr: []
            exprs = self.exprlist()
            return self.multi(exprs)
        if k == "break":
            self.take()
            return lambda fr: BREAK
        # call or assignment
        e = self.suffixed()
        if self.peek() in ("=", ","):
            targets = [e]
            while self.accept(","):
                targets.append(self.suffixed())
            self.take("=")
            exprs = self.exprlist()
            if len(targets) == 1 and len(exprs) == 1:
                store, val = self.store(targets[0]), self.single(exprs[0])

                def run(fr):
                    v = val(fr)
                    fr.line = line
                    store(fr, v)
                return run
            stores, values = [self.store(t) for t in targets], self.multi(exprs)

            def run(fr):
                vals = values(fr)
                n = len(vals)
                fr.line = line
                for i, s in enumerate(stores):
                    s(fr, vals[i] if i < n else None)
            return run
        if e[0] != "call":
            raise LuaError(f"{self.chunk}:{line}: syntax error near '{self.toks[self.i][1]}'")
        call = e[1]

        def run(fr):
            call(fr)
        return run

    def if_(self):
        self.take("if")
        arms = []
        cond = self.expr()
        self.take("then")
        arms.append((cond, self.block()))
        other = None
        while True:
            if self.accept("elseif"):
                cond = self.expr()
                self.take("then")
                arms.append((cond, self.block()))
            elif self.accept("else"):
                other = self.block()
                self.take("end")
                break
            else:
                self.take("end")
                break

        def run(fr):
            for c, b in arms:
                v = c(fr)
                if v is not None and v is not False:
                    return b(fr)
            if other:
                return other(fr)
        return run

    def for_(self):
        lua, line = self.lua, self.line()
        self.take("for")
        names = [self.take("name")]
        if self.accept("="):
            start = self.expr()
            self.take(",")
            stop = self.expr()
            step = self.expr() if self.accept(",") else None
            self.take("do")
            self.open()
            slot = self.declare(names[0])
            body = self.block()
            self.close()
            self.take("end")

            def run(fr):
                a, b, c = tonum(start(fr)), tonum(stop(fr)), tonum(step(fr)) if step else 1
                fr.line = line
                for what, v in (("initial", a), ("limit", b), ("step", c)):
                    if v is None:
                        lua.error(f"'for' {what} value must be a number")
                while (a <= b) if c > 0 else (a >= b):
                    fr.R[slot] = [a]
                    r = body(fr)
                    if r is not None:
                        if r is BREAK:
                            return None
                        return r
                    a += c
                    lua.tick()
            return run
        while self.accept(","):
            names.append(self.take("name"))
        self.take("in")
        values = self.multi(self.exprlist())
        self.take("do")
        self.open()
        slots = [self.declare(n) for n in names]
        body = self.block()
        self.close()
        self.take("end")

        def run(fr):
            vals = values(fr)
            f, s, c = (vals + [None, None, None])[:3]
            while True:
                fr.line = line
                r = lua.callv(f, [s, c], "for iterator")
                c = r[0] if r else None
                if c is None:
                    return None
                n = len(r)
                for i, slot in enumerate(slots):
                    fr.R[slot] = [r[i] if i < n else None]
                x = body(fr)
                if x is not None:
                    if x is BREAK:
                        return None
                    return x
                lua.tick()
        return run

    # expressions: a node is (kind, getter, ...); kinds with several values are "call" and "vararg"
    def const(self, v):
        return lambda fr: v

    def exprlist(self):
        out = [self.expr_node()]
        while self.accept(","):
            out.append(self.expr_node())
        return out

    def single(self, node):
        if node[0] in ("call", "vararg"):
            f = node[1]

            def first(fr):
                r = f(fr)
                return r[0] if r else None
            return first
        return node[1]

    def multi(self, nodes):
        if not nodes:
            return lambda fr: []
        if nodes[-1][0] in ("call", "vararg"):
            last = nodes[-1][1]
            if len(nodes) == 1:
                return lambda fr: list(last(fr))
            head = tuple(self.single(n) for n in nodes[:-1])
            return lambda fr: [e(fr) for e in head] + list(last(fr))
        singles = tuple(self.single(n) for n in nodes)
        if len(singles) == 1:
            one = singles[0]
            return lambda fr: [one(fr)]
        return lambda fr: [e(fr) for e in singles]

    def expr(self):
        return self.single(self.expr_node())

    def var(self, name, line):
        found = self.find(self.fs, name)
        lua = self.lua
        if found is None:
            def get(fr):
                v = fr.env.d.get(name)
                if v is None and fr.env.meta is not None:
                    fr.line = line
                    return lua.index(fr.env, name)
                return v
            return ("global", get, name)
        kind, i = found
        if kind == "local":
            return ("local", lambda fr: fr.R[i][0], i, name)
        return ("up", lambda fr: fr.U[i][0], i, name)

    def store(self, node):
        kind, lua = node[0], self.lua
        if kind == "global":
            name = node[2]

            def put(fr, v):
                if fr.env.meta is not None:
                    lua.setindex(fr.env, name, v)
                else:
                    fr.env.set(name, v)
            return put
        if kind == "local":
            i = node[2]

            def put(fr, v):
                fr.R[i][0] = v
            return put
        if kind == "up":
            i = node[2]

            def put(fr, v):
                fr.U[i][0] = v
            return put
        if kind == "index":
            obj, key, line, desc = node[2:6]

            def put(fr, v):
                o, k = obj(fr), key(fr)
                if type(o) is Table and o.meta is None and k is not None:
                    o.set(k, v)
                else:
                    fr.line = line
                    lua.setindex(o, k, v, desc)
            return put
        raise LuaError(f"{self.chunk}:{self.line()}: cannot assign")

    def index_get(self, obj, key, line, desc):
        lua = self.lua

        def get(fr):
            o, k = obj(fr), key(fr)
            if type(o) is Table:
                v = o.d.get(k) if not (k is True or k is False) else o.get(k)
                if v is not None or o.meta is None:
                    return v
            fr.line = line
            return lua.index(o, k, desc)
        return get

    def args(self):
        k = self.peek()
        if k == "string":
            return [("const", self.const(self.take()))]
        if k == "{":
            return [self.table()]
        self.take("(")
        out = [] if self.peek() == ")" else self.exprlist()
        self.take(")")
        return out

    def suffixed(self):
        line, lua = self.line(), self.lua
        if self.accept("("):
            inner = self.expr()
            self.take(")")
            node, desc = ("paren", inner), "?"
        else:
            name = self.take("name")
            node, desc = self.var(name, line), name
        while True:
            k, line = self.peek(), self.line()
            if k == ".":
                self.take()
                key = self.toks[self.i][1]
                self.i += 1
                desc = f"{desc}.{key}"
                obj, kf = self.single(node), self.const(key)
                node = ("index", self.index_get(obj, kf, line, desc), obj, kf, line, desc)
            elif k == "[":
                self.take()
                kf, obj = self.expr(), self.single(node)
                self.take("]")
                desc += "[?]"
                node = ("index", self.index_get(obj, kf, line, desc), obj, kf, line, desc)
            elif k == ":":
                self.take()
                key = self.take("name")
                desc = f"{desc}:{key}"
                node = ("call", self.method_call(self.single(node), key, self.multi(self.args()), line, desc))
            elif k in ("(", "string", "{"):
                node = ("call", self.plain_call(self.single(node), self.multi(self.args()), line, desc))
            else:
                return node

    def plain_call(self, fn, args, line, desc):
        lua = self.lua

        def call(fr):
            f = fn(fr)
            a = args(fr)
            fr.line = line
            return lua.callv(f, a, desc)
        return call

    def method_call(self, obj, key, args, line, desc):
        lua = self.lua

        def call(fr):
            o = obj(fr)
            fr.line = line
            f = lua.index(o, key, desc.rsplit(":", 1)[0])
            a = args(fr)
            fr.line = line
            return lua.callv(f, [o] + a, desc)
        return call

    def table(self):
        self.take("{")
        items, fields, tail = [], [], None
        while self.peek() != "}":
            if self.peek() == "[":
                self.take()
                k = self.expr()
                self.take("]")
                self.take("=")
                fields.append((k, self.expr()))
            elif self.peek() == "name" and self.toks[self.i + 1][0] == "=":
                k = self.const(self.take())
                self.take("=")
                fields.append((k, self.expr()))
            else:
                node = self.expr_node()
                if node[0] in ("call", "vararg") and (self.peek() == "}" or
                                                      self.peek() in (",", ";") and self.toks[self.i + 1][0] == "}"):
                    tail = node[1]
                else:
                    items.append(self.single(node))
                    fields.append((None, items[-1]))
            if not (self.accept(",") or self.accept(";")):
                break
        self.take("}")
        fields = tuple(fields)
        lua = self.lua

        def make(fr):
            t = Table()
            i = 0
            for k, v in fields:
                if k is None:
                    i += 1
                    x = v(fr)
                    if x is not None:
                        t.d[i] = x
                else:
                    key = k(fr)
                    if key is None:
                        lua.error("table index is nil")
                    t.set(key, v(fr))
            if tail:
                for x in tail(fr):
                    i += 1
                    if x is not None:
                        t.d[i] = x
            t.n = i
            return t
        return ("table", make)

    def simple(self):
        k = self.peek()
        if k in ("number", "string"):
            return ("const", self.const(self.take()))
        if k == "nil":
            self.take()
            return ("const", self.const(None))
        if k == "true":
            self.take()
            return ("const", self.const(True))
        if k == "false":
            self.take()
            return ("const", self.const(False))
        if k == "...":
            self.take()
            if not self.fs.vararg:
                raise LuaError(f"{self.chunk}:{self.line()}: cannot use '...' outside a vararg function")
            return ("vararg", lambda fr: fr.V)
        if k == "{":
            return self.table()
        if k == "function":
            self.take()
            return ("function", self.funcbody("anonymous"))
        return self.suffixed()

    def expr_node(self, limit=0):
        lua, line, k = self.lua, self.line(), self.peek()
        if k in ("not", "-", "#"):
            self.take()
            node = ("op", self.unary(k, self.single(self.expr_node(UNPREC)), line))
        else:
            node = self.simple()
        while True:
            op = self.peek()
            prec = BINPREC.get(op)
            if not prec or prec[0] <= limit:
                return node
            line = self.line()
            self.take()
            a = self.single(node)
            b = self.single(self.expr_node(prec[1]))
            node = ("op", self.binary(op, a, b, line))

    def unary(self, op, a, line):
        lua = self.lua
        if op == "not":
            def f(fr):
                v = a(fr)
                return v is None or v is False
        elif op == "-":
            def f(fr):
                v = a(fr)
                if type(v) is int or type(v) is float:
                    return -v
                fr.line = line
                return lua.arith("-u", v, v)
        else:
            def f(fr):
                v = a(fr)
                if type(v) is Table:
                    return v.length()
                if type(v) is str:
                    return len(v)
                fr.line = line
                lua.error(f"attempt to get length of a {typename(v)} value")
        return f

    def binary(self, op, a, b, line):
        lua = self.lua
        if op == "and":
            def f(fr):
                v = a(fr)
                return v if v is None or v is False else b(fr)
        elif op == "or":
            def f(fr):
                v = a(fr)
                return b(fr) if v is None or v is False else v
        elif op == "==":
            def f(fr):
                return lua.eq(a(fr), b(fr))
        elif op == "~=":
            def f(fr):
                return not lua.eq(a(fr), b(fr))
        elif op in ("<", "<=", ">", ">="):
            swap, strict = op in (">", ">="), op in ("<", ">")

            def f(fr):
                x, y = a(fr), b(fr)
                if swap:
                    x, y = y, x
                tx, ty = type(x), type(y)
                if (tx is int or tx is float) and (ty is int or ty is float) or tx is str and ty is str:
                    return x < y if strict else x <= y
                fr.line = line
                return lua.compare(x, y, strict)
        elif op == "..":
            def f(fr):
                x, y = a(fr), b(fr)
                fr.line = line
                return lua.concat(x, y)
        else:
            def f(fr):
                x, y = a(fr), b(fr)
                tx, ty = type(x), type(y)
                if (tx is int or tx is float) and (ty is int or ty is float):
                    if op == "+":
                        return x + y
                    if op == "-":
                        return x - y
                    if op == "*":
                        return x * y
                fr.line = line
                return lua.arith(op, x, y)
        return f


EVENT = {"+": "__add", "-": "__sub", "*": "__mul", "/": "__div", "%": "__mod", "^": "__pow", "-u": "__unm"}


class Lua:
    def __init__(self):
        self.G = Table()
        self.stack = []
        self.co = None
        self.steps, self.max_steps = 0, None
        self.string_meta = Table()
        self.stdout = lambda text: print(text)
        _install(self)

    def tick(self):
        self.steps += 1
        if self.max_steps and self.steps > self.max_steps:
            self.steps = 0
            self.error("script ran too long")

    # running
    def load(self, src, chunk, env=None):
        if src[:3] == "\xef\xbb\xbf":
            src = src[3:]
        if src[:1] == "#":
            src = "--" + src
        return Function(Compiler(self, src, chunk).chunk_proto(), [], env or self.G)

    def run(self, src, chunk="chunk", *args):
        return self.callv(self.load(src, chunk), list(args), chunk)

    def call(self, f, *args):
        return self.callv(f, list(args))

    def callv(self, f, args, desc="?"):
        t = type(f)
        if t is Function:
            p = f.proto
            fr = Frame()
            fr.R, fr.U, fr.env, fr.line, fr.proto = [None] * p.nslots, f.up, f.env, p.line, p
            n, have = p.nparams, len(args)
            for i in range(n):
                fr.R[i] = [args[i] if i < have else None]
            fr.V = args[n:] if p.vararg else []
            fr.name = desc
            stack = self.stack
            if len(stack) > 195:
                self.error("stack overflow")
            stack.append(fr)
            try:
                r = p.body(fr)
            finally:
                stack.pop()
            return [] if r is None else r
        if t is Table or f is None or t in (int, float, str, bool):
            meta = f.meta if t is Table else None
            h = meta.get("__call") if meta else None
            if h is None:
                self.error(f"attempt to call {_named(desc)} (a {typename(f)} value)")
            return self.callv(h, [f] + args, desc)
        try:
            r = f(*args)
        except TypeError as e:
            tb = e.__traceback__
            if tb.tb_next is None:
                self.error(f"bad arguments to {_named(desc)}: {e}")
            raise
        if r is None:
            return []
        if type(r) is list:
            return r
        if type(r) is tuple:
            return list(r)
        return [r]

    # errors
    def where(self, level=1):
        depth = 0
        for fr in reversed(self.stack):
            depth += 1
            if depth == level:
                return f"{fr.proto.chunk}:{fr.line}: "
        return ""

    def traceback(self):
        return "\n".join(f"  {fr.proto.chunk}:{fr.line}: in {fr.proto.name} ({fr.name})" for fr in reversed(self.stack))

    def error(self, msg, level=1):
        raise LuaError(self.where(level) + msg if type(msg) is str else msg, self.traceback())

    # operators
    def metaof(self, v):
        if type(v) is Table:
            return v.meta
        return self.string_meta if type(v) is str else None

    def index(self, o, k, desc=None):
        for _ in range(100):
            if type(o) is Table:
                v = o.get(k)
                if v is not None or o.meta is None:
                    return v
                h = o.meta.get("__index")
                if h is None:
                    return None
            else:
                meta = self.metaof(o)
                h = meta.get("__index") if meta else None
                if h is None:
                    self.error(f"attempt to index {_named(desc)} (a {typename(o)} value)"
                               + (f" with key '{k}'" if type(k) is str else ""))
            if type(h) is Function or type(h) is not Table and callable(h):
                r = self.callv(h, [o, k], "__index")
                return r[0] if r else None
            o = h
        self.error("loop in gettable")

    def setindex(self, o, k, v, desc=None):
        for _ in range(100):
            if type(o) is Table:
                if k is None:
                    self.error("table index is nil")
                if o.meta is None or o.get(k) is not None:
                    return o.set(k, v)
                h = o.meta.get("__newindex")
                if h is None:
                    return o.set(k, v)
            else:
                self.error(f"attempt to index {_named(desc)} (a {typename(o)} value)")
            if type(h) is not Table:
                self.callv(h, [o, k, v], "__newindex")
                return
            o = h

    def eq(self, a, b):
        if a is b:
            return True
        ta, tb = type(a), type(b)
        if ta is bool or tb is bool:
            return False
        if ta is Table and tb is Table:
            if a.meta and b.meta:
                h = a.meta.get("__eq")
                if h is not None and h is b.meta.get("__eq"):
                    r = self.callv(h, [a, b], "__eq")
                    return bool(r and r[0] not in (None, False))
            return False
        if ta is Table or tb is Table:
            return False
        return a == b

    def compare(self, x, y, strict):
        for v in (x, y):
            meta = self.metaof(v) if type(v) is Table else None
            h = meta.get("__lt" if strict else "__le") if meta else None
            if h is not None:
                r = self.callv(h, [x, y], "compare")
                return bool(r and r[0] not in (None, False))
        tx, ty = typename(x), typename(y)
        self.error(f"attempt to compare two {tx} values" if tx == ty else f"attempt to compare {tx} with {ty}")

    def concat(self, x, y):
        tx, ty = type(x), type(y)
        if tx is str and ty is str:
            return x + y
        if tx in (str, int, float) and ty in (str, int, float):
            return (x if tx is str else numstr(x)) + (y if ty is str else numstr(y))
        for v in (x, y):
            h = v.meta.get("__concat") if type(v) is Table and v.meta else None
            if h is not None:
                r = self.callv(h, [x, y], "__concat")
                return r[0] if r else None
        bad = x if tx not in (str, int, float) else y
        self.error(f"attempt to concatenate a {typename(bad)} value")

    def arith(self, op, x, y):
        a, b = tonum(x), tonum(y)
        if a is None or b is None or type(x) is bool or type(y) is bool:
            for v in (x, y):
                h = v.meta.get(EVENT[op]) if type(v) is Table and v.meta else None
                if h is not None:
                    r = self.callv(h, [x, y], EVENT[op])
                    return r[0] if r else None
            self.error(f"attempt to perform arithmetic on a {typename(x if a is None else y)} value")
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "-u":
            return -a
        if op == "/":
            if b == 0:
                return math.nan if a == 0 or a != a else math.copysign(math.inf, a)
            return _norm(a / b)
        if op == "%":
            if b == 0:
                return math.nan
            if b in (math.inf, -math.inf):
                return a
            return _norm(a - math.floor(a / b) * b)
        try:
            return _norm(float(a) ** float(b))
        except OverflowError:
            return math.inf
        except ZeroDivisionError:
            return math.inf

    def tostring(self, v):
        t = type(v)
        if t is str:
            return v
        if v is None:
            return "nil"
        if v is True:
            return "true"
        if v is False:
            return "false"
        if t is int or t is float:
            return numstr(v)
        if t is Table and v.meta:
            h = v.meta.get("__tostring")
            if h is not None:
                r = self.callv(h, [v], "__tostring")
                return r[0] if r else "nil"
        return f"{typename(v)}: {id(v) & 0xFFFFFFFF:08X}"

    def report(self, exc):
        """LuaError or Python error -> (value, traceback)."""
        if isinstance(exc, LuaError):
            return exc.value, exc.traceback
        import traceback
        return "internal error: " + "".join(traceback.format_exception(exc))[-1500:], ""


def _named(desc):
    return f"'{desc}'" if desc and desc != "?" else "a value"


# ---------------------------------------------------------------------------------------- string patterns
class Matcher:
    def __init__(self, lua, s, p):
        self.lua, self.s, self.p, self.caps = lua, s, p, []

    def cls_end(self, p):
        pat = self.p
        c = pat[p] if p < len(pat) else self.lua.error("malformed pattern")
        p += 1
        if c == "%":
            if p >= len(pat):
                self.lua.error("malformed pattern (ends with '%')")
            return p + 1
        if c == "[":
            if pat[p:p + 1] == "^":
                p += 1
            while True:
                if p >= len(pat):
                    self.lua.error("malformed pattern (missing ']')")
                c = pat[p]
                p += 1
                if c == "%":
                    p += 1
                if p < len(pat) and pat[p] == "]":
                    return p + 1
        return p

    @staticmethod
    def klass(c, cl):
        lo, o = cl.lower(), ord(c)
        if lo == "a":
            r = "a" <= c <= "z" or "A" <= c <= "Z"
        elif lo == "d":
            r = "0" <= c <= "9"
        elif lo == "l":
            r = "a" <= c <= "z"
        elif lo == "u":
            r = "A" <= c <= "Z"
        elif lo == "s":
            r = c in " \t\n\r\f\v"
        elif lo == "w":
            r = o < 128 and c.isalnum()
        elif lo == "p":
            r = 32 < o < 127 and not c.isalnum()
        elif lo == "c":
            r = o < 32 or o == 127
        elif lo == "x":
            r = c in "0123456789abcdefABCDEF"
        elif lo == "z":
            r = o == 0
        else:
            return cl == c
        return r if cl.islower() else not r

    def one(self, s, p, ep):
        if s >= len(self.s):
            return False
        c, pc = self.s[s], self.p[p]
        if pc == ".":
            return True
        if pc == "%":
            return self.klass(c, self.p[p + 1])
        if pc == "[":
            return self.set(c, p, ep - 1)
        return pc == c

    def set(self, c, p, ec):
        pat, neg = self.p, False
        p += 1
        if pat[p] == "^":
            neg = True
            p += 1
        while p < ec:
            if pat[p] == "%":
                if self.klass(c, pat[p + 1]):
                    return not neg
                p += 2
            elif p + 2 < ec and pat[p + 1] == "-":
                if pat[p] <= c <= pat[p + 2]:
                    return not neg
                p += 3
            else:
                if pat[p] == c:
                    return not neg
                p += 1
        return neg

    def match(self, s, p):
        pat = self.p
        while True:
            if p >= len(pat):
                return s
            c = pat[p]
            if c == "(":
                pos = pat[p + 1:p + 2] == ")"
                self.caps.append([s, -2 if pos else -1])
                r = self.match(s, p + (2 if pos else 1))
                if r is None:
                    self.caps.pop()
                return r
            if c == ")":
                for cap in reversed(self.caps):
                    if cap[1] == -1:
                        cap[1] = s - cap[0]
                        r = self.match(s, p + 1)
                        if r is None:
                            cap[1] = -1
                        return r
                self.lua.error("invalid pattern capture")
            if c == "$" and p + 1 == len(pat):
                return s if s == len(self.s) else None
            if c == "%" and p + 1 < len(pat):
                d = pat[p + 1]
                if d == "b":
                    x, y = pat[p + 2], pat[p + 3]
                    if s >= len(self.s) or self.s[s] != x:
                        return None
                    depth, q = 1, s + 1
                    while q < len(self.s):
                        if self.s[q] == y:
                            depth -= 1
                            if depth == 0:
                                break
                        elif self.s[q] == x:
                            depth += 1
                        q += 1
                    else:
                        return None
                    s, p = q + 1, p + 4
                    continue
                if d == "f":
                    p += 2
                    ep = self.cls_end(p)
                    prev = self.s[s - 1] if s > 0 else "\0"
                    cur = self.s[s] if s < len(self.s) else "\0"
                    if not self.set(prev, p, ep - 1) and self.set(cur, p, ep - 1):
                        p = ep
                        continue
                    return None
                if d.isdigit():
                    cap = self.caps[int(d) - 1]
                    text = self.s[cap[0]:cap[0] + cap[1]]
                    if self.s.startswith(text, s):
                        s, p = s + len(text), p + 2
                        continue
                    return None
            ep = self.cls_end(p)
            q = pat[ep] if ep < len(pat) else ""
            if q == "?":
                if self.one(s, p, ep):
                    r = self.match(s + 1, ep + 1)
                    if r is not None:
                        return r
                p = ep + 1
                continue
            if q in ("*", "+") and q:
                i = 0
                while self.one(s + i, p, ep):
                    i += 1
                while i >= (1 if q == "+" else 0):
                    r = self.match(s + i, ep + 1)
                    if r is not None:
                        return r
                    i -= 1
                return None
            if q == "-":
                while True:
                    r = self.match(s, ep + 1)
                    if r is not None:
                        return r
                    if self.one(s, p, ep):
                        s += 1
                    else:
                        return None
            if not self.one(s, p, ep):
                return None
            s, p = s + 1, ep

    def captures(self, s, e, whole=True):
        if not self.caps and whole:
            return [self.s[s:e]]
        return [c[0] + 1 if c[1] == -2 else self.s[c[0]:c[0] + c[1]] for c in self.caps]


def _install(lua):
    G = lua.G

    def tolist(v):
        return v

    def lib(name, funcs):
        t = Table()
        for k, f in funcs.items():
            t.d[k] = f
        G.d[name] = t
        return t

    def checkstr(v, n, fname):
        if type(v) is str:
            return v
        if type(v) in (int, float):
            return numstr(v)
        lua.error(f"bad argument #{n} to '{fname}' (string expected, got {'no value' if v is None else typename(v)})")

    def checknum(v, n, fname):
        r = tonum(v) if type(v) is not bool else None
        if r is None:
            lua.error(f"bad argument #{n} to '{fname}' (number expected, got {'no value' if v is None else typename(v)})")
        return r

    def checktab(v, n, fname):
        if type(v) is not Table:
            lua.error(f"bad argument #{n} to '{fname}' (table expected, got {'no value' if v is None else typename(v)})")
        return v

    # ---- base
    def l_type(*a):
        if not a:
            lua.error("bad argument #1 to 'type' (value expected)")
        return typename(a[0])

    def l_next(t=None, k=None):
        return checktab(t, 1, "next").next(k)

    def l_pairs(t=None, *_):
        return [l_next, checktab(t, 1, "pairs"), None]

    def inext(t, i):
        v = t.get(i + 1)
        return [i + 1, v] if v is not None else [None]

    def l_ipairs(t=None, *_):
        return [inext, checktab(t, 1, "ipairs"), 0]

    def l_pcall(f=None, *a):
        stack, depth = lua.stack, len(lua.stack)
        try:
            return [True] + lua.callv(f, list(a), "pcall")
        except LuaError as e:
            del stack[depth:]
            return [False, e.value]

    def l_xpcall(f=None, h=None, *a):
        stack, depth = lua.stack, len(lua.stack)
        try:
            return [True] + lua.callv(f, [], "xpcall")  # Lua 5.1's xpcall passes no arguments
        except LuaError as e:
            del stack[depth:]
            lua.last_traceback = e.traceback
            return [False] + lua.callv(h, [e.value], "error handler")

    def l_error(msg=None, level=1, *_):
        if type(msg) is str and level:
            lua.error(msg, int(level) + 0)
        raise LuaError(msg, lua.traceback())

    def l_assert(v=None, msg=None, *rest):
        if v is None or v is False:
            raise LuaError(msg if msg is not None else "assertion failed!", lua.traceback())
        return [v, msg, *rest] if msg is not None or rest else [v]

    def l_select(n, *a):
        if n == "#":
            return len(a)
        n = int(checknum(n, 1, "select"))
        if n < 0:
            n = len(a) + n + 1
        if n < 1:
            lua.error("bad argument #1 to 'select' (index out of range)")
        return list(a[n - 1:])

    def l_tonumber(v=None, base=None):
        if base is None or base == 10:
            return tonum(v) if type(v) is not bool else None
        try:
            return int(str(v).strip(), int(base))
        except ValueError:
            return None

    def l_setmeta(t=None, m=None):
        if m is not None and type(m) is not Table:
            lua.error("bad argument #2 to 'setmetatable' (nil or table expected)")
        checktab(t, 1, "setmetatable")
        if t.meta is not None and t.meta.get("__metatable") is not None:
            lua.error("cannot change a protected metatable")
        t.meta = m
        return t

    def l_getmeta(v=None):
        m = lua.metaof(v)
        if m is None:
            return [None]
        p = m.get("__metatable")
        return p if p is not None else m

    def l_newproxy(m=None):
        # newproxy(true): a new metatable; newproxy(proxy): that proxy's. RestrictedExecution.lua needs it, and
        # stops before it freezes the string methods without it.
        proxy = Table()
        proxy.meta = Table() if m is True else m.meta if type(m) is Table else None
        return proxy

    def l_unpack(t=None, i=1, j=None):
        checktab(t, 1, "unpack")
        i = int(i or 1)
        j = t.length() if j is None else int(j)
        return [t.get(x) for x in range(i, j + 1)]

    def l_loadstring(s=None, name=None):
        s = checkstr(s, 1, "loadstring")
        try:
            return lua.load(s, name.lstrip("=@") if name else f'[string "{s.splitlines()[0][:40] if s else ""}"]')
        except LuaError as e:
            return [None, e.value]

    def env_fn(f):
        if type(f) is Function:
            return f
        if type(f) in (int, float):
            if f == 0:
                return None
            level = int(f)
            if level <= len(lua.stack):
                return lua.stack[-level]
        return None

    def l_getfenv(f=1):
        x = env_fn(f)
        return x.env if x is not None else G

    def l_setfenv(f, env):
        x = env_fn(f)
        if x is None:
            lua.error("'setfenv' cannot change environment of given object")
        x.env = env
        return f if type(f) is Function else None

    def rawset(t, k, v):
        t.set(k, v)
        return t

    def rawequal(a=None, b=None):
        return a is b or type(a) is type(b) and type(a) is not Table and a == b

    for k, f in {
        "type": l_type, "next": l_next, "pairs": l_pairs, "ipairs": l_ipairs, "pcall": l_pcall, "xpcall": l_xpcall,
        "error": l_error, "assert": l_assert, "select": l_select, "tonumber": l_tonumber,
        "tostring": lambda v=None, *_: lua.tostring(v), "setmetatable": l_setmeta, "getmetatable": l_getmeta,
        "unpack": l_unpack, "loadstring": l_loadstring, "getfenv": l_getfenv, "setfenv": l_setfenv,
        "rawget": lambda t, k: t.get(k), "rawset": rawset, "rawequal": rawequal,
        "print": lambda *a: lua.stdout("\t".join(lua.tostring(x) for x in a)),
        "collectgarbage": lambda *a: 0, "gcinfo": lambda *a: [0, 0], "newproxy": l_newproxy,
    }.items():
        G.d[k] = f
    G.d["_G"] = G
    G.d["getglobal"] = lambda k=None, *_: G.get(k)
    G.d["setglobal"] = lambda k=None, v=None, *_: G.set(k, v)
    G.d["_VERSION"] = "Lua 5.1"

    # ---- string
    def start(s, i):
        i = int(i)
        return max(0, len(s) + i if i < 0 else i - 1)

    def s_sub(s=None, i=1, j=-1):
        s = checkstr(s, 1, "sub")
        i, j = int(checknum(i, 2, "sub")), int(checknum(j if j is not None else -1, 3, "sub"))
        n = len(s)
        i = max(1, n + i + 1) if i < 0 else max(1, i)
        j = n + j + 1 if j < 0 else min(j, n)
        return s[i - 1:j] if i <= j else ""

    def s_find(s=None, p=None, init=1, plain=None):
        s, p = checkstr(s, 1, "find"), checkstr(p, 2, "find")
        at = start(s, init or 1)
        if at > len(s):
            at = len(s)
        if plain or not re.search(r"[\^$*+?.()\[%-]", p):
            i = s.find(p, at)
            return [i + 1, i + len(p)] if i >= 0 else None
        anchor = p[:1] == "^"
        while at <= len(s):
            m = Matcher(lua, s, p)
            e = m.match(at, 1 if anchor else 0)
            if e is not None:
                return [at + 1, e] + m.captures(at, e, False)
            if anchor:
                return None
            at += 1
        return None

    def s_match(s=None, p=None, init=1):
        s, p = checkstr(s, 1, "match"), checkstr(p, 2, "match")
        at, anchor = min(start(s, init or 1), len(s)), p[:1] == "^"
        while at <= len(s):
            m = Matcher(lua, s, p)
            e = m.match(at, 1 if anchor else 0)
            if e is not None:
                return m.captures(at, e)
            if anchor:
                return None
            at += 1
        return None

    def s_gmatch(s=None, p=None):
        s, p = checkstr(s, 1, "gmatch"), checkstr(p, 2, "gmatch")
        state = [0]

        def it(*_):
            while state[0] <= len(s):
                m = Matcher(lua, s, p)
                e = m.match(state[0], 0)
                if e is not None:
                    b = state[0]
                    state[0] = e if e > b else e + 1
                    return m.captures(b, e)
                state[0] += 1
            return None
        return it

    def s_gsub(s=None, p=None, r=None, limit=None):
        s, p = checkstr(s, 1, "gsub"), checkstr(p, 2, "gsub")
        if type(r) in (int, float):
            r = numstr(r)
        if not (type(r) in (str, Table, Function) or callable(r)):
            lua.error("bad argument #3 to 'gsub' (string/function/table expected)")
        at, n, out, anchor = 0, 0, [], p[:1] == "^"
        while limit is None or n < limit:
            m = Matcher(lua, s, p)
            e = m.match(at, 1 if anchor else 0)
            if e is not None:
                n += 1
                whole, caps = s[at:e], m.captures(at, e)
                if type(r) is str:
                    v = re.sub(r"%(.)", lambda x: whole if x.group(1) == "0" else lua.tostring(caps[int(x.group(1)) - 1])
                               if x.group(1).isdigit() else x.group(1), r, flags=re.S)
                elif type(r) is Table:
                    v = lua.index(r, caps[0])
                else:
                    x = lua.callv(r, caps, "gsub")
                    v = x[0] if x else None
                out.append(whole if v is None or v is False else lua.tostring(v))
            if e is not None and e > at:
                at = e
            elif at < len(s):
                out.append(s[at])
                at += 1
            else:
                break
            if anchor:
                break
        out.append(s[at:])
        return ["".join(out), n]

    def s_format(fmt=None, *a):
        fmt = checkstr(fmt, 1, "format")
        out, at, argi = [], 0, 0
        for m in re.finditer(r"%(?:(\d+)\$)?([-+ #0]*\d*(?:\.\d*)?)(.)", fmt, re.S):
            if m.start() < at:
                continue
            out.append(fmt[at:m.start()])
            at = m.end()
            which, flags, c = m.groups()
            if c == "%":
                out.append("%")
                continue
            if which:
                argi = int(which)
            else:
                argi += 1
            v = a[argi - 1] if argi <= len(a) else None
            if c in "di":
                out.append(("%" + flags + "d") % int(checknum(v, argi + 1, "format")))
            elif c == "c":
                out.append(chr(int(checknum(v, argi + 1, "format"))))
            elif c in "ouxX":
                out.append(("%" + flags + ("d" if c == "u" else c)) % (int(checknum(v, argi + 1, "format")) & 0xFFFFFFFFFFFFFFFF))
            elif c in "eEfgG":
                out.append(("%" + flags + c) % float(checknum(v, argi + 1, "format")))
            elif c == "q":
                out.append('"' + checkstr(v, argi + 1, "format").replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\\n") + '"')
            elif c == "s":
                out.append(("%" + flags + "s") % checkstr(v, argi + 1, "format"))
            else:
                lua.error(f"invalid option '%{c}' to 'format'")
        out.append(fmt[at:])
        return "".join(out)

    def s_byte(s=None, i=1, j=None):
        s = checkstr(s, 1, "byte")
        t = s_sub(s, i, i if j is None else j)
        return [ord(c) for c in t]

    def upper(s=None, *_):
        return re.sub("[a-z]+", lambda m: m.group().upper(), checkstr(s, 1, "upper"))

    def lower(s=None, *_):
        return re.sub("[A-Z]+", lambda m: m.group().lower(), checkstr(s, 1, "lower"))

    def s_split(sep=None, s=None, limit=None):
        out, cur = [], ""
        for i, c in enumerate(checkstr(s, 2, "strsplit")):
            if c in sep and not (limit and len(out) + 1 >= limit):
                out.append(cur)
                cur = ""
            else:
                cur += c
        return out + [cur]

    def s_trim(s=None, chars=" \t\r\n"):
        return checkstr(s, 1, "strtrim").strip(chars or " \t\r\n")

    def s_join(sep, *a):
        return sep.join(lua.tostring(x) for x in a)

    string = lib("string", {
        "sub": s_sub, "find": s_find, "match": s_match, "gmatch": s_gmatch, "gsub": s_gsub, "format": s_format,
        "byte": s_byte, "char": lambda *a: "".join(chr(int(x) & 255) for x in a), "upper": upper, "lower": lower,
        "len": lambda s=None, *_: len(checkstr(s, 1, "len")), "rep": lambda s=None, n=0: checkstr(s, 1, "rep") * max(0, int(n)),
        "reverse": lambda s: checkstr(s, 1, "reverse")[::-1], "split": lambda sep, s, n=None: s_split(sep, s, n),
        "trim": s_trim, "join": s_join,
    })
    lua.string_meta.set("__index", string)
    G.d.update({
        "strsub": s_sub, "strfind": s_find, "strmatch": s_match, "gmatch": s_gmatch, "gsub": s_gsub, "format": s_format,
        "strbyte": s_byte, "strchar": string.d["char"], "strupper": upper, "strlower": lower, "strlen": string.d["len"],
        "strrep": string.d["rep"], "strrev": string.d["reverse"], "strsplit": s_split, "strtrim": s_trim, "strjoin": s_join,
        "strconcat": lambda *a: "".join(lua.tostring(x) for x in a), "strlenutf8": string.d["len"],
        "strcmputf8i": lambda a, b: (a.lower() > b.lower()) - (a.lower() < b.lower()),
        "tostringall": lambda *a: [lua.tostring(x) for x in a],
    })

    # ---- table
    def t_insert(*a):
        t = checktab(a[0] if a else None, 1, "insert")
        n = t.length()
        if len(a) == 2:
            t.set(n + 1, a[1])
        elif len(a) == 3:
            pos = int(checknum(a[1], 2, "insert"))
            for i in range(n, pos - 1, -1):
                t.set(i + 1, t.get(i))
            t.set(pos, a[2])
        else:
            lua.error("wrong number of arguments to 'insert'")

    def t_remove(t=None, pos=None):
        n = checktab(t, 1, "remove").length()
        if n == 0 and pos is None:
            return None
        pos = n if pos is None else int(pos)
        if not 1 <= pos <= n:
            return None
        v = t.get(pos)
        for i in range(pos, n):
            t.set(i, t.get(i + 1))
        t.set(n, None)
        return v

    def t_concat(t=None, sep="", i=1, j=None):
        checktab(t, 1, "concat")
        out = []
        for x in range(int(i), (t.length() if j is None else int(j)) + 1):
            v = t.get(x)
            if type(v) not in (str, int, float):
                lua.error(f"invalid value ({typename(v)}) at index {x} in table for 'concat'")
            out.append(lua.tostring(v))
        return (sep or "").join(out)

    def t_sort(t=None, f=None):
        import functools
        n = checktab(t, 1, "sort").length()
        items = [t.get(i) for i in range(1, n + 1)]

        def less(a, b):
            if f is not None:
                r = lua.callv(f, [a, b], "sort")
                return bool(r) and r[0] is not None and r[0] is not False
            if type(a) in (int, float) and type(b) in (int, float) or type(a) is str and type(b) is str:
                return a < b
            return lua.compare(a, b, True)
        items.sort(key=functools.cmp_to_key(lambda a, b: -1 if less(a, b) else 1 if less(b, a) else 0))
        for i, v in enumerate(items):
            t.set(i + 1, v)

    def wipe(t=None):
        checktab(t, 1, "wipe").d.clear()
        t.n, t.order = 0, None
        return t

    def foreach(t, f):
        k = None
        while True:
            r = t.next(k)
            if r[0] is None:
                return None
            k = r[0]
            x = lua.callv(f, r, "foreach")
            if x and x[0] is not None:
                return x

    def foreachi(t, f):
        for i in range(1, t.length() + 1):
            x = lua.callv(f, [i, t.get(i)], "foreachi")
            if x and x[0] is not None:
                return x

    lib("table", {"insert": t_insert, "remove": t_remove, "concat": t_concat, "sort": t_sort, "wipe": wipe,
                  "getn": lambda t: t.length(), "maxn": lambda t: max([k for k in t.d if type(k) in (int, float)] or [0]),
                  "foreach": foreach, "foreachi": foreachi})
    G.d.update({"tinsert": t_insert, "tremove": t_remove, "sort": t_sort, "wipe": wipe, "getn": lambda t: t.length(),
                "foreach": foreach, "foreachi": foreachi})

    # ---- math and bit
    import random

    def rnd(a=None, b=None):
        if a is None:
            return random.random()
        return random.randint(1, int(a)) if b is None else random.randint(int(a), int(b))

    def num1(f, name):
        return lambda v=None, *_: _norm(f(checknum(v, 1, name)))

    def m_floor(v=None, *_):
        v = checknum(v, 1, "floor")
        return math.floor(v) if abs(v) != math.inf and v == v else v

    def m_ceil(v=None, *_):
        v = checknum(v, 1, "ceil")
        return math.ceil(v) if abs(v) != math.inf and v == v else v

    def m_fmod(a, b):
        return _norm(math.fmod(a, b)) if b else math.nan

    mathlib = lib("math", {
        "floor": m_floor, "ceil": m_ceil, "abs": num1(abs, "abs"), "sqrt": num1(lambda v: math.sqrt(v) if v >= 0 else math.nan, "sqrt"),
        "sin": num1(math.sin, "sin"), "cos": num1(math.cos, "cos"), "tan": num1(math.tan, "tan"),
        "asin": num1(math.asin, "asin"), "acos": num1(math.acos, "acos"), "atan": num1(math.atan, "atan"),
        "atan2": lambda a, b: math.atan2(a, b), "exp": num1(math.exp, "exp"),
        "log": num1(lambda v: math.log(v) if v > 0 else -math.inf, "log"), "log10": num1(lambda v: math.log10(v) if v > 0 else -math.inf, "log10"),
        "deg": num1(math.degrees, "deg"), "rad": num1(math.radians, "rad"), "pow": lambda a, b: _norm(a ** b),
        "max": lambda *a: max(checknum(x, i + 1, "max") for i, x in enumerate(a)) if a else lua.error("bad argument #1 to 'max' (number expected, got no value)"),
        "min": lambda *a: min(checknum(x, i + 1, "min") for i, x in enumerate(a)) if a else lua.error("bad argument #1 to 'min' (number expected, got no value)"),
        "fmod": m_fmod, "mod": m_fmod, "modf": lambda v: [math.trunc(v), _norm(v - math.trunc(v))],
        "frexp": lambda v: list(math.frexp(v)), "ldexp": lambda m, e: _norm(math.ldexp(m, int(e))), "random": rnd,
        "randomseed": lambda *a: None, "pi": math.pi, "huge": math.inf,
    })
    for k in ("floor", "ceil", "abs", "sqrt", "exp", "log", "log10", "max", "min", "mod", "random", "deg", "rad", "ldexp", "frexp"):
        G.d[k] = mathlib.d[k]
    # The client's global trigonometry works in degrees.
    G.d.update({"sin": lambda v: math.sin(math.radians(v)), "cos": lambda v: math.cos(math.radians(v)),
                "tan": lambda v: math.tan(math.radians(v)), "asin": lambda v: math.degrees(math.asin(v)),
                "acos": lambda v: math.degrees(math.acos(v)), "atan": lambda v: math.degrees(math.atan(v)),
                "atan2": lambda a, b: math.degrees(math.atan2(a, b)), "fastrandom": rnd, "PI": math.pi})

    def u32(v, name="bit", n=1):
        return int(checknum(v, n, name)) & 0xFFFFFFFF

    def fold(op):
        def f(*a):
            r = u32(a[0]) if a else lua.error("bad argument #1 (number expected, got no value)")
            for i, x in enumerate(a[1:]):
                r = op(r, u32(x, "bit", i + 2))
            return r & 0xFFFFFFFF
        return f

    def signed(v):
        return v - (1 << 32) if v & 0x80000000 else v

    lib("bit", {"band": fold(lambda a, b: a & b), "bor": fold(lambda a, b: a | b), "bxor": fold(lambda a, b: a ^ b),
                "bnot": lambda a: ~u32(a) & 0xFFFFFFFF, "lshift": lambda a, n: (u32(a) << (int(n) & 31)) & 0xFFFFFFFF,
                "rshift": lambda a, n: u32(a) >> (int(n) & 31), "arshift": lambda a, n: signed(u32(a)) >> (int(n) & 31) & 0xFFFFFFFF,
                "mod": lambda a, b: int(math.fmod(a, b))})

    # ---- coroutine, time
    def co_create(f):
        return Coroutine(lua, f)

    def co_resume(co, *a):
        return co.resume(list(a))

    def co_yield(*a):
        if lua.co is None:
            lua.error("attempt to yield across metamethod/C-call boundary")
        return lua.co.yield_(list(a))

    def co_wrap(f):
        co = Coroutine(lua, f)

        def go(*a):
            r = co.resume(list(a))
            if r[0] is not True:
                raise LuaError(r[1])
            return r[1:]
        return go

    lib("coroutine", {"create": co_create, "resume": co_resume, "yield": co_yield, "wrap": co_wrap,
                      "status": lambda co: co.status, "running": lambda: lua.co})
    G.d["time"] = lambda t=None, *_: int(_time.time()) if t is None else int(_time.mktime((
        int(t.get("year")), int(t.get("month")), int(t.get("day")), int(t.get("hour") or 12), int(t.get("min") or 0),
        int(t.get("sec") or 0), 0, 0, -1)))

    def date(fmt="%c", t=None):
        tm = _time.gmtime(t) if fmt[:1] == "!" else _time.localtime(t)
        fmt = fmt.lstrip("!")
        if fmt[:2] == "*t":
            r = Table()
            for k, v in (("year", tm.tm_year), ("month", tm.tm_mon), ("day", tm.tm_mday), ("hour", tm.tm_hour), ("min", tm.tm_min),
                         ("sec", tm.tm_sec), ("wday", (tm.tm_wday + 1) % 7 + 1), ("yday", tm.tm_yday), ("isdst", False)):
                r.set(k, v)
            return r
        return _time.strftime(fmt, tm)
    G.d["date"] = date


def in_big_stack(fn):
    """Runs fn on a thread with a stack deep enough for Lua's own recursion limit."""
    threading.stack_size(255 * 1024 * 1024)
    box = {}

    def main():
        try:
            box["r"] = fn()
        except BaseException as e:  # noqa: BLE001 - handed to the caller
            box["e"] = e
    t = threading.Thread(target=main)
    t.start()
    t.join()
    threading.stack_size(0)
    if "e" in box:
        raise box["e"]
    return box.get("r")


if __name__ == "__main__":
    def _run():
        interp = Lua()
        interp.G.d["arg"] = Table()
        interp.G.d["dofile"] = lambda p: interp.run(open(p, encoding="latin-1").read(), p)
        os_ = Table()
        os_.d["exit"] = lambda c=0, *_: (_ for _ in ()).throw(SystemExit(int(c or 0)))
        os_.d["getenv"] = lambda *_: None
        interp.G.d["os"] = os_
        try:
            interp.run(open(sys.argv[1], encoding="latin-1").read(), sys.argv[1])
        except LuaError as err:
            print("error:", err.value, "\n" + err.traceback)
            return 1
        return 0
    sys.exit(in_big_stack(_run))
