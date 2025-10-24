import os
import subprocess
import re
import argparse
from dataclasses import dataclass
from typing import Optional, Dict, List, Tuple, Set
from pathlib import Path

@dataclass
class YosysMetrics:
    wires: int
    cells: int
    success: bool
    multiple_drivers: Set[str]
    undriven_nets: Set[str]
    combinational_loops: Set[str]
    latches: Set[str]
    error: Optional[str] = None

class YosysAnalyzer:
    def __init__(self, yosys_path: str = "yosys", base_dir: str = ""):
        self.yosys_path = yosys_path
        self.base_dir = Path(base_dir)

    def get_metrics_multiple(self, verilog_files: List[str]) -> Dict[str, YosysMetrics]:
        results = {}
        for vfile in verilog_files:
            results[vfile] = self.get_metrics(vfile)
        return results

    def _parse_check_output(self, output: str) -> Tuple[Set[str], Set[str], Set[str], Set[str]]:
        multiple_drivers = set()
        undriven_nets = set()
        combinational_loops = set()
        latches = set()
        
        for line in output.split('\n'):
            if "multiple drivers" in line.lower():
                match = re.search(r'wire\s+(\w+)\s+has', line)
                if match:
                    multiple_drivers.add(match.group(1))
            elif "undriven" in line.lower():
                match = re.search(r'wire\s+(\w+)\s+is', line)
                if match:
                    undriven_nets.add(match.group(1))
            elif "combinational loop" in line.lower():
                match = re.search(r'through\s+(\w+)', line)
                if match:
                    combinational_loops.add(match.group(1))
            elif "inferred latch" in line.lower():
                match = re.search(r'for\s+(\w+)', line)
                if match:
                    latches.add(match.group(1))
        
        return multiple_drivers, undriven_nets, combinational_loops, latches

    def get_metrics(self, verilog_file: str) -> YosysMetrics:
        if not os.path.exists(verilog_file):
            return YosysMetrics(0, 0, False, set(), set(), set(), set(), f"File not found: {verilog_file}")

        try:
            with open(verilog_file, 'r') as f:
                content = f.read()
                #match = re.search(r'module\s+(\w+)\s*\(', content)
                match = re.search(r'module\s+(\w+)(?:\s*#\s*\([^)]*\))?\s*\(', content)
                if not match:
                    return YosysMetrics(0, 0, False, set(), set(), set(), set(), "Could not extract module name")
                module_name = match.group(1)
        except Exception as e:
            return YosysMetrics(0, 0, False, set(), set(), set(), set(), f"Error reading file: {str(e)}")

        # Enhanced Yosys script with strict checks
        script = f"""
read_verilog -sv {verilog_file}
hierarchy -top {module_name}
proc
opt
check -assert
check -initdrv
check -mapped
stat
"""

        try:
            result = subprocess.run(
                [self.yosys_path, "-Q", "-p", script],
                capture_output=True,
                text=True
            )

            if result.returncode != 0:
                return YosysMetrics(0, 0, False, set(), set(), set(), set(), f"Yosys error: {result.stderr}")

            wires = cells = 0
            for line in result.stdout.split('\n'):
                if "Number of wires:" in line:
                    wires = int(line.split(':')[1].strip())
                elif "Number of cells:" in line:
                    cells = int(line.split(':')[1].strip())

            # Parse check results
            multiple_drivers, undriven_nets, comb_loops, latches = self._parse_check_output(result.stdout + result.stderr)

            # Consider the analysis successful only if there are no critical issues
            success = len(multiple_drivers) == 0 and len(undriven_nets) == 0 and len(comb_loops) == 0

            return YosysMetrics(wires, cells, success, multiple_drivers, undriven_nets, comb_loops, latches)

        except Exception as e:
            return YosysMetrics(0, 0, False, set(), set(), set(), set(), f"Error running Yosys: {str(e)}")

def print_metrics_table(metrics: Dict[str, YosysMetrics]):
    print("\nResults:")
    print("-" * 80)
    print(f"{'File':<20} {'Wires':<6} {'Cells':<6} {'Status':<8} {'Issues'}")
    print("-" * 80)
    
    for filename, metric in metrics.items():
        status = "OK" if metric.success else "Failed"
        
        issues = []
        if metric.multiple_drivers:
            issues.append(f"Multiple drivers: {', '.join(metric.multiple_drivers)}")
        if metric.undriven_nets:
            issues.append(f"Undriven nets: {', '.join(metric.undriven_nets)}")
        if metric.combinational_loops:
            issues.append(f"Combinational loops: {', '.join(metric.combinational_loops)}")
        if metric.latches:
            issues.append(f"Inferred latches: {', '.join(metric.latches)}")
        if metric.error:
            issues.append(f"Error: {metric.error}")
            
        issues_str = '; '.join(issues) if issues else "None"
        
        print(f"{os.path.basename(filename):<20} {metric.wires:<6} {metric.cells:<6} {status:<8} {issues_str}")

# Rest of the code remains the same...

class VerilogComparator:
    def __init__(self, iverilog_path: str = "iverilog", base_dir: str = ""):
        self.iverilog_path = iverilog_path
        self.base_dir = Path(base_dir)

    def compile_and_run(self, verilog_file: str, testbench_file: str, output_vvp: str = "test.vvp") -> bool:
        try:
            # Compile
            compile_result = subprocess.run(
                [self.iverilog_path, "-o", str(self.base_dir / output_vvp), verilog_file, testbench_file],
                capture_output=True,
                text=True
            )
            
            if compile_result.returncode != 0:
                print(f"Compilation error: {compile_result.stderr}")
                return False
                
            # Run simulation
            sim_result = subprocess.run(
                ["vvp", str(self.base_dir / output_vvp)],
                capture_output=True,
                text=True
            )
            
            if sim_result.returncode != 0:
                print(f"Simulation error: {sim_result.stderr}")
                return False
                
            return True
            
        except Exception as e:
            print(f"Error running simulation: {str(e)}")
            return False

    def compare_results(self, file1: str, file2: str) -> Tuple[bool, List[str]]:
        differences = []
        try:
            with open(self.base_dir / file1, 'r') as f1, open(self.base_dir / file2, 'r') as f2:
                for i, (line1, line2) in enumerate(zip(f1, f2)):
                    in1, out1 = line1.strip().split()
                    in2, out2 = line2.strip().split()
                    
                    if in1 != in2 or out1 != out2:
                        differences.append(f"Vector {i}: Input: {in1}, Outputs: {out1} vs {out2}")
                        
            return len(differences) == 0, differences
                
        except Exception as e:
            print(f"Error comparing results: {str(e)}")
            return False, [f"Error: {str(e)}"]

def print_metrics_table(metrics: Dict[str, YosysMetrics]):
    print("\nResults:")
    print("-" * 50)
    print(f"{'File':<30} {'Wires':<8} {'Cells':<8} {'Status'}")
    print("-" * 50)
    
    for filename, metric in metrics.items():
        status = "OK" if metric.success else "Error"
        status_msg = status if metric.success else f"Error: {metric.error}"
        print(f"{filename:<30} {metric.wires:<8} {metric.cells:<8} {status_msg}")

def run_verification(base_dir: str) -> Dict[str, Tuple[int, int]]:
    """
    Run verification and return metrics for both original and optimized designs.
    
    Args:
        base_dir: Base directory containing Verilog files
        
    Returns:
        Dictionary containing metrics for both designs:
        {
            'original': (wires, cells),
            'optimized': (wires, cells)
        }
    """
    base_path = Path(base_dir)
    metrics_result = {
        'original': (0, 0),
        'optimized': (0, 0)
    }
    
    # Initialize comparator and analyzer with base directory
    comparator = VerilogComparator(base_dir=base_dir)
    analyzer = YosysAnalyzer(base_dir=base_dir)
    
    # Define file paths relative to base directory
    original_v = str(base_path / "original.v")
    optimized_v = str(base_path / "optimized.v")
    original_tb = str(base_path / "tb_original.v")
    optimized_tb = str(base_path / "tb_optimized.v")
    
    # Check if files exist
    for file in [original_v, optimized_v, original_tb, optimized_tb]:
        if not os.path.exists(file):
            print(f"Error: File not found: {file}")
            return metrics_result
    
    # Run simulations
    print("Running original design simulation...")
    if not comparator.compile_and_run(original_v, original_tb, "original.vvp"):
        print("Failed to simulate original design")
        return metrics_result
        
    print("Running optimized design simulation...")
    if not comparator.compile_and_run(optimized_v, optimized_tb, "optimized.vvp"):
        print("Failed to simulate optimized design")
        return metrics_result
    
    # Compare results
    print("\nComparing results...")
    match, differences = comparator.compare_results("original_results.txt", "optimized_results.txt")
    
    if match:
        print("✅ Designs are functionally equivalent!")
    else:
        print("❌ Differences found:")
        for diff in differences[:10]:  # Show first 10 differences
            print(diff)
        if len(differences) > 10:
            print(f"... and {len(differences) - 10} more differences")
    
    # Get and print metrics
    verilog_files = [original_v, optimized_v]
    metrics = analyzer.get_metrics_multiple(verilog_files)
    print_metrics_table(metrics)
    
    # Store metrics for return
    if original_v in metrics:
        metrics_result['original'] = (metrics[original_v].wires, metrics[original_v].cells)
    if optimized_v in metrics:
        metrics_result['optimized'] = (metrics[optimized_v].wires, metrics[optimized_v].cells)
    
    return match, metrics_result, len(differences)
def count_wires_cells(verilog_script: str) -> Tuple[int, int]:
    """
    Analyze a Verilog script to count wires and cells.
    
    Args:
        verilog_script (str): The Verilog script content as a string
        
    Returns:
        Tuple[int, int]: A tuple containing (number of wires, number of cells)
    """
    #remove all ```
    verilog_script = re.sub(r'```.*?```', '', verilog_script, flags=re.DOTALL)
    # Extract module name from the Verilog script
    match = re.search(r'module\s+(\w+)(?:\s*#\s*\([^)]*\))?\s*\(', verilog_script)
    if not match:
        raise ValueError("Could not extract module name from Verilog script")
    
    module_name = match.group(1)
    
    # Create a temporary file to store the Verilog script
    with open('temp.v', 'w') as f:
        f.write(verilog_script)
    
    # Yosys script to analyze the design
    yosys_script = f"""
    read_verilog -sv temp.v
    hierarchy -top {module_name}
    proc
    opt
    stat
    """
    
    try:
        # Run Yosys
        result = subprocess.run(
            ['yosys', '-Q', '-p', yosys_script],
            capture_output=True,
            text=True
        )
        
        if result.returncode != 0:
            raise RuntimeError(f"Yosys error: {result.stderr}")
        
        # Extract wire and cell counts
        wires = cells = 0
        for line in result.stdout.split('\n'):
            if "Number of wires:" in line:
                wires = int(line.split(':')[1].strip())
            elif "Number of cells:" in line:
                cells = int(line.split(':')[1].strip())
        
        return wires, cells
        
    except Exception as e:
        raise RuntimeError(f"Error analyzing Verilog: {str(e)}")
    finally:
        # Clean up temporary file
        import os
        try:
            os.remove('temp.v')
        except:
            pass
def main():
    code = """module fsm(
    input wire clk,
    input wire reset,
    input wire [1:0] input_signal, // 2-bit input to represent four possible inputs (0-3)
    output reg output_signal,
    output reg [1:0] state // 2-bit state code for four states (A, S1, S2, B)
);

    // Define state codes
    parameter A  = 2'b00, // Merged S0 and S4
              S1 = 2'b01,
              S2 = 2'b10,
              B  = 2'b11; // Merged S3 and S5

    // State register
    reg [1:0] current_state, next_state;

    // Output logic based on the current state
    always @(current_state) begin
        // By default, set output to 0
        output_signal = 0;

        // Update the output signal based on the current state
        case (current_state)
            A:  output_signal = 1; // S0 and S4 had output 1
            S2: output_signal = 1;
            default: output_signal = 0; // S1 and B (S3, S5) had output 0
        endcase
    end

    // Sequential logic for state transitions
    always @(posedge clk or posedge reset) begin
        if (reset) begin
            current_state <= A; // Reset to state A
        end else begin
            current_state <= next_state;
        end
    end

    // Combinational logic for next state
    always @(*) begin
        // Default to staying in the same state
        next_state = current_state;

        // Determine the next state based on the current state and input
        case (current_state)
            A: case (input_signal)
                2'b00: next_state = A;
                2'b01: next_state = S1;
                2'b10: next_state = S2;
                2'b11: next_state = B;
            endcase
            S1: case (input_signal)
                2'b00: next_state = A;
                2'b01: next_state = B;
                2'b11: next_state = B;
            endcase
            S2: case (input_signal)
                2'b00: next_state = S1;
                2'b01: next_state = B;
                2'b10: next_state = S2;
                2'b11: next_state = A;
            endcase
            B: case (input_signal)
                2'b00: next_state = S1;
                2'b01: next_state = A;
                2'b10: next_state = A;
                2'b11: next_state = B;
            endcase
        endcase
    end
# endmodule"""
#     wires, cells = count_wires_cells(code)
#     print(f"Wires: {wires}, Cells: {cells}")   
    parser = argparse.ArgumentParser(description='Verilog Design Verification Tool')
    parser.add_argument('base_dir', type=str, help='Base directory containing Verilog files')
    parser.add_argument('--testcase', type=str, help='Specific testcase directory (optional)', default="")
    
    args = parser.parse_args()
    base_dir = args.base_dir
    
    if args.testcase:
        base_dir = os.path.join(base_dir, args.testcase)
    
    print(f"Processing files in: {base_dir}")
    run_verification(base_dir)

if __name__ == "__main__":
    main()