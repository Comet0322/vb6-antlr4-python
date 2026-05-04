from __future__ import annotations

import sys
from pathlib import Path

from antlr4 import CommonTokenStream, InputStream

from vb6parser._antlr.VisualBasic6Lexer import VisualBasic6Lexer
from vb6parser._antlr.VisualBasic6Parser import VisualBasic6Parser


class ParseError(Exception):
    pass


class Parser:
    def parse(self, source: str | bytes) -> VisualBasic6Parser.StartRuleContext:
        if isinstance(source, bytes):
            source = source.decode("utf-8", errors="replace")
        return self._run(source)

    def parse_file(self, path: str | Path) -> VisualBasic6Parser.StartRuleContext:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        return self._run(text)

    @staticmethod
    def _run(source: str) -> VisualBasic6Parser.StartRuleContext:
        stream = InputStream(source)
        lexer = VisualBasic6Lexer(stream)
        lexer.removeErrorListeners()
        tokens = CommonTokenStream(lexer)
        parser = VisualBasic6Parser(tokens)
        parser.removeErrorListeners()
        tree = parser.startRule()
        if parser.getNumberOfSyntaxErrors() > 0:
            raise ParseError(
                f"VB6 parse failed with {parser.getNumberOfSyntaxErrors()} syntax error(s)"
            )
        return tree
