import pyverilog.vparser.ast as vast
from typing import Set, Optional, List
from dataclasses import dataclass, field
from ..baseTemplate import BaseTemplate, Namespace, AnalysisResults, VarInfo

import pyverilog.vparser.ast as vast
from typing import List
from ..baseTemplate import BaseTemplate

class FlatteningOptimizer(BaseTemplate):
    """Optimizes expressions using algebraic transformations with enhanced distribution"""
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
            # First apply algebraic simplifications
            simplified = self._simplify_expression(node.right.var)
            # Then distribute if beneficial
            distributed = self._distribute_if_beneficial(simplified)
            node.right.var = distributed
        return node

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
            
            # Apply distribution here as well for nested expressions
            return self._distribute_if_beneficial(expr)

        return expr

    def _distribute_if_beneficial(self, expr: vast.Node) -> vast.Node:
        """Apply distribution when either operand is an addition"""
        if not isinstance(expr, vast.Times):
            return expr
            
        # First try to simplify operands
        expr.left = self._simplify_expression(expr.left)
        expr.right = self._simplify_expression(expr.right)
            
        left_terms = self._get_addition_terms(expr.left)
        right_terms = self._get_addition_terms(expr.right)
        
        # Modified condition: distribute if either side has multiple terms
        if len(left_terms) > 1 or len(right_terms) > 1:
            print(f"Distributing: {left_terms} * {right_terms}")  # Debug print
            distributed_terms = []
            for left in left_terms:
                for right in right_terms:
                    distributed_terms.append(vast.Times(left, right))
                    
            # Build balanced addition tree
            return self._build_addition_tree(distributed_terms)
            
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
        FlatteningOptimizer()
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
    test_code = """
module example_raw
#(  parameter       BW = 8)
(
    input [BW-1:0] a,
    input [BW-1:0] b,
    input [BW-1:0] c,
    input [BW-1:0] d,
    output [BW-1:0] s6
);
    assign s6 = (b + 1) * a + d + c - b;
endmodule
"""
    print("Original code:")
    print(test_code)
    print("\nOptimized code:")
    optimized = optimize_verilog(test_code)
    print(optimized)