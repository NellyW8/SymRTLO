import pyverilog.vparser.ast as vast
from typing import Dict, Set, List
from dataclasses import dataclass
from templates_optimize.baseTemplate import BaseTemplate
from copy import deepcopy

@dataclass
class VarInfo:
    name: str
    expression: vast.Node
    is_input: bool = False
    is_output: bool = False
    is_reg: bool = False
    uses: int = 0
    assignments: List[vast.Node] = None
    has_complex_features: bool = False
    
    def __post_init__(self):
        if self.assignments is None:
            self.assignments = []

class TempVarEliminator(BaseTemplate):
    def __init__(self):
        super().__init__("temp_var_eliminator")
        self.variables: Dict[str, VarInfo] = {}
        
    def can_apply(self, node: vast.Node) -> bool:
        return isinstance(node, vast.ModuleDef)
        
    def _apply_impl(self, node: vast.ModuleDef) -> vast.Node:
        try:
            # Reset state
            self.variables.clear()
            
            # First pass: collect all variable information
            self._collect_info(node)
            
            # Second pass: count variable uses
            self._count_all_uses(node)
            
            # Keep optimizing until no changes
            changed = True
            while changed:
                changed = False
                # Find all variables that can be eliminated
                for var_name, var_info in list(self.variables.items()):
                    if self._can_safely_eliminate(var_info):
                        self._eliminate_variable(node, var_info)
                        changed = True
            
            # Final pass: remove unused assignments
            new_items = []
            for item in node.items:
                if isinstance(item, vast.Assign):
                    lvalue = item.left.var
                    if isinstance(lvalue, vast.Identifier):
                        var_name = lvalue.name
                        if var_name in self.variables:
                            new_items.append(item)
                        elif var_name not in self.variables:
                            new_items.append(item)
                    else:
                        new_items.append(item)
                else:
                    new_items.append(item)
                    
            node.items = tuple(new_items)
            return node
            
        except Exception as e:
            print(f"Warning: Error in optimization: {e}")
            print("Original code preserved.")
            return node

    def _collect_info(self, node: vast.ModuleDef):
        """Collect information about all variables"""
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
        
        for item in node.items:
            try:
                if isinstance(item, vast.Reg):
                    var_name = item.name
                    self.variables[var_name] = VarInfo(
                        name=var_name,
                        expression=None,
                        is_reg=True
                    )
                elif isinstance(item, vast.Assign):
                    self._process_assignment(item)
                elif isinstance(item, vast.Always):
                    self._process_always_block(item.statement)
            except Exception as e:
                print(f"Warning: Skipping problematic item: {e}")
                continue

    def _process_always_block(self, statement):
        """Process statements inside an always block"""
        if isinstance(statement, vast.Block):
            for item in statement.statements:
                try:
                    if isinstance(item, vast.BlockingSubstitution):
                        lvalue = item.left.var
                        if isinstance(lvalue, vast.Identifier):
                            var_name = lvalue.name
                            if var_name not in self.variables:
                                self.variables[var_name] = VarInfo(
                                    name=var_name,
                                    expression=item.right.var,
                                    is_reg=True
                                )
                            self.variables[var_name].assignments.append(item)
                except Exception as e:
                    print(f"Warning: Error in always block: {e}")
                    continue

    def _process_assignment(self, assign):
        """Process assignments"""
        try:
            lvalue = assign.left.var
            if isinstance(lvalue, vast.Identifier):
                var_name = lvalue.name
                if var_name not in self.variables:
                    self.variables[var_name] = VarInfo(
                        name=var_name,
                        expression=assign.right.var
                    )
                else:
                    self.variables[var_name].expression = assign.right.var
                self.variables[var_name].assignments.append(assign)
        except Exception as e:
            print(f"Warning: Error processing assignment: {e}")

    def _count_all_uses(self, node: vast.ModuleDef):
        """Count all variable uses"""
        # Reset use counts
        for var_info in self.variables.values():
            var_info.uses = 0
            
        # Count uses in all assignments and always blocks
        for item in node.items:
            try:
                if isinstance(item, vast.Assign):
                    self._count_uses_in_expr(item.right.var)
                elif isinstance(item, vast.Always):
                    self._count_uses_in_always(item.statement)
            except Exception as e:
                print(f"Warning: Error counting uses: {e}")
                continue

    def _count_uses_in_always(self, statement):
        """Count variable uses in an always block"""
        if isinstance(statement, vast.Block):
            for item in statement.statements:
                try:
                    if isinstance(item, vast.BlockingSubstitution):
                        self._count_uses_in_expr(item.right.var)
                except Exception as e:
                    print(f"Warning: Error counting uses in always block: {e}")
                    continue

    def _count_uses_in_expr(self, expr: vast.Node):
        """Count variable uses in an expression"""
        try:
            if isinstance(expr, vast.Identifier):
                if expr.name in self.variables:
                    self.variables[expr.name].uses += 1
            elif isinstance(expr, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
                self._count_uses_in_expr(expr.left)
                self._count_uses_in_expr(expr.right)
        except Exception as e:
            print(f"Warning: Error counting uses in expression: {e}")

    def _can_safely_eliminate(self, var_info: VarInfo) -> bool:
        """Check if a variable can be safely eliminated"""
        # Don't eliminate if:
        # 1. It's an input/output port
        # 2. It's a register (from always block)
        # 3. It has no expression assigned
        if (var_info.is_input or 
            var_info.is_output or 
            var_info.is_reg or 
            var_info.expression is None):
            return False

        # Can eliminate if:
        # 1. It's unused
        # 2. It's used once and has one assignment
        # 3. It's used multiple times but all assignments are identical
        return (var_info.uses == 0 or
                (var_info.uses == 1 and len(var_info.assignments) == 1) or
                self._all_assignments_identical(var_info))

    def _eliminate_variable(self, node: vast.ModuleDef, var_info: VarInfo):
        """Eliminate a variable by substituting its expression"""
        try:
            expression = var_info.expression
            var_name = var_info.name
            
            # Update all assignments and always blocks
            for item in node.items:
                if isinstance(item, vast.Assign):
                    if isinstance(item.left.var, vast.Identifier):
                        if item.left.var.name != var_name:
                            item.right.var = self._substitute_in_expr(
                                item.right.var, var_name, expression)
                elif isinstance(item, vast.Always):
                    self._substitute_in_always(item.statement, var_name, expression)
            
            # Remove this variable
            del self.variables[var_name]
            
            # Recount uses after substitution
            self._count_all_uses(node)
        except Exception as e:
            print(f"Warning: Error eliminating variable {var_name}: {e}")
    
    def _substitute_in_always(self, statement, var_name: str, replacement: vast.Node):
        """Substitute a variable in always block statements"""
        if isinstance(statement, vast.Block):
            for item in statement.statements:
                try:
                    if isinstance(item, vast.BlockingSubstitution):
                        if isinstance(item.left.var, vast.Identifier):
                            if item.left.var.name != var_name:
                                item.right.var = self._substitute_in_expr(
                                    item.right.var, var_name, replacement)
                except Exception as e:
                    print(f"Warning: Error in always block substitution: {e}")
                    continue

    def _substitute_in_expr(self, expr: vast.Node, var_name: str, 
                          replacement: vast.Node) -> vast.Node:
        """Substitute a variable with its expression"""
        try:
            if expr is None:
                return None
                
            if isinstance(expr, vast.Identifier) and expr.name == var_name:
                return deepcopy(replacement)
                
            if isinstance(expr, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
                expr.left = self._substitute_in_expr(expr.left, var_name, replacement)
                expr.right = self._substitute_in_expr(expr.right, var_name, replacement)
                
            return expr
        except Exception as e:
            print(f"Warning: Error in expression substitution: {e}")
            return expr

    def _all_assignments_identical(self, var_info: VarInfo) -> bool:
        """Check if all assignments to a variable assign the same expression"""
        if not var_info.assignments:
            return False
        if len(var_info.assignments) == 1:
            return True
            
        # Get the first assignment's expression
        first_expr = None
        if isinstance(var_info.assignments[0], vast.Assign):
            first_expr = var_info.assignments[0].right.var
        elif isinstance(var_info.assignments[0], vast.BlockingSubstitution):
            first_expr = var_info.assignments[0].right.var
            
        if first_expr is None:
            return False
            
        # Check all other assignments match
        for assign in var_info.assignments[1:]:
            curr_expr = None
            if isinstance(assign, vast.Assign):
                curr_expr = assign.right.var
            elif isinstance(assign, vast.BlockingSubstitution):
                curr_expr = assign.right.var
                
            if curr_expr is None:
                return False
                
            # Compare AST structures
            if not self._expressions_equal(first_expr, curr_expr):
                return False
                
        return True

    def _expressions_equal(self, expr1: vast.Node, expr2: vast.Node) -> bool:
        """Compare two expressions for structural equality"""
        if type(expr1) != type(expr2):
            return False
            
        if isinstance(expr1, vast.Identifier):
            return expr1.name == expr2.name
            
        if isinstance(expr1, vast.IntConst):
            return expr1.value == expr2.value
            
        if isinstance(expr1, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
            return (self._expressions_equal(expr1.left, expr2.left) and
                    self._expressions_equal(expr1.right, expr2.right))
                    
        return False

    def _get_port_name(self, port) -> str:
        if isinstance(port, vast.Ioport):
            port = port.first
        return port.name