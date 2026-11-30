"""Sandboxed execution of LLM-generated controller code."""
import sys
from io import StringIO
from typing import Callable, Optional


class CodeSandbox:
    """Execute controller code safely with constraints."""
    
    def __init__(self):
        self.safe_imports = {
            'math', 'numpy', 'min', 'max', 'sum', 'len', 'list', 'range'
        }
    
    def validate_code(self, code: str) -> tuple[bool, str]:
        """Pre-execution validation."""
        # Check 1: Syntax
        try:
            compile(code, '<generated>', 'exec')
        except SyntaxError as e:
            return False, f"Syntax error: {e}"
        
        # Check 2: Dangerous patterns
        dangerous = ['import os', 'import sys', 'eval(', 'exec(', 
                    '__import__', 'open(', 'socket', 'subprocess']
        for pattern in dangerous:
            if pattern in code:
                return False, f"Unsafe pattern detected: {pattern}"
        
        # Check 3: Function signature
        if 'def balance_controller' not in code:
            return False, "Must define balance_controller() function"
        
        return True, "Valid"
    
    def execute_code(self, code: str) -> Optional[Callable]:
        """Execute code and return the function."""
        # Validate first
        valid, msg = self.validate_code(code)
        if not valid:
            raise ValueError(f"Code validation failed: {msg}")
        
        # Execute in controlled namespace
        namespace = {
            'min': min, 'max': max, 'sum': sum, 'len': len, 'range': range,
            'list': list, '__builtins__': {},  # Empty builtins for safety
        }
        
        try:
            exec(code, namespace)
            return namespace.get('balance_controller')
        except Exception as e:
            raise RuntimeError(f"Code execution error: {e}")
    
    def test_function(self, func: Callable, test_inputs: dict) -> dict:
        """Test the function with known inputs."""
        try:
            result = func(
                soc=test_inputs['soc'],
                mean_soc=test_inputs['mean_soc'],
                max_current=test_inputs['max_current']
            )
            
            # Validate outputs
            if not isinstance(result, list):
                raise ValueError("Must return list of currents")
            
            if len(result) != len(test_inputs['soc']):
                raise ValueError("Output length must match input SOC length")
            
            if any(c < 0 for c in result):
                raise ValueError("Currents cannot be negative")
            
            if any(c > test_inputs['max_current'] for c in result):
                raise ValueError(f"Current exceeds max ({test_inputs['max_current']})")
            
            return {'success': True, 'output': result}
        
        except Exception as e:
            return {'success': False, 'error': str(e)}


# Example usage and testing
if __name__ == '__main__':
    sandbox = CodeSandbox()
    
    # Sample LLM-generated code
    generated_code = """
def balance_controller(soc, mean_soc, max_current):
    gain = 300
    return [min(gain * (s - mean_soc), max_current) if s > mean_soc else 0
            for s in soc]
"""
    
    print("Testing Code Sandbox")
    print("=" * 60)
    
    # Test 1: Validate code
    print("\n[Test 1] Code Validation:")
    valid, msg = sandbox.validate_code(generated_code)
    print(f"  Valid: {valid}")
    print(f"  Message: {msg}")
    
    # Test 2: Execute code
    print("\n[Test 2] Code Execution:")
    try:
        func = sandbox.execute_code(generated_code)
        print(f"  ✅ Code executed successfully")
        print(f"  Function: {func.__name__}")
    except Exception as e:
        print(f"  ❌ Execution failed: {e}")
        sys.exit(1)
    
    # Test 3: Test function
    print("\n[Test 3] Function Testing:")
    test_result = sandbox.test_function(func, {
        'soc': [0.90, 0.78, 0.86, 0.81],
        'mean_soc': 0.8375,
        'max_current': 3.0
    })
    
    if test_result['success']:
        print(f"  ✅ Test passed")
        print(f"  Input SOC:  [0.90, 0.78, 0.86, 0.81]")
        print(f"  Mean SOC:   0.8375")
        print(f"  Max current: 3.0A")
        print(f"  Output:     {[f'{x:.2f}' for x in test_result['output']]}")
    else:
        print(f"  ❌ Test failed: {test_result['error']}")
        sys.exit(1)
    
    # Test 4: Reject dangerous code
    print("\n[Test 4] Safety Validation (reject dangerous code):")
    dangerous_code = """
def balance_controller(soc, mean_soc, max_current):
    import os
    return [0, 0, 0, 0]
"""
    valid, msg = sandbox.validate_code(dangerous_code)
    if not valid:
        print(f"  ✅ Correctly rejected dangerous code")
        print(f"  Reason: {msg}")
    else:
        print(f"  ❌ Failed to reject dangerous code!")
        sys.exit(1)
    
    print("\n" + "=" * 60)
    print("✅ All tests passed!")
