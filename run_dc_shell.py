#!/usr/bin/env python3
import sys
import os
import re
import subprocess
from pathlib import Path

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

def generate_dc_script(module_name, input_file):
    """Generate DC shell script with the given module name."""
    script_content = f'''
set search_path "../rtl ../lib/snps ."
set target_library core_typ.db
set link_library {{"*" core_typ.db}}
read_verilog {input_file}
current_design {module_name}
create_clock -name MAIN_CLK -period 10 [get_ports clk]
set_clock_uncertainty 0.1 [get_clocks MAIN_CLK]
set input_list [all_inputs]
remove_from_collection input_list [get_ports clk]
set_input_delay -max 2 -clock MAIN_CLK $input_list
set_output_delay -max 2 -clock MAIN_CLK [all_outputs]
compile -only_design_rule
report_timing > ../reports/timing_report.rpt
report_area > ../reports/dc_area.rpt
report_power > ../reports/dc_power.rpt
write -format verilog -hierarchy -output ../netlist/{module_name}_netlist.v
write -format ddc -hierarchy -output ../netlist/{module_name}_netlist.ddc
exit
'''
    return script_content

def extract_metrics(reports_dir):
    """Extract PPA metrics from the reports."""
    metrics = {}
    
    # Extract Area
    try:
        with open(f"{reports_dir}/dc_area.rpt", 'r') as f:
            content = f.read()
            area_match = re.search(r'Total cell area:\s*([\d.]+)', content)
            if area_match:
                metrics['area'] = float(area_match.group(1))
    except FileNotFoundError:
        metrics['area'] = "Error: Area report not found"

    # Extract Power
    try:
        with open(f"{reports_dir}/dc_power.rpt", 'r') as f:
            content = f.read()
            power_match = re.search(r'Total.*?([\d.]+e?-?\d*)\s+mW\s*$', content, re.MULTILINE)
            if power_match:
                metrics['power'] = float(power_match.group(1))
    except FileNotFoundError:
        metrics['power'] = "Error: Power report not found"

    # Extract Timing
    try:
        with open(f"{reports_dir}/timing_report.rpt", 'r') as f:
            content = f.read()
            timing_match = re.search(r'data arrival time\s*([\d.]+)', content)
            if timing_match:
                metrics['timing'] = float(timing_match.group(1))
    except FileNotFoundError:
        metrics['timing'] = "Error: Timing report not found"

    return metrics

def setup_directories():
    """Create necessary directories if they don't exist."""
    directories = ['reports', 'netlist']
    for dir_name in directories:
        Path(f'../{dir_name}').mkdir(parents=True, exist_ok=True)

def run_dc_shell(script_path):
    """Run DC shell with the generated script."""
    try:
        subprocess.run(['dc_shell-t', '-f', script_path], check=True)
    except subprocess.CalledProcessError as e:
        print(f"Error running DC shell: {e}")
        sys.exit(1)
    except FileNotFoundError:
        print("Error: dc_shell-t command not found. Make sure Synopsys DC is properly installed and in your PATH")
        sys.exit(1)

def main():
    if len(sys.argv) != 2:
        print("Usage: python script.py <verilog_file>")
        sys.exit(1)

    input_file = sys.argv[1]
    
    # Extract module name
    module_name = extract_module_name(input_file)
    print(f"Extracted module name: {module_name}")
    
    # Setup directories
    setup_directories()
    
    # Generate DC shell script
    script_content = generate_dc_script(module_name, input_file)
    
    # Write script to temporary file
    script_path = 'temp_dc_script.tcl'
    with open(script_path, 'w') as f:
        f.write(script_content)
    
    # Run DC shell
    print("Running DC shell analysis...")
    run_dc_shell(script_path)
    
    # Extract metrics
    metrics = extract_metrics("../reports")
    
    # Print PPA results
    print("\n=== PPA Results ===")
    print(f"Power: {metrics['power']:.4f} mW")
    print(f"Performance (Arrival Time): {metrics['timing']:.2f} ns")
    print(f"Area: {metrics['area']:.2f} um²")
    
    # Cleanup
    os.remove(script_path)

if __name__ == "__main__":
    main()