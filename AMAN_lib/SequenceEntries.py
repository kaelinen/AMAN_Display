class SequenceEntries():
    def __init__(self):
        self.sequence = []

    def add_sequence_entry(self, sequence_entry):
        DESEQUENCED='12345678901:DESEQUENCED'
        TERMINATED= '12345678901:TERMINATED'

        if len(self.sequence) == 0:
            [self.sequence.append(entry) for entry in sequence_entry]

        elif len(self.sequence) >= 0:
            for updated in sequence_entry:
                if any(True for entry in self.sequence if entry['identifier'] == updated['identifier']):
                    for index, entry in enumerate(self.sequence):
                        if entry['identifier'] == updated['identifier']:
                            self.sequence[index] = updated
                    
                elif any(True for entry in self.sequence if entry['identifier'] != updated['identifier']):
                    self.sequence.append(updated)

            for index, entry in enumerate(self.sequence):
                if entry['order'] == DESEQUENCED or entry['order'] == TERMINATED:
                    del self.sequence[index]

    def get_updated_sequence(self):
        try:
            self.sequence.sort(key=lambda x: x['order'], reverse=True)
            return self.sequence
        except KeyError:
            return self.sequence