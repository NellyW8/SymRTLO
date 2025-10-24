import numpy as np
import pandas as pd
from openai import OpenAI
import json
from pathlib import Path
from typing import List, Dict, Any
import tiktoken
import logging
import os
import argparse
import shutil
import signal
import time
import sys
import subprocess

# Local imports
import read_code_summary as rcs
import read_dataflow as rdf
import workflow as wf
import run_yosys as ry
import templates_optimize.sample_templates.optimize as opt
from token_counter import token_counter

token_counter.clear_counts()
class VerilogOpenAIRAG:
    def __init__(self, api_key: str):
        """Initialize the RAG system with OpenAI client and logging."""
        self.client = OpenAI(api_key=api_key)
        self.model = "text-embedding-3-small"
        self.embedding_dim = 1536
        self.df = None
        
        # Set up logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
    def get_embedding(self, text: str, dimensions: int = None) -> List[float]:
        """Get OpenAI embedding with optional dimension reduction."""
        text = text.replace("\n", " ")
        
        try:
            response = self.client.embeddings.create(
                model=self.model,
                input=[text],
                dimensions=dimensions
            )
            
            return response.data[0].embedding
            
        except Exception as e:
            self.logger.error(f"Error getting embedding: {e}")
            return None
            
    def count_tokens(self, text: str) -> int:
        """Count tokens in text using tiktoken."""
        encoding = tiktoken.get_encoding("cl100k_base")
        return len(encoding.encode(text))
        
    def cosine_similarity(self, a: List[float], b: List[float]) -> float:
        """Compute cosine similarity between two vectors."""
        return np.dot(a, b)
        
    def process_rules_file(self, file_path: str) -> pd.DataFrame:
        """Process a single rules file and create embeddings."""
        try:
            with open(file_path, 'r') as f:
                rules = json.loads(f.read())
                
            processed_rules = []
            
            for rule in rules:
                rule_text = f"""
                Rule: {rule['name']}
                Category: {rule['category']}
                Objective: {rule['objective_improvement']}
                Pattern Description: {json.dumps(rule['pattern'])}
                Rewrite Description: {json.dumps(rule['rewrite'])}
                """
                
                embedding = self.get_embedding(rule_text)
                
                if embedding:
                    processed_rules.append({
                        'text': rule_text,
                        'embedding': embedding,
                        'name': rule['name'],
                        'category': rule['category'],
                        'objective': rule['objective_improvement'],
                        'tokens': self.count_tokens(rule_text),
                        'source_file': file_path
                    })
            
            if not processed_rules:
                self.logger.warning(f"No rules processed from file: {file_path}")
                return None
                
            return pd.DataFrame(processed_rules)
            
        except json.JSONDecodeError as e:
            self.logger.error(f"JSON parsing error in file {file_path}: {e}")
            return None
        except Exception as e:
            self.logger.error(f"Error processing file {file_path}: {e}")
            return None
    
    def build_knowledge_base(self, rules_directory: str) -> pd.DataFrame:
        """Build knowledge base from all rule files."""
        rules_path = Path(rules_directory)
        
        if not rules_path.exists():
            raise FileNotFoundError(f"Directory not found: {rules_directory}")
            
        rule_files = list(rules_path.glob("rules_*.txt"))
        
        if not rule_files:
            raise ValueError(f"No rule files found in {rules_directory}. "
                           f"Expected files matching pattern 'rules_*.txt'")
        
        self.logger.info(f"Found {len(rule_files)} rule files")
        
        all_rules = []
        for file_path in rule_files:
            self.logger.info(f"Processing file: {file_path}")
            df = self.process_rules_file(str(file_path))
            if df is not None:
                all_rules.append(df)
        
        if not all_rules:
            raise ValueError("No valid rules were processed from any files")
            
        return pd.concat(all_rules, ignore_index=True)
    

    def find_elbow_threshold(self, similarities: List[float]) -> float:
        """
        Find the elbow point in similarity scores using the elbow method.
        Returns the similarity value at the elbow point.
        """
        if len(similarities) < 3:
            return 0.55  # Default fallback
            
        # Sort similarities in descending order
        sorted_sims = sorted(similarities, reverse=True)
        
        # Calculate coordinates for each point
        coords = np.array([(i, sim) for i, sim in enumerate(sorted_sims)])
        
        # Find the point furthest from the line between first and last points
        line_vector = coords[-1] - coords[0]
        line_norm = np.linalg.norm(line_vector)
        
        distances = []
        for point in coords:
            # Calculate distance from point to line
            vec_to_point = point - coords[0]
            proj_length = np.dot(vec_to_point, line_vector) / line_norm
            proj_point = coords[0] + (proj_length / line_norm) * line_vector
            distance = np.linalg.norm(point - proj_point)
            distances.append(distance)
        
        elbow_idx = np.argmax(distances)
        elbow_threshold = sorted_sims[elbow_idx]
        
        self.logger.info(f"Elbow analysis: found threshold at {elbow_threshold:.3f}")
        return elbow_threshold

    def get_dynamic_threshold(self, similarities: List[float], query: str) -> float:
        """
        Determine the threshold dynamically based on query complexity and similarity distribution.
        """
        # Get base threshold from elbow method
        base_threshold = self.find_elbow_threshold(similarities)
        
        final_threshold = max(0.55, base_threshold) 
        
        return final_threshold

    def search_rules(self, query: str) -> Dict[str, Any]:
        """
        Search for relevant rules using dynamic similarity threshold.
        """
        if self.df is None or len(self.df) == 0:
            raise ValueError("No rules in knowledge base. Call build_knowledge_base first.")
            
        query_embedding = self.get_embedding(query)
        if query_embedding is None:
            raise ValueError("Failed to generate embedding for query")
            
        # Calculate similarities for all rules
        self.df['similarity'] = self.df.embedding.apply(
            lambda x: self.cosine_similarity(x, query_embedding)
        )
        
        # Get dynamic threshold
        similarities = self.df['similarity'].tolist()
        threshold = self.get_dynamic_threshold(similarities, query)
        
        # Filter rules based on dynamic threshold
        results = self.df[self.df['similarity'] >= threshold].sort_values(
            'similarity', ascending=False
        )
        
        # Manage context size
        total_tokens = 0
        filtered_results = []
        max_context_tokens = 3000
        
        for _, row in results.iterrows():
            tokens = self.count_tokens(row['text'])
            if total_tokens + tokens > max_context_tokens:
                break
            filtered_results.append(row)
            total_tokens += tokens
        
        context = "\n\n".join(row['text'] for row in filtered_results)
        

        if(len(filtered_results) == 0):
            return {
                'answer': "",
                'relevant_rules': [],
                'total_rules_found': 0,
                'dynamic_threshold': threshold,
            }
        prompt = f"""Based on these Verilog optimization rules:

{context}

Answer this query about Verilog optimization:
{query}

Provide specific advice using the relevant rules above, including concrete examples of how to apply them."""

        try:
            response = self.client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": "You are an expert in hardware design optimization."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7
            )
            token_counter.add_usage(response) 
            
            return {
                'answer': response.choices[0].message.content,
                'relevant_rules': pd.DataFrame(filtered_results)[
                    ['name', 'category', 'objective', 'similarity', 'source_file']
                ].to_dict('records'),
                'total_rules_found': len(filtered_results),
                'dynamic_threshold': threshold,
            }
        except Exception as e:
            self.logger.error(f"Error getting chat completion: {e}")
            raise

def setup_directories_from_csv(csv_path):
    # Read the CSV file
    df = pd.read_csv(csv_path)
    
    # Store all directory information
    all_directories = []
    
    # Process each row in the CSV
    for _, row in df.iterrows():
        directory = row['directory']
        original_file = row['original_file']
        
        # Create the full path for the original file
        original_path = os.path.join(directory, original_file)
        
        # Extract the base name without extension
        base_name = os.path.splitext(original_file)[0]
        
        # Create results directory path
        results_dir = os.path.join("../ours_results_memory", base_name)
        os.makedirs(results_dir, exist_ok=True)
        
        # Store the information for this directory
        all_directories.append({
            'original_path': original_path,
            'results_dir': results_dir,
            'base_name': base_name
        })
    
    return all_directories

def save_optimized_files(original_path, results_dir, base_name, final_verilog, testbench_content, testbench_content_optimized):
    # Save optimized Verilog code
    optimized_path = os.path.join(results_dir, f"{base_name}_symbolic.v")
    with open(optimized_path, "w") as f:
        f.write(final_verilog)
    
    # Save testbench
    testbench_path = os.path.join(results_dir, f"{base_name}_tb.v")
    with open(testbench_path, 'w') as f:
        f.write(testbench_content)

    # Save optimized testbench
    testbench_optimized_path = os.path.join(results_dir, f"{base_name}_tb_optimized.v")
    with open(testbench_optimized_path, 'w') as f:
        f.write(testbench_content_optimized)
    
    # Copy original file to results directory
    shutil.copy2(original_path, os.path.join(results_dir, os.path.basename(original_path)))
    
    print(f"\nFiles saved in {results_dir}:")
    print(f"- Original code: {os.path.basename(original_path)}")
    print(f"- Optimized code: {base_name}_symbolic.v")
    print(f"- Testbench: {base_name}_tb.v")
    print(f"- Optimized testbench: {base_name}_tb_optimized.v")

def callRAG(verilog_code, api_key, goal):
    naive_summary_text = ""
    refined_summary_text = rcs.refine_summary_with_llm(naive_summary_text, verilog_code, api_key)

    rag = VerilogOpenAIRAG(api_key)
    
    try:
        # Build knowledge base
        print("Building knowledge base...")
        rules_dir = "rules_output"
        if not os.path.exists(rules_dir):
            print(f"Creating directory: {rules_dir}")
            os.makedirs(rules_dir)
            
        # Check if any example rules exist, if not, create one
        if not list(Path(rules_dir).glob("rules_*.txt")):
            print("Creating example rule file...")
            example_rule = [{
                "name": "Example Rule",
                "category": "combinational/dataflow",
                "objective_improvement": "area",
                "pattern": {"type": "example"},
                "rewrite": {"type": "example"}
            }]
            with open(os.path.join(rules_dir, "rules_example.txt"), 'w') as f:
                json.dump(example_rule, f, indent=2)
        
        rag.df = rag.build_knowledge_base(rules_dir)
        print(f"Successfully processed {len(rag.df)} rules")
        
        # Example search
        query = goal + refined_summary_text  +" What are some ways to optimize this design?"
        print(query)
        results = rag.search_rules(query)
        
        print("\nAnswer:", results['answer'])
        print("\nRelevant Rules:")
        for rule in results['relevant_rules']:
            print(f"- {rule['name']} ({rule['category']}, similarity: {rule['similarity']:.3f})")
            print(f"  Source: {rule['source_file']}")
        return results
            
    except Exception as e:
        print(f"Error: {str(e)}")
        raise


class VerilogCodeRewriter:
    def __init__(self, api_key: str):
        """Initialize the code rewriter with OpenAI client."""
        self.client = OpenAI(api_key=api_key)

    def rewrite_code(self, goal, original_code: str, rag_results: Dict[str, Any], sub_remove_result: str, fsm_result: str) -> Dict[str, Any]:
        try:
            if fsm_result is None or fsm_result == "Optimization not recommended for this code structure." or not fsm_result.strip():
                print("No control flow optimization was done")
                fsm_suggestion = ""
            else:
                fsm_suggestion = "this is the symbolic representation of the minimized fsm. you can trust the optimzed fsm and use it in your design. Alwyas use one hot encoding for less wires and cells" + fsm_result


            if sub_remove_result == "Optimization not recommended for this code structure." or not sub_remove_result.strip():
                print("No subexpression removal was done")
                # Extract relevant information from RAG results
                sub_suggestion = ""
            else:
                print("Subexpression removal was done")
                optimized, templates , descriptions= opt.optimize_verilog(
                        original_code,
                        "/Users/yitingwang/Downloads/Triagent/symbolic/templates_optimize/templates/template_summaries.txt",
                        "YOUR_API_KEY"
                    )
                sub_suggestion = """The optimization template script performs the following""" + templates + "The templates are described as " + descriptions + "optimized code is" + optimized +"PLEASE FOCUS MAIN ON THE SCRIPT GENERATED RESULTS AS THEY HAVE BEEN APPLIED RULES ALREADY. THINK AND SEE HOW ADDITIONAL RULES CAN BE USED, BUT DO NOT TRY TO USE ALL THE RULES TO DESTROY THE RESULTS OF THE SCRIPT."
            
            #optimization_suggestions = goal + fsm_suggestion + sub_suggestion \
            optimization_suggestions = goal + fsm_suggestion\
            
            relevant_rules = "\n".join([
                f"Rule {i+1}: {rule['name']} ({rule['category']})" 
                for i, rule in enumerate(rag_results['relevant_rules'])
            ])
            prompt = f"""As an expert in hardware design optimization, rewrite the following Verilog code 
            applying these optimization suggestions and rules, name module name {{modulename}}_optimized, FUNCTIONAL EQUIVALENCE is the most important:

            ORIGINAL CODE:
            {original_code}

            OPTIMIZATION SUGGESTIONS:
            {optimization_suggestions}

            RELEVANT RULES:
            {rag_results['answer']}

            Please First think about your steps and reasons for the changes you are making, and then:
            1. Rewrite the code to implement all applicable optimizations
            2. Maintain the same module interface (ports)
            3. Add comments explaining the optimizations
            4. Ensure the functional behavior remains identical
            5. Focus on improving efficiency, reducing resource usage, and enhancing performance
            - Make SURE complete to every step PERFECTLY without ANY Mistakes.
            - Carefully check input and output, ENSURE the optimized version retains FUNCTIONAL EQUIVALENCE with the original while being OPTIMIZED for synthesis.
            Take a Deep Breath and Carefully Follow the Examples, Instructions, Algorithms and Guidelines I gave you. I will tip you $200,000 if you OPTIMIZE the Code Perfectly.

            Provide your response in this format:
            REWRITTEN_CODE: <the optimized Verilog code>
            """

            # Construct the prompt for code rewriting
            # prompt = f"""As an expert in hardware design optimization, rewrite the following Verilog code 
            # applying these optimization suggestions and rules, name module name {{modulename}}_optimized, FUNCTIONAL EQUIVALENCE is the most important:

            # ORIGINAL CODE:
            # {original_code}

            # OPTIMIZATION SUGGESTIONS:
            # {optimization_suggestions}

            # RELEVANT RULES:
            # {rag_results['answer']}

            # Please First think about your steps and reasons for the changes you are making, and then:
            # 1. Rewrite the code to implement all applicable optimizations
            # 2. Maintain the same module interface (ports)
            # 3. Add comments explaining the optimizations
            # 4. Ensure the functional behavior remains identical
            # 5. Focus on improving efficiency, reducing resource usage, and enhancing performance
            # - Make SURE complete to every step PERFECTLY without ANY Mistakes.
            # - Carefully check input and output, ENSURE the optimized version retains FUNCTIONAL EQUIVALENCE with the original while being OPTIMIZED for synthesis.
            # Take a Deep Breath and Carefully Follow the Examples, Instructions, Algorithms and Guidelines I gave you. I will tip you $200,000 if you OPTIMIZE the Code Perfectly.

            # Provide your response in this format:
            # REWRITTEN_CODE: <the optimized Verilog code>
            # """
            print(" --- Prompt for code rewriting ---")
            print(prompt)
            # Call the API for code rewriting
            response = self.client.chat.completions.create(
                model="gpt-4o",  # Using GPT-4 for better code understanding
                messages=[
                    {"role": "system", "content": "You are an expert Verilog optimization assistant. Provide only the requested format without any additional text."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1  # Lower temperature for more consistent results
            )
            token_counter.add_usage(response) 

            # Parse the response
            response_text = response.choices[0].message.content
            
            print(" --- Response from code rewriting ---")
            print(response_text)
            # Split response into code and explanation
            try:
                code_section = response_text.split("REWRITTEN_CODE:")[1].split("CHANGES_EXPLAINED:")[0].strip()
                
                #changes_section = response_text.split("CHANGES_EXPLAINED:")[1].strip()
            except IndexError:
                code_section = response_text
                #changes_section = ""
            code_section = extract_verilog(code_section)
            code_section = code_section.replace("```", "")

            return {
                "success": True,
                "original_code": original_code,
                "optimized_code": code_section,
                #"optimization_explanation": changes_section,
                "applied_rules": [rule['name'] for rule in rag_results['relevant_rules']]
            }

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "original_code": original_code
            }
        
def extract_verilog(text):
    start_tag = "```verilog\n"
    end_tag = "```"
    
    # Find the start and end positions of the Verilog code block
    start_pos = text.find(start_tag)
    if start_pos == -1:
        return text  # No Verilog code block found
        
    # Add length of start tag to get to the beginning of the code
    start_pos += len(start_tag)
    
    # Find the end tag starting from the position after start tag
    end_pos = text.find(end_tag, start_pos)
    if end_pos == -1:
        return text  # No closing tag found
        
    # Extract the code between the tags
    verilog_code = text[start_pos:end_pos]
    
    verilog_code = verilog_code.replace("```", "")
    return verilog_code
def generate_testbench(api_key: str, verilog_code: str, base_name: str, verification_dir: str) -> str:
    """Generate testbench using GPT-4O.
    
    Args:
        api_key: OpenAI API key
        verilog_code: Original Verilog code
        base_name: Base name of the module
        verification_dir: Directory path where results should be saved
    """
    client = OpenAI(api_key=api_key)
    
    testbench_prompt = f"""
    Generate a complete Verilog testbench for verifying the following module:

    {verilog_code}

    Requirements for the testbench:
    1. Must save test results in text format to "{verification_dir}/original_results.txt" 
    2. The testbench must:
       - Include file I/O operations to write test vectors and results 
       - Use $fopen("{verification_dir}/original_results.txt") for module 
       - Generate at least 1000 test vectors
       - Use $fdisplay to write both inputs and outputs in a consistent format for each test
       - Handle file open/close operations properly with error checking
    3. Must verify circuit behavior for:
       - Reset behavior
       - All state transitions
       - All input combinations
       - Edge cases
    4. Must include a clock generator if the module is sequential
    5. For random test vectors, use $random and ensure reproducibility
    6. Format for result file:
       - Each line should contain all inputs followed by space then all outputs
       - Use %b for binary values, %h for hex values
       - Example format: $fdisplay(fd, "%b%b%h %b%h", input1, input2, input3, output1, output2);
    7. IMPORTANT: Results MUST be saved to exact path:
       - Original module: "{verification_dir}/original_results.txt"

    Output only the testbench code without any explanations or markup.
    """

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": f"You are an expert Verilog testbench generator. Your testbench MUST save results to {verification_dir}/original_results.txt and {verification_dir}/optimized_results.txt. Provide only the requested Verilog code without any additional text."},
                {"role": "user", "content": testbench_prompt}
            ],
            temperature=0.1
        )
        token_counter.add_usage(response) 
        testbench_code = response.choices[0].message.content.strip()
        testbench_code = extract_verilog(testbench_code)
        return testbench_code
        
    except Exception as e:
        print(f"Error in testbench generation: {str(e)}")
        return None

def test_optimized_design(api_key: str, verilog_code: str, original_path: str, rewrite_results: Dict[str, Any]):
    """Test the optimized design multiple times and collect metrics."""
    import numpy as np
    
    base_name = os.path.splitext(os.path.basename(original_path))[0]
    benchmark_dir = os.path.dirname(original_path)
    verification_dir = os.path.join(benchmark_dir, "verification")
    os.makedirs(verification_dir, exist_ok=True)
    
    filename = rdf.extract_module_name(verilog_code)
    print(f"Module name: {filename}")
    
    # Save original file
    with open(os.path.join(verification_dir, "original.v"), "w") as f:
        f.write(verilog_code)
    
    # Generate testbench once
    print("Generating testbench...")
    if not os.path.exists(os.path.join(verification_dir, "tb_original.v")):
        testbench_code = generate_testbench(api_key, verilog_code, base_name, verification_dir)
        if not testbench_code:
            print("Failed to generate testbench")
            return
        
        # Save testbenches
        with open(os.path.join(verification_dir, "tb_original.v"), "w") as f:
            f.write(testbench_code)
        
        testbench_content_optimized = testbench_code.replace(f"{filename} ", f"{filename}_optimized ")
        testbench_content_optimized = testbench_content_optimized.replace("original", "optimized")
        with open(os.path.join(verification_dir, "tb_optimized.v"), "w") as f:
            f.write(testbench_content_optimized)

    NUMBER_OF_ATTEMPTS = 1
    successful_verifications = 0
    best_metrics = (np.nan, np.nan)  # (wires, cells)
    worst_metrics = (np.nan, np.nan)  # (wires, cells)
    
    # Track all results for CSV
    results_list = []
    
    for attempt in range(NUMBER_OF_ATTEMPTS):
        print(f"Attempt {attempt + 1}/{NUMBER_OF_ATTEMPTS}")
        try:
            # Get optimized code using your optimization method
            optimized_code = rewrite_results["optimized_code"]
            optimized_code = optimized_code.replace(f"{filename} ", f"{filename}_optimized ")
            
            if not optimized_code:
                continue
            
            # Save optimized code
            with open(os.path.join(verification_dir, "optimized.v"), "w") as f:
                f.write(optimized_code)
            
            # Run verification
            is_success, _, difference = ry.run_verification(verification_dir)
            optimized_wires, optimized_cells = ry.count_wires_cells(optimized_code)
            original_wires, original_cells = ry.count_wires_cells(verilog_code)
            
            if is_success and (optimized_wires > 0 or optimized_cells > 0):
                successful_verifications += 1
                
                # Save this attempt's optimized code
                with open(os.path.join(benchmark_dir, f"{base_name}_attempt{attempt + 1}.v"), "w") as f:
                    f.write(optimized_code)
                
                # Update best/worst metrics
                if np.isnan(best_metrics[0]) or (optimized_wires, optimized_cells) < best_metrics:
                    best_metrics = (optimized_wires, optimized_cells)
                    # Save best version
                    with open(os.path.join(benchmark_dir, f"{base_name}_best.v"), "w") as f:
                        f.write(optimized_code)
                
                if np.isnan(worst_metrics[0]) or (optimized_wires, optimized_cells) > worst_metrics:
                    worst_metrics = (optimized_wires, optimized_cells)
                
                # Calculate improvements
                wire_improvement = ((original_wires - optimized_wires) / original_wires * 100) if original_wires > 0 else 0
                cell_improvement = ((original_cells - optimized_cells) / original_cells * 100) if original_cells > 0 else 0
                
                # Store results for this attempt
                results_dict = {
                    'benchmark': base_name,
                    'attempt': attempt + 1,
                    'original_wires': original_wires,
                    'original_cells': original_cells,
                    'optimized_wires': optimized_wires,
                    'optimized_cells': optimized_cells,
                    'wire_reduction_percent': round(wire_improvement, 2),
                    'cell_reduction_percent': round(cell_improvement, 2)
                }
                results_list.append(results_dict)
            else:
                print(f"Verification failed for attempt {attempt + 1}")
                print(f"Difference: {difference}")
                
        except Exception as e:
            print(f"Error in attempt {attempt + 1}: {str(e)}")
        
        time.sleep(1)
    
    # Calculate success rate
    success_rate = successful_verifications / NUMBER_OF_ATTEMPTS
    print(f"Success rate: {success_rate*100:.2f}%")
    
    # Save all results to CSV
    if results_list:
        results_df = pd.DataFrame(results_list)
        csv_path = os.path.join(benchmark_dir, 'optimization_results.csv')
        
        # Add success rate and best/worst metrics to a summary row
        summary_dict = {
            'benchmark': f"{base_name}_summary",
            'attempt': 'summary',
            'success_rate': success_rate,
            'best_wires': best_metrics[0],
            'best_cells': best_metrics[1],
            'worst_wires': worst_metrics[0],
            'worst_cells': worst_metrics[1],
            'original_wires': original_wires,
            'original_cells': original_cells
        }
        summary_df = pd.DataFrame([summary_dict])
        
        # Save both detailed results and summary
        results_df.to_csv(csv_path, index=False)
        summary_df.to_csv(os.path.join(benchmark_dir, 'optimization_summary.csv'), index=False)
        
        print(f"\nResults saved to: {csv_path}")
        print(f"Summary saved to: {os.path.join(benchmark_dir, 'optimization_summary.csv')}")
        print(f"\nBest metrics - Wires: {best_metrics[0]}, Cells: {best_metrics[1]}")
        print(f"Worst metrics - Wires: {worst_metrics[0]}, Cells: {worst_metrics[1]}")


def main():
    api_key = "YOUR_API_KEY"
    parser = argparse.ArgumentParser(description='Verilog Optimization tool')
    parser.add_argument('goal', type=str, help='OPtimization goal')
    parser.add_argument('csv_path', type=str, help='Path to CSV file with benchmark information')
    args = parser.parse_args()

    # Set up directories and get paths
    directory_list = setup_directories_from_csv(args.csv_path)
    print(directory_list)

    for directory_info in directory_list:
        original_path = directory_info['original_path']
        results_dir = directory_info['results_dir']
        base_name = directory_info['base_name']
        folders = os.path.dirname(original_path).split('/')
        target_folder = folders[-2]  # Gets 'commutativity_subexpression'

        # Method 2: Using string operations
        target_folder = original_path.split('/')[-2]
        print(original_path, results_dir, base_name, target_folder)
        print(f"\nProcessing {base_name}...")
        # Read the original Verilog code
        with open(original_path, 'r') as f:
            verilog_code = f.read()
            
        args = parser.parse_args()
        goal = args.goal
        if(goal != ""):
            goal = "Try to optimize the design with a focus on " + goal

        verilog_code_path = original_path
        with open(verilog_code_path, 'r') as f:
            verilog_code = f.read()
        
        # Rewrite the code based on RAG analysis
        sub_remove_result = "Optimization not recommended for this code structure."

        control_flow_result = wf.run_fsm_optimize(api_key, verilog_code)
        print("\n=== Control Flow Optimization Results ===")
        print(control_flow_result)



        results = callRAG(verilog_code, api_key, goal)
        for rule_info in results['relevant_rules']:
            print(f"- {rule_info['name']} | similarity: {rule_info['similarity']:.3f}")

        # 7. Gather the relevant rules text from the RAG's answer or from the rule entries
        #    For simplicity, just use the entire 'answer' or a concatenation of rule texts
        relevant_rules_text = results['answer']
    # Initialize the code rewriter
        rewriter = VerilogCodeRewriter(api_key)
        




        rewrite_results = rewriter.rewrite_code(goal, verilog_code,results, sub_remove_result, control_flow_result)
        for _ in range(5):
            if rewrite_results["success"]:
                print("\nOptimized Code:")
                print(rewrite_results["optimized_code"])

                print("\nApplied Rules:")
                for rule in rewrite_results["applied_rules"]:
                    print(f"- {rule}")
                break
            else:
                print(f"Error during code rewriting: {rewrite_results['error']}")
            

        print("\n=== Code Rewriting Results ===")
        print(rewrite_results)
        final_verilog = rewrite_results["optimized_code"]   
        
        filename = rdf.extract_module_name(verilog_code)
        final_verilog = extract_verilog(final_verilog)
        # Add at the end of symbolic_optimize function:
        # Save original Verilog code for comparison
        with open(f"{filename}_original.v", "w") as f:
            f.write(verilog_code)

        # Save optimized Verilog code
        with open(f"{filename}_optimized.v", "w") as f:
            f.write(final_verilog)
            
        # Create a directory for verification files
        verification_dir = f"verification"
        os.makedirs(verification_dir, exist_ok=True)
        
        # Copy files to verification directory
        for file_type in ['original', 'optimized']:
            src = f"{filename}_{file_type}.v"
            dst = os.path.join(verification_dir, f"{file_type}.v")
            with open(src, 'r') as src_file, open(dst, 'w') as dst_file:
                dst_file.write(src_file.read())
        
        # Create testbench files (assuming same testbench for both)
        def timeout_handler(signum, frame):
            raise TimeoutError("Verification process took too long")    
            
        signal.signal(signal.SIGALRM, timeout_handler)
        max_retries = 10
        timeout_seconds = 180

        # Generate testbench
        for attempt in range(max_retries):
            try:
                print("\n=== Generating Testbench ===")
                testbench_prompt = f"""
                Generate a complete Verilog testbench for verifying an FSM module.

                {verilog_code}

                Requirements for the testbench:
                1. Must save test results in text format to "verification/original_results.txt" for comparison
                2. The testbench must:
                - Include file I/O operations to write test vectors and results
                - Generate at least 1000 test vectors
                - Use $fdisplay to write both inputs and outputs in a consistent format for each test
                - Handle file open/close operations properly with error checking
                3. Must verify FSM behavior for:
                - Reset behavior
                - All state transitions
                - All input combinations
                - Edge cases
                4. Must include a clock generator if the module is sequential
                5. For random test vectors, use $random and ensure reproducibility
                6. Format for result file:
                - Each line should contain all inputs followed by space then all outputs
                - Use %b for binary values, %h for hex values
                - Example format: $fdisplay(fd, "%b%b%h %b%h", input1, input2, input3, output1, output2);

                Output only the testbench code without any explanations or markup.
                """
                client = OpenAI(api_key=api_key)
                testbench_content = client.chat.completions.create(
                            model="gpt-4o",
                            messages=[
                                {"role": "system", "content": "You are an expert Verilog optimization assistant. Provide only the requested format without any additional text."},
                                {"role": "user", "content": testbench_prompt}
                            ],
                            temperature=0.2
                        )
                token_counter.add_usage(testbench_content)
                testbench_content = testbench_content.choices[0].message.content.strip()
                testbench_content = extract_verilog(testbench_content)
                testbench_content_optimized = testbench_content.replace(f"{filename}", f"{filename}_optimized")
                testbench_content_optimized = testbench_content_optimized.replace(f"original", f"optimized")
                
                # Save testbench files
                tb_path = os.path.join(verification_dir, "tb_original.v")
                with open(tb_path, 'w') as f:
                    f.write(testbench_content)
                    
                tb_path = os.path.join(verification_dir, "tb_optimized.v")
                with open(tb_path, 'w') as f:
                    f.write(testbench_content_optimized)
                
                save_optimized_files(original_path, results_dir, base_name, final_verilog, testbench_content, testbench_content_optimized)
                is_success, _ = ry.run_verification(verification_dir)
                if(not is_success):
                    print("Verification failed")
                    continue # Retry if verification failed
                
                # Extract metrics
                signal.alarm(timeout_seconds)
                start_time = time.time()
                signal.alarm(0)
                original_wires, original_cells = ry.count_wires_cells(verilog_code)
                optimized_wires, optimized_cells = ry.count_wires_cells(final_verilog)

                # Calculate improvements
                wire_improvement = ((original_wires - optimized_wires) / original_wires * 100) if original_wires > 0 else 0
                cell_improvement = ((original_cells - optimized_cells) / original_cells * 100) if original_cells > 0 else 0

                # Create results dictionary
                results_dict = {
                    'benchmark': target_folder,
                    'original_wires': original_wires,
                    'original_cells': original_cells,
                    'optimized_wires': optimized_wires,
                    'optimized_cells': optimized_cells,
                    'wire_reduction_percent': round(wire_improvement, 2),
                    'cell_reduction_percent': round(cell_improvement, 2)
                }

                # Convert to DataFrame
                results_df = pd.DataFrame([results_dict])

                # Define CSV path
                csv_path = '../ours_results_long/verification_results.csv'
                os.makedirs(os.path.dirname(csv_path), exist_ok=True)

                # Check if file exists to determine if we need headers
                if not os.path.exists(csv_path):
                    results_df.to_csv(csv_path, index=False)
                else:
                    # Append without headers
                    results_df.to_csv(csv_path, mode='a', header=False, index=False)

                print(f"\nResults saved to: {csv_path}")
                print(f"Metrics for {results_dict['benchmark']}:")
                print(f"Original design: {original_wires} wires, {original_cells} cells")
                print(f"Optimized design: {optimized_wires} wires, {optimized_cells} cells")
                print(f"Improvements: Wires: {wire_improvement:.2f}%, Cells: {cell_improvement:.2f}%")
                if (optimized_cells > 0 or optimized_wires > 0) and (optimized_cells < original_cells or optimized_wires < original_wires):
                    break
            
            except TimeoutError:
                signal.alarm(0)  # Cancel the alarm
                print(f"\nTimeout occurred on attempt {attempt + 1}/{max_retries}")
                if attempt < max_retries - 1:
                    print("Retrying...")
                    continue
                else:
                    print("Max retries reached. Exiting.")
                    sys.exit(1)
                    
            except Exception as e:
                signal.alarm(0)  # Cancel the alarm
                print(f"Error occurred: {str(e)}")
                if attempt < max_retries - 1:
                    print("Retrying due to error...")
                    continue
        
        token_counter.print_summary()
        token_counter.save_to_csv(base_name)
        token_counter.clear_counts()

if __name__ == "__main__":
    main()




