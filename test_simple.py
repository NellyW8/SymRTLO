#!/usr/bin/env python3
import sys
sys.path.append('/Users/yitingwang/Downloads/SymRTLO_final')

# Test if imports work
try:
    from openai import OpenAI
    print("✓ OpenAI import successful")
except ImportError as e:
    print(f"✗ OpenAI import failed: {e}")
    
try:
    import tiktoken
    print("✓ tiktoken import successful")
except ImportError as e:
    print(f"✗ tiktoken import failed: {e}")

try:
    import numpy as np
    print("✓ numpy import successful")
except ImportError as e:
    print(f"✗ numpy import failed: {e}")

try:
    import pandas as pd
    print("✓ pandas import successful")
except ImportError as e:
    print(f"✗ pandas import failed: {e}")

# Test OpenAI client initialization
try:
    client = OpenAI(api_key="sk-test")
    print("✓ OpenAI client initialization successful")
except Exception as e:
    print(f"✗ OpenAI client initialization failed: {e}")