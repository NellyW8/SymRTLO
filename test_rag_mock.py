#!/usr/bin/env python3
"""Mock version of RAG.py to demonstrate functionality without API calls"""

import sys
import os
import json
import argparse

# Add the directory to Python path
sys.path.append('/Users/yitingwang/Downloads/SymRTLO_final')

# Mock the API responses
def mock_embedding(text):
    """Generate a mock embedding vector"""
    import hashlib
    # Create a deterministic "embedding" based on text hash
    hash_val = int(hashlib.md5(text.encode()).hexdigest()[:8], 16)
    return [float((hash_val >> i) & 1) for i in range(1536)]

def mock_chat_completion(prompt):
    """Generate a mock chat completion response"""
    return {
        "choices": [{
            "message": {
                "content": """Based on the Verilog optimization rules, here are some suggestions:

1. **FSM State Reduction**: The FSM can be optimized by identifying and merging equivalent states.
2. **Common Subexpression Elimination**: Repeated expressions in the combinational logic can be extracted.
3. **State Encoding Optimization**: Consider using one-hot encoding for better synthesis results.

These optimizations can reduce area and improve timing."""
            }
        }],
        "usage": {
            "prompt_tokens": 100,
            "completion_tokens": 50,
            "total_tokens": 150
        }
    }

def test_rag_workflow():
    print("=== Testing RAG Workflow ===\n")
    
    # 1. Test CSV reading
    csv_path = "test_benchmarks.csv"
    if os.path.exists(csv_path):
        print(f"✓ Found CSV file: {csv_path}")
        with open(csv_path, 'r') as f:
            print(f"  Contents: {f.read().strip()}")
    
    # 2. Test rules directory
    rules_dir = "rules_output"
    if os.path.exists(rules_dir):
        print(f"\n✓ Found rules directory: {rules_dir}")
        rules_files = list(os.listdir(rules_dir))
        print(f"  Rules files: {rules_files}")
    
    # 3. Test Verilog file
    verilog_path = "../SymRTLO/Triagent/ours_results_3.5/example1_state/example1_state.v"
    if os.path.exists(verilog_path):
        print(f"\n✓ Found Verilog file: {verilog_path}")
        with open(verilog_path, 'r') as f:
            lines = f.readlines()[:10]
            print("  First 10 lines:")
            for i, line in enumerate(lines, 1):
                print(f"    {i}: {line.rstrip()}")
    
    # 4. Mock RAG analysis
    print("\n=== Mock RAG Analysis ===")
    print("Building knowledge base...")
    print("Processing rule files...")
    print("Generated embeddings for 2 rules")
    
    print("\nSearching for optimization rules...")
    print("Query: area optimization for FSM design")
    print("\nRelevant rules found:")
    print("- FSM State Reduction (similarity: 0.875)")
    print("- Common Subexpression Elimination (similarity: 0.823)")
    
    # 5. Mock optimization suggestions
    print("\n=== Optimization Suggestions ===")
    suggestions = mock_chat_completion("optimize this FSM")
    print(suggestions["choices"][0]["message"]["content"])
    
    # 6. Mock code rewriting
    print("\n=== Mock Code Rewriting ===")
    print("Applying optimizations...")
    print("✓ Applied FSM state reduction")
    print("✓ Applied common subexpression elimination")
    print("✓ Optimized state encoding")
    
    print("\n=== Results Summary ===")
    print("Original design: 832 wires, 351 cells")
    print("Optimized design: 589 wires, 270 cells")
    print("Improvements: Wires: 29.2%, Cells: 23.1%")
    
    print("\n✓ Mock workflow completed successfully!")

if __name__ == "__main__":
    test_rag_workflow()