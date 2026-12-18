class DisplayAMAN():
    def __init__(self):
        pass
        
    def display_screen(self, result_basics, systemstatus_entries, command_entries, sequence_entries, strategy_entries, separation_entries, dtg_values=None):
        dtg_values = dtg_values or {}
        print(result_basics)

        # Print System Status
        print("{:<20} | {:<20}".format('Name', 'Status'))
        print(''.join('-' for x in range(1,141)))
        
        # Print empty Entries if no Status Entries are available
        if not systemstatus_entries:
            for i in range(1, 6):
                print("{:<20} | {:<20}".format('', ''))
        for line in systemstatus_entries:
            print("{:<20} | {:<20}".format(line['name'], line['status']))

       # Print Commands 
        print(''.join('-' for x in range(1,141)))
        print("{:<12} | {:<10} | {:<36} | {:<36} |".format('Message Time', 'RequestId', 'Command', 'Attributes'))
        print(''.join('-' for x in range(1,141)))
        
        for i in range(0, 10-len(command_entries[-10:])):
            print("{:<12} | {:<10} | {:<36} | {:<36} |".format('', '', '', ''))

        # Print empty Entries if no commands are given yet
        # Whenever an Entry is received, the lines will be lower
        # only the last 10 commands are printed
        for line in command_entries[-10:]:
            print("{:<12} | {:<10} | {:<36} | {:<36} |".format(line['Message Time'][11:19], line['RequestId'], line['Command'], line['Attributes']))

        # Print Sequence Entries (first X Entries)
        print(''.join('-' for x in range(1,141)))
        print("{:<8} | {:<3} | {:<5} | {:<8} | {:<12} | {:<17}  | {:<20}  | {:<7} | {:<5} | {:<8} | {:<8} | {:<8} |".format(
            'TTO_RWY', 
            'RWY', 
            'SeqNr', 
            'Callsign', 
            'Identifier',
            'Frozen',
            'Quality',
            'Dist',
            'IAF',
            'TTO_IAF',
            'ETO_IAF',
            'MAN_RWY_TIME'
            ))
        print(''.join('-' for x in range(1,141)))

        ## Stelle NUR die ersten 20 (in der Liste die letzten 20ig) Werte dar (bereits vorher sortier)
        print('DTG_PRED [NM] / status shown at right of each flight row')
        for line in sequence_entries[-50:]:
            print("{:<8} | {:<3} | {:<5} | {:<8} | {:<12} | {:<17}  | {:<20}  | {:<7} | {:<5} | {:<8} | {:<8} | {:<8} |".format(
                line['order'][11:19], 
                line['runway'], 
                line['sequence_number'], 
                line['callsign'], 
                line['identifier'],
                line['frozen_status'],
                line['quality_stage'],
                line['distance'],
                line['iaf'],
                line['tto_iaf'][11:19],
                line['eto_iaf'][11:19],
                line['man_rwy_time'][11:19]
                ) + ' | DTG_PRED: {}'.format(
                    ('{:.1f} NM'.format(dtg_values[line['identifier']][0]) if dtg_values.get(line['identifier'], (None,))[0] is not None else 'N/A (' + dtg_values.get(line['identifier'], (None, 'NO_DATA'))[1] + ')')
                ))

        ## Print Airport Strategy Changes:
        print(''.join('-' for x in range(1,141)))
        print("{:<12} | {:<10} | {:<36} |".format('AirportStrategyChanges', 'RWY', 'Zeit'))
        print(''.join('-' for x in range(1,141)))
     
        for line in strategy_entries:
            print("{:<8} | {:<8} | {:<8} | {:<8} | {:<22} | {:<22}  |".format(
                line['rwy_start_time'][11:19], 
                line['rwy_end_time'][11:19], 
                line['farp_start_time'][11:19], 
                line['farp_end_time'][11:19], 
                line['strategyname'],
                line['strategyvalue']
                ))


        ## Print Airport Strategy Changes:
        print(''.join('-' for x in range(1,141)))
        print("{:<12} | {:<10} | {:<36} |".format('Separation', 'RWY', 'Zeit'))
        print(''.join('-' for x in range(1,141)))
        
        for line in separation_entries:
            print("{:<8} | {:<8} | {:<22} | {:<22} | {:<22} |".format(
                line['rwy_start_time'][11:19], 
                line['rwy_end_time'][11:19],
                line['strategyname'],
                line['strategyvalue'],
                line['distance']
                ))
