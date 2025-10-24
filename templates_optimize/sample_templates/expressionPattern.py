import pyverilog.vparser.ast as vast
from typing import Set, Optional, List
from dataclasses import dataclass, field
from ..baseTemplate import BaseTemplate, Namespace, AnalysisResults, VarInfo


class ExpressionOptimizer(BaseTemplate):
    """Optimizes expressions using algebraic transformations and constant folding"""
    def __init__(self):
        super().__init__("expression_optimizer")
        
    def can_apply(self, node: vast.Node) -> bool:
        return isinstance(node, vast.ModuleDef)
        
    def _apply_impl(self, node: vast.ModuleDef) -> vast.Node:
        new_items = []
        for item in node.items:
            if isinstance(item, vast.Assign):
                new_items.append(self._optimize_assign(item))
            else:
                new_items.append(item)
        node.items = tuple(new_items)
        return node
    
    def _optimize_assign(self, node: vast.Assign) -> vast.Assign:
        if isinstance(node.right, vast.Rvalue):
            # First apply constant folding
            folded = self._fold_constants(node.right.var)
            # Then apply algebraic simplifications
            simplified = self._simplify_expression(folded)
            node.right.var = simplified
        return node

    def _fold_constants(self, expr: vast.Node) -> vast.Node:
        """Fold constant expressions"""
        if expr is None:
            return None
            
        # Recursively fold constants in children first
        if isinstance(expr, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
            expr.left = self._fold_constants(expr.left)
            expr.right = self._fold_constants(expr.right)
            
            # If both operands are constants, evaluate
            if isinstance(expr.left, vast.IntConst) and isinstance(expr.right, vast.IntConst):
                left_val = self._parse_int_const(expr.left)
                right_val = self._parse_int_const(expr.right)
                
                try:
                    if isinstance(expr, vast.Times):
                        result = left_val * right_val
                    elif isinstance(expr, vast.Plus):
                        result = left_val + right_val
                    elif isinstance(expr, vast.Minus):
                        result = left_val - right_val
                    elif isinstance(expr, vast.Divide):
                        if right_val == 0:
                            return expr  # Avoid division by zero
                        result = left_val // right_val
                    else:
                        return expr
                        
                    return vast.IntConst(str(result))
                except (ValueError, ZeroDivisionError):
                    return expr
                    
        return expr

    def _parse_int_const(self, node: vast.IntConst) -> int:
        """Parse IntConst node value"""
        value = node.value
        
        # Handle sized numbers (e.g., 8'd5)
        if "'" in value:
            size, num = value.split("'")
            base = {'d': 10, 'h': 16, 'b': 2, 'o': 8}
            base_char = num[0]
            if base_char in base:
                return int(num[1:], base[base_char])
            return int(num)
            
        return int(value)

    def _simplify_expression(self, expr: vast.Node) -> vast.Node:
        """Apply algebraic simplifications"""
        if expr is None:
            return None
            
        # First recursively simplify children
        if isinstance(expr, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
            expr.left = self._simplify_expression(expr.left)
            expr.right = self._simplify_expression(expr.right)
            
        # Handle basic algebraic identities
        if isinstance(expr, vast.Plus):
            # x + 0 = x
            if self._is_zero(expr.right):
                return expr.left
            if self._is_zero(expr.left):
                return expr.right
                
        elif isinstance(expr, vast.Times):
            # x * 1 = x
            if self._is_one(expr.right):
                return expr.left
            if self._is_one(expr.left):
                return expr.right
            # x * 0 = 0
            if self._is_zero(expr.right) or self._is_zero(expr.left):
                return vast.IntConst("0")

        return expr
    
    def _get_addition_terms(self, expr: vast.Node) -> List[vast.Node]:
        """Get terms in an addition"""
        if not isinstance(expr, vast.Plus):
            return [expr]
            
        terms = []
        if isinstance(expr.left, vast.Plus):
            terms.extend(self._get_addition_terms(expr.left))
        else:
            terms.append(expr.left)
            
        if isinstance(expr.right, vast.Plus):
            terms.extend(self._get_addition_terms(expr.right))
        else:
            terms.append(expr.right)
            
        return terms

    def _build_addition_tree(self, terms: List[vast.Node]) -> vast.Node:
        """Build a balanced tree of additions"""
        if not terms:
            return vast.IntConst("0")
        if len(terms) == 1:
            return terms[0]
            
        mid = len(terms) // 2
        left_terms = terms[:mid]
        right_terms = terms[mid:]
        
        return vast.Plus(
            self._build_addition_tree(left_terms),
            self._build_addition_tree(right_terms)
        )

    def _is_zero(self, expr: vast.Node) -> bool:
        """Check if expression is constant 0"""
        return (isinstance(expr, vast.IntConst) and 
                expr.value in ("0", "'d0", "'h0"))
                
    def _is_one(self, expr: vast.Node) -> bool:
        """Check if expression is constant 1"""
        return (isinstance(expr, vast.IntConst) and 
                expr.value in ("1", "'d1", "'h1"))

def optimize_verilog(code: str) -> str:
    """Main optimization function"""
    from pyverilog.vparser.parser import parse
    from pyverilog.ast_code_generator.codegen import ASTCodeGenerator
    
    # Parse the code
    ast = parse([code])
    ast = ast[0] if isinstance(ast, tuple) else ast
    
    # Create and apply templates
    templates = [
        ExpressionOptimizer()
    ]
    
    # Apply each template to the module definition
    for desc in ast.description.definitions:
        if isinstance(desc, vast.ModuleDef):
            for template in templates:
                desc = template.apply(desc)
                
    # Generate code from optimized AST
    generator = ASTCodeGenerator()
    return generator.visit(ast)

# Example usage
if __name__ == "__main__":
    # Test cases including constant folding
    test_codes = [
        # Original test case with constant expressions
        """
module example_raw
#(  parameter       BW = 8)
(
    input [BW-1:0] a,
    input [BW-1:0] b,
    input [BW-1:0] c,
    output [BW-1:0] s1,
    output [BW-1:0] s2,
    output [BW-1:0] s3
);
    assign s1 = a + b + 3 * 5;
    assign s2 = a * b - 0 * c;
    assign s3 = a - b + 1 * 2 + 4;
endmodule
"""
    ]
    
    for i, test_code in enumerate(test_codes, 1):
        print(f"\nTest Case {i}:")
        print("Original code:")
        print(test_code)
        print("\nOptimized code:")
        optimized = optimize_verilog(test_code)
        print(optimized)