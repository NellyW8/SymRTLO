class FSM:
    def __init__(self, states, transitions, outputs):
        self.states = states
        self.transitions = transitions
        self.outputs = outputs

class TrafficLightFSM:
    def __init__(self):
        self.states = ['S0', 'S1', 'S2', 'S3', 'S4', 'S5']
        self.transitions = {
            'S0': {
                'input_signal=00': {'next_state': 'S0'},
                'input_signal=01': {'next_state': 'S1'},
                'input_signal=10': {'next_state': 'S2'},
                'input_signal=11': {'next_state': 'S3'}
            },
            'S1': {
                'input_signal=00': {'next_state': 'S0'},
                'input_signal=01': {'next_state': 'S3'},
                'input_signal=11': {'next_state': 'S5'}
            },
            'S2': {
                'input_signal=00': {'next_state': 'S1'},
                'input_signal=01': {'next_state': 'S3'},
                'input_signal=10': {'next_state': 'S2'},
                'input_signal=11': {'next_state': 'S4'}
            },
            'S3': {
                'input_signal=00': {'next_state': 'S1'},
                'input_signal=01': {'next_state': 'S0'},
                'input_signal=10': {'next_state': 'S4'},
                'input_signal=11': {'next_state': 'S5'}
            },
            'S4': {
                'input_signal=00': {'next_state': 'S0'},
                'input_signal=01': {'next_state': 'S1'},
                'input_signal=10': {'next_state': 'S2'},
                'input_signal=11': {'next_state': 'S5'}
            },
            'S5': {
                'input_signal=00': {'next_state': 'S1'},
                'input_signal=01': {'next_state': 'S4'},
                'input_signal=10': {'next_state': 'S0'}
            }
        }
        self.outputs = {
            'S0': {'output_signal': 1},
            'S1': {'output_signal': 0},
            'S2': {'output_signal': 1},
            'S3': {'output_signal': 0},
            'S4': {'output_signal': 1},
            'S5': {'output_signal': 0}
        }

class FSMMinimizer:
    @staticmethod
    def minimize_fsm(fsm):
        all_conditions = set()
        for state in fsm.states:
            all_conditions.update(fsm.transitions[state].keys())

        for state in fsm.states:
            cond_dict = fsm.transitions[state]
            for c in all_conditions:
                if c not in cond_dict:
                    cond_dict[c] = {'next_state': state}

        partitions_map = {}
        for state in fsm.states:
            output_signal = fsm.outputs[state]['output_signal']
            output_signature = [(condition, output_signal) for condition in sorted(fsm.transitions[state].keys())]
            key = tuple(output_signature)
            partitions_map.setdefault(key, set()).add(state)

        current_partitions = list(partitions_map.values())

        changed = True
        while changed:
            changed = False
            new_partitions = []

            for group in current_partitions:
                split_map = {}

                for state in group:
                    refinement_signature = []
                    conditions = fsm.transitions[state]

                    for condition in sorted(conditions.keys()):
                        next_state = conditions[condition]['next_state']
                        output_signal = fsm.outputs[state]['output_signal']

                        next_state_index = None
                        for i, p in enumerate(current_partitions):
                            if next_state in p:
                                next_state_index = i
                                break

                        refinement_signature.append((condition, output_signal, next_state_index))

                    refinement_key = tuple(refinement_signature)
                    split_map.setdefault(refinement_key, set()).add(state)

                for _, sub_group in split_map.items():
                    new_partitions.append(sub_group)

                if len(split_map) > 1:
                    changed = True

            current_partitions = new_partitions

        state_mapping = {}
        minimized_states = []
        minimized_transitions = {}
        minimized_outputs = {}

        for group in current_partitions:
            representative = '_'.join(sorted(group))
            minimized_states.append(representative)
            for s in group:
                state_mapping[s] = representative

        for rep_state in minimized_states:
            original_state = rep_state.split('_')[0]
            minimized_conditions = {}
            original_conditions = fsm.transitions[original_state]

            for condition in sorted(original_conditions.keys()):
                next_state = original_conditions[condition]['next_state']
                minimized_conditions[condition] = {
                    'next_state': state_mapping[next_state]
                }

            minimized_transitions[rep_state] = minimized_conditions
            minimized_outputs[rep_state] = fsm.outputs[original_state]

        minimized_fsm = FSM(minimized_states, minimized_transitions, minimized_outputs)
        return minimized_fsm

def display_fsm(fsm, title):
    print(f"{title}:")
    for state in fsm.states:
        print(f"State: {state}")
        print(f"  Output: {fsm.outputs[state]['output_signal']}")
        for condition, transition in fsm.transitions[state].items():
            print(f"  {condition} -> {transition['next_state']}")
    print()

def main():
    traffic_light_fsm_instance = TrafficLightFSM()
    traffic_light_fsm = FSM(traffic_light_fsm_instance.states, traffic_light_fsm_instance.transitions, traffic_light_fsm_instance.outputs)

    display_fsm(traffic_light_fsm, "Original FSM")

    minimized_traffic_light_fsm = FSMMinimizer.minimize_fsm(traffic_light_fsm)

    display_fsm(minimized_traffic_light_fsm, "Minimized FSM")

if __name__ == "__main__":
    main()