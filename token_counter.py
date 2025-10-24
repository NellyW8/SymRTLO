import os
import csv
from datetime import datetime


class SimpleTokenCounter:
    _instance = None
    
    @classmethod
    def get_instance(cls):
        """Get or create the singleton instance"""
        if cls._instance is None:
            cls._instance = SimpleTokenCounter()
        return cls._instance
    
    def __init__(self):
        self.clear_counts()
    
    def clear_counts(self):
        """Reset all counters to zero."""
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.total_tokens = 0
        self.api_calls = 0
    
    def add_usage(self, response):
        """Add token usage from an API response."""
        if hasattr(response, 'usage'):
            self.total_prompt_tokens += response.usage.prompt_tokens
            self.total_completion_tokens += response.usage.completion_tokens
            self.total_tokens += response.usage.total_tokens
            self.api_calls += 1
            print(f"API call: +{response.usage.total_tokens} tokens")
            # Debug print to verify counter is working
            print(f"Counter state: calls={self.api_calls}, total={self.total_tokens}")
    
    def print_summary(self):
        """Print a summary of token usage."""
        print("\n=== Token Usage Summary ===")
        print(f"Total API Calls: {self.api_calls}")
        print(f"Total Prompt Tokens: {self.total_prompt_tokens}")
        print(f"Total Completion Tokens: {self.total_completion_tokens}")
        print(f"Total Tokens: {self.total_tokens}")
        print(f"Estimated Cost (GPT-4o): ${(self.total_prompt_tokens * 0.00001 + self.total_completion_tokens * 0.00003):.2f}")
    
    def save_to_csv(self, file_name, output_dir='token_usage_2'):
        """
        Save the token usage stats to a CSV file.
        
        Args:
            file_name: Name of the file/circuit being processed (used in CSV filename)
            output_dir: Directory to save CSV files (will be created if it doesn't exist)
        """
        # Create output directory if it doesn't exist
        os.makedirs(output_dir, exist_ok=True)
        
        # Calculate estimated cost
        estimated_cost = (self.total_prompt_tokens * 0.00001 + 
                          self.total_completion_tokens * 0.00003)
        
        # Prepare data
        data = {
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'file_name': file_name,
            'api_calls': self.api_calls,
            'prompt_tokens': self.total_prompt_tokens,
            'completion_tokens': self.total_completion_tokens,
            'total_tokens': self.total_tokens,
            'estimated_cost': round(estimated_cost, 4)
        }
        
        # Also append to a master CSV with all files
        master_csv = os.path.join(output_dir, "all_files_token_usage.csv")
        file_exists = os.path.isfile(master_csv)
        with open(master_csv, 'a', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=data.keys())
            if not file_exists:
                writer.writeheader()
            writer.writerow(data)
        
        print(f"\nToken usage for {file_name} saved to:")
        print(f"- Master file: {master_csv}")
        
        return data
    
token_counter = SimpleTokenCounter().get_instance()
