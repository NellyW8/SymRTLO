import re
import openai
import os
from typing import Dict, Any, Optional
from openai import OpenAI
from datetime import datetime
import csv
from openai import Client as OpenAI
from token_counter import SimpleTokenCounter, token_counter

# Example: a naive function that tries to detect repeated expressions
def detect_repeated_expressions(verilog_code: str):
    """
    A simple approach to find repeated subexpressions in the assignment lines.
    This is purely illustrative; real detection may require an AST or tokenization.
    Returns a dictionary with subexpression -> count.
    """
    # A very naive pattern that looks for (x + y) or (x & y), etc. in assign statements
    # Adjust or expand as needed
    expr_pattern = re.compile(r'assign\s+\w+\s*=\s*(.+?);')
    
    # We’ll store subexpression counts in a dict
    subexpr_counts = {}
    
    # Find all expressions on "assign" lines
    for match in expr_pattern.finditer(verilog_code):
        expr = match.group(1).strip()
        # We might do further splitting by '(', ')', '+', '-', '&', '|', etc. or parse with sympy
        # For demo, let's just store exact strings as keys
        subexpr_counts[expr] = subexpr_counts.get(expr, 0) + 1
    
    # Return only those repeated more than once
    repeated = {k: v for k, v in subexpr_counts.items() if v > 1}
    return repeated

def detect_bit_widths(verilog_code: str):
    """
    Naive detection of wire or reg bit widths.
    Returns a list of (wire_name, declared_width) or something similar.
    """
    # match lines like: wire [31:0] sum;
    wire_pattern = re.compile(r'(wire|reg)\s+\[(\d+):(\d+)\]\s+(\w+)\s*;')
    
    wires = []
    for match in wire_pattern.finditer(verilog_code):
        wire_type = match.group(1)  # "wire" or "reg"
        msb = int(match.group(2))
        lsb = int(match.group(3))
        name = match.group(4)
        declared_width = (msb - lsb) + 1
        wires.append((wire_type, name, declared_width))
    return wires

def naive_verilog_summary(verilog_code: str) -> Dict[str, Any]:
    """
    Produce a naive summary of key features in the Verilog snippet.
    Returns a dictionary that you can then turn into a textual summary.
    """
    summary = {}
    
    # 1. Repeated expressions
    repeats = detect_repeated_expressions(verilog_code)
    if repeats:
        summary['repeated_expressions'] = repeats
    
    # 2. Wires/reg bit widths
    wires = detect_bit_widths(verilog_code)
    if wires:
        summary['wires'] = wires
    
    # 3. Operator usage stats (optional)
    # e.g., count how many +, &, *, etc. appear in assign statements
    operators = {'+': 0, '&': 0, '|': 0, '^': 0, '*': 0}
    assign_lines = re.findall(r'assign\s+\w+\s*=\s*(.+?);', verilog_code)
    for expr in assign_lines:
        for op in operators.keys():
            operators[op] += expr.count(op)
    # Filter out operators with zero usage
    op_usage = {k: v for k, v in operators.items() if v > 0}
    if op_usage:
        summary['operator_usage'] = op_usage
    
    return summary

def convert_summary_to_text(summary: Dict[str, Any]) -> str:
    """
    Convert the dictionary summary into a short textual snippet suitable for RAG.
    """
    lines = []
    if 'repeated_expressions' in summary:
        lines.append("Repeated expressions detected:")
        for expr, count in summary['repeated_expressions'].items():
            lines.append(f" - {expr} appears {count} times")
    
    if 'wires' in summary and summary['wires']:
        lines.append("Wire/reg declarations with bit widths:")
        for (wtype, name, width) in summary['wires']:
            lines.append(f" - {wtype} {name}, declared width: {width}")
    
    if 'operator_usage' in summary and summary['operator_usage']:
        lines.append("Operator usage:")
        for op, cnt in summary['operator_usage'].items():
            lines.append(f" - '{op}' used {cnt} times")
    
    if not lines:
        lines.append("No significant patterns detected.")
    
    # Join into a single text block
    return "\n".join(lines)

def refine_summary_with_llm(naive_summary: str, verilog_code: str, api_key: str) -> str:
    """
    Optionally use an LLM to refine or expand the summary with additional insights.
    For demonstration, we prompt the LLM with the naive summary + code,
    and ask it to highlight any other potential optimization angles.
    """
    openai.api_key = api_key
    prompt = f"""You are an expert in hardware design and Verilog optimization.

Here is a naive summary of a Verilog snippet:
{naive_summary}

Here is the Verilog code:
{verilog_code}

Please refine or expand on the summary with any additional optimization-related insights you see.
Focus on patterns like redundant logic, potential subexpression sharing, bitwidth reductions, internal register optimizations, redundent internal signals and registers,
and other standard combinational or FSM optimizations. Output only the refined summary, no code.
"""
    try:
        client = OpenAI(api_key=api_key)
        response = client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": "You are an expert in hardware design rule extraction."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.2,
                max_tokens=1000
            )
        token_counter.add_usage(response)
        rules_text = response.choices[0].message.content
        return rules_text
    except Exception as e:
        print(f"LLM refinement error: {e}")
        return naive_summary  # fallback to naive summary

def main():
    # 1. Example Verilog code snippet
    verilog_code = r"""
    // Inefficient RTL Example: Unnecessary Wide Bit Width
// This module calculates the sum of two 8-bit numbers but uses a 128-bit register to store the result, which is unnecessary and inefficient for the given operation.

module example(
    input [7:0] a,  // 8-bit input
    input [7:0] b,  // 8-bit input
    output [8:0] sum  // Excessively wide output
);

    // Use of a 128-bit register to store an 8-bit operation result
    reg [127:0] internal_sum;

    always @(a or b) begin
        internal_sum = a + b;  // Result will never use more than 9 bits
        sum = internal_sum[8:0];
    end

endmodule
    """

    # 2. Build naive summary
    summary_dict = naive_verilog_summary(verilog_code)
    naive_summary_text = convert_summary_to_text(summary_dict)
    print("Naive Summary:\n", naive_summary_text, "\n")

    # 3. (Optional) Refine with LLM
    # Provide your own valid OpenAI API key here
    api_key = "YOUR_API_KEY"
    
    refined_summary_text = refine_summary_with_llm(naive_summary_text, verilog_code, api_key)
    print("Refined Summary:\n", refined_summary_text, "\n")

    # This final refined summary can then be used in your RAG search pipeline

if __name__ == "__main__":
    main()
