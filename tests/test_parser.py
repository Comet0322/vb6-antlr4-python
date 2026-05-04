"""Tests for the pure-Python ANTLR4 VB6 parser."""
import pytest
from vb6parser import ParseError, Parser


@pytest.fixture()
def parser():
    return Parser()


def test_parse_returns_tree(parser):
    tree = parser.parse("Sub Hello()\nEnd Sub\n")
    assert tree is not None


def test_parse_bytes(parser):
    tree = parser.parse(b"Sub Hello()\nEnd Sub\n")
    assert tree is not None


def test_parse_sub(parser):
    tree = parser.parse("Sub Hello()\nEnd Sub\n")
    from vb6parser._antlr.VisualBasic6Parser import VisualBasic6Parser
    subs = []
    def find(ctx):
        if isinstance(ctx, VisualBasic6Parser.SubStmtContext):
            subs.append(ctx.ambiguousIdentifier().getText())
        for i in range(ctx.getChildCount()):
            from antlr4 import ParserRuleContext
            c = ctx.getChild(i)
            if isinstance(c, ParserRuleContext):
                find(c)
    find(tree)
    assert "Hello" in subs


def test_parse_function(parser):
    tree = parser.parse("Function Add(a, b)\n  Add = a + b\nEnd Function\n")
    from vb6parser._antlr.VisualBasic6Parser import VisualBasic6Parser
    from antlr4 import ParserRuleContext
    fns = []
    def find(ctx):
        if isinstance(ctx, VisualBasic6Parser.FunctionStmtContext):
            fns.append(ctx.ambiguousIdentifier().getText())
        for i in range(ctx.getChildCount()):
            c = ctx.getChild(i)
            if isinstance(c, ParserRuleContext):
                find(c)
    find(tree)
    assert "Add" in fns


def test_parse_property_get(parser):
    tree = parser.parse("Public Property Get Name() As String\n  Name = m_name\nEnd Property\n")
    assert tree is not None


def test_parse_no_errors_simple(parser):
    # ParseError not raised for valid code
    parser.parse("Sub A()\nEnd Sub\n")


def test_parse_file(parser, tmp_path):
    f = tmp_path / "mod.bas"
    f.write_text("Sub FileTest()\nEnd Sub\n")
    tree = parser.parse_file(f)
    assert tree is not None


def test_parse_error_raised(parser):
    with pytest.raises(ParseError):
        parser.parse("Sub !!!Invalid\n")
