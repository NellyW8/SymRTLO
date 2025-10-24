from typing import Optional, Union, Dict, Callable
import pyverilog.vparser.ast as vast
from copy import deepcopy
import operator
from ..baseTemplate import BaseTemplate
from typing import Optional
import pyverilog.vparser.ast as vast
from copy import deepcopy

class ConstantFolding(BaseTemplate):
    """Template for constant folding optimization."""
    
    def __init__(self):
        super().__init__(name="ConstantFolding")

    def can_apply(self, node: vast.Node) -> bool:
        """Check if constant folding can be applied to the given node."""
        if not isinstance(node, (vast.Times, vast.Plus)):
            return False
            
        # Direct constant operation (e.g., 3 * 5)
        if (isinstance(node.left, vast.IntConst) and 
            isinstance(node.right, vast.IntConst)):
            return True
            
        # Operation with zero (e.g., 0 * c)
        if isinstance(node.left, vast.IntConst) and self._is_zero(node.left):
            return True
        if isinstance(node.right, vast.IntConst) and self._is_zero(node.right):
            return True
            
        return False

    def _is_zero(self, node: vast.IntConst) -> bool:
        """Check if an IntConst node represents zero."""
        try:
            value = node.value
            if "'" in value:  # Handle sized constants
                base = {'d': 10, 'h': 16, 'b': 2, 'o': 8}
                _, num = value.split("'")
                base_char = num[0]
                if base_char in base:
                    return int(num[1:], base[base_char]) == 0
                return int(num) == 0
            return int(value) == 0
        except ValueError:
            return False

    def _evaluate_const(self, left: vast.IntConst, right: vast.IntConst, 
                       op: type) -> Optional[int]:
        """Evaluate a constant operation."""
        try:
            left_val = int(left.value)
            right_val = int(right.value)
            
            if op == vast.Times:
                return left_val * right_val
            elif op == vast.Plus:
                return left_val + right_val
            return None
        except ValueError:
            return None

    def _apply_impl(self, node: vast.Node) -> vast.Node:
        """Implement constant folding."""
        # Handle zero multiplication
        if isinstance(node, vast.Times):
            if (isinstance(node.left, vast.IntConst) and self._is_zero(node.left)) or \
               (isinstance(node.right, vast.IntConst) and self._is_zero(node.right)):
                return vast.IntConst('0')

        # Handle constant multiplication/addition
        if isinstance(node, (vast.Times, vast.Plus)) and \
           isinstance(node.left, vast.IntConst) and \
           isinstance(node.right, vast.IntConst):
            result = self._evaluate_const(node.left, node.right, type(node))
            if result is not None:
                return vast.IntConst(str(result))

        return node

    def optimize(self, node: vast.Node) -> vast.Node:
        """Apply constant folding optimization to the entire AST."""
        if node is None:
            return None

        # Create a deep copy to avoid modifying the original
        node = deepcopy(node)
        
        # Process children first
        for attr_name, attr_value in node.__dict__.items():
            if isinstance(attr_value, vast.Node):
                setattr(node, attr_name, self.optimize(attr_value))
            elif isinstance(attr_value, list):
                new_list = []
                for item in attr_value:
                    if isinstance(item, vast.Node):
                        new_list.append(self.optimize(item))
                    else:
                        new_list.append(item)
                setattr(node, attr_name, new_list)

        # Then try to optimize this node
        if self.can_apply(node):
            return self._apply_impl(node)
            
        return node
            
        node.parent = parent
        
        for child_name, child in node.__dict__.items():
            if isinstance(child, vast.Node):
                self._set_parent_refs(child, node)
            elif isinstance(child, list):
                for item in child:
                    if isinstance(item, vast.Node):
                        self._set_parent_refs(item, node)