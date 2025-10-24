# # This file contains the main optimization function that applies a set of optimization templates to a Verilog code.
# from ..baseTemplate import BaseTemplate, Namespace, AnalysisResults, VarInfo
# from .flattening import FlatteningOptimizer
# from .commonSub import CommonSubexpressionTemplate
# from .expressionPattern import ExpressionOptimizer
# from .criticalPath import CriticalPathTemplate
# from .tempremove import TempVarEliminator
# from .DeadCode import DeadVariableEliminator
# from .multiplyConstant import MultiplyByConstantTemplate
# from .loopFusion import LoopFusionTemplate
# from .constantFolding import ConstantFolding
# import pyverilog.vparser.ast as vast
# from pyverilog.vparser.parser import parse
# from pyverilog.ast_code_generator.codegen import ASTCodeGenerator
# def optimize_verilog(code: str) -> str:

    
#     # Parse the code
#     ast = parse([code])
#     ast = ast[0] if isinstance(ast, tuple) else ast
    
#     # Create and apply templates
#     templates = [
#         CommonSubexpressionTemplate(),
#         DeadVariableEliminator(),
#         TempVarEliminator(),
#     ]
    
#     # Apply each template to the module definition
#     for desc in ast.description.definitions:
#         if isinstance(desc, vast.ModuleDef):
#             for template in templates:
#                 desc = template.apply(desc)
                
#     # Generate code from optimized AST
#     generator = ASTCodeGenerator()
#     return generator.visit(ast)

# # Example usage
# if __name__ == "__main__":
#     # Test cases
#     test_codes = [
#         # Test case 1: Distribution
       
# """
# module example_raw
# #(  parameter       BW = 8)
# (
#     input [BW-1:0] a,
#     input [BW-1:0] b,
#     input [BW-1:0] c,
#     input [BW-1:0] d,
#     output [BW-1:0] s1
# );
#     assign s2 = a * b;
#     assign s3 = a % b +d;
#     assign s4 = c + d + b * a;
#     assign s5 = a - b;
#     assign s6 = (b + 1) * a + d + c -b;
#     assign s1 = a + 23;
# endmodule
# """
#     ]
    
#     for i, test_code in enumerate(test_codes, 1):
#         print(f"\nTest Case {i}:")
#         print("Original code:")
#         print(test_code)
#         print("\nOptimized code:")
#         optimized = optimize_verilog(test_code)
#         print(optimized)


import json
import openai
from typing import List, Dict
import pyverilog.vparser.ast as vast
from pyverilog.vparser.parser import parse
from pyverilog.ast_code_generator.codegen import ASTCodeGenerator

from ..baseTemplate import BaseTemplate
from .flattening import FlatteningOptimizer
from .commonSub import CommonSubexpressionTemplate
from .expressionPattern import ExpressionOptimizer
from .criticalPath import CriticalPathTemplate
from .tempremove import TempVarEliminator
from .DeadCode import DeadVariableEliminator
from .multiplyConstant import MultiplyByConstantTemplate
from .loopFusion import LoopFusionTemplate
from .constantFolding import ConstantFolding
import RAG_cleaned as rag
from openai import OpenAI
import json
import os
import csv
from datetime import datetime
import pdb
from token_counter import SimpleTokenCounter, token_counter

def read_template_summaries(filename: str) -> List[Dict]:
    """Read template summaries from file and flatten the structure"""
    with open(filename, 'r') as f:
        nested_summaries = json.load(f)
        # Flatten the nested structure
        return [item[0] for item in nested_summaries]

def generate_template_selection_prompt(verilog_code: str, template_summaries: Dict) -> str:
    """Generate prompt for template selection"""
    summaries_text = "\n".join([
        f"{summary['name']}:\n"
        f"- Pattern: {summary['pattern']['description']}\n"
        f"- Rewrite: {summary['rewrite']['description']}\n"
        f"- Category: {summary['category']}\n"
        for summary in template_summaries
    ])
    
    return f"""Given this Verilog code:


{verilog_code}


And these optimization templates:

{summaries_text}

List the optimization templates that should be applied in order. Consider:
1. Code patterns present
2. Potential optimizations
3. Dependencies between optimizations

Format your response as a JSON list of template names, e.g.:
```json ["TemplateName1", "TemplateName2"] ```
be sure to include the ```json and ``` backticks around the template list.

here are some examples for you and what templates applied:


for example for code: module example_optimized (input clk, in_a, in_b, in_c, in_d, in_e, in_f, in_g, in_h, in_i, output reg sum);
    // Directly compute the sum using inputs, eliminating redundant registers
    always @(posedge clk) begin
        sum <= in_a + in_b + in_c + in_d + in_e + in_f + in_g + in_h + in_i;
    end
endmodule

it needs to only call CriticalPathTemplate

for ecample: #(  parameter       BW = 8)
(
    input [BW-1:0] a,
    input [BW-1:0] b,
    input [BW-1:0] c,
    input [BW-1:0] d,
    output [BW-1:0] s1,
    output [BW-1:0] s2,
    output [BW-1:0] s3,
    output [BW-1:0] s4,
    output [BW-1:0] s5,
    output [BW-1:0] s6
);

    assign s1 = a + b;
    assign s2 = a * b;
    assign s3 = a % b +d;
    assign s4 = c + d + b * a;
    assign s5 = a - b;
    assign s6 = (b + 1) * a + d + c -b;
endmodule

to optimize s6, you will flatten first, then call  CommonSubexpressionTemplate(),         TempVarEliminator(),

another example: module arithmetic_operations(
    input [31:0] A, B, C, D, E, F, G, H,
    output [31:0] result1, result2, result3, result4, result5, result6
);

// Original expressions showing potential for optimization via commutativity and associativity
assign result1 = (A + B) + (C * D);
assign result2 = (D * C) + (E - F);
assign result3 = (B + G + A) + H;
assign result4 = (D * C + E) * (B + A);
assign result5 = (C * D + B) - (F + B + A);
assign result6 = (A + C + B) * (E - F);

endmodule

You will need         CommonSubexpressionTemplate(),
        DeadVariableEliminator(),

another example: module example_raw
#(  parameter       BW = 8)
(
    input [BW-1:0] a,
    input [BW-1:0] b,
    input [BW-1:0] c,
    input [BW-1:0] d,
    output [BW-1:0] s1
);
    assign s2 = a * b;
    assign s3 = a % b +d;
    assign s4 = c + d + b * a;
    assign s5 = a - b;
    assign s6 = (b + 1) * a + d + c -b;
    assign s1 = a + 23;
endmodule

for this, since s1 is only needed for output, only deadcode elimination is needed.

"""

def get_recommended_templates(verilog_code: str, template_summaries: Dict, api_key: str) -> List[str]:
    """Get LLM recommendations for templates to apply"""
    client = OpenAI(api_key=api_key)
    prompt = generate_template_selection_prompt(verilog_code, template_summaries)
    
    response = client.chat.completions.create(
        model="gpt-4",
        messages=[
            {"role": "system", "content": "You are a hardware optimization expert."},
            {"role": "user", "content": prompt}
        ],
        temperature=0,  # Use zero temperature for maximum consistency
        top_p=0.1,     # Narrow sampling for high precision
        max_tokens=1000,
        presence_penalty=0,
        frequency_penalty=0
    )

    
    token_counter.add_usage(response)
    response_text = response.choices[0].message.content
    print(response_text)
    # Extract JSON between triple backticks
    try:
        # Find the JSON content between ```json and ```
        start_idx = response_text.find("```json") + 7  # Skip past ```json
        if start_idx == -1:  # If ```json not found, try just ```
            start_idx = response_text.find("```") + 3
        
        end_idx = response_text.find("```", start_idx)
        
        if start_idx != -1 and end_idx != -1:
            json_str = response_text[start_idx:end_idx].strip()
            return json.loads(json_str)
        else:
            print("Could not find JSON content between triple backticks")
            return []
            
    except json.JSONDecodeError:
        print("Error parsing LLM response")
        print("Response content:", response_text)
        return []

def get_template_class(template_name: str) -> BaseTemplate:
    """Map template name to template class"""
    template_map = {
        "FlatteningOptimizer": FlatteningOptimizer,
        "CommonSubexpression": CommonSubexpressionTemplate,
        "ExpressionOptimizer": ExpressionOptimizer,
        "CriticalPath": CriticalPathTemplate,
        "TempVarEliminator": TempVarEliminator,
        "DeadCodeEliminator": DeadVariableEliminator,
        "DeadVariableEliminator": DeadVariableEliminator,
        "MultiplyByConstant": MultiplyByConstantTemplate,
        "LoopFusion": LoopFusionTemplate,
        "ConstantFolding": ConstantFolding
    }
    return template_map.get(template_name, None)

def get_template_descriptions(template_names: List[str], template_summaries: List[Dict]) -> List[Dict]:
    """Get descriptions for the recommended templates"""
    descriptions = []
    for template_name in template_names:
        for summary in template_summaries:
            if summary['name'] == template_name:
                descriptions.append({
                    'name': template_name,
                    'pattern': summary['pattern']['description'],
                    'rewrite': summary['rewrite']['description'],
                    'category': summary['category'],
                    'objective_improvement': summary['objective_improvement']
                })
                break
    return descriptions

def optimize_verilog(code: str, template_summaries_file: str, api_key: str) -> tuple:
    """
    Optimize Verilog code using recommended templates
    
    Returns:
        tuple: (optimized_code, recommended_templates, template_descriptions)
    """
    # Read template summaries
    template_summaries = read_template_summaries(template_summaries_file)
    
    # Get template recommendations
    recommended_templates = get_recommended_templates(code, template_summaries, api_key)
    
    # Get template descriptions
    template_descriptions = get_template_descriptions(recommended_templates, template_summaries)
    
    # Parse the code
    ast = parse([code])
    ast = ast[0] if isinstance(ast, tuple) else ast
    
    # Create template instances
    templates = []
    for template_name in recommended_templates:
        template_class = get_template_class(template_name)
        if template_class:
            templates.append(template_class())
    
    # Apply templates
    for desc in ast.description.definitions:
        if isinstance(desc, vast.ModuleDef):
            for template in templates:
                print(f"Applying template: {template.__class__.__name__}")
                desc = template.apply(desc)
    
    # Generate code
    generator = ASTCodeGenerator()
    # token_counter.print_summary()
        
    # token_counter.save_to_csv("temp")
    # token_counter.clear_counts()    
    return generator.visit(ast), recommended_templates, template_descriptions

if __name__ == "__main__":
    # Example usage
    test_code = """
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
    """
    
    optimized, templates, descriptions = optimize_verilog(
        test_code,
        "/Users/yitingwang/Downloads/Triagent/symbolic/templates_optimize/templates/template_summaries.txt",
        "YOUR_API_KEY"
    )
    print("Optimized code:")
    print(optimized)
    print("\nRecommended templates and their descriptions:")
    for desc in descriptions:
        print(f"\nTemplate: {desc['name']}")
        print(f"Pattern: {desc['pattern']}")
        print(f"Rewrite: {desc['rewrite']}")
        print(f"Category: {desc['category']}")
        print(f"Improvements: {desc['objective_improvement']}")
