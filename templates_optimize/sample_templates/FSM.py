from typing import Dict, List, Set, Tuple, Optional
from pyverilog.vparser.ast import Node, Always, Case, Block, IfStatement
from pyverilog.vparser.ast import Identifier, Constant, Value
import pyverilog.vparser.ast as vast
from copy import deepcopy
from ..baseTemplate import BaseTemplate

class FSMMinimizationTemplate(BaseTemplate):
    """Template for minimizing Finite State Machines in Verilog code.
    
    This template identifies FSM patterns in the AST and applies state minimization
    techniques to reduce the number of states while preserving functionality.
    """
    
    def __init__(self):
        super().__init__("FSM Minimization")
        self.state_var = None
        self.next_state_var = None
        self.output_vars = set()
        self.states = set()
        self.transitions = {}
        self.state_encoding = {}
    
    def can_apply(self, node: Node) -> bool:
        """Check if the node represents an FSM that can be minimized.
        
        Args:
            node: The AST node to check
            
        Returns:
            bool: True if the node is an FSM that can be minimized
        """
        if not isinstance(node, Always):
            return False
            
        # Try to identify state variable and transitions
        success = self._extract_fsm_info(node)
        return success and len(self.states) > 1
    
    def _extract_fsm_info(self, node: Node) -> bool:
        """Extract FSM information from the AST node.
        
        Args:
            node: The AST node containing FSM logic
            
        Returns:
            bool: True if valid FSM information was extracted
        """
        try:
            # Find state register
            state_reg = self._find_state_register(node)
            if not state_reg:
                return False
                
            self.state_var = state_reg.name
            self.next_state_var = f"next_{self.state_var}"
            
            # Extract states and transitions from case statement
            case_node = self._find_case_statement(node)
            if not case_node:
                return False
                
            self._extract_states_and_transitions(case_node)
            return len(self.states) > 0 and len(self.transitions) > 0
            
        except Exception:
            return False
    
    def _find_state_register(self, node: Node) -> Optional[Identifier]:
        """Find the state register in always block.
        
        Args:
            node: Always block node
            
        Returns:
            Optional[Identifier]: State register identifier if found
        """
        if isinstance(node.statement, Block):
            for item in node.statement.statements:
                if isinstance(item, IfStatement):
                    # Look for state assignment in if statement
                    return self._extract_state_reg(item)
        return None
    
    def _extract_state_reg(self, if_node: IfStatement) -> Optional[Identifier]:
        """Extract state register from if statement.
        
        Args:
            if_node: If statement node
            
        Returns:
            Optional[Identifier]: State register identifier if found
        """
        if isinstance(if_node.true_statement, Block):
            for stmt in if_node.true_statement.statements:
                if isinstance(stmt.left, Identifier) and isinstance(stmt.right, Identifier):
                    # Found potential state assignment
                    return stmt.left
        return None
    
    def _find_case_statement(self, node: Node) -> Optional[Case]:
        """Find the case statement containing FSM logic.
        
        Args:
            node: AST node to search
            
        Returns:
            Optional[Case]: Case statement if found
        """
        if isinstance(node.statement, Block):
            for item in node.statement.statements:
                if isinstance(item, Case):
                    if self._is_state_case(item):
                        return item
        return None
    
    def _is_state_case(self, case_node: Case) -> bool:
        """Check if case statement switches on state variable.
        
        Args:
            case_node: Case statement node
            
        Returns:
            bool: True if case statement is for state transitions
        """
        return isinstance(case_node.comp, Identifier) and case_node.comp.name == self.state_var
    
    def _extract_states_and_transitions(self, case_node: Case):
        """Extract states and transitions from case statement.
        
        Args:
            case_node: Case statement containing FSM logic
        """
        for item in case_node.caselist:
            # Extract state from case item
            state = self._extract_state_value(item.cond)
            if state is not None:
                self.states.add(state)
                
                # Extract transitions
                transitions = self._extract_transitions(item.statement)
                if transitions:
                    self.transitions[state] = transitions
    
    def _extract_state_value(self, node: Node) -> Optional[str]:
        """Extract state value from case condition.
        
        Args:
            node: Case condition node
            
        Returns:
            Optional[str]: State value if found
        """
        if isinstance(node, Constant):
            return node.value
        return None
    
    def _extract_transitions(self, node: Node) -> Dict:
        """Extract transitions from case item statement.
        
        Args:
            node: Case item statement node
            
        Returns:
            Dict: Dictionary of transitions and outputs
        """
        transitions = {}
        
        if isinstance(node, Block):
            for stmt in node.statements:
                if isinstance(stmt, IfStatement):
                    # Extract condition and next state
                    condition = self._extract_condition(stmt.cond)
                    next_state = self._extract_next_state(stmt.true_statement)
                    if condition and next_state:
                        transitions[condition] = {
                            'next_state': next_state,
                            'outputs': self._extract_outputs(stmt.true_statement)
                        }
        
        return transitions
    
    def _extract_condition(self, node: Node) -> Optional[str]:
        """Extract transition condition.
        
        Args:
            node: Condition node
            
        Returns:
            Optional[str]: Condition string if valid
        """
        # Convert AST condition to string representation
        try:
            return self._node_to_str(node)
        except:
            return None
    
    def _extract_next_state(self, node: Node) -> Optional[str]:
        """Extract next state from statement.
        
        Args:
            node: Statement node
            
        Returns:
            Optional[str]: Next state value if found
        """
        if isinstance(node, Block):
            for stmt in node.statements:
                if isinstance(stmt.left, Identifier) and stmt.left.name == self.next_state_var:
                    if isinstance(stmt.right, Constant):
                        return stmt.right.value
        return None
    
    def _extract_outputs(self, node: Node) -> Dict:
        """Extract output assignments.
        
        Args:
            node: Statement node
            
        Returns:
            Dict: Dictionary of output assignments
        """
        outputs = {}
        if isinstance(node, Block):
            for stmt in node.statements:
                if isinstance(stmt.left, Identifier) and stmt.left.name != self.next_state_var:
                    if isinstance(stmt.right, Value):
                        outputs[stmt.left.name] = stmt.right.value
        return outputs
    
    def _minimize_fsm(self) -> Tuple[Set[str], Dict]:
        """Minimize the FSM using state reduction algorithm.
        
        Returns:
            Tuple[Set[str], Dict]: Minimized states and transitions
        """
        # Initialize partitions based on outputs
        partitions = self._initial_partition()
        
        # Iteratively refine partitions
        while True:
            new_partitions = self._refine_partitions(partitions)
            if self._partitions_equal(partitions, new_partitions):
                break
            partitions = new_partitions
        
        # Create minimized FSM
        return self._create_minimized_fsm(partitions)
    
    def _initial_partition(self) -> List[Set[str]]:
        """Create initial partitions based on outputs.
        
        Returns:
            List[Set[str]]: Initial state partitions
        """
        output_groups = {}
        for state in self.states:
            outputs = frozenset((k, v) for trans in self.transitions[state].values() 
                              for k, v in trans['outputs'].items())
            if outputs not in output_groups:
                output_groups[outputs] = set()
            output_groups[outputs].add(state)
        return list(output_groups.values())
    
    def _refine_partitions(self, partitions: List[Set[str]]) -> List[Set[str]]:
        """Refine partitions based on transitions.
        
        Args:
            partitions: Current state partitions
            
        Returns:
            List[Set[str]]: Refined partitions
        """
        new_partitions = []
        for partition in partitions:
            partition_groups = {}
            for state in partition:
                signature = self._get_partition_signature(state, partitions)
                if signature not in partition_groups:
                    partition_groups[signature] = set()
                partition_groups[signature].add(state)
            new_partitions.extend(partition_groups.values())
        return new_partitions
    
    def _get_partition_signature(self, state: str, partitions: List[Set[str]]) -> Tuple:
        """Get signature for state based on transitions and outputs.
        
        Args:
            state: State to get signature for
            partitions: Current state partitions
            
        Returns:
            Tuple: State signature
        """
        signature = []
        for condition, transition in sorted(self.transitions[state].items()):
            next_state = transition['next_state']
            partition_idx = self._find_partition_index(next_state, partitions)
            signature.append((condition, partition_idx, 
                            frozenset(transition['outputs'].items())))
        return tuple(signature)
    
    def _find_partition_index(self, state: str, partitions: List[Set[str]]) -> int:
        """Find partition index containing state.
        
        Args:
            state: State to find
            partitions: List of partitions
            
        Returns:
            int: Partition index
        """
        for i, partition in enumerate(partitions):
            if state in partition:
                return i
        return -1
    
    def _partitions_equal(self, p1: List[Set[str]], p2: List[Set[str]]) -> bool:
        """Check if two partitionings are equal.
        
        Args:
            p1: First partitioning
            p2: Second partitioning
            
        Returns:
            bool: True if partitionings are equal
        """
        if len(p1) != len(p2):
            return False
        return all(any(s1 == s2 for s2 in p2) for s1 in p1)
    
    def _create_minimized_fsm(self, partitions: List[Set[str]]) -> Tuple[Set[str], Dict]:
        """Create minimized FSM from partitions.
        
        Args:
            partitions: Final state partitions
            
        Returns:
            Tuple[Set[str], Dict]: Minimized states and transitions
        """
        # Create new states
        new_states = set()
        state_mapping = {}
        for i, partition in enumerate(partitions):
            new_state = f"S{i}"
            new_states.add(new_state)
            for state in partition:
                state_mapping[state] = new_state
        
        # Create new transitions
        new_transitions = {}
        for partition in partitions:
            rep_state = next(iter(partition))
            new_state = state_mapping[rep_state]
            new_transitions[new_state] = {}
            
            for condition, transition in self.transitions[rep_state].items():
                new_transitions[new_state][condition] = {
                    'next_state': state_mapping[transition['next_state']],
                    'outputs': transition['outputs']
                }
        
        return new_states, new_transitions
    
    def _apply_impl(self, node: Node) -> Node:
        """Apply FSM minimization to the node.
        
        Args:
            node: AST node to transform
            
        Returns:
            Node: Transformed AST node
        """
        # Create deep copy to avoid modifying original
        new_node = deepcopy(node)
        
        # Minimize FSM
        min_states, min_transitions = self._minimize_fsm()
        
        # Update state encoding
        self._update_state_encoding(min_states)
        
        # Transform AST
        self._transform_ast(new_node, min_states, min_transitions)
        
        return new_node
    
    def _update_state_encoding(self, min_states: Set[str]):
        """Update state encoding for minimized states.
        
        Args:
            min_states: Minimized set of states
        """
        bits_needed = (len(min_states) - 1).bit_length()
        for i, state in enumerate(sorted(min_states)):
            self.state_encoding[state] = format(i, f'0{bits_needed}b')
    
    def _transform_ast(self, node: Node, min_states: Set[str], 
                      min_transitions: Dict):
        """Transform AST to use minimized FSM.
        
        Args:
            node: AST node to transform
            min_states: Minimized states
            min_transitions: Minimized transitions
        """
        if isinstance(node.statement, Block):
            # Update case statement
            for stmt in node.statement.statements:
                if isinstance(stmt, Case) and self._is_state_case(stmt):
                    self._update_case_statement(stmt, min_states, min_transitions)
    
    def _update_case_statement(self, case_node: Case, min_states: Set[str],
                             min_transitions: Dict):
        """Update case statement with minimized FSM logic.
        
        Args:
            case_node: Case statement to update
            min_states: Minimized states
            min_transitions: Minimized transitions
        """
        new_caselist = []
        
        for state in min_states:
            # Create case item for state
            cond = vast.IntConst(self.state_encoding[state])
            
            # Create transitions
            statements = []
            for condition, transition in min_transitions[state].items():
                if_stmt = self._create_transition_if(
                    condition, 
                    transition['next_state'],
                    transition['outputs']
                )
                statements.append(if_stmt)
            
            block = vast.Block(statements)
            case_item = vast.Case(cond, block)
            new_caselist.append(case_item)
        
        case_node.caselist = new_caselist
    
    def _create_transition_if(self, condition: str, next_state: str,
                            outputs: Dict) -> IfStatement:
        """Create if statement for state transition.
        
        Args:
            condition: Transition condition
            next_state: Next state identifier
            outputs: Dictionary of output assignments
            
        Returns:
            IfStatement: AST node for transition logic
        """
        # Create condition node
        cond_node = self._str_to_node(condition)
        
        # Create assignments
        statements = []
        
        # Add next state assignment
        next_state_id = vast.Identifier(self.next_state_var)
        next_state_val = vast.IntConst(self.state_encoding[next_state])
        next_state_assign = vast.NonblockingSubstitution(
            next_state_id,
            next_state_val
        )
        statements.append(next_state_assign)
        
        # Add output assignments
        for output_name, value in outputs.items():
            output_id = vast.Identifier(output_name)
            output_val = vast.IntConst(str(value))
            output_assign = vast.NonblockingSubstitution(
                output_id,
                output_val
            )
            statements.append(output_assign)
        
        # Create block for true case
        true_block = vast.Block(statements)
        
        # Create if statement
        return vast.IfStatement(cond_node, true_block, None)
    
    def _str_to_node(self, condition: str) -> Node:
        """Convert condition string to AST node.
        
        Args:
            condition: Condition string to convert
            
        Returns:
            Node: AST node representing condition
        """
        # Handle basic constants
        if condition.isdigit():
            return vast.IntConst(condition)
            
        # Handle basic identifiers
        if condition.isidentifier():
            return vast.Identifier(condition)
            
        # Handle basic comparisons
        if '==' in condition:
            left, right = condition.split('==')
            return vast.Eq(
                self._str_to_node(left.strip()),
                self._str_to_node(right.strip())
            )
        
        if '!=' in condition:
            left, right = condition.split('!=')
            return vast.NotEq(
                self._str_to_node(left.strip()),
                self._str_to_node(right.strip())
            )
            
        if '<=' in condition:
            left, right = condition.split('<=')
            return vast.LessEq(
                self._str_to_node(left.strip()),
                self._str_to_node(right.strip())
            )
            
        if '>=' in condition:
            left, right = condition.split('>=')
            return vast.GreaterEq(
                self._str_to_node(left.strip()),
                self._str_to_node(right.strip())
            )
            
        if '<' in condition:
            left, right = condition.split('<')
            return vast.Less(
                self._str_to_node(left.strip()),
                self._str_to_node(right.strip())
            )
            
        if '>' in condition:
            left, right = condition.split('>')
            return vast.Greater(
                self._str_to_node(left.strip()),
                self._str_to_node(right.strip())
            )
        
        # Handle boolean operations
        if ' and ' in condition.lower():
            left, right = condition.lower().split(' and ')
            return vast.Land(
                self._str_to_node(left.strip()),
                self._str_to_node(right.strip())
            )
            
        if ' or ' in condition.lower():
            left, right = condition.lower().split(' or ')
            return vast.Lor(
                self._str_to_node(left.strip()),
                self._str_to_node(right.strip())
            )
            
        # Handle not operation
        if condition.lower().startswith('not '):
            operand = condition[4:].strip()
            return vast.Unot(self._str_to_node(operand))
            
        raise ValueError(f"Unable to parse condition: {condition}")
    
    def _node_to_str(self, node: Node) -> str:
        """Convert AST node to string representation.
        
        Args:
            node: AST node to convert
            
        Returns:
            str: String representation of node
        """
        if isinstance(node, vast.IntConst):
            return node.value
            
        if isinstance(node, vast.Identifier):
            return node.name
            
        if isinstance(node, vast.Eq):
            return f"{self._node_to_str(node.left)}=={self._node_to_str(node.right)}"
            
        if isinstance(node, vast.NotEq):
            return f"{self._node_to_str(node.left)}!={self._node_to_str(node.right)}"
            
        if isinstance(node, vast.LessEq):
            return f"{self._node_to_str(node.left)}<={self._node_to_str(node.right)}"
            
        if isinstance(node, vast.GreaterEq):
            return f"{self._node_to_str(node.left)}>={self._node_to_str(node.right)}"
            
        if isinstance(node, vast.Less):
            return f"{self._node_to_str(node.left)}<{self._node_to_str(node.right)}"
            
        if isinstance(node, vast.Greater):
            return f"{self._node_to_str(node.left)}>{self._node_to_str(node.right)}"
            
        if isinstance(node, vast.Land):
            return f"{self._node_to_str(node.left)} and {self._node_to_str(node.right)}"
            
        if isinstance(node, vast.Lor):
            return f"{self._node_to_str(node.left)} or {self._node_to_str(node.right)}"
            
        if isinstance(node, vast.Unot):
            return f"not {self._node_to_str(node.right)}"
            
        raise ValueError(f"Unable to convert node to string: {type(node)}")