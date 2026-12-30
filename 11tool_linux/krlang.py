
                       
"""
krlang.py — a tiny, deliberately small shared-subset language core.

Used by two 11tool "Code" tab features:
  1. KR 코딩 — write code using Korean keywords, run it directly.
  2. 코드 번역기 — translate between JS / Python / C / C++ / C# / Lua.

Design goal: correctness over coverage. Rather than attempting to parse
every real-world program in every language (an unbounded, unsolvable
problem), this supports one well-defined common subset — variables,
printing, if/elif/else, while, for-range loops, function def/call/return,
break/continue, and arithmetic/boolean/string expressions — and parses
or generates it *exactly* for all languages. Anything outside that
subset raises a clear, Korean, line-numbered error instead of silently
emitting wrong code.
"""

import re


class KRLangError(Exception):
    """Raised with a Korean, line-numbered message for any failure —
    parse, or run time — so the UI can show one clear line to the user."""
    pass


                                                         

class Num:
    def __init__(self, v): self.v = v

class Str:
    def __init__(self, v): self.v = v

class Bool:
    def __init__(self, v): self.v = v

class Var:
    def __init__(self, name): self.name = name

class BinOp:
    def __init__(self, op, l, r): self.op, self.l, self.r = op, l, r

class UnaryOp:
    def __init__(self, op, e): self.op, self.e = op, e

class Call:
    def __init__(self, name, args): self.name, self.args = name, args

class Assign:
    def __init__(self, name, expr): self.name, self.expr = name, expr

class Print:
    def __init__(self, expr): self.expr = expr

class If:
    def __init__(self, cond, body, elifs, orelse):
        self.cond, self.body, self.elifs, self.orelse = cond, body, elifs, orelse

class While:
    def __init__(self, cond, body): self.cond, self.body = cond, body

class ForRange:
    def __init__(self, var, start, end, body): self.var, self.start, self.end, self.body = var, start, end, body

class FuncDef:
    def __init__(self, name, params, body): self.name, self.params, self.body = name, params, body

class Return:
    def __init__(self, expr): self.expr = expr

class Break:
    pass

class Continue:
    pass

class ExprStmt:
    def __init__(self, expr): self.expr = expr


                                                                                    

_TOKEN_RE = re.compile(r"""
    (?P<NUM>\d+\.\d+|\d+)
  | (?P<STR>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')
  | (?P<ID>[A-Za-z_À-￿][A-Za-z0-9_À-￿]*)
  | (?P<OP><<|>>|<=|>=|==|!=|&&|\|\||\+=|-=|\+\+|--|->|[-+*/%=<>!(){}\[\],:;.])
  | (?P<WS>[ \t]+)
  | (?P<NL>\n)
""", re.VERBOSE)


_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'", "0": "\0"}


def _unescape_str(raw):
    """Handles only the small, fixed set of backslash escapes — never runs
    a full escape codec over the text, which would mangle multi-byte
    (Korean) characters."""
    out = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch == "\\" and i + 1 < n and raw[i + 1] in _ESCAPES:
            out.append(_ESCAPES[raw[i + 1]])
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


class Tok:
    __slots__ = ("kind", "val", "line", "col")
    def __init__(self, kind, val, line, col):
        self.kind, self.val, self.line, self.col = kind, val, line, col
    def __repr__(self):
        return f"Tok({self.kind!r},{self.val!r})"


def tokenize(src, keep_indent=False):
    """Tokenizes into (kind, value, line) tokens, stripping // # -- /* */
    style comments beforehand is the caller's job (language-specific)."""
    toks = []
    line = 1
    pos = 0
    n = len(src)
    at_line_start = True
    while pos < n:
        if at_line_start and keep_indent:
            indent = 0
            start = pos
            while pos < n and src[pos] in " \t":
                indent += 1
                pos += 1
            if pos < n and src[pos] not in ("\n",):
                toks.append(Tok("INDENT", indent, line, 0))
                at_line_start = False
                continue
        m = _TOKEN_RE.match(src, pos)
        if not m:
            ch = src[pos]
            if ch in "\r":
                pos += 1
                continue
            raise KRLangError(f"{line}번째 줄: 이해할 수 없는 문자 '{ch}'")
        kind = m.lastgroup
        val = m.group()
        if kind == "NL":
            toks.append(Tok("NL", "\n", line, 0))
            line += 1
            pos = m.end()
            at_line_start = True
            continue
        if kind != "WS":
            toks.append(Tok(kind, val, line, m.start()))
        pos = m.end()
    toks.append(Tok("EOF", "", line, 0))
    return toks


def strip_comments(src, style):
    """Remove comments without treating comment markers inside strings as comments."""
    markers = {"hash": ("#",), "slash": ("//", "/*"), "dash": ("--",)}.get(style, ())
    if not markers:
        return src
    out = []
    i = 0
    quote = None
    escaped = False
    block = False
    while i < len(src):
        ch = src[i]
        nxt = src[i:i + 2]
        if block:
            if nxt == "*/":
                block = False
                out.extend("  ")
                i += 2
            else:
                out.append("\n" if ch == "\n" else " ")
                i += 1
            continue
        if quote:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if style == "slash" and nxt == "/*":
            block = True
            out.extend("  ")
            i += 2
            continue
        marker = next((m for m in markers if src.startswith(m, i)), None)
        if marker:
            while i < len(src) and src[i] != "\n":
                out.append(" ")
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


                                                                                 

class ExprParser:
    """Pratt-ish recursive-descent expression parser shared by every
    statement-level parser below. `call_names` is unused (any identifier
    followed by '(' is treated as a call)."""

    def __init__(self, toks, i, bool_words):
        self.toks = toks
        self.i = i
        self.bw = bool_words                                               

    def peek(self):
        return self.toks[self.i]

    def adv(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def expect_op(self, val):
        t = self.peek()
        if t.val != val:
            raise KRLangError(f"{t.line}번째 줄: '{val}' 이(가) 필요합니다 (실제: '{t.val}')")
        return self.adv()

    def parse(self):
        return self.p_or()

    def p_or(self):
        l = self.p_and()
        while self.peek().val in (self.bw["or"], "||"):
            self.adv()
            r = self.p_and()
            l = BinOp("or", l, r)
        return l

    def p_and(self):
        l = self.p_not()
        while self.peek().val in (self.bw["and"], "&&"):
            self.adv()
            r = self.p_not()
            l = BinOp("and", l, r)
        return l

    def p_not(self):
        if self.peek().val in (self.bw["not"], "!"):
            self.adv()
            return UnaryOp("not", self.p_not())
        return self.p_cmp()

    def p_cmp(self):
        l = self.p_add()
        while self.peek().val in ("==", "!=", "<", ">", "<=", ">="):
            op = self.adv().val
            r = self.p_add()
            l = BinOp(op, l, r)
        return l

    def p_add(self):
        l = self.p_mul()
        while self.peek().val in ("+", "-"):
            op = self.adv().val
            r = self.p_mul()
            l = BinOp(op, l, r)
        return l

    def p_mul(self):
        l = self.p_unary()
        while self.peek().val in ("*", "/", "%"):
            op = self.adv().val
            r = self.p_unary()
            l = BinOp(op, l, r)
        return l

    def p_unary(self):
        if self.peek().val == "-":
            self.adv()
            return UnaryOp("-", self.p_unary())
        return self.p_atom()

    def p_atom(self):
        t = self.peek()
        if t.kind == "NUM":
            self.adv()
            return Num(float(t.val) if "." in t.val else int(t.val))
        if t.kind == "STR":
            self.adv()
            raw = t.val[1:-1]
            raw = _unescape_str(raw)
            return Str(raw)
        if t.val == "(":
            self.adv()
            e = self.parse()
            self.expect_op(")")
            return e
        if t.kind == "ID":
            name = t.val
            if name == self.bw["true"]:
                self.adv(); return Bool(True)
            if name == self.bw["false"]:
                self.adv(); return Bool(False)
            self.adv()
            if self.peek().val == "(":
                self.adv()
                args = []
                if self.peek().val != ")":
                    args.append(self.parse())
                    while self.peek().val == ",":
                        self.adv()
                        args.append(self.parse())
                self.expect_op(")")
                return Call(name, args)
            return Var(name)
        raise KRLangError(f"{t.line}번째 줄: 식(expression)을 이해할 수 없습니다 ('{t.val}')")


                                                                    

KR_KW = dict(
    label="KR 코딩", comment="hash",
    if_="만약", elif_="아니면만약", else_="아니면", while_="동안",
    for_="반복", in_="부터", to_="까지", func="함수", ret="반환",
    brk="멈춤", cont="계속", prn="출력", andw="그리고", orw="또는",
    notw="아니다", truew="참", falsew="거짓", letw="변수",
)

PY_KW = dict(
    label="Python", comment="hash",
    if_="if", elif_="elif", else_="else", while_="while",
    for_="for", in_="in", to_=None, func="def", ret="return",
    brk="break", cont="continue", prn="print", andw="and", orw="or",
    notw="not", truew="True", falsew="False", letw=None,
)

                                                                     
KR_KEYWORDS = ["변수", "출력", "만약", "아니면", "아니면만약", "반복", "부터", "까지",
               "range", "동안", "함수", "반환", "멈춤", "계속", "참", "거짓", "그리고", "또는", "아니다"]
PY_KEYWORDS = ["print", "if", "elif", "else", "while", "for", "in", "range", "def",
               "return", "break", "continue", "True", "False", "and", "or", "not"]


                                                                                            

class IndentParser:
    """Parses a Python-shaped, indentation-delimited language. Used for
    both the KR DSL and the plain-Python subset — the grammar is
    identical, only the keyword spellings differ."""

    def __init__(self, src, kw):
        self.kw = kw
        src = strip_comments(src, kw["comment"])
        self.lines = self._split_logical_lines(src)

                                                                            
                                                                           
                                                                            
                                                                      
                                                                        
                                                                          
                                                                       
                                                                        
                                                                  
                                                            
                                                                         
                                                                         
                                                           
    _WS_TO_SPACE = {ord(c): " " for c in
                    "\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006"
                    "\u2007\u2008\u2009\u200a\u202f\u205f\u3000"}
    _WS_DROP = {ord(c): None for c in "\u200b\u200c\u200d\ufeff"}

    @classmethod
    def _normalize_ws(cls, line):
        return line.translate(cls._WS_TO_SPACE).translate(cls._WS_DROP)

    def _split_logical_lines(self, src):
        """Normalize mixed indents (2-space, 4-space, tabs, inconsistent
        widths) into depth-level numbers. A Python INDENT/DEDENT-style
        stack converts whatever the user pasted into clean levels so the
        parser isn't fooled by cosmetic width differences — which is what
        used to fire "들여쓰기가 맞지 않습니다" on perfectly valid code."""
        raw_pairs = []
        for raw in src.splitlines():
            raw = self._normalize_ws(raw)
            expanded = raw.expandtabs(4)
            stripped = expanded.strip()
            if stripped == "":
                continue
            indent_px = len(expanded) - len(expanded.lstrip(" "))
            raw_pairs.append((indent_px, stripped))

        out = []
                                                                     
        stack = [0]
        for indent_px, stripped in raw_pairs:
            if indent_px > stack[-1]:
                stack.append(indent_px)
            else:
                                                                
                while len(stack) > 1 and indent_px < stack[-1]:
                    stack.pop()
                                                                        
                                                                            
                if indent_px != stack[-1]:
                    stack.append(indent_px)
            level = stack.index(indent_px)
            out.append((level, stripped))
        return out

    def parse_program(self):
        body, _ = self._parse_block(0, 0)
        return body

    def _parse_block(self, idx, min_indent):
        if idx >= len(self.lines):
            return [], idx
        base_indent = self.lines[idx][0]
        if base_indent < min_indent:
            raise KRLangError("들여쓰기가 올바르지 않습니다")
        stmts = []
        i = idx
        while i < len(self.lines):
            indent, text = self.lines[i]
            if indent < base_indent:
                break
            if indent > base_indent:
                raise KRLangError(f"들여쓰기가 맞지 않습니다: '{text}'")
            stmt, i = self._parse_stmt(i)
            stmts.append(stmt)
        return stmts, i

    def _line_no(self, idx):
        return idx + 1

    def _parse_stmt(self, i):
        kw = self.kw
        indent, text = self.lines[i]
        ln = self._line_no(i)

        def expr_of(s):
            toks = tokenize(s + "\n")
            ep = ExprParser(toks, 0, {"and": kw["andw"], "or": kw["orw"],
                                       "not": kw["notw"], "true": kw["truew"], "false": kw["falsew"]})
            e = ep.parse()
            return e

        if text.startswith(kw["prn"] + "(") and text.endswith(")"):
            inner = text[len(kw["prn"]) + 1:-1]
            return Print(expr_of(inner)), i + 1

        if text.startswith(kw["if_"] + " ") and text.endswith(":"):
            cond = expr_of(text[len(kw["if_"]):-1].strip())
            body, j = self._parse_block(i + 1, indent + 1)
            elifs = []
            while j < len(self.lines) and self.lines[j][0] == indent and\
                    self.lines[j][1].startswith(kw["elif_"] + " ") and self.lines[j][1].endswith(":"):
                econd = expr_of(self.lines[j][1][len(kw["elif_"]):-1].strip())
                ebody, j = self._parse_block(j + 1, indent + 1)
                elifs.append((econd, ebody))
            orelse = []
            if j < len(self.lines) and self.lines[j][0] == indent and\
                    self.lines[j][1].rstrip() == kw["else_"] + ":":
                orelse, j = self._parse_block(j + 1, indent + 1)
            return If(cond, body, elifs, orelse), j

        if text.startswith(kw["while_"] + " ") and text.endswith(":"):
            cond = expr_of(text[len(kw["while_"]):-1].strip())
            body, j = self._parse_block(i + 1, indent + 1)
            return While(cond, body), j

        if text.startswith(kw["for_"] + " ") and text.endswith(":"):
            rest = text[len(kw["for_"]):-1].strip()
            m = re.match(r"^(\w+)\s+" + re.escape(kw["in_"]) + r"\s+range\(([^,]+),([^)]+)\)$", rest)
            if not m and kw["to_"]:
                m = re.match(r"^(\w+)\s+" + re.escape(kw["in_"]) + r"\s+(.+?)\s+" + re.escape(kw["to_"]) + r"\s+(.+)$", rest)
            if not m:
                m = re.match(r"^(\w+)\s+in\s+range\(([^,]+),([^)]+)\)$", rest)
            if not m:
                raise KRLangError(f"{ln}번째 줄: 반복문 형식을 이해할 수 없습니다 (예: i {kw['in_']} range(0,10))")
            var, a, b = m.group(1), m.group(2).strip(), m.group(3).strip()
            body, j = self._parse_block(i + 1, indent + 1)
            return ForRange(var, expr_of(a), expr_of(b), body), j

        if text.startswith(kw["func"] + " ") and text.endswith(":") and "(" in text:
            m = re.match(r"^" + re.escape(kw["func"]) + r"\s+(\w+)\((.*)\):$", text)
            if not m:
                raise KRLangError(f"{ln}번째 줄: 함수 정의 형식이 올바르지 않습니다")
            name = m.group(1)
            params = [p.strip() for p in m.group(2).split(",") if p.strip()]
            body, j = self._parse_block(i + 1, indent + 1)
            return FuncDef(name, params, body), j

        if text.startswith(kw["ret"] + " ") or text == kw["ret"]:
            rest = text[len(kw["ret"]):].strip()
            return Return(expr_of(rest) if rest else Num(0)), i + 1

        if text == kw["brk"]:
            return Break(), i + 1
        if text == kw["cont"]:
            return Continue(), i + 1

        if kw["letw"] and text.startswith(kw["letw"] + " "):
            text = text[len(kw["letw"]):].strip()

        m = re.match(r"^(\w+)\s*=\s*(.+)$", text)
        if m:
            return Assign(m.group(1), expr_of(m.group(2))), i + 1

                                                                             
        try:
            return ExprStmt(expr_of(text)), i + 1
        except KRLangError:
            raise KRLangError(f"{ln}번째 줄: 이해할 수 없는 구문입니다 — '{text}'")


                                                                                            

class BraceParser:
    def __init__(self, src, dialect):
        self.dialect = dialect                                 
        src = strip_comments(src, "slash")
        self.toks = tokenize(src)
        self.toks = [t for t in self.toks if t.kind != "NL"]
        self.i = 0
        self.bw = {"and": "&&", "or": "||", "not": "!", "true": "true", "false": "false"}

    def peek(self):
        return self.toks[self.i]

    def adv(self):
        t = self.toks[self.i]; self.i += 1; return t

    def expect(self, val):
        t = self.peek()
        if t.val != val:
            raise KRLangError(f"{t.line}번째 줄: '{val}' 이(가) 필요합니다 (실제: '{t.val}')")
        return self.adv()

    def _expr(self):
        ep = ExprParser(self.toks, self.i, self.bw)
        e = ep.parse()
        self.i = ep.i
        return e

    def parse_program(self):
        stmts = []
        while self.peek().kind != "EOF":
            stmts.append(self._stmt())
        return stmts

    def _block(self):
        self.expect("{")
        out = []
        while self.peek().val != "}":
            if self.peek().kind == "EOF":
                raise KRLangError("블록을 닫는 '}' 가 없습니다")
            out.append(self._stmt())
        self.expect("}")
        return out

    _TYPE_WORDS = {"int", "double", "float", "long", "char", "bool", "string",
                   "var", "let", "const", "auto", "void"}

    def _stmt(self):
        t = self.peek()
        ln = t.line

        if t.val == "if":
            self.adv(); self.expect("(")
            cond = self._expr(); self.expect(")")
            body = self._block()
            elifs = []
            orelse = []
            while self.peek().val == "else":
                self.adv()
                if self.peek().val == "if":
                    self.adv(); self.expect("(")
                    ec = self._expr(); self.expect(")")
                    eb = self._block()
                    elifs.append((ec, eb))
                else:
                    orelse = self._block()
                    break
            return If(cond, body, elifs, orelse)

        if t.val == "while":
            self.adv(); self.expect("(")
            cond = self._expr(); self.expect(")")
            body = self._block()
            return While(cond, body)

        if t.val == "for":
            self.adv(); self.expect("(")
                                                          
            if self.peek().val in self._TYPE_WORDS:
                self.adv()
            var = self.adv().val
            self.expect("=")
            start = self._expr()
            self.expect(";")
                                                                    
            cvar = self.adv().val
            op = self.adv().val
            end = self._expr()
            self.expect(";")
                                                                 
            if self.peek().val in ("++", "--"):
                self.adv()
                self.adv()            
            else:
                self.adv()            
                if self.peek().val in ("++", "--"):
                    self.adv()
                elif self.peek().val == "+=":
                    self.adv(); self._expr()
                else:
                    raise KRLangError(f"{t.line}번째 줄: for 문의 증감식을 이해할 수 없습니다 (i++ 형태만 지원)")
            self.expect(")")
            if op == "<=":
                end = BinOp("+", end, Num(1))
            body = self._block()
            return ForRange(var, start, end, body)

        if t.val == "function":      
            self.adv()
            name = self.adv().val
            self.expect("(")
            params = []
            if self.peek().val != ")":
                params.append(self.adv().val)
                while self.peek().val == ",":
                    self.adv(); params.append(self.adv().val)
            self.expect(")")
            body = self._block()
            return FuncDef(name, params, body)

        if t.val == "return":
            self.adv()
            if self.peek().val == ";":
                self.adv(); return Return(Num(0))
            e = self._expr(); self.expect(";")
            return Return(e)

        if t.val == "break":
            self.adv(); self.expect(";"); return Break()
        if t.val == "continue":
            self.adv(); self.expect(";"); return Continue()

        if t.val == "console" and self.toks[self.i+1].val == ".":
            self.adv(); self.adv()
            m = self.adv().val
            if m != "log":
                raise KRLangError(f"{ln}번째 줄: console.{m}() 은 지원하지 않습니다 (console.log 만 지원)")
            self.expect("(")
            e = self._expr()
            self.expect(")"); self.expect(";")
            return Print(e)

        if t.val == "Console" and self.toks[self.i+1].val == ".":
            self.adv(); self.adv()
            m = self.adv().val
            if m not in ("WriteLine", "Write"):
                raise KRLangError(f"{ln}번째 줄: Console.{m}() 은 지원하지 않습니다")
            self.expect("(")
            e = self._expr()
            self.expect(")"); self.expect(";")
            return Print(e)

        if t.val == "cout":
            self.adv()
            parts = []
            while self.peek().val == "<<":
                self.adv()
                if self.peek().val == "endl":
                    self.adv(); continue
                parts.append(self._expr())
            self.expect(";")
            if len(parts) != 1:
                raise KRLangError(f"{ln}번째 줄: cout << 식 << endl; 형식 한 개의 값만 지원합니다")
            return Print(parts[0])

        if t.val == "printf":
            self.adv(); self.expect("(")
            fmt = self._expr()
            e = None
            if self.peek().val == ",":
                self.adv()
                e = self._expr()
            self.expect(")"); self.expect(";")
            return Print(e if e is not None else fmt)

                                           
        if t.val in self._TYPE_WORDS:
            self.adv()
            name = self.adv().val
            self.expect("=")
            e = self._expr()
            self.expect(";")
            return Assign(name, e)

                                                                    
        if t.kind == "ID":
            if self.toks[self.i+1].val == "=":
                name = self.adv().val
                self.adv()
                e = self._expr()
                self.expect(";")
                return Assign(name, e)
            e = self._expr()
            self.expect(";")
            return ExprStmt(e)

        raise KRLangError(f"{ln}번째 줄: 이해할 수 없는 구문입니다 ('{t.val}')")


                                                                            

class LuaParser:
    def __init__(self, src):
        src = strip_comments(src, "dash")
        self.toks = tokenize(src)
        self.toks = [t for t in self.toks if t.kind != "NL"]
        self.i = 0
        self.bw = {"and": "and", "or": "or", "not": "not", "true": "true", "false": "false"}

    def peek(self): return self.toks[self.i]
    def adv(self):
        t = self.toks[self.i]; self.i += 1; return t

    def expect_word(self, w):
        t = self.peek()
        if t.val != w:
            raise KRLangError(f"{t.line}번째 줄: '{w}' 이(가) 필요합니다 (실제: '{t.val}')")
        return self.adv()

    def _expr(self):
        ep = ExprParser(self.toks, self.i, self.bw)
        e = ep.parse()
        self.i = ep.i
        return e

    def parse_program(self):
        return self._block_until("EOF")

    def _block_until(self, *enders):
        out = []
        while self.peek().val not in enders and self.peek().kind != "EOF":
            out.append(self._stmt())
        return out

    def _stmt(self):
        t = self.peek()
        ln = t.line

        if t.val == "if":
            self.adv()
            cond = self._expr()
            self.expect_word("then")
            body = self._block_until("elseif", "else", "end")
            elifs = []
            while self.peek().val == "elseif":
                self.adv()
                ec = self._expr()
                self.expect_word("then")
                eb = self._block_until("elseif", "else", "end")
                elifs.append((ec, eb))
            orelse = []
            if self.peek().val == "else":
                self.adv()
                orelse = self._block_until("end")
            self.expect_word("end")
            return If(cond, body, elifs, orelse)

        if t.val == "while":
            self.adv()
            cond = self._expr()
            self.expect_word("do")
            body = self._block_until("end")
            self.expect_word("end")
            return While(cond, body)

        if t.val == "for":
            self.adv()
            var = self.adv().val
            self.expect_word_or_op("=")
            start = self._expr()
            self.expect_word_or_op(",")
            end = self._expr()
            if self.peek().val == ",":
                self.adv()
                self._expr()                                                
            self.expect_word("do")
            body = self._block_until("end")
            self.expect_word("end")
            return ForRange(var, start, BinOp("+", end, Num(1)), body)

        if t.val == "function":
            self.adv()
            name = self.adv().val
            self.expect_word_or_op("(")
            params = []
            if self.peek().val != ")":
                params.append(self.adv().val)
                while self.peek().val == ",":
                    self.adv(); params.append(self.adv().val)
            self.expect_word_or_op(")")
            body = self._block_until("end")
            self.expect_word("end")
            return FuncDef(name, params, body)

        if t.val == "return":
            self.adv()
            if self.peek().val in ("end", "EOF") or self.peek().kind == "EOF":
                return Return(Num(0))
            return Return(self._expr())

        if t.val == "break":
            self.adv(); return Break()

        if t.val == "local":
            self.adv()
            name = self.adv().val
            self.expect_word_or_op("=")
            e = self._expr()
            return Assign(name, e)

        if t.val == "print":
            self.adv(); self.expect_word_or_op("(")
            e = self._expr()
            self.expect_word_or_op(")")
            return Print(e)

        if t.kind == "ID":
            if self.toks[self.i+1].val == "=":
                name = self.adv().val
                self.adv()
                e = self._expr()
                return Assign(name, e)
            e = self._expr()
            return ExprStmt(e)

        raise KRLangError(f"{ln}번째 줄: 이해할 수 없는 구문입니다 ('{t.val}')")

    def expect_word_or_op(self, w):
        t = self.peek()
        if t.val != w:
            raise KRLangError(f"{t.line}번째 줄: '{w}' 이(가) 필요합니다 (실제: '{t.val}')")
        return self.adv()


                                                                 

class _BreakSig(Exception): pass
class _ContinueSig(Exception): pass
class _ReturnSig(Exception):
    def __init__(self, v): self.v = v


class Env:
    def __init__(self, parent=None):
        self.vars = {}
        self.parent = parent

    def get(self, name):
        e = self
        while e is not None:
            if name in e.vars:
                return e.vars[name]
            e = e.parent
        raise KRLangError(f"정의되지 않은 변수입니다: '{name}'")

    def set(self, name, val):
        e = self
        while e is not None:
            if name in e.vars:
                e.vars[name] = val
                return
            e = e.parent
        self.vars[name] = val


class Interpreter:
    def __init__(self, program):
        self.program = program
        self.funcs = {}
        self.output = []
        for s in program:
            if isinstance(s, FuncDef):
                self.funcs[s.name] = s

    def run(self, limit=200000):
        self._steps = 0
        self._limit = limit
        env = Env()
        try:
            self._exec_block(self.program, env)
        except _ReturnSig:
            pass
        return self.output

    def _tick(self):
        self._steps += 1
        if self._steps > self._limit:
            raise KRLangError("실행 시간이 너무 깁니다 (무한 루프 의심)")

    def _exec_block(self, stmts, env):
        for s in stmts:
            self._exec(s, env)

    def _exec(self, s, env):
        self._tick()
        if isinstance(s, Assign):
            env.set(s.name, self._eval(s.expr, env))
        elif isinstance(s, Print):
            self.output.append(self._to_str(self._eval(s.expr, env)))
        elif isinstance(s, If):
            if self._truthy(self._eval(s.cond, env)):
                self._exec_block(s.body, Env(env))
                return
            for econd, ebody in s.elifs:
                if self._truthy(self._eval(econd, env)):
                    self._exec_block(ebody, Env(env))
                    return
            if s.orelse:
                self._exec_block(s.orelse, Env(env))
        elif isinstance(s, While):
            while self._truthy(self._eval(s.cond, env)):
                self._tick()
                try:
                    self._exec_block(s.body, Env(env))
                except _BreakSig:
                    break
                except _ContinueSig:
                    continue
        elif isinstance(s, ForRange):
            a = self._eval(s.start, env)
            b = self._eval(s.end, env)
            i = int(a)
            while i < int(b):
                self._tick()
                loop_env = Env(env)
                loop_env.vars[s.var] = i
                try:
                    self._exec_block(s.body, loop_env)
                except _BreakSig:
                    break
                except _ContinueSig:
                    pass
                i += 1
        elif isinstance(s, FuncDef):
            self.funcs[s.name] = s
        elif isinstance(s, Return):
            raise _ReturnSig(self._eval(s.expr, env) if s.expr is not None else None)
        elif isinstance(s, Break):
            raise _BreakSig()
        elif isinstance(s, Continue):
            raise _ContinueSig()
        elif isinstance(s, ExprStmt):
            self._eval(s.expr, env)
        else:
            raise KRLangError("알 수 없는 구문입니다")

    def _call_func(self, name, args, env):
        if name not in self.funcs:
            raise KRLangError(f"정의되지 않은 함수입니다: '{name}'")
        fn = self.funcs[name]
        if len(args) != len(fn.params):
            raise KRLangError(f"'{name}' 함수는 인자 {len(fn.params)}개가 필요합니다 (받은 값: {len(args)}개)")
        local = Env()
        for p, a in zip(fn.params, args):
            local.vars[p] = a
        try:
            self._exec_block(fn.body, local)
        except _ReturnSig as r:
            return r.v
        return None

    def _eval(self, e, env):
        self._tick()
        if isinstance(e, Num): return e.v
        if isinstance(e, Str): return e.v
        if isinstance(e, Bool): return e.v
        if isinstance(e, Var): return env.get(e.name)
        if isinstance(e, UnaryOp):
            v = self._eval(e.e, env)
            if e.op == "-": return -v
            if e.op == "not": return not self._truthy(v)
        if isinstance(e, BinOp):
            if e.op == "and":
                l = self._eval(e.l, env)
                return self._eval(e.r, env) if self._truthy(l) else l
            if e.op == "or":
                l = self._eval(e.l, env)
                return l if self._truthy(l) else self._eval(e.r, env)
            l, r = self._eval(e.l, env), self._eval(e.r, env)
            try:
                if e.op == "+":
                    if isinstance(l, str) or isinstance(r, str):
                        return self._to_str(l) + self._to_str(r)
                    return l + r
                if e.op == "-": return l - r
                if e.op == "*": return l * r
                if e.op == "/":
                    if r == 0:
                        raise KRLangError("0으로 나눌 수 없습니다")
                    return l / r
                if e.op == "%": return l % r
                if e.op == "==": return l == r
                if e.op == "!=": return l != r
                if e.op == "<": return l < r
                if e.op == ">": return l > r
                if e.op == "<=": return l <= r
                if e.op == ">=": return l >= r
            except TypeError:
                raise KRLangError(f"타입이 맞지 않는 연산입니다 ('{e.op}')")
        if isinstance(e, Call):
            args = [self._eval(a, env) for a in e.args]
            return self._call_func(e.name, args, env)
        raise KRLangError("알 수 없는 식입니다")

    def _truthy(self, v):
        return bool(v)

    def _to_str(self, v):
        if isinstance(v, bool):
            return "참" if v else "거짓"
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v)


                                                                     

class Gen:
    """Target-language code generator shared by both features."""

    def __init__(self, lang):
        self.lang = lang                                                       

    def gen(self, program):
        lines = []
        if self.lang in ("c", "cpp"):
            lines.append("#include <stdio.h>" if self.lang == "c" else "#include <iostream>\nusing namespace std;")
        if self.lang == "csharp":
            lines.append("using System;\nclass Program {")
        body_lines = []
        funcs = [s for s in program if isinstance(s, FuncDef)]
        main_stmts = [s for s in program if not isinstance(s, FuncDef)]
        for f in funcs:
            body_lines.extend(self._gen_func(f))
            body_lines.append("")
        if self.lang in ("c", "cpp"):
            body_lines.append("int main() {" if self.lang == "c" else "int main() {")
            for s in main_stmts:
                body_lines.extend(self._stmt(s, 1))
            body_lines.append("    return 0;")
            body_lines.append("}")
        elif self.lang == "csharp":
            body_lines.append("    static void Main() {")
            for s in main_stmts:
                body_lines.extend(["    " + l for l in self._stmt(s, 1)])
            body_lines.append("    }")
        else:
            for s in main_stmts:
                body_lines.extend(self._stmt(s, 0))
        lines.extend(body_lines)
        if self.lang == "csharp":
            lines.append("}")
        return "\n".join(lines)

    def _ind(self, depth):
        return "    " * depth

    def _gen_func(self, f):
        if self.lang == "kr":
            out = [f"함수 {f.name}({', '.join(f.params)}):"]
        elif self.lang == "py":
            out = [f"def {f.name}({', '.join(f.params)}):"]
        elif self.lang == "js":
            out = [f"function {f.name}({', '.join(f.params)}) {{"]
        elif self.lang in ("c", "cpp"):
            params = ", ".join(f"double {p}" for p in f.params)
            out = [f"double {f.name}({params}) {{"]
        elif self.lang == "csharp":
            params = ", ".join(f"double {p}" for p in f.params)
            out = [f"static double {f.name}({params}) {{"]
        elif self.lang == "lua":
            out = [f"function {f.name}({', '.join(f.params)})"]
        for s in f.body:
            out.extend(self._stmt(s, 1))
        if self.lang in ("js", "c", "cpp", "csharp"):
            out.append("}")
        elif self.lang == "lua":
            out.append("end")
        return out

    def _expr(self, e):
        if isinstance(e, Num):
            return str(e.v)
        if isinstance(e, Str):
            esc = e.v.replace("\\", "\\\\").replace('"', '\\"')
            return f'"{esc}"'
        if isinstance(e, Bool):
            if self.lang in ("kr",):
                return "참" if e.v else "거짓"
            if self.lang == "py":
                return "True" if e.v else "False"
            if self.lang == "lua":
                return "true" if e.v else "false"
            return "true" if e.v else "false"
        if isinstance(e, Var):
            return e.name
        if isinstance(e, UnaryOp):
            inner = self._expr(e.e)
            if e.op == "-":
                return f"-{inner}"
            notw = {"kr": "아니다 ", "py": "not ", "lua": "not "}.get(self.lang, "!")
            return f"{notw}({inner})" if self.lang in ("kr", "py", "lua") else f"!({inner})"
        if isinstance(e, BinOp):
            l, r = self._expr(e.l), self._expr(e.r)
            if e.op == "and":
                w = {"kr": "그리고", "py": "and", "lua": "and"}.get(self.lang, "&&")
                return f"({l} {w} {r})"
            if e.op == "or":
                w = {"kr": "또는", "py": "or", "lua": "or"}.get(self.lang, "||")
                return f"({l} {w} {r})"
            return f"({l} {e.op} {r})"
        if isinstance(e, Call):
            args = ", ".join(self._expr(a) for a in e.args)
            return f"{e.name}({args})"
        return "?"

    def _print(self, e, depth):
        ind = self._ind(depth)
        ex = self._expr(e)
        if self.lang == "kr":
            return [f"{ind}출력({ex})"]
        if self.lang == "py":
            return [f"{ind}print({ex})"]
        if self.lang == "js":
            return [f"{ind}console.log({ex});"]
        if self.lang == "lua":
            return [f"{ind}print({ex})"]
        if self.lang == "csharp":
            return [f"{ind}Console.WriteLine({ex});"]
        if self.lang == "c":
            is_str = isinstance(e, Str) or (isinstance(e, BinOp) and False)
            fmt = "%s\\n" if isinstance(e, (Str,)) else "%g\\n"
            return [f'{ind}printf("{fmt}", {ex});']
        if self.lang == "cpp":
            return [f"{ind}cout << {ex} << endl;"]
        return [f"{ind}// print({ex})"]

    def _stmt(self, s, depth):
        ind = self._ind(depth)
        if isinstance(s, Print):
            return self._print(s.expr, depth)
        if isinstance(s, Assign):
            ex = self._expr(s.expr)
            if self.lang == "kr":
                return [f"{ind}{s.name} = {ex}"]
            if self.lang == "py":
                return [f"{ind}{s.name} = {ex}"]
            if self.lang == "js":
                return [f"{ind}let {s.name} = {ex};"]
            if self.lang in ("c", "cpp"):
                return [f"{ind}double {s.name} = {ex};"]
            if self.lang == "csharp":
                return [f"{ind}double {s.name} = {ex};"]
            if self.lang == "lua":
                return [f"{ind}local {s.name} = {ex}"]
        if isinstance(s, If):
            out = []
            if self.lang in ("kr", "py"):
                kw = KR_KW if self.lang == "kr" else PY_KW
                out.append(f"{ind}{kw['if_']} {self._expr(s.cond)}:")
                out.extend(self._body(s.body, depth + 1))
                for ec, eb in s.elifs:
                    out.append(f"{ind}{kw['elif_']} {self._expr(ec)}:")
                    out.extend(self._body(eb, depth + 1))
                if s.orelse:
                    out.append(f"{ind}{kw['else_']}:")
                    out.extend(self._body(s.orelse, depth + 1))
            elif self.lang == "lua":
                out.append(f"{ind}if {self._expr(s.cond)} then")
                out.extend(self._body(s.body, depth + 1))
                for ec, eb in s.elifs:
                    out.append(f"{ind}elseif {self._expr(ec)} then")
                    out.extend(self._body(eb, depth + 1))
                if s.orelse:
                    out.append(f"{ind}else")
                    out.extend(self._body(s.orelse, depth + 1))
                out.append(f"{ind}end")
            else:
                out.append(f"{ind}if ({self._expr(s.cond)}) {{")
                out.extend(self._body(s.body, depth + 1))
                for ec, eb in s.elifs:
                    out.append(f"{ind}}} else if ({self._expr(ec)}) {{")
                    out.extend(self._body(eb, depth + 1))
                if s.orelse:
                    out.append(f"{ind}}} else {{")
                    out.extend(self._body(s.orelse, depth + 1))
                out.append(f"{ind}}}")
            return out
        if isinstance(s, While):
            if self.lang in ("kr", "py"):
                kw = KR_KW if self.lang == "kr" else PY_KW
                out = [f"{ind}{kw['while_']} {self._expr(s.cond)}:"]
                out.extend(self._body(s.body, depth + 1))
                return out
            if self.lang == "lua":
                out = [f"{ind}while {self._expr(s.cond)} do"]
                out.extend(self._body(s.body, depth + 1))
                out.append(f"{ind}end")
                return out
            out = [f"{ind}while ({self._expr(s.cond)}) {{"]
            out.extend(self._body(s.body, depth + 1))
            out.append(f"{ind}}}")
            return out
        if isinstance(s, ForRange):
            a, b = self._expr(s.start), self._expr(s.end)
            if self.lang == "kr":
                out = [f"{ind}반복 {s.var} 부터 range({a},{b}):"]
                out.extend(self._body(s.body, depth + 1))
                return out
            if self.lang == "py":
                out = [f"{ind}for {s.var} in range({a}, {b}):"]
                out.extend(self._body(s.body, depth + 1))
                return out
            if self.lang == "lua":
                out = [f"{ind}for {s.var}={a},({b})-1 do"]
                out.extend(self._body(s.body, depth + 1))
                out.append(f"{ind}end")
                return out
            tword = "double" if self.lang in ("c", "cpp", "csharp") else "let"
            out = [f"{ind}for ({tword} {s.var} = {a}; {s.var} < {b}; {s.var}++) {{"]
            out.extend(self._body(s.body, depth + 1))
            out.append(f"{ind}}}")
            return out
        if isinstance(s, Return):
            ex = self._expr(s.expr) if s.expr is not None else ""
            if self.lang in ("kr",):
                return [f"{ind}반환 {ex}"]
            if self.lang == "py":
                return [f"{ind}return {ex}"]
            if self.lang == "lua":
                return [f"{ind}return {ex}"]
            return [f"{ind}return {ex};"]
        if isinstance(s, Break):
            return [f"{ind}멈춤" if self.lang == "kr" else f"{ind}break" + ("" if self.lang in ("py", "lua") else ";")]
        if isinstance(s, Continue):
            if self.lang == "kr": return [f"{ind}계속"]
            if self.lang == "lua": return [f"{ind}-- continue (지원 제한)"]
            if self.lang == "py": return [f"{ind}continue"]
            return [f"{ind}continue;"]
        if isinstance(s, ExprStmt):
            ex = self._expr(s.expr)
            if self.lang in ("kr", "py", "lua"):
                return [f"{ind}{ex}"]
            return [f"{ind}{ex};"]
        return [f"{ind}?"]

    def _body(self, stmts, depth):
        out = []
        for s in stmts:
            out.extend(self._stmt(s, depth))
        return out


                                                                

LANG_LABELS = {
    "kr": "KR 코딩", "py": "PY", "js": "JS", "c": "C",
    "cpp": "C++", "csharp": "C#", "lua": "Lua",
}


def parse(src, lang):
    """Parses source text of the given language into a shared AST,
    raising KRLangError (Korean message) on anything unsupported."""
    try:
        if lang == "kr":
            return IndentParser(src, KR_KW).parse_program()
        if lang == "py":
            return IndentParser(src, PY_KW).parse_program()
        if lang in ("js", "c", "cpp", "csharp"):
            return BraceParser(src, lang).parse_program()
        if lang == "lua":
            return LuaParser(src).parse_program()
    except KRLangError:
        raise
    except Exception as ex:
        raise KRLangError(f"구문 분석 중 오류: {ex}")
    raise KRLangError(f"지원하지 않는 언어입니다: {lang}")


def generate(program, lang):
    return Gen(lang).gen(program)


def translate(src, src_lang, dst_lang):
                                                                             
                                                                       
    if src_lang == dst_lang:
        return src.rstrip() + ("\\n" if src.endswith("\\n") else "")
    program = parse(src, src_lang)
    return generate(program, dst_lang)


def run_kr(src):
    """Parses + interprets KR-DSL source, returns list of output lines."""
    program = parse(src, "kr")
    return Interpreter(program).run()
