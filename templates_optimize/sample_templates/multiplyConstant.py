import pyverilog.vparser.ast as vast
from copy import deepcopy
from ..baseTemplate import BaseTemplate

class MultiplyByConstantTemplate(BaseTemplate):
    def __init__(self):
        super().__init__("multiply_by_constant")
        self.constant_map = {
            4: self._rewrite_mult4,
            5: self._rewrite_mult5,
            9: self._rewrite_mult9,
        }
    
    def can_apply(self, node: vast.Node) -> bool:
        return isinstance(node, vast.ModuleDef)
    
    def _apply_impl(self, node: vast.ModuleDef) -> vast.Node:
        new_items = []
        for item in node.items:
            if isinstance(item, vast.Always):
                # Handle statements in always blocks
                new_statement = self._process_always_block(item.statement)
                new_items.append(vast.Always(item.sens_list, new_statement))
            elif isinstance(item, vast.Assign):
                # Handle continuous assignments
                rewritten_expr = self._rewrite_multiplications(item.right.var)
                new_items.append(
                    vast.Assign(
                        item.left,
                        vast.Rvalue(rewritten_expr)
                    )
                )
            else:
                new_items.append(item)
        
        node.items = tuple(new_items)
        return node

    def _process_always_block(self, statement: vast.Node) -> vast.Node:
        if isinstance(statement, vast.Block):
            new_statements = []
            for stmt in statement.statements:
                if isinstance(stmt, vast.BlockingSubstitution):
                    rewritten_expr = self._rewrite_multiplications(stmt.right.var)
                    new_statements.append(
                        vast.BlockingSubstitution(
                            stmt.left,
                            vast.Rvalue(rewritten_expr)
                        )
                    )
                else:
                    new_statements.append(stmt)
            return vast.Block(new_statements)
        return statement

    def _rewrite_multiplications(self, expr: vast.Node) -> vast.Node:
        if expr is None:
            return None
        
        if isinstance(expr, vast.Times):
            left = expr.left
            right = expr.right
            if isinstance(left, vast.IntConst) and self._is_supported_constant(left.value):
                return self._apply_constant_mult(right, int(left.value))
            elif isinstance(right, vast.IntConst) and self._is_supported_constant(right.value):
                return self._apply_constant_mult(left, int(right.value))
            
            expr.left = self._rewrite_multiplications(left)
            expr.right = self._rewrite_multiplications(right)
            return expr
        
        if hasattr(expr, 'left') and hasattr(expr, 'right'):
            expr.left = self._rewrite_multiplications(expr.left)
            expr.right = self._rewrite_multiplications(expr.right)
        
        return expr

    def _is_supported_constant(self, val_str: str) -> bool:
        try:
            val = int(val_str)
            return val in self.constant_map
        except ValueError:
            print(f"Warning: Invalid constant value '{val_str}'")
            return False
    
    def _apply_constant_mult(self, var_expr: vast.Node, const_val: int) -> vast.Node:
        rewrite_fn = self.constant_map.get(const_val)
        if rewrite_fn is not None:
            return rewrite_fn(var_expr)
        else:
            return vast.Times(var_expr, vast.IntConst(str(const_val)))

    def _rewrite_mult4(self, var_expr: vast.Node) -> vast.Node:
        # (a * 4) -> (a << 2)
        shift_amount = vast.IntConst("2")
        return vast.Sll(deepcopy(var_expr), shift_amount)
    
    def _rewrite_mult5(self, var_expr: vast.Node) -> vast.Node:
        # (b * 5) -> ((b << 2) + b)
        shift_amount = vast.IntConst("2")
        shift_expr = vast.Sll(deepcopy(var_expr), shift_amount)
        return vast.Plus(shift_expr, deepcopy(var_expr))
    
    def _rewrite_mult9(self, var_expr: vast.Node) -> vast.Node:
        # (c * 9) -> ((c << 3) + c)
        shift_amount = vast.IntConst("3")
        shift_expr = vast.Sll(deepcopy(var_expr), shift_amount)
        return vast.Plus(shift_expr, deepcopy(var_expr))