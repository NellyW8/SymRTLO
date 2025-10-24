import pyverilog.vparser.ast as vast
from dataclasses import dataclass
from typing import Dict, List, Set, Optional, Any
import sys
from pyverilog.vparser.parser import parse
import logging


class Namespace:
    """Manages variable naming and scope"""
    def __init__(self, ast: vast.Source):
        self.used_names = set()
        self.collect_names(ast)
        
    def collect_names(self, node):
        """Collect all used names from the AST"""
        if isinstance(node, vast.Identifier):
            self.used_names.add(node.name)
        # PyVerilog AST specific traversal
        if hasattr(node, 'children'):
            for child in node.children():
                if isinstance(child, tuple):
                    for item in child:
                        if isinstance(item, vast.Node):
                            self.collect_names(item)
                else:
                    self.collect_names(child)

    def new_name(self, prefix: str) -> str:
        """Generate a new unique name with given prefix"""
        counter = 0
        while True:
            name = f"{prefix}{counter}"
            if name not in self.used_names:
                self.used_names.add(name)
                return name
            counter += 1

class AnalysisResults:
    """Stores analysis results for the Verilog code"""
    def __init__(self):
        self.vars: Dict[str, VarInfo] = {}
        self.widths: Dict[str, int] = {}
        self.assignments: Dict[str, List[vast.Node]] = {}
        self.always_blocks: List[vast.Always] = []
        self.conditions: Set[vast.Node] = set()

@dataclass
class VarInfo:
    """Information about a variable in the Verilog code"""
    name: str
    width: Optional[int]  # None means width couldn't be determined
    is_reg: bool = False
    is_wire: bool = False
    is_input: bool = False
    is_output: bool = False
    is_signed: bool = False
    depends_on: Set[str] = None  # Variables this one depends on
    
    def __post_init__(self):
        if self.depends_on is None:
            self.depends_on = set()


class BaseTemplate:
    def __init__(self, name: str):
        self.name = name
        self.namespace = None
        self.analysis_results = None

    def apply(self, node: vast.Node) -> vast.Node:
        """Apply the template to a node"""
        if not self.can_apply(node):
            return node
        return self._apply_impl(node)

    def can_apply(self, node: vast.Node) -> bool:
        raise NotImplementedError
        
    def _apply_impl(self, node: vast.Node) -> vast.Node:
        raise NotImplementedError

from abc import ABC, abstractmethod

class NodeVisitor(ABC):
    """Abstract base visitor class for AST traversal"""
    @abstractmethod
    def visit_item(self, node):
        pass
    
    @abstractmethod
    def visit_always(self, node):
        pass
    
    @abstractmethod
    def visit_assign(self, node):
        pass
    
    @abstractmethod 
    def visit_decl(self, node):
        pass

class VerilogAnalyzer(NodeVisitor):
    """Concrete analyzer implementing the visitor interface"""
    def __init__(self):
        self.logger = logging.getLogger(self.__class__.__name__)
        self.results = AnalysisResults()
        
    def analyze(self, ast: vast.Source) -> AnalysisResults:
        if isinstance(ast, tuple):
            for item in ast:
                if isinstance(item, vast.Description):
                    self.visit_description(item)
        else:
            self.visit_description(ast.description)
        return self.results

    def visit_description(self, desc: vast.Description):
        for definition in desc.definitions:
            if isinstance(definition, vast.ModuleDef):
                self.visit_module(definition)

    def visit_module(self, node: vast.ModuleDef):
        # Process port declarations
        if hasattr(node, 'portlist') and node.portlist:
            for port in node.portlist.ports:
                self.process_port(port)
            
        # Process module items
        for item in node.items:
            self.visit_item(item)

    def visit_item(self, item: vast.Node):
        if isinstance(item, vast.Always):
            self.results.always_blocks.append(item)
            self.visit_always(item)
        elif isinstance(item, vast.Assign):
            self.visit_assign(item)
        elif isinstance(item, vast.Decl):
            self.visit_decl(item)

    def visit_always(self, node: vast.Always):
        self.visit_statement(node.statement)
        
    def visit_assign(self, node: vast.Assign):
        lvalue = node.left.var
        if isinstance(lvalue, vast.Identifier):
            if lvalue.name not in self.results.assignments:
                self.results.assignments[lvalue.name] = []
            self.results.assignments[lvalue.name].append(node)
            
    def visit_decl(self, node: vast.Decl):
        for item in node.list:
            if isinstance(item, (vast.Wire, vast.Reg)):
                width = self._get_width(item.width) if hasattr(item, 'width') else None
                var_info = VarInfo(
                    name=item.name,
                    width=width,
                    is_reg=isinstance(item, vast.Reg),
                    is_wire=isinstance(item, vast.Wire),
                    is_signed=item.signed if hasattr(item, 'signed') else False
                )
                self.results.vars[item.name] = var_info
                self.results.widths[item.name] = width

    def visit_statement(self, node):
        if isinstance(node, vast.Block):
            for item in node.statements:
                self.visit_statement(item)
        elif isinstance(node, vast.IfStatement):
            self.results.conditions.add(node.cond)
            self.visit_statement(node.true_statement)
            if node.false_statement:
                self.visit_statement(node.false_statement)
        elif isinstance(node, vast.CaseStatement):
            for case in node.caselist:
                self.visit_statement(case.statement)
        elif isinstance(node, (vast.BlockingSubstitution, vast.NonblockingSubstitution)):
            lvalue = node.left.var
            if isinstance(lvalue, vast.Identifier):
                if lvalue.name not in self.results.assignments:
                    self.results.assignments[lvalue.name] = []
                self.results.assignments[lvalue.name].append(node)

    def _get_width(self, width):
        if width is None:
            return None
        if isinstance(width, vast.IntConst):
            return int(width.value)
        elif isinstance(width, vast.Width):
            msb = int(width.msb.value)
            lsb = int(width.lsb.value)
            return msb - lsb + 1
        return None

    def process_port(self, port):
        if isinstance(port, vast.Ioport):
            port = port.first
            
        name = port.name
        width = self._get_width(port.width) if hasattr(port, 'width') else None
        is_signed = port.signed if hasattr(port, 'signed') else False
        
        if isinstance(port, vast.Input):
            self.results.vars[name] = VarInfo(name, width, is_input=True, is_signed=is_signed)
        elif isinstance(port, vast.Output):
            self.results.vars[name] = VarInfo(name, width, is_output=True, is_signed=is_signed)


def parse_verilog(code: str) -> vast.Source:
    """Parse Verilog code into an AST"""
    try:
        ast = parse([code])
        # ast is a tuple containing (Description, )
        if isinstance(ast, tuple) and len(ast) > 0:
            return ast[0]  # Return the Description node
        return ast
    except Exception as e:
        logging.error(f"Failed to parse Verilog code: {e}")
        raise

def ast_to_str(node) -> str:
    """Convert AST back to Verilog code string"""
    from pyverilog.ast_code_generator.codegen import ASTCodeGenerator
    generator = ASTCodeGenerator()
    return generator.visit(node)

class ASTVisitor:
    """Base class for AST traversal"""
    def visit(self, node):
        print(f"Visiting node type: {type(node)}")
        if isinstance(node, vast.Source):
            return self.visit_source(node)
        elif isinstance(node, vast.Description):
            return self.visit_description(node)
        elif isinstance(node, vast.ModuleDef):
            return self.visit_module(node)
        return node

    def visit_source(self, node: vast.Source):
        print("Visiting Source node")
        new_description = self.visit(node.description)
        if new_description != node.description:
            node.description = new_description
        return node

    def visit_description(self, node: vast.Description):
        print("Visiting Description node")
        new_definitions = []
        for definition in node.definitions:
            new_definitions.append(self.visit(definition))
        node.definitions = tuple(new_definitions)
        return node

    def visit_module(self, node: vast.ModuleDef):
        print("Visiting ModuleDef node")
        new_items = []
        for item in node.items:
            new_items.append(self.visit(item))
        node.items = tuple(new_items)
        return node


class AlwaysBlockOptimizer(BaseTemplate):
    def __init__(self):
        super().__init__("always_block_optimizer")
    
    def can_apply(self, node: vast.Node) -> bool:
        return isinstance(node, vast.Always)
    
    def _apply_impl(self, node: vast.Always) -> vast.Node:
        """Optimize an always block"""
        if self._is_combinational(node):
            return self._optimize_combinational(node)
        return node

    def _is_combinational(self, node: vast.Always):
        """Check if this is a combinational always block"""
        if not isinstance(node.sens_list, vast.SensList):
            return False
        return any(isinstance(s, vast.Sens) and s.type == 'all' 
                  for s in node.sens_list.list)

    def _optimize_combinational(self, node: vast.Always):
        # Implement combinational block optimization
        return node

# Utility functions for handling common AST operations
def get_width(node: vast.Node) -> Optional[int]:
    """Get the width of a node if possible"""
    if isinstance(node, vast.IntConst):
        return node.width
    elif isinstance(node, vast.Identifier):
        return None  # Would need symbol table lookup
    return None

def get_dependencies(node: vast.Node) -> Set[str]:
    """Get all variables that a node depends on"""
    deps = set()
    if isinstance(node, vast.Identifier):
        deps.add(node.name)
    for child in node.children():
        deps.update(get_dependencies(child))
    return deps
class OptimizationVisitor(ASTVisitor):
    def __init__(self, templates: List[BaseTemplate]):
        super().__init__()
        self.templates = templates
        self.modified = False
        print("Initialized OptimizationVisitor")

    def visit(self, node):
        if node is None:
            return None
            
        print(f"Visiting node: {type(node)}")

        # Apply templates first
        for template in self.templates:
            orig_node = node
            node = template.apply(node)  # Now matches BaseTemplate's apply signature
            if node != orig_node:
                print("Node was modified by template")
                self.modified = True

        # Then continue traversal
        if isinstance(node, vast.Source):
            node.description = self.visit(node.description)
        elif isinstance(node, vast.Description):
            node.definitions = tuple(self.visit(d) for d in node.definitions)
        elif isinstance(node, vast.ModuleDef):
            node.items = tuple(self.visit(item) for item in node.items)
        
        return node

def optimize_verilog(code: str, templates: List[BaseTemplate]) -> str:
    """Main optimization function"""
    print("\n=== Starting Verilog Optimization ===")
    
    # Parse the code
    ast = parse_verilog(code)
    print(f"Initial AST type: {type(ast)}")
    
    # Create namespace
    namespace = Namespace(ast)
    
    # Create analysis results
    analyzer = VerilogAnalyzer()
    analysis_results = analyzer.analyze(ast)
    
    # Initialize templates
    for template in templates:
        template.namespace = namespace
        template.analysis_results = analysis_results
    
    # Apply optimizations until no more changes
    visitor = OptimizationVisitor(templates)
    modified = True
    iteration = 0
    
    while modified and iteration < 10:  # Limit iterations to prevent infinite loops
        print(f"\nOptimization iteration {iteration}")  # Debug print
        visitor.modified = False
        ast = visitor.visit(ast)
        modified = visitor.modified
        iteration += 1
    
    return ast_to_str(ast)

class SubExpressionTemplate(BaseTemplate):
    def __init__(self):
        super().__init__("subexpression_optimizer")
        self.expr_map = {}  # Maps expression strings to temp variables
        self.expr_counts = {}  # Tracks how many times each expression appears
    
    def can_apply(self, node: vast.Node) -> bool:
        if isinstance(node, vast.ModuleDef):
            # For module, do pre-analysis
            self.pre_analyze(node)
            return True
            
        if isinstance(node, vast.Assign):
            # Check if assignment contains common subexpressions
            expr_str = self._expr_to_str(node.right.var)
            return self.expr_counts.get(expr_str, 0) > 1
        return False
        
    def pre_analyze(self, node: vast.ModuleDef):
        """First pass to collect and count expressions"""
        for item in node.items:
            if isinstance(item, vast.Assign):
                self._count_expression(item.right.var)

    def _count_expression(self, expr: vast.Node):
        """Count occurrences of expressions"""
        if not expr:
            return
            
        if isinstance(expr, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
            # Get string representation
            expr_str = self._expr_to_str(expr)
            self.expr_counts[expr_str] = self.expr_counts.get(expr_str, 0) + 1
            
            # Recursively count subexpressions
            self._count_expression(expr.left)
            self._count_expression(expr.right)

    def _apply_impl(self, node: vast.Node) -> vast.Node:
        if isinstance(node, vast.ModuleDef):
            # First collect expressions
            self.pre_analyze(node)
            
            # Filter to only keep expressions that appear multiple times
            common_exprs = {expr: count for expr, count in self.expr_counts.items() 
                          if count > 1}
            
            new_items = []
            if common_exprs:
                # Create declarations for common subexpressions
                for expr_str in common_exprs:
                    var_name = self.namespace.new_name('temp')
                    self.expr_map[expr_str] = var_name
                    
                    # Add wire declaration
                    new_items.append(vast.Wire(var_name, None))
                    
                    # Add assignment
                    expr_node = self._parse_expr_str(expr_str)
                    new_items.append(vast.Assign(
                        vast.Lvalue(vast.Identifier(var_name)),
                        vast.Rvalue(expr_node)
                    ))
            
            # Process original assignments
            for item in node.items:
                if isinstance(item, vast.Assign):
                    new_expr = self._process_expression(item.right.var)
                    new_items.append(vast.Assign(item.left, vast.Rvalue(new_expr)))
                else:
                    new_items.append(item)
                    
            node.items = tuple(new_items)
            return node
            
        return node

    def _process_expression(self, expr: vast.Node) -> vast.Node:
        """Replace expressions with temp variables where possible"""
        if not expr:
            return expr
            
        expr_str = self._expr_to_str(expr)
        if expr_str in self.expr_map:
            return vast.Identifier(self.expr_map[expr_str])
            
        if isinstance(expr, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
            return type(expr)(
                self._process_expression(expr.left),
                self._process_expression(expr.right)
            )
            
        return expr

    def _parse_expr_str(self, expr_str: str) -> vast.Node:
        """Convert expression string back to AST node"""
        print(f"Parsing expression string: {expr_str}")  # Debug print
        
        # Remove outer parentheses
        expr_str = expr_str.strip()
        if expr_str.startswith('(') and expr_str.endswith(')'):
            expr_str = expr_str[1:-1].strip()

        # Helper function to split expression while respecting parentheses
        def split_expr(s: str):
            stack = []
            parts = []
            current = []
            
            for char in s:
                if char == '(':
                    stack.append(char)
                    current.append(char)
                elif char == ')':
                    stack.pop()
                    current.append(char)
                elif char == ' ' and not stack:  # Only split on space when not inside parentheses
                    if current:
                        parts.append(''.join(current).strip())
                        current = []
                else:
                    current.append(char)
                    
            if current:
                parts.append(''.join(current).strip())
                
            return [p for p in parts if p]

        parts = split_expr(expr_str)
        print(f"Split parts: {parts}")  # Debug print

        # Handle simple identifier
        if len(parts) == 1:
            return vast.Identifier(parts[0])
            
        # Handle binary operation
        if len(parts) == 3:
            left_str = parts[0]
            op = parts[1]
            right_str = parts[2]
            
            # Recursively parse left and right operands
            left = self._parse_expr_str(left_str)
            right = self._parse_expr_str(right_str)
            
            if op == 'Plus':
                return vast.Plus(left, right)
            elif op == 'Times':
                return vast.Times(left, right)
            elif op == 'Minus':
                return vast.Minus(left, right)
            elif op == 'Divide':
                return vast.Divide(left, right)
                
        raise ValueError(f"Invalid expression string: {expr_str}")

    def _expr_to_str(self, expr: vast.Node) -> str:
        """Convert expression to canonical string form"""
        if isinstance(expr, vast.Identifier):
            return expr.name
        elif isinstance(expr, vast.IntConst):
            return expr.value
        elif isinstance(expr, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
            left = self._expr_to_str(expr.left)
            right = self._expr_to_str(expr.right)
            op = expr.__class__.__name__
            
            # Add parentheses around each operand if it's also a binary operation
            if isinstance(expr.left, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
                left = f"({left})"
            if isinstance(expr.right, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
                right = f"({right})"
                
            return f"{left} {op} {right}"
        
        return str(expr)

def main():
    templates = [SubExpressionTemplate()]
    
    # Test case with obvious common subexpressions
    input_code = """
    module test(
        input [7:0] a, b, c,
        output [7:0] out1, out2
    );
        assign temp1 = a + b;
        assign out1 = (a + b) * c;  // Common subexpression (a + b)
        assign out2 = (a + b) + c;  // Same subexpression
    endmodule
    """
    
    print("\n=== Starting Test ===")
    print("Original code:")
    print(input_code)
    
    optimized_code = optimize_verilog(input_code, templates)
    
    print("\n=== Result ===")
    print("Optimized code:")
    print(optimized_code)

if __name__ == "__main__":
    main()