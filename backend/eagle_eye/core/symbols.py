import re

_PREFIX_RE = re.compile(r"^(SH|SZ|BJ)[.\s]?(\d{6})$")
_SUFFIX_RE = re.compile(r"^(\d{6})[.\s]?(SH|SZ|BJ)$")
_CODE_RE = re.compile(r"^\d{6}$")

_EASTMONEY_PREFIX = {"SH": "1", "SZ": "0", "BJ": "0"}


def normalize_symbol(raw: str) -> str:
    if not isinstance(raw, str):
        raise TypeError(f"invalid symbol type: {type(raw).__name__}")
    s = raw.strip().upper()
    if not s:
        raise ValueError("empty symbol")
    m = _PREFIX_RE.fullmatch(s)
    if m:
        return f"{m.group(2)}.{m.group(1)}"
    m = _SUFFIX_RE.fullmatch(s)
    if m:
        return f"{m.group(1)}.{m.group(2)}"
    if _CODE_RE.fullmatch(s):
        first = s[0]
        if first == "6":
            ex = "SH"
        elif first in ("0", "3"):
            ex = "SZ"
        elif first in ("4", "8", "9"):
            ex = "BJ"
        else:
            raise ValueError(f"cannot infer exchange for symbol: {raw!r}")
        return f"{s}.{ex}"
    raise ValueError(f"invalid symbol: {raw!r}")


def _split(symbol: str) -> tuple[str, str]:
    code, ex = normalize_symbol(symbol).split(".")
    return code, ex


def exchange_of(symbol: str) -> str:
    return _split(symbol)[1]


def to_baostock(symbol: str) -> str:
    code, ex = _split(symbol)
    return f"{ex.lower()}.{code}"


def to_eastmoney_secid(symbol: str) -> str:
    code, ex = _split(symbol)
    return f"{_EASTMONEY_PREFIX[ex]}.{code}"


def to_tencent(symbol: str) -> str:
    code, ex = _split(symbol)
    return f"{ex.lower()}{code}"


def board_of(symbol: str) -> str:
    code, ex = _split(symbol)
    if ex == "BJ":
        return "北交所"
    if code[:3] in ("300", "301", "302"):
        return "创业板"
    if code[:3] in ("688", "689"):
        return "科创板"
    return "主板"
