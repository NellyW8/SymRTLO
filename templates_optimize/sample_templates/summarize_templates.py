import os
import json
import openai

def summarize_template(template_file: str) -> dict:
    """
    Read a template file and use ChatGPT to generate a standardized summary.
    
    Args:
        template_file (str): Path to the template Python file
        
    Returns:
        dict: Template summary in standardized format
    """
    # Read the template file
    with open(template_file, 'r') as f:
        code = f.read()
    
    # Construct prompt for ChatGPT
    prompt = f"""Please analyze this optimization template code and provide a summary in the following JSON format, you can provide multiple JSON objects if needed if the template does multiple things,try to be as specific about the rules and transformations as possible:
    {{
        "isTemplate": true,#this is always true
        "name": "TemplateName",
        "pattern": {{
            "description": "Pattern this template identifies"
        }},
        "doNotUse": {{"description": "When not to use this template, what operations it might break"}},
        "rewrite": {{
            "description": "How this template transforms the code"
        }},
            "category": "memory", # or MUX, dataflow, or control flow",
            "objective_improvement": "area", # or "power", "delay", "area,power", "area,delay", "power,delay", "area,power,delay"
            "template_guidance": "Explain how this rule in template was implemented"
            "function_name": "TemplateName"
    }}

    Name and function_name should be the same, it should be the name of the function in the template code.
    Here is the template code to analyze:
    {code}
    
    Provide only the JSON output, no additional text.
    """
    
    # Call ChatGPT API
    client = openai.Client(api_key="YOUR_API_KEY")
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": "You are an expert in hardware design rule extraction. Output only raw JSON arrays with no markdown formatting or code block markers."},
            {"role": "user", "content": prompt}
        ],
        temperature=0.2,
        max_tokens=3000
    )
    # Parse the response into JSON
    try:
        summary = json.loads(response.choices[0].message.content)
    except json.JSONDecodeError:
        print(f"Error parsing response for {template_file}")
        return None
        
    return summary

def summarize_all_templates(template_dir: str) -> list:
    """
    Summarize all template files in a directory.
    
    Args:
        template_dir (str): Directory containing template files
        
    Returns:
        list: List of template summaries
    """
    summaries = []
    template_files = [
        'flattening.py',
        'commonSub.py',
        'expressionPattern.py',
        'criticalPath.py',
        'tempremove.py',
        'DeadCode.py',
        'multiplyConstant.py',
        'loopFusion.py',
        'constantFolding.py'
    ]
    
    for filename in template_files:
        filepath = os.path.join(template_dir, filename)
        if os.path.exists(filepath):
            summary = summarize_template(filepath)
            if summary:
                summaries.append(summary)
    
    return summaries

def save_summaries(summaries: list, output_file: str):
    """
    Save template summaries to a JSON file.
    
    Args:
        summaries (list): List of template summaries
        output_file (str): Output JSON file path
    """
    with open(output_file, 'w') as f:
        json.dump(summaries, f, indent=2)

if __name__ == "__main__":
    
    # Directory containing template files
    template_dir = "./"
    
    # Get summaries for all templates
    summaries = summarize_all_templates(template_dir)
    
    # Save summaries to file
    save_summaries(summaries, "template_summaries.json")