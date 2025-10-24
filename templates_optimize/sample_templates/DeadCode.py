import pyverilog.vparser.ast as vast
from typing import Dict, Set, List
from dataclasses import dataclass
from ..baseTemplate import BaseTemplate
from copy import deepcopy

@dataclass
class VarInfo:
    name: str
    expression: vast.Node
    is_input: bool = False
    is_output: bool = False
    uses: int = 0
    assignments: List[vast.Assign] = None  # Track all assignments using this var
    direct_assignment_uses: List[vast.Assign] = None  # Track where this var is used in direct assignments
    
    def __post_init__(self):
        if self.assignments is None:
            self.assignments = []
        if self.direct_assignment_uses is None:
            self.direct_assignment_uses = []

class DeadVariableEliminator(BaseTemplate):
    def __init__(self):
        super().__init__("temp_var_eliminator")
        self.variables: Dict[str, VarInfo] = {}
        
    def can_apply(self, node: vast.Node) -> bool:
        return isinstance(node, vast.ModuleDef)
        
    def _apply_impl(self, node: vast.ModuleDef) -> vast.Node:
        # Keep applying optimizations until no more changes can be made
        prev_items_count = -1
        while prev_items_count != len(node.items):
            prev_items_count = len(node.items)
            
            # Reset state
            self.variables.clear()
            
            # First pass: collect all variable information
            self._collect_info(node)
            
            # Second pass: count variable uses and track direct assignments
            self._count_all_uses(node)
            
            # Keep optimizing current iteration until no changes
            changed = True
            while changed:
                changed = False
                # Find all variables that can be eliminated
                for var_name, var_info in list(self.variables.items()):
                    if self._can_eliminate(var_info):
                        self._eliminate_variable(node, var_info)
                        changed = True
            
            # Remove unused assignments and wire declarations
            new_items = []
            remaining_vars = set(self.variables.keys())
            
            for item in node.items:
                if isinstance(item, vast.Assign):
                    lvalue = item.left.var
                    if isinstance(lvalue, vast.Identifier):
                        var_name = lvalue.name
                        if var_name in remaining_vars:  # Keep only remaining variables
                            new_items.append(item)
                elif isinstance(item, vast.Decl):
                    # Filter wire declarations
                    new_vars = []
                    for var in item.list:
                        if isinstance(var, vast.Wire):
                            if var.name in remaining_vars:
                                new_vars.append(var)
                    if new_vars:  # Only keep declaration if it has remaining variables
                        item.list = tuple(new_vars)
                        new_items.append(item)
                else:
                    new_items.append(item)
                    
            node.items = tuple(new_items)
            
        return node
        
    def _is_direct_assignment(self, item: vast.Assign) -> bool:
        """Check if an assignment is a direct assignment (just copying the variable)"""
        return isinstance(item.right.var, vast.Identifier)

    def _collect_info(self, node: vast.ModuleDef):
        """Collect information about all variables"""
        # Process ports
        if node.portlist:
            for port in node.portlist.ports:
                port_name = self._get_port_name(port)
                if port_name:
                    self.variables[port_name] = VarInfo(
                        name=port_name,
                        expression=None,
                        is_input=isinstance(port, (vast.Input, vast.Ioport)),
                        is_output=isinstance(port, (vast.Output, vast.Ioport))
                    )
        
        # Process assignments
        for item in node.items:
            if isinstance(item, vast.Assign):
                lvalue = item.left.var
                if isinstance(lvalue, vast.Identifier):
                    var_name = lvalue.name
                    if var_name not in self.variables:
                        self.variables[var_name] = VarInfo(
                            name=var_name,
                            expression=item.right.var
                        )
                    else:
                        self.variables[var_name].expression = item.right.var
                    self.variables[var_name].assignments.append(item)

    def _count_all_uses(self, node: vast.ModuleDef):
        """Count all variable uses and track direct assignment uses"""
        # Reset use counts and direct assignment lists
        for var_info in self.variables.values():
            var_info.uses = 0
            var_info.direct_assignment_uses.clear()
            
        # Count uses in all assignments
        for item in node.items:
            if isinstance(item, vast.Assign):
                self._count_uses_in_expr(item.right.var)
                # Track direct assignment uses
                if isinstance(item.right.var, vast.Identifier):
                    used_var_name = item.right.var.name
                    if used_var_name in self.variables:
                        self.variables[used_var_name].direct_assignment_uses.append(item)
                    
    def _count_uses_in_expr(self, expr: vast.Node):
        """Count variable uses in an expression"""
        if isinstance(expr, vast.Identifier):
            if expr.name in self.variables:
                self.variables[expr.name].uses += 1
        elif isinstance(expr, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
            self._count_uses_in_expr(expr.left)
            self._count_uses_in_expr(expr.right)
                    
    def _can_eliminate(self, var_info: VarInfo) -> bool:
        """Check if a variable can be eliminated"""
        if var_info.is_input or var_info.is_output:
            return False
        if not var_info.expression:
            return False
        if var_info.uses == 0:  # Unused variable
            return True
        
        # New condition: if variable is only used once and only in a direct assignment
        if var_info.uses == 1 and len(var_info.direct_assignment_uses) == 1:
            direct_use = var_info.direct_assignment_uses[0]
            # Make sure the direct assignment target isn't used elsewhere
            target_var_name = direct_use.left.var.name
            if target_var_name in self.variables:
                target_var = self.variables[target_var_name]
                # Only eliminate if the target variable itself isn't used in other direct assignments
                if len(target_var.direct_assignment_uses) == 0:
                    return True
                    
        return False
        
    def _eliminate_variable(self, node: vast.ModuleDef, var_info: VarInfo):
        """Eliminate a variable by substituting its expression"""
        expression = var_info.expression
        var_name = var_info.name
        
        # Handle direct assignment case
        if var_info.uses == 1 and len(var_info.direct_assignment_uses) == 1:
            direct_use = var_info.direct_assignment_uses[0]
            direct_use.right.var = deepcopy(expression)
        else:
            # Update all assignments (original behavior)
            for item in node.items:
                if isinstance(item, vast.Assign):
                    if isinstance(item.left.var, vast.Identifier):
                        if item.left.var.name != var_name:  # Don't modify the assignment we're eliminating
                            item.right.var = self._substitute_in_expr(
                                item.right.var, var_name, expression)
        
        # Remove this variable
        del self.variables[var_name]
        
        # Recount uses after substitution
        self._count_all_uses(node)
        
    def _substitute_in_expr(self, expr: vast.Node, var_name: str, 
                          replacement: vast.Node) -> vast.Node:
        """Substitute a variable with its expression"""
        if expr is None:
            return None
            
        if isinstance(expr, vast.Identifier) and expr.name == var_name:
            return deepcopy(replacement)
            
        if isinstance(expr, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
            expr.left = self._substitute_in_expr(expr.left, var_name, replacement)
            expr.right = self._substitute_in_expr(expr.right, var_name, replacement)
            
        return expr
        
    def _get_port_name(self, port) -> str:
        if isinstance(port, vast.Ioport):
            port = port.first
        return port.name

def optimize_verilog(code: str) -> str:
    from pyverilog.vparser.parser import parse
    from pyverilog.ast_code_generator.codegen import ASTCodeGenerator
    
    ast = parse([code])
    ast = ast[0] if isinstance(ast, tuple) else ast
    
    templates = [DeadVariableEliminator()]
    
    for desc in ast.description.definitions:
        if isinstance(desc, vast.ModuleDef):
            for template in templates:
                desc = template.apply(desc)
                
    generator = ASTCodeGenerator()
    return generator.visit(ast)

if __name__ == "__main__":
    test_codes = [
        # Test case 1: Dead variable in assignment
        """
module test1(
    input [7:0] a, b,
    output [7:0] out
);
    wire [7:0] temp;
    assign temp = a + b;  // Dead variable
    assign out = a - b;
endmodule
""",
        # Test case 2: Mixed live and dead variables
        """
module test2(
    input [7:0] a, b,
    output [7:0] out1, out2
);
    wire [7:0] temp1, temp2, temp3;
    assign temp1 = a + b;  // Dead variable
    assign temp2 = a - b;
    assign temp3 = temp2;  // Direct assignment that can be eliminated
    assign out1 = temp2;
    assign out2 = temp3;  // This will be optimized to: assign out2 = temp2
endmodule
""",
        # Test case 3: Chain of direct assignments
        """
module test3(
    input [7:0] a, b,
    output [7:0] out
);
    wire [7:0] temp1, temp2;
    assign temp1 = a + b;
    assign temp2 = temp1;  // Direct assignment
    assign out = temp2;    // Will be optimized to: assign out = temp1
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