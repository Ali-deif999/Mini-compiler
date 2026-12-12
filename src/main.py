from pathlib import Path
import sys

from Lexer.Lexer import Lexer, LexerError
from Parser.Parser import Parser, ParserError
from Semantic.SemanticAnalyzer import SemanticAnalyzer, SemanticError
from Semantic.SymbolTable import SymbolTableError


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python main.py <source-file>")
        return

    source_path = Path(sys.argv[1])
    try:
        source = source_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        print(f"Could not read source file {source_path}: {error}")
        return

    try:
        lexer = Lexer(source)
        tokens = lexer.tokenize()
        parser = Parser(tokens)
        program = parser.parse_program()
        semantic_analyzer = SemanticAnalyzer(parser.symbol_table)
        semantic_analyzer.analyze(program)
    except (LexerError, ParserError, SemanticError, SymbolTableError) as error:
        print(error)
        return


    print("Tokens:")
    for token in tokens:
        print(token)

    print("\nParsed Program:")
    print(program)

    print("\nSemantic analysis passed.")


if __name__ == "__main__":
    main()

