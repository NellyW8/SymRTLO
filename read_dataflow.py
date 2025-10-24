import os
import tempfile
from typing import List, Dict, Any, Tuple
from pyverilog.dataflow.dataflow_analyzer import VerilogDataflowAnalyzer

class VerilogAnalyzer:
    def __init__(self):
        self.temp_files = []

    def cleanup(self):
        """Clean up temporary files."""
        for file_path in self.temp_files:
            try:
                os.remove(file_path)
            except OSError:
                pass

    def create_temp_file(self, verilog_code: str) -> str:
        """Create a temporary file with the Verilog code."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.v', delete=False) as temp:
            temp.write(verilog_code)
            self.temp_files.append(temp.name)
            return temp.name

    def format_terms(self, terms: Dict) -> str:
        """Format terms into readable text."""
        result = []
        for _, term in sorted(terms.items(), key=lambda x: str(x[0])):
            result.append(term.tostr())
        return "\n".join(result)

    def format_bindings(self, binddict: Dict) -> str:
        """Format bindings into readable text."""
        result = []
        for _, bindings in sorted(binddict.items(), key=lambda x: str(x[0])):
            for binding in bindings:
                result.append(binding.tostr())
        return "\n".join(result)

    def analyze_verilog(self, verilog_code: str, top_module: str = "TOP") -> str:
        """
        Analyze Verilog code and return a formatted text summary.
        
        Args:
            verilog_code: String containing Verilog code
            top_module: Name of the top module (default: "TOP")
            
        Returns:
            Formatted string containing analysis results
        """
        try:
            # Create temporary file for the Verilog code
            temp_file = self.create_temp_file(verilog_code)
            
            # Initialize analyzer
            analyzer = VerilogDataflowAnalyzer(
                [temp_file],
                top_module,
                noreorder=False,
                nobind=False,
                preprocess_include=[],
                preprocess_define=[]
            )
            
            # Generate analysis
            analyzer.generate()
            
            # Collect results
            directives = analyzer.get_directives()
            instances = analyzer.getInstances()
            terms = analyzer.getTerms()
            binddict = analyzer.getBinddict()
            signals = analyzer.getSignals()
            consts = analyzer.getConsts()
            
            # Format results
            sections = []
            
            # Module Information
            sections.append("=== Module Information ===")
            sections.append(f"Top Module: {top_module}")
            
            # Directives
            if directives:
                sections.append("\n=== Directives ===")
                sections.extend(str(dr) for dr in sorted(directives, key=str))
            
            # Instances
            if instances:
                sections.append("\n=== Module Instances ===")
                for module, instname in sorted(instances, key=lambda x: str(x[1])):
                    sections.append(f"Module: {module}, Instance: {instname}")
            
            # # Signals
            # if signals:
            #     sections.append("\n=== Signals ===")
            #     sections.extend(str(sig) for sig in signals)
            
            # Constants
            if consts:
                sections.append("\n=== Constants ===")
                sections.extend(str(con) for con in consts)
            
            # Terms
            if terms:
                sections.append("\n=== Terms ===")
                sections.append(self.format_terms(terms))
            
            # Bindings
            if binddict:
                sections.append("\n=== Bindings ===")
                sections.append(self.format_bindings(binddict))
            
            return "\n".join(sections)
            
        except Exception as e:
            return f"Error analyzing Verilog code: {str(e)}"
            
        finally:
            self.cleanup()

def extract_module_name(verilog_code: str) -> str:
    """
    Extract the first module name from Verilog code.
    
    Args:
        verilog_code: String containing Verilog code
        
    Returns:
        Module name or "TOP" if not found
    """
    # Remove comments
    code_lines = []
    in_multiline_comment = False
    
    for line in verilog_code.split('\n'):
        # Handle multi-line comments
        if '/*' in line and '*/' in line:
            line = line[:line.find('/*')] + line[line.find('*/') + 2:]
        elif '/*' in line:
            in_multiline_comment = True
            line = line[:line.find('/*')]
        elif '*/' in line:
            in_multiline_comment = False
            line = line[line.find('*/') + 2:]
        elif in_multiline_comment:
            continue
            
        # Remove single-line comments
        if '//' in line:
            line = line[:line.find('//')]
            
        code_lines.append(line)
    
    cleaned_code = ' '.join(code_lines)
    
    # Look for module declaration
    import re
    module_pattern = r'module\s+(\w+)\s*[#(]'  # Matches "module name #" or "module name ("
    simple_module_pattern = r'module\s+(\w+)\s*;'  # Matches "module name;"
    
    # Try with parameters/ports first
    match = re.search(module_pattern, cleaned_code)
    if match:
        return match.group(1)
        
    # Try simple module declaration
    match = re.search(simple_module_pattern, cleaned_code)
    if match:
        return match.group(1)
        
    return "TOP"

def analyze_verilog_code(verilog_code: str, top_module: str = None) -> str:
    """
    Convenience function to analyze Verilog code.
    
    Args:
        verilog_code: String containing Verilog code
        top_module: Name of the top module (default: "TOP")
        
    Returns:
        Formatted string containing analysis results
    """
    analyzer = VerilogAnalyzer()
    if top_module is None:
        top_module = extract_module_name(verilog_code)
    return analyzer.analyze_verilog(verilog_code, top_module)

# Example usage
if __name__ == "__main__":
    test_code = """
    module top(
    input [7:0] a,
    input [7:0] b,
    input [7:0] c,
    input [7:0] d,
    output [9:0] sum  // Output to accommodate possible overflow
);

    // Direct addition without intermediate sharing
    wire [8:0] sum_ab;    // Sum of a and b
    wire [9:0] sum_abc;   // Sum of a+b and c
    wire [10:0] sum_abcd;  // Final sum of a+b+c+d

    // Calculate sum of a and b
    assign sum_ab = a + b;

    // Calculate sum of a+b and c
    assign sum_abc = sum_ab + c;

    // Calculate final sum of a+b+c and d
    assign sum_abcd = sum_abc + d;

    // Output the final sum
    assign sum = sum_abcd;

endmodule
    """
    
    result = analyze_verilog_code(test_code)
    print(result)