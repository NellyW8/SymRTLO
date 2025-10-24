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
    is_combinational: bool = False
    parent_assign: vast.Node = None

class CriticalPathLogicalTemplate(BaseTemplate):
    def __init__(self):
        super().__init__("critical_path_optimization")
        self.next_temp_id = 0

    def can_apply(self, node: vast.Node) -> bool:
        return isinstance(node, vast.ModuleDef)
    
    def _collect_additive_expressions(self, node: vast.ModuleDef) -> List[CriticalPathInfo]:
        """Collect all additive expressions in the module."""
        critical_path_exprs = []
        
        def process_multiplication(expr):
            """Process multiplication terms and return the final expression."""
            if isinstance(expr, vast.Times):
                return [expr]
            return [expr]

        def process_expression(expr, parent_node=None, field_name=None, always_block=None, assign_node=None):
            if isinstance(expr, vast.Cond):
                # Handle conditional expression
                true_terms = process_expression(expr.true_value, expr, 'true_value', always_block, assign_node)
                false_terms = process_expression(expr.false_value, expr, 'false_value', always_block, assign_node)
                if true_terms or false_terms:
                    critical_path_exprs.append(
                        CriticalPathInfo(
                            expr=expr,
                            terms=true_terms + false_terms,
                            occurrences=[(parent_node, field_name)],
                            always_block=always_block,
                            is_combinational=True,
                            parent_assign=assign_node
                        )
                    )
            elif isinstance(expr, vast.Plus):
                terms = []
                for term in self._flatten_addition(expr):
                    terms.extend(process_multiplication(term))
                if len(terms) > 2:
                    critical_path_exprs.append(
                        CriticalPathInfo(
                            expr=expr,
                            terms=terms,
                            occurrences=[(parent_node, field_name)],
                            always_block=always_block,
                            is_combinational=True,
                            parent_assign=assign_node
                        )
                    )
                return terms
            return []

        def process_statement(stmt, always_block=None):
            if isinstance(stmt, vast.NonblockingSubstitution):
                process_expression(stmt.right.var if isinstance(stmt.right, vast.Rvalue) else stmt.right,
                                stmt, 'right', always_block, stmt)
            elif isinstance(stmt, vast.Assign):
                process_expression(stmt.right.var if isinstance(stmt.right, vast.Rvalue) else stmt.right,
                                stmt, 'right', None, stmt)
            elif isinstance(stmt, vast.Block):
                for item in stmt.statements:
                    process_statement(item, always_block)

        for item in node.items:
            if isinstance(item, vast.Always):
                process_statement(item.statement, always_block=item)
            elif isinstance(item, vast.Assign):
                process_statement(item)

        return critical_path_exprs

    def _apply_impl(self, node: vast.ModuleDef) -> vast.Node:
        self.next_temp_id = 0
        critical_path_exprs = self._collect_additive_expressions(node)
        new_items = list(node.items)
        wire_declarations = []
        
        used_wire_names = set()
        wire_count = 0
        
        for info in critical_path_exprs:
            if len(info.terms) > 2:
                terms = info.terms
                temp_assignments = []
                
                # Group terms in pairs and create intermediate wires
                groups = []
                for i in range(0, len(terms), 2):
                    group = terms[i:i + 2]
                    if len(group) > 1:
                        # Generate unique wire name
                        wire_name = f"wire_{chr(97 + wire_count)}_sum"
                        while wire_name in used_wire_names:
                            wire_count += 1
                            wire_name = f"wire_{chr(97 + wire_count)}_sum"
                        used_wire_names.add(wire_name)
                        wire_count += 1
                        
                        wire_declarations.append(vast.Wire(wire_name, None))
                        
                        # Create addition for this group
                        group_expr = group[0]
                        for term in group[1:]:
                            group_expr = vast.Plus(group_expr, term)
                            
                        temp_assign = vast.Assign(
                            vast.Lvalue(vast.Identifier(wire_name)),
                            vast.Rvalue(group_expr)
                        )
                        temp_assignments.append(temp_assign)
                        groups.append(vast.Identifier(wire_name))
                    else:
                        groups.extend(group)
                
                # Create final addition of group results
                if len(groups) > 1:
                    final_expr = groups[0]
                    for group in groups[1:]:
                        final_expr = vast.Plus(final_expr, group)
                        
                    # Find the parent assignment node
                    parent_node = info.parent_assign
                    if parent_node is not None and parent_node in new_items:
                        insert_idx = new_items.index(parent_node)
                        
                        # Insert temporary assignments before the parent node
                        if temp_assignments:
                            new_items[insert_idx:insert_idx] = temp_assignments

                    # Update the conditional expression separately
                    if isinstance(info.expr, vast.Cond):
                        parent_node = info.parent_assign
                        if parent_node and isinstance(parent_node.right, vast.Rvalue):
                            new_cond = vast.Cond(
                                info.expr.cond,
                                final_expr if info.occurrences[0][1] == 'true_value' else info.expr.true_value,
                                final_expr if info.occurrences[0][1] == 'false_value' else info.expr.false_value
                            )
                            parent_node.right = vast.Rvalue(new_cond)
        
        # Add wire declarations at the beginning of the module
        if wire_declarations:
            port_index = next((i for i, item in enumerate(new_items) 
                             if not isinstance(item, (vast.Parameter, vast.Localparam))), 0)
            new_items = new_items[:port_index] + wire_declarations + new_items[port_index:]

        node.items = tuple(new_items)
        return node

    def _flatten_addition(self, expr: vast.Node) -> List[vast.Node]:
        if not isinstance(expr, vast.Plus):
            return [expr]
        left_terms = self._flatten_addition(expr.left) if expr.left else []
        right_terms = self._flatten_addition(expr.right) if expr.right else []
        return left_terms + right_terms

def optimize_verilog(code: str) -> str:
    from pyverilog.vparser.parser import parse
    from pyverilog.ast_code_generator.codegen import ASTCodeGenerator
    
    ast = parse([code])
    ast = ast[0] if isinstance(ast, tuple) else ast
    
    templates = [CriticalPathLogicalTemplate()]
    
    for desc in ast.description.definitions:
        if isinstance(desc, vast.ModuleDef):
            for template in templates:
                desc = template.apply(desc)
    
    generator = ASTCodeGenerator()
    return generator.visit(ast)