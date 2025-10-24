import pyverilog.vparser.ast as vast
from typing import List, Tuple
from dataclasses import dataclass
from copy import deepcopy
from ..baseTemplate import BaseTemplate

@dataclass
class CriticalPathInfo:
    expr: vast.Node
    terms: List[vast.Node]
    temp_vars: List[str] = None
    occurrences: List[Tuple[vast.Node, str]] = None
    always_block: vast.Always = None

class CriticalPathTemplate(BaseTemplate):
    def __init__(self):
        super().__init__("critical_path_optimization")
        self.next_temp_id = 0

    def can_apply(self, node: vast.Node) -> bool:
        return isinstance(node, vast.ModuleDef)
    
    def _collect_additive_expressions(self, node: vast.ModuleDef) -> List[CriticalPathInfo]:
        """Collect all additive expressions in the module."""
        critical_path_exprs = []
        
        def process_statement(stmt, always_block=None):
            print(f"DEBUG: Processing statement type: {type(stmt)}")
            if isinstance(stmt, vast.NonblockingSubstitution):
                right_expr = stmt.right
                print(f"DEBUG: Found NonblockingSubstitution, right type: {type(right_expr)}")
                
                if isinstance(right_expr, vast.Rvalue) and hasattr(right_expr, 'var'):
                    right_expr = right_expr.var
                    print(f"DEBUG: Inside Rvalue, var type: {type(right_expr)}")
                
                if isinstance(right_expr, vast.Plus):
                    print(f"DEBUG: Found Plus expression in NonblockingSubstitution")
                    terms = self._flatten_addition(right_expr)
                    print(f"DEBUG: Flattened terms count: {len(terms)}")
                    critical_path_exprs.append(
                        CriticalPathInfo(
                            expr=right_expr,
                            terms=terms,
                            occurrences=[(stmt, 'right')],
                            always_block=always_block
                        )
                    )
            elif isinstance(stmt, vast.Block):
                print(f"DEBUG: Processing Block with {len(stmt.statements)} statements")
                for item in stmt.statements:
                    process_statement(item, always_block)

        for item in node.items:
            print(f"DEBUG: Processing module item type: {type(item)}")
            if isinstance(item, vast.Always):
                print(f"DEBUG: Found Always block, statement type: {type(item.statement)}")
                process_statement(item.statement, always_block=item)

        print(f"DEBUG: Found {len(critical_path_exprs)} critical path expressions")
        return critical_path_exprs

    def _apply_impl(self, node: vast.ModuleDef) -> vast.Node:
        print("\nDEBUG: Starting _apply_impl")
        self.next_temp_id = 0
        
        critical_path_exprs = self._collect_additive_expressions(node)
        new_items = list(node.items)
        reg_declarations = []
        
        for info in critical_path_exprs:
            if len(info.terms) > 2:
                terms = info.terms
                temp_assignments = []
                
                # Group terms in threes and create intermediate registers
                groups = []
                for i in range(0, len(terms), 3):
                    group = terms[i:i + 3]
                    if len(group) > 1:  # Only create temp reg if more than one term
                        temp_var = f"reg_{chr(97 + len(groups))}_sum"  # reg_a_sum, reg_b_sum, etc.
                        reg_declarations.append(vast.Reg(temp_var, None))
                        
                        # Create addition for this group
                        group_expr = group[0]
                        for term in group[1:]:
                            group_expr = vast.Plus(group_expr, term)
                            
                        temp_assign = vast.NonblockingSubstitution(
                            vast.Lvalue(vast.Identifier(temp_var)),
                            vast.Rvalue(group_expr)
                        )
                        temp_assignments.append(temp_assign)
                        groups.append(vast.Identifier(temp_var))
                    else:
                        groups.extend(group)  # Add single terms directly
                
                # Create final addition of group results
                if len(groups) > 1:
                    final_expr = groups[0]
                    for group in groups[1:]:
                        final_expr = vast.Plus(final_expr, group)
                        
                    # Replace original expression
                    parent_node, field_name = info.occurrences[0]
                    parent_node.right = vast.Rvalue(final_expr)
                    
                    # Update always block
                    for i, item in enumerate(new_items):
                        if isinstance(item, vast.Always):
                            if isinstance(item.statement, vast.Block):
                                item.statement.statements = tuple(temp_assignments + [item.statement.statements[-1]])
                            break
                
        # Add register declarations at the beginning of the module
        if reg_declarations:
            port_index = next((i for i, item in enumerate(new_items) 
                             if not isinstance(item, (vast.Parameter, vast.Localparam))), 0)
            new_items = new_items[:port_index] + reg_declarations + new_items[port_index:]

        node.items = tuple(new_items)
        return node

    def _flatten_addition(self, expr: vast.Node) -> List[vast.Node]:
        print(f"DEBUG: Flattening addition, expr type: {type(expr)}")
        if not isinstance(expr, vast.Plus):
            return [expr]
        left_terms = self._flatten_addition(expr.left) if expr.left else []
        right_terms = self._flatten_addition(expr.right) if expr.right else []
        terms = left_terms + right_terms
        print(f"DEBUG: Found {len(terms)} terms")
        return terms

def optimize_verilog(code: str) -> str:
    print("\nDEBUG: Starting optimization")
    from pyverilog.vparser.parser import parse
    from pyverilog.ast_code_generator.codegen import ASTCodeGenerator
    
    print("DEBUG: Parsing code")
    ast = parse([code])
    ast = ast[0] if isinstance(ast, tuple) else ast
    
    templates = [CriticalPathTemplate()]
    
    print("DEBUG: Applying templates")
    for desc in ast.description.definitions:
        if isinstance(desc, vast.ModuleDef):
            for template in templates:
                desc = template.apply(desc)
    
    print("DEBUG: Generating code")
    generator = ASTCodeGenerator()
    return generator.visit(ast)