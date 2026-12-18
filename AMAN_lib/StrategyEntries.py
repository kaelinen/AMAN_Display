class StrategyEntries():
    def __init__(self):
        self.strategy = []
        self.separation = []
        
    def add_strategy_entry(self, strategy_entry):
        self.strategy = strategy_entry
        
    def add_separation_entry(self, separation_entry):
        self.separation = separation_entry
        
    def get_strategy(self):
        self.strategy.sort(key=lambda x: x['rwy_start_time'], reverse=True)
        return self.strategy
        
    def get_separation(self):
        self.separation.sort(key=lambda x: (x['strategyvalue'], x['rwy_start_time']))
        return self.separation