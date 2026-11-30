"""Walking clang's AST for facts about threads, synchronization and shared variables.

Everything here is read off the syntax: names, calls and their lines. The walk does not know
what a pointer points to (*p, p->f, p[i]), does not follow calls through function pointers,
and says nothing about whether two accesses are ordered. Lines are lines of the source file.

The calls it knows are the C11 and POSIX thread APIs and the GCC/clang atomic builtins.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from racellm.source import c_scan
from racellm.source.cleaners import mask_filenames

# callee -> (index of the start-function argument, index of the argument passed to the thread)
THREAD_CREATE = {"pthread_create": (2, 3), "thrd_create": (1, 2)}
THREAD_JOIN = frozenset({"pthread_join", "thrd_join"})
SYNC = frozenset({
    "pthread_mutex_lock", "pthread_mutex_trylock", "pthread_mutex_timedlock", "pthread_mutex_unlock",
    "pthread_rwlock_rdlock", "pthread_rwlock_tryrdlock", "pthread_rwlock_timedrdlock",
    "pthread_rwlock_wrlock", "pthread_rwlock_trywrlock", "pthread_rwlock_timedwrlock", "pthread_rwlock_unlock",
    "pthread_spin_lock", "pthread_spin_trylock", "pthread_spin_unlock",
    "pthread_cond_wait", "pthread_cond_timedwait", "pthread_cond_signal", "pthread_cond_broadcast",
    "pthread_barrier_wait", "pthread_once", "pthread_exit", "pthread_detach",
    "sem_wait", "sem_trywait", "sem_timedwait", "sem_post",
    "mtx_lock", "mtx_trylock", "mtx_timedlock", "mtx_unlock",
    "cnd_wait", "cnd_timedwait", "cnd_signal", "cnd_broadcast", "call_once", "thrd_exit", "thrd_detach",
})
THREAD_API = re.compile(r"(pthread|sem|mtx|cnd|thrd|tss)_")        # their arguments are sync objects
ATOMIC_CALL = re.compile(r"(__sync_|__atomic_|__c11_atomic_|atomic_)")
LOOPS = frozenset({"ForStmt", "WhileStmt", "DoStmt"})
CONTEXT_FREE = frozenset({"atomic", "sync", "none", "callee"})      # roles that pass through & and casts


@dataclass
class Event:
    """A call that matters for threads: create, join, lock, wait, atomic operation, ..."""
    line: int
    function: str
    name: str            # the function called
    text: str            # the call as written, or "" when it is not plain text in the file (a macro)
    in_loop: bool = False
    start: str = ""      # for a thread creation: the start function, "" if it is not a named function


@dataclass
class Variable:
    name: str
    type: str
    scope: str                    # global, static local, local, parameter
    function: str = ""            # the function of a local or parameter
    line: int = 0                 # declaration line in the source file, 0 if not in it
    thread_local: bool = False
    atomic: bool = False          # declared with an _Atomic type
    accesses: list = field(default_factory=list)       # (line, function, kind): kind read/write/update/atomic
    address_taken: list = field(default_factory=list)  # (line, function)


@dataclass
class Facts:
    functions: dict = field(default_factory=dict)      # name -> definition line, for functions defined in the file
    function_ranges: dict = field(default_factory=dict)  # name -> (first line, last line) of its definition
    function_values: set = field(default_factory=set)  # functions used as values, so callable through a pointer
    calls: dict = field(default_factory=dict)          # function -> names it calls directly
    creates: list = field(default_factory=list)        # [Event]
    joins: list = field(default_factory=list)
    sync: list = field(default_factory=list)           # locks, waits, signals, barriers, semaphores, once, exit
    atomics: list = field(default_factory=list)
    pointer_calls: list = field(default_factory=list)  # (line, function)
    variables: dict = field(default_factory=dict)      # key -> Variable


def _point(loc):
    """The location in the file the code was written at (the macro use, for macro-expanded code)."""
    if not isinstance(loc, dict):
        return None
    loc = loc.get("expansionLoc", loc)
    return loc if "offset" in loc else None


def _where(node: dict):
    p = _point(node.get("loc")) or _point((node.get("range") or {}).get("begin"))
    return (p["file"], p["line"]) if p else (None, 0)


def _source(src: bytes, start: int, end: int) -> str:
    if not 0 <= start < end <= len(src) or end - start > 300:
        return ""
    text = mask_filenames(c_scan.strip_comments(src[start:end].decode("utf-8", "replace")))
    return " ".join(text.split())


def _text(node: dict, main: str, src: bytes) -> str:
    """The code as written: the whole expression, or for code a macro expands to, the macro's name."""
    r = node.get("range") or {}
    b, e = r.get("begin") or {}, r.get("end") or {}
    if "offset" in b and "offset" in e and b.get("file") == main and e.get("file") == main:
        return _source(src, b["offset"], e["offset"] + e.get("tokLen", 0))
    use = b.get("expansionLoc") or {}
    if "offset" in use and use.get("file") == main:
        name = _source(src, use["offset"], use["offset"] + use.get("tokLen", 0))
        return f"{name}(...)" if name else ""
    return ""


# clang names a type that has no name by where it is defined:
# "struct (unnamed struct at /path/to/file.c:2:1)". The path would show the model the file name.
_UNNAMED_AT = re.compile(r"\((unnamed|anonymous)(\s+(?:struct|union|enum))?\s+at\s+.+?:\d+:\d+\)")


def _type_name(qual_type: str) -> str:
    """A type as written for the facts, without the file path clang adds to types that have no name."""
    return _UNNAMED_AT.sub(lambda m: f"({m.group(1)}{m.group(2) or ''})", qual_type)


def _strip(node, kinds=("ImplicitCastExpr", "ParenExpr")):
    while isinstance(node, dict) and node.get("kind") in kinds and node.get("inner"):
        node = node["inner"][0]
    return node


def _function_name(node):
    """The function a callee or a function-valued argument names, or None."""
    node = _strip(node, ("ImplicitCastExpr", "ParenExpr", "CStyleCastExpr"))
    if isinstance(node, dict) and node.get("kind") == "UnaryOperator" and node.get("opcode") == "&":
        node = _strip((node.get("inner") or [None])[0], ("ImplicitCastExpr", "ParenExpr"))
    if isinstance(node, dict) and node.get("kind") == "DeclRefExpr":
        ref = node.get("referencedDecl") or {}
        if ref.get("kind") == "FunctionDecl":
            return ref.get("name")
    return None


class _Walker:
    def __init__(self, main: str, src: bytes):
        self.main, self.src = main, src
        self.facts = Facts()
        self.keys = {}               # declaration id -> variable key

    # ---------------------------------------------------------------- declarations
    def declare(self, node: dict, function: str = None) -> None:
        name = node.get("name")
        if not name:
            return
        storage = node.get("storageClass", "")
        if function is None or storage == "extern":
            key, scope = ("global", name), "global"
        elif node.get("kind") == "ParmVarDecl":
            key, scope = node["id"], "parameter"
        else:
            key, scope = node["id"], "static local" if storage == "static" else "local"
        self.keys[node["id"]] = key
        file, line = _where(node)
        line = line if file == self.main else 0
        var = self.facts.variables.get(key)
        if var is None:
            typ = node.get("type") or {}
            self.facts.variables[key] = Variable(
                name=name, type=_type_name(typ.get("qualType", "")), scope=scope, function=function or "", line=line,
                thread_local=bool(node.get("tls")),
                atomic="_Atomic" in typ.get("qualType", "") + typ.get("desugaredQualType", ""))
        elif not var.line and line:
            var.line = line

    def access(self, node: dict, role, function: str) -> None:
        ref = node.get("referencedDecl") or {}
        if ref.get("kind") == "FunctionDecl" and role != "callee" and ref.get("name"):
            self.facts.function_values.add(ref["name"])
        if ref.get("kind") not in ("VarDecl", "ParmVarDecl"):
            return
        var = self.facts.variables.get(self.keys.get(ref.get("id")))
        file, line = _where(node)
        if var is None or file != self.main or not line:
            return
        role = role[1] if isinstance(role, tuple) else role
        if role in ("read", "write", "update", "atomic"):
            var.accesses.append((line, function, role))
        elif role == "addr":
            var.address_taken.append((line, function))

    # ---------------------------------------------------------------- calls
    def call(self, node: dict, inner: list, function: str, in_loop: bool) -> list:
        """Record the call; return the role of each child (callee first)."""
        callee = _function_name(inner[0]) if inner else None
        args = inner[1:]
        file, line = _where(node)
        here = file == self.main and line
        if callee is None:
            if here:
                self.facts.pointer_calls.append((line, function))
            return ["use"] * len(inner)
        self.facts.calls.setdefault(function, set()).add(callee)

        def event(**extra):
            return Event(line=line, function=function, name=callee, text=_text(node, self.main, self.src),
                         in_loop=in_loop, **extra)

        roles = ["callee"] + ["use"] * len(args)
        if callee in THREAD_CREATE:
            start_at, arg_at = THREAD_CREATE[callee]
            start = _function_name(args[start_at]) if len(args) > start_at else None
            if here:
                self.facts.creates.append(event(start=start or ""))
            roles = ["callee"] + ["use" if i == arg_at else "sync" for i in range(len(args))]
        elif callee in THREAD_JOIN or callee in SYNC:
            if here:
                (self.facts.joins if callee in THREAD_JOIN else self.facts.sync).append(event())
            roles = ["callee"] + ["sync"] * len(args)
        elif ATOMIC_CALL.match(callee):
            if here:
                self.facts.atomics.append(event())
            roles = ["callee"] + ["atomic" if i == 0 else "use" for i in range(len(args))]
        elif THREAD_API.match(callee):
            roles = ["callee"] + ["sync"] * len(args)
        return roles

    # ---------------------------------------------------------------- expressions and statements
    def child_roles(self, node: dict, inner: list, role, function: str, in_loop: bool) -> list:
        kind = node.get("kind")
        if role == "none":
            return ["none"] * len(inner)
        if kind == "CallExpr":
            return self.call(node, inner, function, in_loop)
        if kind == "AtomicExpr":
            file, line = _where(node)
            if file == self.main and line:
                self.facts.atomics.append(Event(line=line, function=function, name=node.get("name", ""),
                                                text=_text(node, self.main, self.src), in_loop=in_loop))
            return ["atomic"] + ["use"] * (len(inner) - 1)
        if kind == "ImplicitCastExpr":
            cast = node.get("castKind")
            if cast == "LValueToRValue":
                r = "read"
            elif cast == "ArrayToPointerDecay":
                r = role[1] if isinstance(role, tuple) else role if role in CONTEXT_FREE else "addr"
            elif cast == "NoOp":
                r = role
            else:
                r = role if role in CONTEXT_FREE else "use"
            return [r] * len(inner)
        if kind == "CStyleCastExpr":
            return [role if role in CONTEXT_FREE else "use"] * len(inner)
        if kind == "UnaryOperator":
            op = node.get("opcode")
            if op == "&":
                r = role if role in CONTEXT_FREE else "addr"
            elif op in ("++", "--"):
                r = "update"
            else:
                r = "use"
            return [r] * len(inner)
        if kind == "BinaryOperator" and node.get("opcode") == "=":
            return ["write"] + ["use"] * (len(inner) - 1)
        if kind == "CompoundAssignOperator":
            return ["update"] + ["use"] * (len(inner) - 1)
        if kind == "MemberExpr":
            return ["use" if node.get("isArrow") else role] * len(inner)
        if kind == "ArraySubscriptExpr":
            base = role[1] if isinstance(role, tuple) else role
            return [("sub", base)] + ["use"] * (len(inner) - 1)
        if kind == "ParenExpr":
            return [role] * len(inner)
        if kind == "UnaryExprOrTypeTraitExpr":          # sizeof, alignof: nothing is accessed
            return ["none"] * len(inner)
        return ["use"] * len(inner)

    def function(self, fn: dict) -> None:
        name = fn["name"]
        first = _where(fn)[1]
        end = _point((fn.get("range") or {}).get("end"))
        self.facts.functions.setdefault(name, first)
        self.facts.function_ranges.setdefault(name, (first, end["line"] if end else first))
        self.facts.calls.setdefault(name, set())
        stack = [(c, "use", False) for c in reversed(fn.get("inner") or [])]
        while stack:
            node, role, in_loop = stack.pop()
            if not isinstance(node, dict) or "kind" not in node:
                continue
            kind = node["kind"]
            inner = node.get("inner") or []
            if kind in ("VarDecl", "ParmVarDecl"):
                self.declare(node, name)
                roles = ["use"] * len(inner)
            elif kind == "DeclRefExpr":
                self.access(node, role, name)
                continue
            else:
                roles = self.child_roles(node, inner, role, name, in_loop)
            loop = in_loop or kind in LOOPS
            stack.extend((c, r, loop) for c, r in reversed(list(zip(inner, roles))))

    def function_values_in(self, nodes: list) -> None:
        """Functions named in a global initializer (e.g. a table of function pointers)."""
        stack = list(nodes)
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                ref = node.get("referencedDecl") or {}
                if node.get("kind") == "DeclRefExpr" and ref.get("kind") == "FunctionDecl" and ref.get("name"):
                    self.facts.function_values.add(ref["name"])
                stack.extend(node.get("inner") or [])

    def translation_unit(self, tree: dict) -> Facts:
        for node in tree.get("inner") or []:
            kind = node.get("kind")
            if kind == "VarDecl":
                self.declare(node)
                self.function_values_in(node.get("inner") or [])
            elif kind == "FunctionDecl" and _where(node)[0] == self.main and node.get("name") and \
                    any(c.get("kind") == "CompoundStmt" for c in node.get("inner") or []):
                self.function(node)
        return self.facts


def extract(tree: dict, main: str, src: bytes) -> Facts:
    """Facts about the code in file `main` (as clang names it), whose bytes are `src`."""
    return _Walker(main, src).translation_unit(tree)
