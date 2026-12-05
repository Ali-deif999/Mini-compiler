from dataclasses import dataclass
from enum import Enum
from SourceLocation import SourceLocation


class DataType(Enum):
    INT = "int"
    FLOAT = "float"
    STRING = "string"
    BOOL = "bool"


class ScopeKind(Enum):
    GLOBAL = "global"
    FUNCTION = "function"
    LOOP = "loop"


@dataclass
class SymbolInfo:
    name: str
    type: DataType | None
    declaration_location: SourceLocation
    references: list[SourceLocation] 

    def references_before_declaration(self) -> list[SourceLocation]:
        earlier_references = []

        for location in self.references:
            if location.offset < self.declaration_location.offset:
                earlier_references.append(location)

        return earlier_references


class SymbolTableError(Exception):
    def __init__(self, message: str, location: SourceLocation | None = None) -> None:
        self.message = message
        self.location = location

        if location is not None:
            message = f"{message} at {location}"
        super().__init__(message)


class SymbolTable:
    # hash symbol table with scopes

    def __init__(self) -> None:
        self._scopes: list[dict[str, SymbolInfo]] = [{}]
        self._scope_kinds: list[ScopeKind] = [ScopeKind.GLOBAL]

        self._pending_references: list[dict[str, list[SourceLocation]]] = [{}]
        self._unresolved_references: list[tuple[str, SourceLocation]] = []

    @property
    def scope_depth(self) -> int:
        return len(self._scopes) - 1

    def enter_scope(self, kind: ScopeKind) -> None:
        if kind == ScopeKind.GLOBAL:
            raise ValueError("The global scope is created automatically")
        self._scopes.append({})
        self._scope_kinds.append(kind)
        self._pending_references.append({})

    def enter_loop_scope(self) -> None:
        self.enter_scope(ScopeKind.LOOP)

    def enter_function_scope(self) -> None:
        self.enter_scope(ScopeKind.FUNCTION)

    def exit_scope(self) -> None:
        if len(self._scopes) == 1:
            raise RuntimeError("Cannot exit the global symbol-table scope")

        pending = self._pending_references.pop()
        for name, locations in pending.items():
            for location in locations:
                self._unresolved_references.append((name, location))

        self._scopes.pop()
        self._scope_kinds.pop()

    def _declare_in_scope(self,scope_index: int, name: str,symbol_type: DataType | None,location: SourceLocation,) -> SymbolInfo:
        scope = self._scopes[scope_index]
        if name in scope:
            previous = scope[name]
            raise SymbolTableError(
                f"Variable {name!r} is already declared in this scope "
                f"(first declared at {previous.declaration_location})",
                location,
            )

        # Attach reads that were recorded before this variable was declared.
        references = self._pending_references[scope_index].pop(name, [])
        symbol = SymbolInfo(name, symbol_type, location, references)
        scope[name] = symbol
        return symbol

    def declare(self,name: str,symbol_type: DataType | None,location: SourceLocation,) -> SymbolInfo:
        for index in range(len(self._scopes) - 1, -1, -1):
            if self._scope_kinds[index] != ScopeKind.LOOP:
                return self._declare_in_scope(index, name, symbol_type, location)
            
        raise RuntimeError("Symbol table has no enclosing variable scope")

    def declare_loop_variable( self, name: str, symbol_type: DataType | None, location: SourceLocation,) -> SymbolInfo:
        if self._scope_kinds[-1] != ScopeKind.LOOP:
            raise RuntimeError("A loop variable requires an active loop scope")
        return self._declare_in_scope(len(self._scopes) - 1, name, symbol_type, location)

    def lookup(self, name: str) -> SymbolInfo | None:
        # from innermost to outermost scope, return the first matching symbol
        for scope in reversed(self._scopes):
            symbol = scope.get(name)
            if symbol is not None:
                return symbol
        return None

    def record_reference(self, name: str, location: SourceLocation) -> SymbolInfo | None:
        symbol = self.lookup(name)

        if symbol is not None:
            symbol.references.append(location)
            return symbol

        # save location for later
        for index in range(len(self._scopes) - 1, -1, -1):
            scope_kind = self._scope_kinds[index]
            if scope_kind == ScopeKind.LOOP:
                continue

            references_by_name = self._pending_references[index]
            if name not in references_by_name:
                references_by_name[name] = []

            references_by_name[name].append(location)
            return None

        raise RuntimeError("Symbol table has no enclosing variable scope")

    @property
    def unresolved_references(self) -> list[tuple[str, SourceLocation]]:
        """References that still have no matching declaration in their scope."""
        unresolved = list(self._unresolved_references)

        for pending in self._pending_references:
            for name, locations in pending.items():
                for location in locations:
                    unresolved.append((name, location))

        return unresolved

    def require(self, name: str, location: SourceLocation) -> SymbolInfo:
        symbol = self.lookup(name)
        if symbol is None:
            raise SymbolTableError(f"Undefined variable {name!r}", location)
        return symbol
