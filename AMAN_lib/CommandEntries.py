class CommandEntries():
    def __init__(self):
        self.commandentries = []
        
    def add_commandentries(self, command_entry):
        self.commandentries.append(command_entry)
        
    def get_commandentries(self):
        try:
            self.commandentries.sort(key=lambda x: x[0]['Message Time'])
            return self.commandentries
        except KeyError:
            return self.commandentries