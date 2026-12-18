"""Python 3.6-compatible offline tests: python3.6 -m unittest -v test_aman_py36"""
import os
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from AMAN_lib.ProcessXmlLine import ProcessXmlLine
from AMAN_lib.SequenceEntries import SequenceEntries
from AMAN_lib.Port_Sniffer import Port_Sniffer

LOG = os.path.join(os.path.dirname(__file__), 'BACKENDIF-0_2026-12-15-09-45-00_1468735.log.xml')
TERM='12345678901:TERMINATED'
DESEQ='12345678901:DESEQUENCED'
def entry(identifier, order='2026-12-15T10:00:00Z'):
    return {'identifier': identifier, 'order': order}

def messages():
    with open(LOG, encoding='utf-8') as f:
        for line in f:
            if line.strip():
                yield ET.fromstring(line)

class TestSequence(unittest.TestCase):
    def test_initial_termination(self):
        s=SequenceEntries();s.add_sequence_entry([entry('A',TERM)]);self.assertEqual(s.sequence,[])
    def test_adjacent_removals(self):
        s=SequenceEntries();s.add_sequence_entry([entry('A'),entry('B'),entry('C')]);s.add_sequence_entry([entry('A',TERM),entry('B',DESEQ)]);self.assertEqual([x['identifier'] for x in s.sequence],['C'])
    def test_update(self):
        s=SequenceEntries();s.add_sequence_entry([entry('A')]);s.add_sequence_entry([entry('A','2026-12-15T10:01:00Z')]);self.assertEqual(len(s.sequence),1);self.assertEqual(s.sequence[0]['order'],'2026-12-15T10:01:00Z')
    def test_insert(self):
        s=SequenceEntries();s.add_sequence_entry([entry('A'),entry('B')]);self.assertEqual(len(s.sequence),2)
    def test_xml_invalid(self):
        with self.assertRaises(ET.ParseError):ET.fromstring('<root><flight></root>')
    def test_incomplete_soap(self):
        self.assertIsNone(Port_Sniffer().construct_xml(['<soap:Envelope xmlns:soap="urn:x">']))
    def test_complete_soap(self):
        x='<soap:Envelope xmlns:soap="urn:x"></soap:Envelope>'
        self.assertEqual(Port_Sniffer().construct_xml([x]),('aman_output',x))

@unittest.skipUnless(os.path.isfile(LOG),'Copy original AMAN XML log next to test file')
class TestRecordedLog(unittest.TestCase):
    def test_message_categories(self):
        roots=list(messages());self.assertEqual(len(roots),1069)
        c=Counter(r[0].tag.rsplit('}',1)[-1] for r in roots)
        self.assertEqual(c,{'data':832,'communication':180,'command':57})
    def test_metadata(self):
        for root in messages():
            p=ProcessXmlLine();result=p.extract_basic_message_elements(root,'aman_output');self.assertEqual(result['Version'],'3.5.1-AMANCH.1')
    def test_data_parsing(self):
        count=0
        for root in messages():
            if root[0].tag.rsplit('}',1)[-1]=='data':
                p=ProcessXmlLine();p.aman_output(root);count+=len(p.get_sequence())
        self.assertEqual(count,2083)
    def test_command_parsing(self):
        count=0
        for root in messages():
            if root[0].tag.rsplit('}',1)[-1]=='command':
                p=ProcessXmlLine();p.aman_command(root);self.assertIsInstance(p.get_commands(),dict);count+=1
        self.assertEqual(count,57)
    def test_replay_state(self):
        state=SequenceEntries()
        for root in messages():
            if root[0].tag.rsplit('}',1)[-1]=='data':
                p=ProcessXmlLine();p.aman_output(root);state.add_sequence_entry(p.get_sequence())
        self.assertEqual(len(state.sequence),52)
        self.assertEqual(len({x['identifier'] for x in state.sequence}),52)
        self.assertFalse(any(x['order'] in (TERM,DESEQ) for x in state.sequence))

if __name__=='__main__':unittest.main()
