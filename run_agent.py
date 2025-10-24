import os
import subprocess
from dataclasses import dataclass
from typing import Optional, Tuple, List
import anthropic
import logging
import json
import re

@dataclass
class SynthesisResult:
    success: bool
    errors: List[str]
    netlist: Optional[str]

class RTLWorkflow:
    def __init__(self, anthropic_api_key: str, yosys_path: str):
        """Initialize the RTL workflow system."""
        self.client = anthropic.Anthropic(api_key=anthropic_api_key)
        self.yosys_path = yosys_path
        self.setup_logging()

    def setup_logging(self):
        """Configure logging for the workflow"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('rtl_workflow.log'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger('RTLWorkflow')

    def clean_rtl_code(self, rtl_code: str) -> str:
        """
        Clean and validate RTL code.
        
        Args:
            rtl_code (str): Raw RTL code from Claude
            
        Returns:
            str: Cleaned RTL code
        """
        # Remove any potential markdown formatting
        code = rtl_code.replace('```verilog', '').replace('```', '')
        
        # Remove any leading/trailing whitespace
        code = code.strip()
        
        # Ensure the code starts with a module declaration
        if not code.startswith('module'):
            raise ValueError("Invalid RTL code: Does not start with module declaration")
            
        # Ensure the code ends with endmodule
        if not code.endswith('endmodule'):
            raise ValueError("Invalid RTL code: Does not end with endmodule")
            
        return code

    async def process_user_input(self, user_input: str) -> str:
        """Generate initial RTL code from user input."""
        self.logger.info(f"Processing user input: {user_input}")
        
        system_prompt = """You are an expert hardware designer. Generate synthesizable Verilog RTL code from the specification.
        Rules:
        1. Use only standard Verilog-2005 syntax
        2. Include explicit port declarations
        3. Never use SystemVerilog syntax
        4. Do not use asserts or properties
        5. No compiler directives
        6. No markdown formatting
        7. use only gates for addition, subtraction, division and multiplication operations, no built-in functions
        
        The code must start with 'module' and end with 'endmodule'.
        
        Output format example:
        module example(
            input clk,
            input rst_n,
            input [7:0] a,
            input [7:0] b,
            output reg [15:0] result
        );
            // Implementation here
        endmodule"""
        
        try:
            response = self.client.messages.create(
                model="claude-3-5-sonnet-20241022",
                max_tokens=4000,
                temperature=0,
                system=system_prompt,
                messages=[{
                    "role": "user",
                    "content": f"Generate synthesizable Verilog RTL code for: {user_input}"
                }]
            )
            
            rtl_code = response.content[0].text
            cleaned_code = self.clean_rtl_code(rtl_code)
            
            # Log the code for debugging
            self.logger.info(f"Generated RTL code:\n{cleaned_code}")
            
            return cleaned_code
            
        except Exception as e:
            self.logger.error(f"Error in RTL generation: {str(e)}")
            raise

    def run_synthesis(self, rtl_code: str, output_dir: str) -> SynthesisResult:
        """Run synthesis using Yosys."""
        self.logger.info("Starting Yosys synthesis")
        
        rtl_file = os.path.join(output_dir, "design.v")
        script_file = os.path.join(output_dir, "synthesis.ys")
        netlist_file = os.path.join(output_dir, "netlist.v")
        
        # Extract module name
        match = re.search(r'module\s+(\w+)\s*\(', rtl_code)
        if not match:
            return SynthesisResult(False, ["Could not extract module name"], None)
        module_name = match.group(1)
        
        # Write RTL code to file
        try:
            with open(rtl_file, 'w') as f:
                f.write(rtl_code)
            
            # Log the written file content
            self.logger.info(f"Written RTL code to {rtl_file}:")
            self.logger.info(rtl_code)
        except Exception as e:
            return SynthesisResult(False, [f"Failed to write RTL file: {str(e)}"], None)
        
        # Create Yosys script
        yosys_script = f"""
read_verilog {rtl_file}
hierarchy -top {module_name}
proc
opt
memory
techmap
opt
clean
write_verilog {netlist_file}
"""
        
        try:
            with open(script_file, 'w') as f:
                f.write(yosys_script)
        except Exception as e:
            return SynthesisResult(False, [f"Failed to write Yosys script: {str(e)}"], None)
        
        # Run Yosys
        try:
            result = subprocess.run(
                [self.yosys_path, script_file],
                capture_output=True,
                text=True
            )
            
            # Log the full Yosys output
            #self.logger.info(f"Yosys stdout:\n{result.stdout}")
            #self.logger.info(f"Yosys stderr:\n{result.stderr}")
            
            if result.returncode == 0 and os.path.exists(netlist_file):
                with open(netlist_file, 'r') as f:
                    netlist = f.read()
                return SynthesisResult(True, [], netlist)
            else:
                errors = [line for line in result.stderr.split('\n') 
                         if line and not line.startswith(" /--")]
                return SynthesisResult(False, errors, None)
                
        except Exception as e:
            return SynthesisResult(False, [f"Failed to run Yosys: {str(e)}"], None)

# Example usage
def main():
    # Set up workflow
    workflow = RTLWorkflow(
        anthropic_api_key=os.getenv('ANTHROPIC_API_KEY'),
        yosys_path="yosys"
    )
    
    # Example input
    user_input = """
    Create an 8-bit multiplier with:
    - Two 8-bit inputs (a, b)
    - One 16-bit registered output (product)
    - Clock input (clk)
    - Active-low reset (rst_n)
    - Synchronous operation
    """
    
    output_dir = "rtl_output"
    os.makedirs(output_dir, exist_ok=True)
    
    # Run initial synthesis
    import asyncio
    try:
        # Generate and synthesize RTL code
        rtl_code = asyncio.run(workflow.process_user_input(user_input))
        print("\nGenerated RTL code:")
        print(rtl_code)
        
        result = workflow.run_synthesis(rtl_code, output_dir)
        
        if result.success:
            print("\nSynthesis successful!")
            #print("\nGenerated netlist:")
            #print(result.netlist)
        else:
            print("\nSynthesis failed with errors:")
            for error in result.errors:
                print(f"- {error}")
                
    except Exception as e:
        print(f"\nError in workflow: {str(e)}")

if __name__ == "__main__":
    main()