import pyverilog.vparser.ast as vast
from copy import deepcopy
from ..baseTemplate import BaseTemplate

class LoopFusionTemplate(BaseTemplate):
    def __init__(self):
        super().__init__("loop_fusion")

    def can_apply(self, node: vast.Node) -> bool:
        """We apply this template on module definitions."""
        return isinstance(node, vast.ModuleDef)

    def _apply_impl(self, node: vast.ModuleDef) -> vast.Node:
        """Find and fuse consecutive loops in the module."""
        new_items = []
        i = 0
        items = list(node.items)
        
        while i < len(items):
            if isinstance(items[i], vast.Always):
                # Process always block contents
                items[i].statement = self._process_always_block(items[i].statement)
                new_items.append(items[i])
            else:
                new_items.append(items[i])
            i += 1
            
        node.items = tuple(new_items)
        return node

    def _process_always_block(self, statement: vast.Node) -> vast.Node:
        """Process statements within an always block."""
        if isinstance(statement, vast.Block):
            new_statements = []
            i = 0
            statements = statement.statements
            
            while i < len(statements):
                if (i + 1 < len(statements) and 
                    isinstance(statements[i], vast.ForStatement) and 
                    isinstance(statements[i + 1], vast.ForStatement)):
                    
                    # Try to fuse the loops
                    fused_loop = self._try_fuse_loops(statements[i], statements[i + 1])
                    if fused_loop:
                        new_statements.append(fused_loop)
                        i += 2  # Skip the next loop since we fused it
                        continue
                
                new_statements.append(statements[i])
                i += 1
            
            return vast.Block(new_statements)
        return statement

    def _try_fuse_loops(self, loop1: vast.ForStatement, loop2: vast.ForStatement) -> vast.ForStatement:
        """
        Try to fuse two consecutive for loops if they have matching bounds
        and independent operations.
        """
        if not self._loops_match(loop1, loop2):
            return None
        
        # Create a new block containing both loop bodies
        if isinstance(loop1.statement, vast.Block):
            body1_statements = loop1.statement.statements
        else:
            body1_statements = [loop1.statement]
            
        if isinstance(loop2.statement, vast.Block):
            body2_statements = loop2.statement.statements
        else:
            body2_statements = [loop2.statement]
        
        # Combine the statements from both loops
        fused_body = vast.Block(list(body1_statements) + list(body2_statements))
        
        # Create the fused loop using the bounds from the first loop
        return vast.ForStatement(
            loop1.pre,
            loop1.cond,
            loop1.post,
            fused_body
        )

    def _loops_match(self, loop1: vast.ForStatement, loop2: vast.ForStatement) -> bool:
        """
        Check if two loops have matching iteration bounds and can be safely fused.
        """
        # Check initialization
        if not self._ast_nodes_equal(loop1.pre, loop2.pre):
            return False
            
        # Check condition
        if not self._ast_nodes_equal(loop1.cond, loop2.cond):
            return False
            
        # Check increment
        if not self._ast_nodes_equal(loop1.post, loop2.post):
            return False
            
        # Check for dependencies between loops
        if self._has_loop_dependencies(loop1, loop2):
            return False
            
        return True

    def _ast_nodes_equal(self, node1: vast.Node, node2: vast.Node) -> bool:
        """
        Compare two AST nodes for structural equality.
        """
        if type(node1) != type(node2):
            return False
            
        if isinstance(node1, vast.Identifier):
            return node1.name == node2.name
            
        if isinstance(node1, vast.IntConst):
            return node1.value == node2.value
            
        if isinstance(node1, (vast.Plus, vast.Minus, vast.Times, vast.Divide)):
            return (self._ast_nodes_equal(node1.left, node2.left) and 
                   self._ast_nodes_equal(node1.right, node2.right))
            
        # Add more cases as needed for other node types
        return True

    def _has_loop_dependencies(self, loop1: vast.ForStatement, loop2: vast.ForStatement) -> bool:
        """
        Check if there are data dependencies between the two loops that would
        prevent fusion. Returns True if dependencies exist.
        """
        # Get written variables from first loop
        writes_loop1 = set()
        self._collect_written_vars(loop1.statement, writes_loop1)
        
        # Get read variables from second loop
        reads_loop2 = set()
        self._collect_read_vars(loop2.statement, reads_loop2)
        
        # If there's any overlap between writes of loop1 and reads of loop2,
        # we have a dependency
        return bool(writes_loop1.intersection(reads_loop2))

    def _collect_written_vars(self, node: vast.Node, vars_set: set):
        """Collect all variables written to in an AST node."""
        if isinstance(node, vast.BlockingSubstitution):
            if isinstance(node.left, vast.Identifier):
                vars_set.add(node.left.name)
            elif isinstance(node.left, vast.Pointer):
                if isinstance(node.left.var, vast.Identifier):
                    vars_set.add(node.left.var.name)
        
        # Recurse on child nodes
        for child in self._get_node_children(node):
            self._collect_written_vars(child, vars_set)

    def _collect_read_vars(self, node: vast.Node, vars_set: set):
        """Collect all variables read from in an AST node."""
        if isinstance(node, vast.Identifier):
            vars_set.add(node.name)
        
        # Recurse on child nodes
        for child in self._get_node_children(node):
            self._collect_read_vars(child, vars_set)

    def _get_node_children(self, node: vast.Node) -> list:
        """Get all child nodes of an AST node."""
        children = []
        if hasattr(node, 'statement'):
            children.append(node.statement)
        if hasattr(node, 'statements'):
            children.extend(node.statements)
        if hasattr(node, 'left'):
            children.append(node.left)
        if hasattr(node, 'right'):
            children.append(node.right)
        if hasattr(node, 'var'):
            children.append(node.var)
        return [c for c in children if c is not None]