import xml.etree.ElementTree as ET
import os
import socket, sys
from struct import *
import re
import AMAN_lib

SERVER = 'localhost'
PORT = 25796

initial_download = ''

class Download(AMAN_lib.BifConnection):
    def HandleConnection(self, root, raw_msg):
        if root[0][0].tag.split('}')[-1] == 'download':
            globals()['initial_download'] = raw_msg
            self.Disconnect()
            return False
        
        print('Keep going => ' + root[0][0].tag.split('}')[-1])
        return True

def main_process(result_basics, systemstatus, commands, sequence, strategy, display_aman, process_xml):
    systemstatus_entry = process_xml.get_systemstatus()
    command_entry = process_xml.get_commands()
    sequence_entry = process_xml.get_sequence()
    separation_entry = process_xml.get_separation()
    strategy_entry = process_xml.get_strategy()
    
    if command_entry:
        commands.add_commandentries(command_entry)
    
    if systemstatus_entry:
        systemstatus.add_systemstatus(systemstatus_entry)
    
    if sequence_entry:
        sequence.add_sequence_entry(sequence_entry)
    
    if strategy_entry:
        strategy.add_strategy_entry(strategy_entry)
    
    if separation_entry:
        strategy.add_separation_entry(separation_entry)

    # Before displaying anything
    os.system('clear')
    command_entries = commands.get_commandentries()
    systemstatus_entries = systemstatus.get_systemstatus()
    sequence_entries = sequence.get_updated_sequence()
    strategy_entries = strategy.get_strategy()
    separation_entries = strategy.get_separation()

    display_aman.display_screen(result_basics, systemstatus_entries, command_entries, sequence_entries, strategy_entries, separation_entries)

def main():
    ### Create basic Objects for AMAN Display and Sequence prior While Loops
    systemstatus = AMAN_lib.SystemStatus()
    commands = AMAN_lib.CommandEntries()
    sequence = AMAN_lib.SequenceEntries()
    strategy = AMAN_lib.StrategyEntries()
    display_aman = AMAN_lib.DisplayAMAN()
    
    ### Initial Status directly via connecting to the AMAN Server
    Download().MainLoop(SERVER, PORT)
    if not initial_download:
        raise RuntimeError("No initial AMAN download received")
    root = ET.fromstring(initial_download)
    
    ### Process the Initial Status
    process_xml = AMAN_lib.ProcessXmlLine()
    result_basics = process_xml.extract_basic_message_elements(root, 'aman_output')
    getattr(process_xml, 'aman_output')(root)
    
    ### Start Processing the Main sequence
    main_process(result_basics, systemstatus, commands, sequence, strategy, display_aman, process_xml)

    ### Start sniffing the incoming messages from TRACE / Skyvisu
    try:
        s = socket.socket( socket.AF_PACKET , socket.SOCK_RAW , socket.ntohs(0x0003))
    except socket.error as msg:
        print("Socket could not be created: {}".format(msg))
        sys.exit()

    xml_list = []
    ports = (51003, 29003)   

    #### Create Objects and Port Sniffer
    sniffer = AMAN_lib.Port_Sniffer()
    
    while True:
        packet = s.recvfrom(65565)
        single_data = sniffer.extract_messages(packet, ports)

        if single_data is not None:
            chunks = single_data.decode('utf-8', 'replace').split('\r\n')
            [xml_list.append(i) for i in chunks if '<' in i]
        
        if xml_list:
            xml_line = sniffer.construct_xml(xml_list)
            
            if xml_line is not None:
                parsed_ok = False
                try:
                    root = ET.fromstring(xml_line[1])
#                    print('[DEBUG] XML Validation Passed')
                    
                    process_xml = AMAN_lib.ProcessXmlLine()
                    result_basics = process_xml.extract_basic_message_elements(root, xml_line[0])
                    getattr(process_xml, xml_line[0])(root)
                    parsed_ok = True

                except ET.ParseError:
                    print('[ERROR] XML Validation Failed')

                xml_list = []
                if parsed_ok:
                    main_process(result_basics, systemstatus, commands, sequence, strategy, display_aman, process_xml)
                
                
    
if __name__ == "__main__":
    main()
