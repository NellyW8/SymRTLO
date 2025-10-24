
from dataclasses import dataclass
from typing import Dict, List, Set, Optional
import pyverilog.vparser.parser as vparser
from pyverilog.vparser.ast import *
import networkx as nx
import matplotlib.pyplot as plt

@dataclass
class SignalInfo:
    name: str
    width: int
    direction: Optional[str] = None  # input, output, wire, reg
    driver: Optional[str] = None     # module/block driving this signal
    consumers: List[str] = None      # modules/blocks consuming this signal
    
@dataclass
class ModuleInfo:
    name: str
    parameters: Dict[str, str]
    ports: Dict[str, SignalInfo]
    internal_signals: Dict[str, SignalInfo]
    instances: List[str]
    always_blocks: List[str]
    assignments: List[str]

class VerilogAnalyzer:
    def __init__(self):
        self.ast = None
        self.modules = {}
        self.flow_graph = nx.DiGraph()
        
    def parse(self, verilog_file: str):
        """Parse Verilog file into AST"""
        try:
            self.ast, _ = vparser.parse([verilog_file])
            self._analyze_ast(self.ast)
            return True
        except Exception as e:
            print(f"Error parsing Verilog: {e}")
            return False
            
    def _analyze_ast(self, node, parent=None):
        """Recursively analyze AST nodes"""
        if isinstance(node, ModuleDef):
            self._analyze_module(node)
        elif isinstance(node, Always):
            self._analyze_always_block(node, parent)
        elif isinstance(node, Assign):
            self._analyze_assignment(node, parent)
            
        # Recursively analyze children
        for child in node.children():
            self._analyze_ast(child, node)

    def _analyze_module(self, node: ModuleDef):
        """Analyze module definition"""
        module_name = node.name
        self.modules[module_name] = ModuleInfo(
            name=module_name,
            parameters={},
            ports={},
            internal_signals={},
            instances=[],
            always_blocks=[],
            assignments=[]
        )
        
        # Analyze ports
        for port in node.portlist.ports:
            width = 1
            if isinstance(port.width, IntConst):
                width = int(port.width.value)
            elif isinstance(port.width, Width):
                msb = int(port.width.msb.value)
                lsb = int(port.width.lsb.value)
                width = msb - lsb + 1
                
            self.modules[module_name].ports[port.name] = SignalInfo(
                name=port.name,
                width=width,
                direction=port.direction
            )

    def _analyze_always_block(self, node: Always, parent):
        """Analyze always block"""
        module_name = self._find_parent_module(parent)
        if module_name:
            self.modules[module_name].always_blocks.append(node)
            
            # Analyze sensitivity list
            sens_list = []
            if isinstance(node.sens_list, list):
                for sens in node.sens_list:
                    sens_list.append(sens.var.name)
                    
            # Add edges to flow graph
            for sens in sens_list:
                for stmt in node.statement.children():
                    if isinstance(stmt, Assign):
                        self.flow_graph.add_edge(sens, stmt.left.name)

    def _analyze_assignment(self, node: Assign, parent):
        """Analyze continuous assignment"""
        module_name = self._find_parent_module(parent)
        if module_name:
            self.modules[module_name].assignments.append(node)
            
            # Add to flow graph
            if isinstance(node.right, Identifier):
                self.flow_graph.add_edge(node.right.name, node.left.name)
            elif isinstance(node.right, Operator):
                self._analyze_operator(node.right, node.left.name)

    def _analyze_operator(self, node: Operator, target: str):
        """Analyze operator and its operands"""
        if isinstance(node.left, Identifier):
            self.flow_graph.add_edge(node.left.name, target)
        if isinstance(node.right, Identifier):
            self.flow_graph.add_edge(node.right.name, target)
            
    def _find_parent_module(self, node) -> Optional[str]:
        """Find parent module name"""
        while node:
            if isinstance(node, ModuleDef):
                return node.name
            node = node.parent
        return None

    def generate_ast_visualization(self) -> str:
        """Generate ASCII representation of AST"""
        def _visualize_node(node, level=0):
            result = []
            indent = "  " * level
            
            if node is None:
                return []
                
            # Node type and basic info
            node_info = f"{indent}{node.__class__.__name__}"
            if hasattr(node, 'name'):
                node_info += f": {node.name}"
            result.append(node_info)
            
            # Recursively visualize children
            for child in node.children():
                result.extend(_visualize_node(child, level + 1))
                
            return result
            
        return "\n".join(_visualize_node(self.ast))

    def generate_flow_visualization(self):
        """Visualize signal flow graph"""
        plt.figure(figsize=(12, 8))
        pos = nx.spring_layout(self.flow_graph)
        nx.draw(self.flow_graph, pos, with_labels=True, 
                node_color='lightblue', 
                node_size=1500, 
                arrows=True,
                font_size=8)
        plt.title("Signal Flow Graph")
        plt.show()

    def generate_semantic_report(self) -> str:
        """Generate semantic analysis report"""
        report = []
        
        for module_name, module in self.modules.items():
            report.append(f"\nModule: {module_name}")
            
            report.append("\nPorts:")
            for port_name, port in module.ports.items():
                report.append(f"  {port.direction} {port_name}[{port.width-1}:0]")
                
            report.append("\nSignal Dependencies:")
            for edge in self.flow_graph.edges():
                report.append(f"  {edge[0]} -> {edge[1]}")
                
            report.append("\nCritical Paths:")
            try:
                paths = nx.all_simple_paths(self.flow_graph, 
                    source=[n for n,d in self.flow_graph.in_degree() if d==0],
                    target=[n for n,d in self.flow_graph.out_degree() if d==0])
                for path in paths:
                    report.append(f"  {' -> '.join(path)}")
            except:
                report.append("  No complete paths found")
                
        return "\n".join(report)

# Example usage
def analyze_verilog(file_path: str):
    analyzer = VerilogAnalyzer()
    if analyzer.parse(file_path):
        print("\nAST Structure:")
        print(analyzer.generate_ast_visualization())
        
        print("\nSemantic Analysis Report:")
        print(analyzer.generate_semantic_report())
        
        # Visualize flow graph
        analyzer.generate_flow_visualization()
    else:
        print("Failed to parse Verilog file")

if __name__ == "__main__":
    # Example usage
    verilog_file = "cla_4bit.v"
    analyze_verilog(verilog_file)