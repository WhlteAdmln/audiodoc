# Copyright (c) 2026 Nikolai Zelensky
"""Convert the Office Math (OMML) of Word documents to LaTeX."""

from collections.abc import Callable

from docx.oxml.ns import qn
from docx.oxml.xmlchemy import BaseOxmlElement

ESCAPES = str.maketrans(
    {
        "\\": r"\backslash ",
        "{": r"\{",
        "}": r"\}",
        "#": r"\#",
        "$": r"\$",
        "%": r"\%",
        "&": r"\&",
        "_": r"\_",
        "^": r"\hat{}",
        "~": r"\sim ",
    }
)
ACCENTS = {
    "\u0300": r"\grave",
    "\u0301": r"\acute",
    "\u0302": r"\hat",
    "\u0303": r"\tilde",
    "\u0304": r"\bar",
    "\u0305": r"\overline",
    "\u0306": r"\breve",
    "\u0307": r"\dot",
    "\u0308": r"\ddot",
    "\u030c": r"\check",
    "\u20d7": r"\vec",
    "\u20db": r"\dddot",
}
OPERATORS = {
    "\u220f": r"\prod",
    "\u2210": r"\coprod",
    "\u2211": r"\sum",
    "\u222b": r"\int",
    "\u222c": r"\iint",
    "\u222d": r"\iiint",
    "\u222e": r"\oint",
    "\u22c0": r"\bigwedge",
    "\u22c1": r"\bigvee",
    "\u22c2": r"\bigcap",
    "\u22c3": r"\bigcup",
    "\u2a00": r"\bigodot",
    "\u2a01": r"\bigoplus",
    "\u2a02": r"\bigotimes",
    "\u2a04": r"\biguplus",
}
FUNCTIONS = frozenset(
    {
        "arccos",
        "arcsin",
        "arctan",
        "arg",
        "cos",
        "cosh",
        "cot",
        "coth",
        "csc",
        "deg",
        "det",
        "dim",
        "exp",
        "gcd",
        "hom",
        "inf",
        "ker",
        "lg",
        "lim",
        "liminf",
        "limsup",
        "ln",
        "log",
        "max",
        "min",
        "Pr",
        "sec",
        "sin",
        "sinh",
        "sup",
        "tan",
        "tanh",
    }
)
BRACES = {"\u23de": r"\overbrace", "\u23df": r"\underbrace"}
FRACTIONS = {
    "lin": "{{{}}}/{{{}}}",
    "noBar": r"\genfrac{{}}{{}}{{0pt}}{{}}{{{}}}{{{}}}",
}
FRACTION = r"\frac{{{}}}{{{}}}"
TOP = "top"


def latex(element: BaseOxmlElement) -> str:
    """Return the LaTeX of an OMML element.

    A run and an element the converter does not know become their escaped
    linear text, so a formula keeps its text where its structure is lost.
    """
    return CONVERTERS.get(element.tag, _text)(element)


def _text(element: BaseOxmlElement) -> str:
    """Return the escaped text of the runs in an element."""
    return "".join(element.itertext(qn("m:t"), with_tail=False)).translate(ESCAPES)


def _sequence(element: BaseOxmlElement) -> str:
    """Return the LaTeX of the children of an element one after another."""
    return "".join(latex(child) for child in element)


def _argument(element: BaseOxmlElement, name: str) -> str:
    """Return the LaTeX of an argument of an element, empty if it has none."""
    found = element.find(qn(f"m:{name}"))
    return "" if found is None else latex(found)


def _arguments(element: BaseOxmlElement, name: str) -> list[str]:
    """Return the LaTeX of each argument of an element with a name."""
    return [latex(found) for found in element.iterchildren(qn(f"m:{name}"))]


def _setting(element: BaseOxmlElement, name: str, default: str) -> str:
    """Return a property of an element, the default when it is not set.

    The properties of m:x live in m:xPr. An empty value is kept, since it means
    none, as in a delimiter without its closing character.
    """
    tag = element.tag.rpartition("}")[2]
    found = element.find(f"{qn(f'm:{tag}Pr')}/{qn(f'm:{name}')}")
    value = None if found is None else found.get(qn("m:val"))
    return default if value is None else value


def _top(element: BaseOxmlElement) -> bool:
    """Return whether an element is placed over its base, not under it."""
    return _setting(element, "pos", "bot") == TOP


def _scripts(element: BaseOxmlElement) -> str:
    """Return the subscript and the superscript an element has."""
    return "".join(
        f"{mark}{{{script}}}"
        for name, mark in (("sub", "_"), ("sup", "^"))
        if (script := _argument(element, name))
    )


def _accent(element: BaseOxmlElement) -> str:
    """Return an accent over its base, a hat by default."""
    mark = _setting(element, "chr", "\u0302")
    base = _argument(element, "e")
    if mark in ACCENTS:
        return f"{ACCENTS[mark]}{{{base}}}"
    return f"\\overset{{{mark.translate(ESCAPES)}}}{{{base}}}"


def _bar(element: BaseOxmlElement) -> str:
    """Return a bar under its base, or over it when it is at the top."""
    command = "overline" if _top(element) else "underline"
    return f"\\{command}{{{_argument(element, 'e')}}}"


def _border(element: BaseOxmlElement) -> str:
    """Return the base of a border box in a box."""
    return f"\\boxed{{{_argument(element, 'e')}}}"


def _delimiter(element: BaseOxmlElement) -> str:
    """Return the bases of a delimiter between its characters and separators."""
    start = _setting(element, "begChr", "(").translate(ESCAPES)
    end = _setting(element, "endChr", ")").translate(ESCAPES)
    separator = _setting(element, "sepChr", "|").translate(ESCAPES)
    return f"{start}{separator.join(_arguments(element, 'e'))}{end}"


def _equations(element: BaseOxmlElement) -> str:
    """Return the rows of an equation array, each centered on its line."""
    rows = "\\\\".join(_arguments(element, "e"))
    return f"\\begin{{gathered}}{rows}\\end{{gathered}}"


def _fraction(element: BaseOxmlElement) -> str:
    """Return a fraction, stacked, linear or without a bar by its type."""
    template = FRACTIONS.get(_setting(element, "type", "bar"), FRACTION)
    return template.format(_argument(element, "num"), _argument(element, "den"))


def _function(element: BaseOxmlElement) -> str:
    """Return a function name applied to its argument.

    A name LaTeX knows becomes its command and any other plain name an operator
    name, while a name with structure, such as a limit, keeps its own LaTeX.
    """
    name = _argument(element, "fName")
    if name in FUNCTIONS:
        name = f"\\{name}"
    elif name.isalpha():
        name = f"\\operatorname{{{name}}}"
    return f"{name}{{{_argument(element, 'e')}}}"


def _group(element: BaseOxmlElement) -> str:
    """Return a grouping character under its base, or over it at the top.

    The character is a brace by default, and any other character is stacked.
    """
    top = _top(element)
    mark = _setting(element, "chr", "\u23de" if top else "\u23df")
    base = _argument(element, "e")
    if mark in BRACES:
        return f"{BRACES[mark]}{{{base}}}"
    stack = "overset" if top else "underset"
    return f"\\{stack}{{{mark.translate(ESCAPES)}}}{{{base}}}"


def _lower(element: BaseOxmlElement) -> str:
    """Return a lower limit, the subscript of a function LaTeX knows."""
    return _limit(element, "_", "underset")


def _upper(element: BaseOxmlElement) -> str:
    """Return an upper limit, the superscript of a function LaTeX knows."""
    return _limit(element, "^", "overset")


def _limit(element: BaseOxmlElement, mark: str, stack: str) -> str:
    """Return a limit as a script of a known function or stacked on its base."""
    base = _argument(element, "e")
    limit = _argument(element, "lim")
    if base in FUNCTIONS:
        return f"\\{base}{mark}{{{limit}}}"
    return f"\\{stack}{{{limit}}}{{{base}}}"


def _matrix(element: BaseOxmlElement) -> str:
    """Return the rows of a matrix with their cells."""
    rows = "\\\\".join(
        "&".join(_arguments(row, "e")) for row in element.iterchildren(qn("m:mr"))
    )
    return f"\\begin{{matrix}}{rows}\\end{{matrix}}"


def _operator(element: BaseOxmlElement) -> str:
    """Return an n-ary operator with its limits and its base.

    The operator is an integral by default, and a character LaTeX has no
    command for becomes an operator of its own.
    """
    mark = _setting(element, "chr", "\u222b")
    command = OPERATORS.get(mark, f"\\mathop{{{mark.translate(ESCAPES)}}}")
    return f"{command}{_scripts(element)}{{{_argument(element, 'e')}}}"


def _prescripts(element: BaseOxmlElement) -> str:
    """Return the scripts before a base."""
    return f"{{}}{_scripts(element)}{{{_argument(element, 'e')}}}"


def _radical(element: BaseOxmlElement) -> str:
    """Return a square root, or a root of the degree it shows."""
    degree = _argument(element, "deg")
    index = f"[{degree}]" if degree else ""
    return f"\\sqrt{index}{{{_argument(element, 'e')}}}"


def _subscripts(element: BaseOxmlElement) -> str:
    """Return a base with the scripts after it."""
    return f"{{{_argument(element, 'e')}}}{_scripts(element)}"


CONVERTERS: dict[str, Callable[[BaseOxmlElement], str]] = {
    **dict.fromkeys(
        (
            qn(f"m:{name}")
            for name in (
                "oMath",
                "e",
                "num",
                "den",
                "sub",
                "sup",
                "deg",
                "lim",
                "fName",
                "box",
                "phant",
            )
        ),
        _sequence,
    ),
    **dict.fromkeys((qn("m:sSub"), qn("m:sSup"), qn("m:sSubSup")), _subscripts),
    qn("m:acc"): _accent,
    qn("m:bar"): _bar,
    qn("m:borderBox"): _border,
    qn("m:d"): _delimiter,
    qn("m:eqArr"): _equations,
    qn("m:f"): _fraction,
    qn("m:func"): _function,
    qn("m:groupChr"): _group,
    qn("m:limLow"): _lower,
    qn("m:limUpp"): _upper,
    qn("m:m"): _matrix,
    qn("m:nary"): _operator,
    qn("m:sPre"): _prescripts,
    qn("m:rad"): _radical,
}
