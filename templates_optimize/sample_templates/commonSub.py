import pyverilog.vparser.ast as vast
from typing import Dict, Set, List, Tuple
from dataclasses import dataclass
from copy import deepcopy
from ..baseTemplate import BaseTemplate, Namespace, AnalysisResults, VarInfo


@dataclass
class ExpressionInfo:
    expr: vast.Node  # The expression itself
    occurrences: List[Tuple[vast.Node, str]]  # List of (parent_node, field_name)
    temp_var: str = None  # Name of temporary variable if created
    complexity: int = 0  # Measure of expression complexity
    
class CommonSubexpressionTemplate(BaseTemplate):
    def __init__(self):
        super().__init__("common_subexpression_elimination")
        self.expressions: Dict[str, ExpressionInfo] = {}
        self.next_temp_id = 0
        
    def can_apply(self, node: vast.Node) -> bool:
        return isinstance(node, vast.ModuleDef)
        
    def _apply_impl(self, node: vast.ModuleDef) -> vast.Node:
        # Reset state
        self.expressions.clear()
        self.next_temp_id = 0
        
        # First pass: collect all expressions
        self._collect_expressions(node)
        
        # Sort expressions by complexity and number of occurrences
        sorted_exprs = sorted(
            [(expr_str, info) for expr_str, info in self.expressions.items()],
            key=lambda x: (x[1].complexity * len(x[1].occurrences), len(x[1].occurrences)),
            reverse=True
        )
        
        # Create list for new items
        new_items = list(node.items)
        temp_assignments = []
        
        # Process expressions from most to least valuable
        for expr_str, expr_info in sorted_exprs:
            if len(expr_info.occurrences) > 1:  # Used multiple times
                # Create temp variable
                temp_var = self._create_temp_var()
                expr_info.temp_var = temp_var
                
                # Create assignment for temp variable
                temp_assign = vast.Assign(
                    vast.Lvalue(vast.Identifier(temp_var)),
                    vast.Rvalue(deepcopy(expr_info.expr))
                )
                temp_assignments.append(temp_assign)
                
                # Replace all occurrences
                for parent, field_name in expr_info.occurrences:
                    if not any(self._is_in_assignment(parent, prev_assign) 
                             for prev_assign in temp_assignments):
                        setattr(parent, field_name, vast.Identifier(temp_var))
        
        # Add all temporary assignments at the beginning
        new_items = temp_assignments + new_items
        node.items = tuple(new_items)
        return node
    
    def _collect_expressions(self, node: vast.ModuleDef):
        """Collect all expressions and their locations"""
        for item in node.items:
            if isinstance(item, vast.Assign):
                self._process_expression(item.right.var, item.right, 'var')
                
    def _process_expression(self, expr: vast.Node, parent: vast.Node, field_name: str):
        """Process an expression and its subexpressions"""
        if expr is None or isinstance(expr, (vast.Identifier, vast.IntConst)):
            return
            
        if isinstance(expr, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
            # Process children first (bottom-up)
            self._process_expression(expr.left, expr, 'left')
            self._process_expression(expr.right, expr, 'right')
            
            # Now process this expression
            expr_str = self._expr_to_str(expr)
            complexity = self._get_expression_complexity(expr)
            
            if expr_str not in self.expressions:
                self.expressions[expr_str] = ExpressionInfo(
                    expr=deepcopy(expr),
                    occurrences=[],
                    complexity=complexity
                )
            self.expressions[expr_str].occurrences.append((parent, field_name))
    
    def _get_expression_complexity(self, expr: vast.Node) -> int:
        """Calculate expression complexity"""
        if expr is None or isinstance(expr, (vast.Identifier, vast.IntConst)):
            return 1
            
        if isinstance(expr, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
            return (1 + self._get_expression_complexity(expr.left) + 
                   self._get_expression_complexity(expr.right))
            
        return 1
        
    def _is_in_assignment(self, node: vast.Node, assign: vast.Assign) -> bool:
        """Check if a node is part of an assignment"""
        if node is None:
            return False
        if node is assign:
            return True
        for child in node.children():
            if isinstance(child, vast.Node):
                if self._is_in_assignment(child, assign):
                    return True
        return False
    
    def _expr_to_str(self, expr: vast.Node) -> str:
        """Convert expression to canonical string form for comparison"""
        if expr is None:
            return ""
            
        if isinstance(expr, vast.Identifier):
            return expr.name
            
        if isinstance(expr, vast.IntConst):
            return expr.value
            
        if isinstance(expr, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
            op = expr.__class__.__name__
            left = self._expr_to_str(expr.left)
            right = self._expr_to_str(expr.right)
            
            # Sort operands for commutative operations
            if isinstance(expr, (vast.Plus, vast.Times)):
                left, right = sorted([left, right])
                
            return f"({left} {op} {right})"
        
        return str(expr)
        
    def _create_temp_var(self) -> str:
        """Create a new temporary variable name"""
        temp_var = f"cse_temp_{self.next_temp_id}"
        self.next_temp_id += 1
        return temp_var

def optimize_verilog(code: str) -> str:
    from pyverilog.vparser.parser import parse
    from pyverilog.ast_code_generator.codegen import ASTCodeGenerator
    
    ast = parse([code])
    ast = ast[0] if isinstance(ast, tuple) else ast
    
    templates = [CommonSubexpressionTemplate()]
    
    for desc in ast.description.definitions:
        if isinstance(desc, vast.ModuleDef):
            for template in templates:
                desc = template.apply(desc)
                
    generator = ASTCodeGenerator()
    return generator.visit(ast)

if __name__ == "__main__":
    test_codes = [
        # Test case 1: Simple common subexpression
        """
module test1(
    input [7:0] a, b, c, d,
    output [7:0] out
);
    assign t1 = a + b;
    assign t2 = a + b;
    assign out = t1 + t2;
endmodule
""",
        # Test case 2: Multiple common subexpressions
        """
module test2(
    input [7:0] a, b, c, d,
    output [7:0] out1, out2, out3
);
    assign out1 = (a + b) * (c + d);
    assign out2 = (c + d) * b;
    assign out3 = (a + b) + (c + d);
endmodule
""",
        # Test case 3: Complex expressions
        """
module test3(
    input [7:0] a, b, c, d,
    output [7:0] out1, out2
);
    assign out1 = ((a + b) * (c - d)) + ((a + b) * (c + d));
    assign out2 = (a + b) * (c - d);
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