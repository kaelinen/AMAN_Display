class SequenceEntries(object):
    DESEQUENCED = '12345678901:DESEQUENCED'
    TERMINATED = '12345678901:TERMINATED'

    def __init__(self):
        self.sequence = []

    def add_sequence_entry(self, sequence_entry):
        # Preserve the public list interface and last-update-wins behavior.
        by_id = {entry['identifier']: entry for entry in self.sequence}
        for entry in sequence_entry:
            identifier = entry['identifier']
            if entry['order'] in (self.DESEQUENCED, self.TERMINATED):
                by_id.pop(identifier, None)
            else:
                by_id[identifier] = entry
        self.sequence = list(by_id.values())

    def get_updated_sequence(self):
        self.sequence.sort(key=lambda x: x['order'], reverse=True)
        return self.sequence
