# Copyright (c) 2026 Nikolai Zelensky

"""Tests for extractors omml."""

import pytest
from docx.oxml import parse_xml

from audiodoc.document_engine.extractors.omml import latex


def _latex(body: str) -> str:
    namespace = "http://schemas.openxmlformats.org/officeDocument/2006/math"
    return latex(parse_xml(f'<m:oMath xmlns:m="{namespace}">{body}</m:oMath>'))


def _run(text: str) -> str:
    return f"<m:r><m:t>{text}</m:t></m:r>"


def _setting(name: str, value: str) -> str:
    return f'<m:{name} m:val="{value}"/>'


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        pytest.param(_run("E=mc"), "E=mc", id="run"),
        pytest.param(
            f"<m:f><m:num>{_run('a')}</m:num><m:den>{_run('b7')}</m:den></m:f>",
            r"\frac{a}{b7}",
            id="fraction",
        ),
        pytest.param(
            f"<m:f><m:fPr>{_setting('type', 'lin')}</m:fPr>"
            f"<m:num>{_run('k')}</m:num><m:den>{_run('2')}</m:den></m:f>",
            "{k}/{2}",
            id="linear fraction",
        ),
        pytest.param(
            f"<m:f><m:fPr>{_setting('type', 'noBar')}</m:fPr>"
            f"<m:num>{_run('n')}</m:num><m:den>{_run('r')}</m:den></m:f>",
            r"\genfrac{}{}{0pt}{}{n}{r}",
            id="fraction without bar",
        ),
        pytest.param(
            f"<m:sSup><m:e>{_run('x')}</m:e><m:sup>{_run('3')}</m:sup></m:sSup>",
            "{x}^{3}",
            id="superscript",
        ),
        pytest.param(
            f"<m:sSub><m:e>{_run('a')}</m:e><m:sub>{_run('n+1')}</m:sub></m:sSub>",
            "{a}_{n+1}",
            id="subscript",
        ),
        pytest.param(
            f"<m:sSubSup><m:e>{_run('T')}</m:e><m:sub>{_run('ij')}</m:sub>"
            f"<m:sup>{_run('k')}</m:sup></m:sSubSup>",
            "{T}_{ij}^{k}",
            id="subscript and superscript",
        ),
        pytest.param(
            f"<m:sPre><m:sub>{_run('6')}</m:sub><m:sup>{_run('14')}</m:sup>"
            f"<m:e>{_run('C')}</m:e></m:sPre>",
            "{}_{6}^{14}{C}",
            id="prescripts",
        ),
        pytest.param(
            f"<m:rad><m:radPr><m:degHide m:val='1'/></m:radPr><m:deg/>"
            f"<m:e>{_run('y')}</m:e></m:rad>",
            r"\sqrt{y}",
            id="square root",
        ),
        pytest.param(
            f"<m:rad><m:deg>{_run('3')}</m:deg><m:e>{_run('27')}</m:e></m:rad>",
            r"\sqrt[3]{27}",
            id="root of a degree",
        ),
        pytest.param(
            f"<m:d><m:e>{_run('p-q')}</m:e></m:d>",
            "(p-q)",
            id="parentheses",
        ),
        pytest.param(
            f"<m:d><m:dPr>{_setting('begChr', '{')}{_setting('endChr', '')}</m:dPr>"
            f"<m:e>{_run('x&gt;0')}</m:e></m:d>",
            r"\{x>0",
            id="brace without closing delimiter",
        ),
        pytest.param(
            f"<m:d><m:dPr>{_setting('begChr', '⟨')}{_setting('sepChr', ',')}"
            f"{_setting('endChr', '⟩')}</m:dPr>"
            f"<m:e>{_run('u')}</m:e><m:e>{_run('w')}</m:e></m:d>",
            "⟨u,w⟩",
            id="delimiter with separator",
        ),
        pytest.param(
            f"<m:nary><m:naryPr>{_setting('chr', '∑')}</m:naryPr>"
            f"<m:sub>{_run('i=1')}</m:sub><m:sup>{_run('n')}</m:sup>"
            f"<m:e>{_run('i')}</m:e></m:nary>",
            r"\sum_{i=1}^{n}{i}",
            id="sum",
        ),
        pytest.param(
            f"<m:nary><m:naryPr><m:subHide m:val='1'/><m:supHide m:val='1'/>"
            f"</m:naryPr><m:sub/><m:sup/><m:e>{_run('f dx')}</m:e></m:nary>",
            r"\int{f dx}",
            id="integral by default",
        ),
        pytest.param(
            f"<m:nary><m:naryPr>{_setting('chr', '⨊')}</m:naryPr><m:sub/><m:sup/>"
            f"<m:e>{_run('z')}</m:e></m:nary>",
            r"\mathop{⨊}{z}",
            id="unknown n-ary operator",
        ),
        pytest.param(
            f"<m:func><m:fName>{_run('sin')}</m:fName><m:e>{_run('θ')}</m:e></m:func>",
            r"\sin{θ}",
            id="function",
        ),
        pytest.param(
            f"<m:func><m:fName>{_run('sgn')}</m:fName><m:e>{_run('v')}</m:e></m:func>",
            r"\operatorname{sgn}{v}",
            id="unknown function",
        ),
        pytest.param(
            f"<m:func><m:fName><m:limLow><m:e>{_run('lim')}</m:e>"
            f"<m:lim>{_run('n→∞')}</m:lim></m:limLow></m:fName>"
            f"<m:e>{_run('a')}</m:e></m:func>",
            r"\lim_{n→∞}{a}",
            id="limit",
        ),
        pytest.param(
            f"<m:limLow><m:e>{_run('→')}</m:e><m:lim>{_run('f')}</m:lim></m:limLow>",
            r"\underset{f}{→}",
            id="lower limit",
        ),
        pytest.param(
            f"<m:limUpp><m:e>{_run('=')}</m:e><m:lim>{_run('def')}</m:lim></m:limUpp>",
            r"\overset{def}{=}",
            id="upper limit",
        ),
        pytest.param(
            f"<m:acc><m:e>{_run('a')}</m:e></m:acc>",
            r"\hat{a}",
            id="accent by default",
        ),
        pytest.param(
            f"<m:acc><m:accPr>{_setting('chr', '⃗')}</m:accPr>"
            f"<m:e>{_run('F')}</m:e></m:acc>",
            r"\vec{F}",
            id="vector accent",
        ),
        pytest.param(
            f"<m:acc><m:accPr>{_setting('chr', '*')}</m:accPr>"
            f"<m:e>{_run('g')}</m:e></m:acc>",
            r"\overset{*}{g}",
            id="unknown accent",
        ),
        pytest.param(
            f"<m:bar><m:e>{_run('AB')}</m:e></m:bar>",
            r"\underline{AB}",
            id="bar below by default",
        ),
        pytest.param(
            f"<m:bar><m:barPr>{_setting('pos', 'top')}</m:barPr>"
            f"<m:e>{_run('z')}</m:e></m:bar>",
            r"\overline{z}",
            id="bar above",
        ),
        pytest.param(
            f"<m:groupChr><m:e>{_run('a+b')}</m:e></m:groupChr>",
            r"\underbrace{a+b}",
            id="group character below by default",
        ),
        pytest.param(
            f"<m:groupChr><m:groupChrPr>{_setting('pos', 'top')}</m:groupChrPr>"
            f"<m:e>{_run('c+d')}</m:e></m:groupChr>",
            r"\overbrace{c+d}",
            id="group character above",
        ),
        pytest.param(
            f"<m:groupChr><m:groupChrPr>{_setting('chr', '→')}</m:groupChrPr>"
            f"<m:e>{_run('t')}</m:e></m:groupChr>",
            r"\underset{→}{t}",
            id="arrow below",
        ),
        pytest.param(
            f"<m:borderBox><m:e>{_run('E=0')}</m:e></m:borderBox>",
            r"\boxed{E=0}",
            id="border box",
        ),
        pytest.param(
            f"<m:box><m:e>{_run('dx')}</m:e></m:box>",
            "dx",
            id="box",
        ),
        pytest.param(
            f"<m:m><m:mr><m:e>{_run('1')}</m:e><m:e>{_run('0')}</m:e></m:mr>"
            f"<m:mr><m:e>{_run('0')}</m:e><m:e>{_run('2')}</m:e></m:mr></m:m>",
            r"\begin{matrix}1&0\\0&2\end{matrix}",
            id="matrix",
        ),
        pytest.param(
            f"<m:eqArr><m:e>{_run('x=1')}</m:e><m:e>{_run('y=4')}</m:e></m:eqArr>",
            r"\begin{gathered}x=1\\y=4\end{gathered}",
            id="equation array",
        ),
    ],
)
def test_omml_converts_a_construct_to_latex(body: str, expected: str) -> None:
    assert _latex(body) == expected, "an OMML construct became the wrong LaTeX"


def test_omml_escapes_the_special_characters_of_latex() -> None:
    text = _run("50% &amp; {q}_#$ a\\b ~c^")
    expected = r"50\% \& \{q\}\_\#\$ a\backslash b \sim c\hat{}"
    assert _latex(text) == expected, "a special character of LaTeX was not escaped"


def test_omml_keeps_the_text_of_an_unknown_construct() -> None:
    fraction = f"<m:f><m:num>{_run('u')}</m:num><m:den>{_run('9')}</m:den></m:f>"
    body = f"<m:mystery>{fraction}</m:mystery>"
    expected = "u9"
    assert _latex(body) == expected, "the text of an unknown OMML construct was dropped"


def test_omml_converts_deeply_nested_fractions() -> None:
    depth = 120
    body = _run("w")
    expected = "w"
    for _ in range(depth):
        body = f"<m:f><m:num>{body}</m:num><m:den>{_run('5')}</m:den></m:f>"
        expected = f"\\frac{{{expected}}}{{5}}"
    assert _latex(body) == expected, "deeply nested fractions were not converted"
