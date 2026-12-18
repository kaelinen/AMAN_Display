class SystemStatus():
    def __init__(self):
        self.systemstatus = []
    
    def add_systemstatus(self, systemstatus_entry):
        self.systemstatus = systemstatus_entry
    
    def get_systemstatus(self):
        return self.systemstatus