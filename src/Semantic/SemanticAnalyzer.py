from Parser.AST import (
    Assignment,
    Binary,
    Expression,
    Identifier,
    If,
    Literal,
    Log,
    Loop,
    Program,
    Statement,
    Unary,
)
from Semantic.SymbolTable import DataType, SymbolTable


class SemanticError(Exception):

    def __init__(self, message: str) -> None:
        super().__init__(message)


class SemanticAnalyzer:
    def __init__(self, symbol_table: SymbolTable) -> None:
        self.symbol_table = symbol_table

    def analyze(self, program: Program) -> None:
        for statement in program.statements:
            self._check_statement(statement)

    def _check_statement(self, statement: Statement) -> None:
        if isinstance(statement, Assignment):
            self.check_assignment(statement)
            return

        if isinstance(statement, Log):
            # Logging accepts any expression type, but the expression itself
            # still needs to be valid and all of its names need known types.
            self.expression_type(statement.expression)
            return

        if isinstance(statement, If):
            self.check_condition(statement.condition)

            for child_statement in statement.then_body:
                self._check_statement(child_statement)

            if statement.else_body is not None:
                for child_statement in statement.else_body:
                    self._check_statement(child_statement)
            return

        if isinstance(statement, Loop):
            loop_variable_type = self.check_loop_header(statement)
            variable_location = statement.variable_location or statement.location

            self.symbol_table.enter_loop_scope()
            try:
                self.symbol_table.declare_loop_variable(
                    statement.variable,
                    loop_variable_type,
                    variable_location,
                )

                for child_statement in statement.body:
                    self._check_statement(child_statement)
            finally:
                self.symbol_table.exit_scope()
            return

        raise SemanticError(
            f"Semantic analysis does not support statement "
            f"{type(statement).__name__}"
        )

    def check_assignment(self, assignment: Assignment) -> None:
        value_types = []
        for value in assignment.values:
            value_types.append(self.expression_type(value))

        if len(assignment.targets) != len(value_types):
            raise SemanticError(
                f"Assignment has {len(assignment.targets)} target(s) but "
                f"{len(value_types)} value(s) at {assignment.location}"
            )


        types_to_set = {}

        for target, value_type in zip(assignment.targets, value_types):
            symbol = self.symbol_table.lookup(target.value)
            if symbol is None:
                raise SemanticError(
                    f"Variable {target.value!r} was not added to the symbol table "
                    f"at {target.location}"
                )

            current_type = symbol.type
            if current_type is None:
                current_type = types_to_set.get(target.value)

            if current_type is None:
                types_to_set[target.value] = value_type
            elif current_type != value_type:
                raise SemanticError(
                    f"Cannot assign {value_type.value} to variable "
                    f"{target.value!r}, which has type {current_type.value} "
                    f"at {target.location}"
                )

        # All checks passed
        for name, data_type in types_to_set.items():
            symbol = self.symbol_table.lookup(name)
            symbol.type = data_type

    def check_condition(self, condition: Expression) -> None:
        condition_type = self.expression_type(condition)

        if condition_type != DataType.BOOL:
            raise SemanticError(
                f"An if condition must have type bool, but got "
                f"{condition_type.value} at {condition.location}"
            )

    def check_loop_header(self, loop: Loop) -> DataType:
        """Check numeric loop bounds and return the loop variable's type."""
        expressions = [
            ("start", loop.start),
            ("end", loop.end),
        ]

        if loop.step is not None:
            expressions.append(("step", loop.step))

        header_types = []
        for part_name, expression in expressions:
            part_type = self.expression_type(expression)
            if not self._is_numeric(part_type):
                raise SemanticError(
                    f"Loop {part_name} must be numeric, but got "
                    f"{part_type.value} at {expression.location}"
                )
            header_types.append(part_type)

        if DataType.FLOAT in header_types:
            return DataType.FLOAT
        return DataType.INT

    def _is_numeric(self, data_type: DataType) -> bool:
        return data_type in (DataType.INT, DataType.FLOAT)

    def expression_type(self, expression: Expression) -> DataType:
        if isinstance(expression, Literal):
            if expression.kind == "number":
                if "." in expression.value:
                    return DataType.FLOAT
                return DataType.INT

            if expression.kind == "string":
                return DataType.STRING

            if expression.kind == "bool":
                return DataType.BOOL

            raise SemanticError(
                f"Unknown literal kind {expression.kind!r} at {expression.location}"
            )

        if isinstance(expression, Identifier):
            symbol = self.symbol_table.require(expression.value, expression.location)

            if expression.location in symbol.references_before_declaration():
                raise SemanticError(
                    f"Variable {expression.value!r} is referenced before its "
                    f"declaration at {expression.location}; it is first assigned "
                    f"at {symbol.declaration_location}"
                )

            if symbol.type is None:
                raise SemanticError(
                    f"Type of variable {expression.value!r} is not known yet "
                    f"at {expression.location}"
                )
            return symbol.type

        if isinstance(expression, Unary):
            operand_type = self.expression_type(expression.operand)

            if expression.operator == "!":
                if operand_type == DataType.BOOL:
                    return DataType.BOOL
                raise SemanticError(
                    f"Operator '!' requires a bool operand at {expression.location}"
                )

            if expression.operator in ("+", "-"):
                if self._is_numeric(operand_type):
                    return operand_type
                raise SemanticError(
                    f"Unary {expression.operator!r} requires a numeric operand "
                    f"at {expression.location}"
                )

            raise SemanticError(
                f"Unknown unary operator {expression.operator!r} "
                f"at {expression.location}"
            )

        if isinstance(expression, Binary):
            left_type = self.expression_type(expression.left)
            right_type = self.expression_type(expression.right)
            operator = expression.operator

            if operator in ("+", "-", "*"):
                if self._is_numeric(left_type) and self._is_numeric(right_type):
                    if left_type == DataType.INT and right_type == DataType.INT:
                        return DataType.INT
                    return DataType.FLOAT
                raise SemanticError(
                    f"Operator {operator!r} requires numeric operands "
                    f"at {expression.location}"
                )

            if operator == "/":
                if self._is_numeric(left_type) and self._is_numeric(right_type):
                    return DataType.FLOAT
                raise SemanticError(
                    f"Operator '/' requires numeric operands at {expression.location}"
                )

            if operator == "%":
                if left_type == DataType.INT and right_type == DataType.INT:
                    return DataType.INT
                raise SemanticError(
                    f"Operator '%' requires int operands at {expression.location}"
                )

            if operator == "^":
                if self._is_numeric(left_type) and self._is_numeric(right_type):
                    if left_type == DataType.FLOAT or right_type == DataType.FLOAT:
                        return DataType.FLOAT
                    return DataType.INT
                raise SemanticError(
                    f"Operator '^' requires numeric operands at {expression.location}"
                )

            if operator in ("<", "<=", ">", ">="):
                if self._is_numeric(left_type) and self._is_numeric(right_type):
                    return DataType.BOOL
                raise SemanticError(
                    f"Operator {operator!r} requires numeric operands "
                    f"at {expression.location}"
                )

            if operator in ("==", "!="):
                same_type = left_type == right_type
                both_numeric = (
                    self._is_numeric(left_type) and self._is_numeric(right_type)
                )
                if same_type or both_numeric:
                    return DataType.BOOL
                raise SemanticError(
                    f"Operator {operator!r} requires compatible operands "
                    f"at {expression.location}"
                )

            if operator in ("&&", "||"):
                if left_type == DataType.BOOL and right_type == DataType.BOOL:
                    return DataType.BOOL
                raise SemanticError(
                    f"Operator {operator!r} requires bool operands "
                    f"at {expression.location}"
                )

            raise SemanticError(
                f"Unknown binary operator {operator!r} at {expression.location}"
            )

        raise NotImplementedError(
            f"Type inference for {type(expression).__name__} is not implemented yet"
        )


