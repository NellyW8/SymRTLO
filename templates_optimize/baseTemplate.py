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
    """Base template class for all optimization templates"""
    def __init__(self, name: str):
        self.name = name
        self.namespace = None
        self.analysis_results = None

    def apply(self, node: vast.Node) -> vast.Node:
        if not self.can_apply(node):
            return node
        return self._apply_impl(node)

    def can_apply(self, node: vast.Node) -> bool:
        raise NotImplementedError
        
    def _apply_impl(self, node: vast.Node) -> vast.Node:
        raise NotImplementedError
