from openai import OpenAI
import subprocess
import os
import pdb
from datetime import datetime
import csv
from openai import Client as OpenAI
from token_counter import SimpleTokenCounter, token_counter


def check_optimization_necessity(api_key: str, verilog_code: str) -> bool:
    """
    Consults LLM to determine if the Verilog code needs optimization.
    Returns True if optimization is recommended, False otherwise.
    """
    client = OpenAI(api_key=api_key)
    
    system_prompt = """You are an expert in hardware design and optimization.
Your task is to analyze Verilog code and determine if symbolic expression optimization would be beneficial. 
Respond with ONLY 'yes' or 'no' - no other text."""

    description = """First, think whether the verilog code has fsm that can be optimized. Then consider the following:
1. Converts Verilog to control flow symbolic expressions
2. reduce to minimized states
"""

    user_prompt = f"""Analyze this Verilog code and determine if it would benefit from symbolic expression optimization:

{verilog_code}

Script capabilities:
{description}

Would this code benefit from optimization? Answer ONLY 'yes' or 'no'."""

    try:
        response = client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.1
        )
        token_counter.add_usage(response)

        answer = response.choices[0].message.content.strip().lower()
        return answer == 'yes'
    except Exception as e:
        print(f"[ERROR] LLM consultation failed: {e}")
        # Default to True if LLM call fails, to err on the side of optimization
        return True
    

def symbolic_optimize(verilog_code, filename):
    # Initialize OpenAI client
    client = OpenAI(api_key="YOUR_API_KEY")
    print("OpenAI client initialized")


    print("\nInput Verilog code loaded")

    def run_script_and_capture_output(script_path):
        """Run a Python script and capture its output"""
        print(f"\nRunning script: {script_path}")
        try:
            result = subprocess.check_output(["python3", script_path], universal_newlines=True)
            print(f"Script execution successful")
            return result
        except subprocess.CalledProcessError as e:
            print(f"Error running script {script_path}: {str(e)}")
            return None

    def get_completion(prompt, system_role, step_name):
        """Helper function to get completions from OpenAI API"""
        print(f"\nStarting {step_name}")
        try:
            response = client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": system_role},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.2,  # Lower temperature for more deterministic output
                max_tokens=4000,  # Increased token limit for longer code
                top_p=0.95,      # Nucleus sampling - consider only top 95% likely tokens
                frequency_penalty=0.0,  # No penalty for repeated tokens (good for code)
                presence_penalty=0.0,   # No penalty for new tokens
                stop=None        # No custom stop sequences
            )
            token_counter.add_usage(response)
            print(f"{step_name} completed successfully")
            return response.choices[0].message.content.strip()
        except Exception as e:
            print(f"Error in {step_name}: {str(e)}")
            return None

    # Step 1: Algorithm optimization
    print("\n=== Starting Algorithm Optimization ===")
    algorithm_prompt = f"""
    You are an algorithm optimization expert for hardware designs.

    Given this Verilog code:
    {verilog_code}

    1. Provide a high-level algorithmic improvement or confirm that the FSM approach is fine.
    2. Just output a high-level description (no code), that could serve as a guide for subsequent FSM and dataflow transformations.

    Output only the improved algorithmic description.
    """

    # algorithmic_description = get_completion(algorithm_prompt, "You are an expert in hardware design.", "Algorithm Optimization")
    # print(f"Algorithm optimization result:\n{algorithmic_description}")
    # print(f"Algorithm optimization result length: {len(algorithmic_description) if algorithmic_description else 0} characters")

    # Step 2: FSM optimization
    print("\n=== Starting FSM Symbolic Representation ===")

    # First prompt: Extract symbolic FSM representation
    fsm_extract_prompt = f"""
    I have a Verilog module that implements a state machine. I need you to output ONLY the Python dictionary representation of the FSM states, transitions, and outputs. Do not include any explanations or code fence marks.

    The representation should be in this format:
    fsm_representation = {{
        'states': ['S0', 'S1', ...],  # List all states
        'transitions': {{
            'S0': {{'next_state': 'S1'}},  # Simple format for this case
            'S1': {{'next_state': 'S2'}},
            # ... other transitions
        }},
        'outputs': {{
            'S0': {{'highway_light': 0, 'farm_light': 0}},
            'S1': {{'highway_light': 1, 'farm_light': 0}},
            # ... outputs for each state
        }}
    }}

    another example: self.states = [
                'S0', 'S1', 'S2', 'S3', 'S4',
                'S5', 'S6', 'S7', 'S8', 'S9', 'S10'
            ]
            
            # Define transitions and outputs
            self.transitions = {{
                'S0': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S2', 'sm_out': 1}},
                        'condition=0': {{'next_state': 'S1', 'sm_out': 1}}
                    }}
                }},
                'S1': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S5', 'sm_out': 1}},
                        'condition=0': {{'next_state': 'S3', 'sm_out': 1}}
                    }}
                }},
                'S2': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S4', 'sm_out': 0}},
                        'condition=0': {{'next_state': 'S5', 'sm_out': 0}}
                    }}
                }},
                'S3': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S6', 'sm_out': 1}},
                        'condition=0': {{'next_state': 'S1', 'sm_out': 1}}
                    }}
                }},
                'S4': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S2', 'sm_out': 0}},
                        'condition=0': {{'next_state': 'S5', 'sm_out': 0}}
                    }}
                }},
                'S5': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S3', 'sm_out': 0}},
                        'condition=0': {{'next_state': 'S4', 'sm_out': 0}}
                    }}
                }},
                'S6': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S6', 'sm_out': 0}},
                        'condition=0': {{'next_state': 'S5', 'sm_out': 0}}
                    }}
                }},
                'S7': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S4', 'sm_out': 0}},
                        'condition=0': {{'next_state': 'S9', 'sm_out': 0}}
                    }}
                }},
                'S8': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S6', 'sm_out': 1}},
                        'condition=0': {{'next_state': 'S10', 'sm_out': 1}}
                    }}
                }},
                'S9': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S0', 'sm_out': 0}},
                        'condition=0': {{'next_state': 'S2', 'sm_out': 0}}
                    }}
                }},
                'S10': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S5', 'sm_out': 1}},
                        'condition=0': {{'next_state': 'S0', 'sm_out': 1}}
                    }}
                }}
            }}

    Here's my Verilog code:
    {verilog_code}

    Output ONLY the Python dictionary, no other text or markers.
    """

    # Get symbolic representation
    fsm_representation = get_completion(fsm_extract_prompt, "You are an expert in FSM extraction.", "FSM Symbolic Representation")
    print(f"FSM representation:\n{fsm_representation}")

    print("\n=== Starting FSM Implementation Generation ===")

    # Second prompt: Generate implementation based on the representation
    fsm_implement_prompt = f"""
    I have a symbolic FSM representation:
    {fsm_representation}

    Generate a complete Python script that implements this FSM with minimization capabilities. The script should include:

    1. The base FSM class:
    class FSM:
        def __init__(self, states, transitions):
            self.states = states
            self.transitions = transitions

    2. The specific TrafficLightFSM class that implements the representation above

    3. The FSMMinimizer class with these capabilities:
    - Groups equivalent states based on outputs and transitions
    - Handles unconditional transitions
    - Removes redundant intermediate states
    - Maintains the original FSM behavior

    4. A display function to show both original and minimized FSMs

    Base the implementation on this minimizer structure, modify it so that it can work with the current FSM representation:
    # FSM class definition
    class FSM:
        def __init__(self, states, transitions):
            self.states = states          # List of states
            self.transitions = transitions  # Dictionary of transitions and outputs


    class VendingMachineFSM:
        def __init__(self):
            # Define states
            self.states = [
                'S0', 'S1', 'S2', 'S3', 'S4',
                'S5', 'S6', 'S7', 'S8', 'S9', 'S10'
            ]
            
            # Define transitions and outputs
            self.transitions = {{
                'S0': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S2', 'sm_out': 1}},
                        'condition=0': {{'next_state': 'S1', 'sm_out': 1}}
                    }}
                }},
                'S1': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S5', 'sm_out': 1}},
                        'condition=0': {{'next_state': 'S3', 'sm_out': 1}}
                    }}
                }},
                'S2': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S4', 'sm_out': 0}},
                        'condition=0': {{'next_state': 'S5', 'sm_out': 0}}
                    }}
                }},
                'S3': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S6', 'sm_out': 1}},
                        'condition=0': {{'next_state': 'S1', 'sm_out': 1}}
                    }}
                }},
                'S4': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S2', 'sm_out': 0}},
                        'condition=0': {{'next_state': 'S5', 'sm_out': 0}}
                    }}
                }},
                'S5': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S3', 'sm_out': 0}},
                        'condition=0': {{'next_state': 'S4', 'sm_out': 0}}
                    }}
                }},
                'S6': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S6', 'sm_out': 0}},
                        'condition=0': {{'next_state': 'S5', 'sm_out': 0}}
                    }}
                }},
                'S7': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S4', 'sm_out': 0}},
                        'condition=0': {{'next_state': 'S9', 'sm_out': 0}}
                    }}
                }},
                'S8': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S6', 'sm_out': 1}},
                        'condition=0': {{'next_state': 'S10', 'sm_out': 1}}
                    }}
                }},
                'S9': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S0', 'sm_out': 0}},
                        'condition=0': {{'next_state': 'S2', 'sm_out': 0}}
                    }}
                }},
                'S10': {{
                    'condition': {{
                        'condition=1': {{'next_state': 'S5', 'sm_out': 1}},
                        'condition=0': {{'next_state': 'S0', 'sm_out': 1}}
                    }}
                }}
            }}



    # FSM representation of fsm_1.v
    class ExampleFSM:
    def __init__(self):
        # Define the 6 states
        self.states = [
            'S0',  # 3'b000
            'S1',  # 3'b001
            'S2',  # 3'b010
            'S3',  # 3'b011
            'S4',  # 3'b100
            'S5'   # 3'b101
        ]
        
        # Define transitions and outputs (sm_out) based on the current state
        self.transitions = {{
            'S0': {{
                'condition': {{
                    "input_signal=2'b00": {{'next_state': 'S0', 'sm_out': 1}},
                    "input_signal=2'b01": {{'next_state': 'S1', 'sm_out': 1}},
                    "input_signal=2'b10": {{'next_state': 'S2', 'sm_out': 1}},
                    "input_signal=2'b11": {{'next_state': 'S3', 'sm_out': 1}}
                }}
            }},
            'S1': {{
                'condition': {{
                    "input_signal=2'b00": {{'next_state': 'S0', 'sm_out': 0}},
                    "input_signal=2'b01": {{'next_state': 'S3', 'sm_out': 0}},
                    # Verilog has "no case" for 2'b10 => stay in S1
                    "input_signal=2'b10": {{'next_state': 'S1', 'sm_out': 0}},
                    "input_signal=2'b11": {{'next_state': 'S5', 'sm_out': 0}}
                }}
            }},
            'S2': {{
                'condition': {{
                    "input_signal=2'b00": {{'next_state': 'S1', 'sm_out': 1}},
                    "input_signal=2'b01": {{'next_state': 'S3', 'sm_out': 1}},
                    "input_signal=2'b10": {{'next_state': 'S2', 'sm_out': 1}},
                    "input_signal=2'b11": {{'next_state': 'S4', 'sm_out': 1}}
                }}
            }},
            'S3': {{
                'condition': {{
                    "input_signal=2'b00": {{'next_state': 'S1', 'sm_out': 0}},
                    "input_signal=2'b01": {{'next_state': 'S0', 'sm_out': 0}},
                    "input_signal=2'b10": {{'next_state': 'S4', 'sm_out': 0}},
                    "input_signal=2'b11": {{'next_state': 'S5', 'sm_out': 0}}
                }}
            }},
            'S4': {{
                'condition': {{
                    "input_signal=2'b00": {{'next_state': 'S0', 'sm_out': 1}},
                    "input_signal=2'b01": {{'next_state': 'S1', 'sm_out': 1}},
                    "input_signal=2'b10": {{'next_state': 'S2', 'sm_out': 1}},
                    "input_signal=2'b11": {{'next_state': 'S5', 'sm_out': 1}}
                }}
            }},
            'S5': {{
                'condition': {{
                    "input_signal=2'b00": {{'next_state': 'S1', 'sm_out': 0}},
                    "input_signal=2'b01": {{'next_state': 'S4', 'sm_out': 0}},
                    "input_signal=2'b10": {{'next_state': 'S0', 'sm_out': 0}},
                    # Verilog has "no case" for 2'b11 => stay in S5
                    "input_signal=2'b11": {{'next_state': 'S5', 'sm_out': 0}}
                }}
            }}
        }}


    # State minimization function
def minimize_fsm_complex(fsm):
    '''
    Improved FSM minimization function that:
    1) Includes outputs in *every* partition refinement step (not just initially).
    2) Ensures every input condition (including 'default') is explicitly handled.
    3) Iterates until partitions fully converge.
    4) Consistently builds next-state signatures.

    Assumes 'fsm.states' is a list of states, and
    'fsm.transitions[state]["condition"]' is a dict of {{input_condition: {{"next_state": ..., "sm_out": ...}}}}
    '''
    # ------------------------------------------------------------
    # STEP 0: Ensure every state has a complete set of conditions
    #         (including default or missing branches).
    # IMPROVEMENT: If certain inputs are missing, fill them in as
    # "stay in the same state" or a known default. This ensures
    # every state has identical sets of conditions to compare.
    # ------------------------------------------------------------
    all_conditions = set()
    for state in fsm.states:
        all_conditions.update(fsm.transitions[state]['condition'].keys())

    for state in fsm.states:
        cond_dict = fsm.transitions[state]['condition']
        for c in all_conditions:
            if c not in cond_dict:
                # Example: treat missing condition c as "stay in same state, same output"
                # or some other default logic
                cond_dict[c] = {{
                    'next_state': state,  # Stay put if missing
                    'sm_out': cond_dict[list(cond_dict.keys())[0]]['sm_out'] 
                               if cond_dict else 0
                }}

    # ------------------------------------------------------------
    # STEP 1: Create initial partitions based on (full-output pattern).
    #
    # We gather for each state: the "output pattern" across *all*
    # input conditions. That is, a sorted list of (condition, sm_out).
    # We use that to group states that have identical outputs for all inputs.
    # ------------------------------------------------------------
    partitions_map = {{}}
    for state in fsm.states:
        output_signature = []
        conditions = fsm.transitions[state]['condition']
        # Sort by condition name for consistent ordering
        for condition in sorted(conditions.keys()):
            sm_out = conditions[condition]['sm_out']
            output_signature.append((condition, sm_out))
        key = tuple(output_signature)  # unify as a tuple
        partitions_map.setdefault(key, set()).add(state)

    current_partitions = list(partitions_map.values())

    # ------------------------------------------------------------
    # STEP 2: Refine partitions iteratively
    #
    # In each iteration, for each partition group, we split states
    # if they differ in:
    #   1) next-state partition indices *per input condition*,
    #   2) or the output (already accounted for in Step 1),
    # but we keep the output factor in the signature for clarity.
    # ------------------------------------------------------------
    changed = True
    while changed:
        changed = False
        new_partitions = []

        for group in current_partitions:
            # We'll build sub-groups (split groups) keyed by a "refinement signature"
            # that includes next-state partition + sm_out for each condition.
            split_map = {{}}

            for state in group:
                refinement_signature = []
                conditions = fsm.transitions[state]['condition']

                for condition in sorted(conditions.keys()):
                    next_state = conditions[condition]['next_state']
                    sm_out = conditions[condition]['sm_out']

                    # Find which partition 'next_state' belongs to
                    next_state_index = None
                    for i, p in enumerate(current_partitions):
                        if next_state in p:
                            next_state_index = i
                            break

                    # Combine the next-state partition & output in one signature
                    refinement_signature.append((condition, sm_out, next_state_index))

                refinement_key = tuple(refinement_signature)
                split_map.setdefault(refinement_key, set()).add(state)

            # Add the newly formed sub-groups
            for _, sub_group in split_map.items():
                new_partitions.append(sub_group)

            # If any group split into multiple sub-groups, mark changed = True
            if len(split_map) > 1:
                changed = True

        current_partitions = new_partitions

    # ------------------------------------------------------------
    # STEP 3: Build the minimized FSM
    #
    # We'll create a mapping from original states -> new "representative" states.
    # ------------------------------------------------------------
    state_mapping = {{}}
    minimized_states = []
    minimized_transitions = {{}}

    for group in current_partitions:
        # e.g. representative name is a concatenation of states in that group
        representative = '_'.join(sorted(group))
        minimized_states.append(representative)
        for s in group:
            state_mapping[s] = representative

    # Build transitions for each minimized state
    for rep_state in minimized_states:
        # Pick just one original state from the rep name
        original_state = rep_state.split('_')[0]
        # We'll now build new conditions referencing 'state_mapping' for next states
        minimized_conditions = {{}}
        original_conditions = fsm.transitions[original_state]['condition']

        for condition in sorted(original_conditions.keys()):
            next_state = original_conditions[condition]['next_state']
            sm_out = original_conditions[condition]['sm_out']

            minimized_conditions[condition] = {{
                'next_state': state_mapping[next_state],
                'sm_out': sm_out
            }}

        minimized_transitions[rep_state] = {{
            'condition': minimized_conditions
        }}

    # Create the new FSM
    minimized_fsm = FSM(minimized_states, minimized_transitions)
    return minimized_fsm




    vending_fsm_instance = VendingMachineFSM()
    vending_fsm = FSM(vending_fsm_instance.states, vending_fsm_instance.transitions)

    # Minimize the FSM
    minimized_vending_fsm = minimize_fsm_complex(vending_fsm)

    # Display the minimized FSM
    display_fsm_complex(minimized_vending_fsm)



    Output ONLY the Python script, no explanations or code fence marks.
    Most importantly:
    - Make sure the implementation matches the exact structure of the provided FSM representation
    - Adapt the minimizer to handle the simple transition format from the representation
    - Include a main() function that demonstrates the FSM creation and minimization
    """

    # Get implementation
    fsm_script = get_completion(fsm_implement_prompt, "You are an expert in FSM implementation and minimization.", "FSM Implementation Generation")
    if fsm_script.startswith("```python\n"):
        fsm_script = fsm_script[len("```python\n"):]
    if fsm_script.endswith("\n```"):
        fsm_script = fsm_script[:-4]
    print(f"FSM script:\n{fsm_script}")
    print(f"FSM script length: {len(fsm_script) if fsm_script else 0} characters")

    # Save and run FSM script
    print("\nSaving FSM script to file")
    with open("fsm_extractor.py", "w") as f:
        f.write(fsm_script)

    fsm_results = run_script_and_capture_output("fsm_extractor.py")
    print(f"FSM implementation results:\n{fsm_results}")
    return fsm_results

    # # Step 4: Final optimization
    # print("\n=== Starting Final Verilog Generation ===")
    # final_prompt = f"""
    # You are a hardware synthesis expert. Your job is to optimize the given Verilog design based on the improved algorithmic approach. name it {{modulename}}_optimized.v. keep in mind that clockgating is unnecessary, and one hot state encoding is preferred.
    # original_verilog = {verilog_code}

    # FSM results:
    # {fsm_results}


    # Use the above information to produce a final optimized Verilog design that reflects:
    # - The improved algorithmic approach
    # - The minimized FSM
    # - The optimized dataflow
    # - Appropriate retiming/pipelining and clock gating if possible

    # Output only the Verilog code.
    # """

    # final_verilog = get_completion(final_prompt, "You are an expert in hardware optimization.", "Final Verilog Generation")
    # print(f"Final Verilog length: {len(final_verilog) if final_verilog else 0} characters")

    # print("\n=== Final Optimized Verilog ===")
    # print(final_verilog)

    # print("\n=== Optimization Process Complete ===")

    # print(f"FSM implementation results:\n{fsm_results}")
    # if final_verilog.startswith("```verilog\n"):
    #     final_verilog = final_verilog[len("```verilog\n"):]
    # if final_verilog.endswith("\n```"):
    #     final_verilog = final_verilog[:-4]
    # # Add at the end of symbolic_optimize function:
    # # Save original Verilog code for comparison
    # with open(f"{filename}_original.v", "w") as f:
    #     f.write(verilog_code)

    # # Save optimized Verilog code
    # with open(f"{filename}_optimized.v", "w") as f:
    #     f.write(final_verilog)
        
    # # Create a directory for verification files
    # verification_dir = f"fsm_out/verification_{filename}"
    # os.makedirs(verification_dir, exist_ok=True)
    
    # # Copy files to verification directory
    # for file_type in ['original', 'optimized']:
    #     src = f"{filename}_{file_type}.v"
    #     dst = os.path.join(verification_dir, f"{file_type}.v")
    #     with open(src, 'r') as src_file, open(dst, 'w') as dst_file:
    #         dst_file.write(src_file.read())
    
    # # Create testbench files (assuming same testbench for both)
    # print("\n=== Generating Testbench ===")
    # testbench_prompt = f"""
    # Generate a complete Verilog testbench for verifying an FSM module.
    
    # {verilog_code}
    
    # Requirements for the testbench:
    # 1. Must verify FSM behavior for all states and transitions
    # 2. Include a comprehensive test suite that covers:
    #    - Reset behavior
    #    - All state transitions
    #    - All input combinations
    #    - Edge cases
    # 4. Generate VCD file for waveform viewing
    # 5. Print comparison results between original and optimized versions
    # 6. Report coverage metrics

    # Output only the testbench code without any explanations or markup.
    # """

    # testbench_content = get_completion(
    #     testbench_prompt, 
    #     "You are an expert in SystemVerilog testbench development.", 
    #     "Testbench Generation"
    # )
    # if testbench_content.startswith("```verilog\n"):
    #     testbench_content = testbench_content[len("```verilog\n"):]
    # if testbench_content.endswith("\n```"):
    #     testbench_content = testbench_content[:-4]
    # testbench_content_optimized = testbench_content.replace(f"{filename}", f"{filename}_optimized")
    
    # # Save testbench files
    # tb_path = os.path.join(verification_dir, "tb_original.v")
    # with open(tb_path, 'w') as f:
    #     f.write(testbench_content)
        
    # tb_path = os.path.join(verification_dir, "tb_optimized.v")
    # with open(tb_path, 'w') as f:
    #     f.write(testbench_content_optimized)
    
    # # Run verification using command line
    # verification_cmd = f"python3 ../run_yosys.py {verification_dir}"

    # verification_cmd2 = f"python3 ../run_abc.py {verification_dir}/original.v"
    # verification_cmd3 = f"python3 ../run_abc.py {verification_dir}/optimized.v"
    # try:
    #     subprocess.run(verification_cmd.split(), check=True)
    #     subprocess.run(verification_cmd2.split(), check=True)
    #     subprocess.run(verification_cmd3.split(), check=True)
    # except subprocess.CalledProcessError as e:
    #     print(f"Error running verification: {str(e)}")
    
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


def run_fsm_optimize(api_key, verilog_code):

    module_name = extract_module_name(verilog_code)

    print(f"Extracted module name: {module_name}")

    if check_optimization_necessity(api_key, verilog_code):
        print("LLM recommends optimization - proceeding with FSM symbolic expression optimization...")
        return symbolic_optimize(verilog_code,module_name)
    else:
        print("LLM suggests optimization is not necessary for this code.")
        return "Optimization not recommended for this code structure."
# Original Verilog code
# verilog_code = r"""
# module example (
#     input wire clk,
#     input wire reset,
#     input wire x,
#     output reg output_signal
# );

#     // State encoding
#     localparam S0 = 3'b000,
#                S1 = 3'b001,
#                S2 = 3'b010,
#                S3 = 3'b011,
#                S4 = 3'b100,
#                S5 = 3'b101,
#                S6 = 3'b110;

#     reg [2:0] next_state;
#     reg [2:0] state;  // 3-bit state representation for S0 to S6

#     // Sequential logic for state transitions
#     always @(posedge clk or posedge reset) begin
#         if (reset) begin
#             state <= S0;  // Reset to state S0
#         end else begin
#             state <= next_state;
#         end
#     end

#     // Combinational logic for next state and output
#     always @(*) begin
#         case (state)
#             S0: begin
#                 next_state = x ? S2 : S1;
#                 output_signal = 1'b1;
#             end
#             S1: begin
#                 next_state = x ? S5 : S3;
#                 output_signal = 1'b1;
#             end
#             S2: begin
#                 next_state = x ? S4 : S5;
#                 output_signal = 1'b0;
#             end
#             S3: begin
#                 next_state = x ? S6 : S1;
#                 output_signal = 1'b1;
#             end
#             S4: begin
#                 next_state = x ? S2 : S5;
#                 output_signal = 1'b0;
#             end
#             S5: begin
#                 next_state = x ? S3 : S4;
#                 output_signal = 1'b0;
#             end
#             S6: begin
#                 next_state = x ? S6 : S5;
#                 output_signal = 1'b0;
#             end
#             default: begin
#                 next_state = S0;  // Default to state S0 if an undefined state is encountered
#                 output_signal = 1'b0;
#             end
#         endcase
#     end
# endmodule

# """
# filename = "example"
# run_fsm_optimize(verilog_code)

