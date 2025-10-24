# This file contains the main optimization function that applies a set of optimization templates to a Verilog code.
from ..baseTemplate import BaseTemplate, Namespace, AnalysisResults, VarInfo
from .flattening import FlatteningOptimizer
from .commonSub import CommonSubexpressionTemplate
from .expressionPattern import ExpressionOptimizer
from .criticalPath import CriticalPathTemplate
from .tempremove import TempVarEliminator
from .DeadCode import DeadVariableEliminator
from .multiplyConstant import MultiplyByConstantTemplate
from .loopFusion import LoopFusionTemplate
from .constantFolding import ConstantFolding
from .CriticalPathLogical import CriticalPathLogicalTemplate
import pyverilog.vparser.ast as vast
from pyverilog.vparser.parser import parse
from pyverilog.ast_code_generator.codegen import ASTCodeGenerator
def optimize_verilog(code: str) -> str:

    
    # Parse the code
    ast = parse([code])
    ast = ast[0] if isinstance(ast, tuple) else ast
    
    # Create and apply templates
    templates = [
        TempVarEliminator(),
        DeadVariableEliminator(),
        ExpressionOptimizer()
    ]
    
    # Apply each template to the module definition
    for desc in ast.description.definitions:
        if isinstance(desc, vast.ModuleDef):
            for template in templates:
                desc = template.apply(desc)
                
    # Generate code from optimized AST
    generator = ASTCodeGenerator()
    return generator.visit(ast)

# Example usage
if __name__ == "__main__":
    # Test cases
    test_codes = ["""
module example_raw
#(  parameter    BW = 8)
(
    input [BW-1:0] a,
    input [BW-1:0] b,
    output [BW-1:0] s1,
    output [BW-1:0] s2
);
    wire [BW-1:0] t1, t2;
    assign s1 = a + b;
    assign t1 = s1 + 0;
    assign t2 = s1 * 1;
    assign s2 = t1 + t2;
endmodule


    """]
    
    for i, test_code in enumerate(test_codes, 1):
        print(f"\nTest Case {i}:")
        print("Original code:")
        print(test_code)
        print("\nOptimized code:")
        optimized = optimize_verilog(test_code)
        print(optimized)