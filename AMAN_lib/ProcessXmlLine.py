import xml.etree.ElementTree as ET
import socket, sys
from struct import *
import re
import os

NAMESPACES = {
        'osyris': 'http://www.orthogon.com/osyris/backendInterface/osyris',
        'base': 'http://www.orthogon.com/osyris/backendInterface/base'
        }

DESEQUENCED='12345678901:DESEQUENCED'
TERMINATED= '12345678901:TERMINATED'

class ProcessXmlLine():
    def __init__(self):
        self.message_time = {}
        self.message_counter = '0'
        self.requestId = '-1'
        self.version = '0.0.0'
        self.basic_elements = {}

        self.systemstatus = []
        self.commands = {}
        self.sequence = []
        self.strategy = []
        self.separation = []

    def extract_basic_message_elements(self, root, source):
    #    message_time = root[0][0][1].get('messageTime')
        try:
            self.message_time = root.find('.//*[@messageTime]').attrib
        except:
            self.message_time = root.find('./[@messageTime]').attrib
        
        try:
            self.message_counter = root.find('.//MessageCounter').text
        except AttributeError:
            self.message_counter = '0'
        
        requestIdElement = root.find('.//*[@requestId]', NAMESPACES)
        if requestIdElement is not None:
            self.requestId = requestIdElement.get('requestId')

        requestIdElement = root.find('.//*[@base:requestId]', NAMESPACES)
        if requestIdElement is not None:
            self.requestId = requestIdElement.attrib['{http://www.orthogon.com/osyris/backendInterface/base}requestId']
            
        self.basic_elements = {
              'Source': source
            , 'Message Counter': self.message_counter
            , 'Message Time': self.message_time['messageTime']
            , 'Version': self.message_time['version']
            , 'RequestId': self.requestId
            }
        
        return self.basic_elements
        
    def aman_command(self, root):
        # message time, requestid, command details
        content = []
        element_text = ''

        try:
            self.message_time = root.find('.//*[@messageTime]').attrib
        except:
            self.message_time = root.find('./[@messageTime]').attrib

        requestIdElement = root.find('.//*[@base:requestId]', NAMESPACES)
        if requestIdElement is not None:
            self.requestId = requestIdElement.attrib['{http://www.orthogon.com/osyris/backendInterface/base}requestId']

        ## To exclude 
        if self.requestId == '-1':
            return

        try:
            command = root.find('.//osyris:commandEntry/*', NAMESPACES).tag
        except AttributeError:
            command = root.find('.//osyris:comand/*', NAMESPACES).tag

#        for element in root.iterfind('.//osyris:commandEntry//*', NAMESPACES):
#            element_without_tag = re.sub('.*}', '', element.tag)

        attribute = 'n/a'
        if command == 'createSeqParChgWithStartTimeOnly':
            attribute = root.find('.//osyris:commandEntry/createSeqParChgWithStartTimeOnly/startTime/base:time', NAMESPACES).text


        if command == 'sequenceFlightWithReferenceFlight':
            flightId = root.find('.//osyris:commandEntry/sequenceFlightWithReferenceFlight/[@osyris:flightId]', NAMESPACES)
            if flightId is not None:
                flightId = flightId.attrib['{http://www.orthogon.com/osyris/backendInterface/osyris}flightId']

            referenceFlightId = root.find('.//osyris:commandEntry/sequenceFlightWithReferenceFlight/referenceFlight/base:id', NAMESPACES).text

            attribute = "flightId: " + str(flightId) + " refFlightId: " + str(referenceFlightId)
  

        self.commands = {
                'Message Time': self.message_time['messageTime']
            ,   'RequestId': self.requestId
            ,   'Command': command
            ,   'Attributes': attribute
            }
            

    def aman_output(self, root):

        def handle_flight(element):
            
            def fill_sequence(order, identifier, callsign, runway, seq_number, frozen_reason, quality_stage, distance, iaf, tto_iaf, eto_iaf, man_rwy_time):
                self.sequence.append(dict(
                    {
                        'order': order
                    ,   'identifier': identifier
                    ,   'callsign': callsign
                    ,   'runway': runway
                    ,   'sequence_number': seq_number
                    ,   'frozen_status': frozen_reason
                    ,   'quality_stage': quality_stage
                    ,   'distance': distance[:3]
                    ,   'iaf': iaf
                    ,   'tto_iaf': tto_iaf
                    ,   'eto_iaf': eto_iaf
                    ,   'man_rwy_time': man_rwy_time
                    }))
                    
            # gather all Information:
            # callsign is everywhere
            callsign = element.attrib['callSign']
            
            # get Identifier:
            try:
                identifier = element.find('./projectSequenceData/FlightIdentifier', NAMESPACES).text
            except AttributeError:
                identifier = element.find('./projectFlightData/FlightIdentifier', NAMESPACES).text
            
            # get runway id:
            try:
                runwayId = element.find('./arrivalSequenceData/runwayId', NAMESPACES).text
            except AttributeError:
                runwayId = 'N/A'
                
            # get Sequence Number:
            try:
                sequence_number = element.find('./arrivalSequenceData/arrivalStatus/base:seqNumber', NAMESPACES).text
            except AttributeError:
                sequence_number = 'N/A'
            
            # Frozen Status
            try:
                frozen_reason = element.find('./arrivalSequenceData/arrivalStatus/base:frozenReason', NAMESPACES).text
            except AttributeError:
                frozen_reason = 'N/A'
            
            # Quality Stage
            try:
                quality_stage = element.find('./projectSequenceData/QualityIndication/Description', NAMESPACES).text
            except AttributeError:
                quality_stage = 'N/A'
            
            # Distance to predecessor
            try:
                distance = element.find('./projectSequenceData/MinSepToPredecessor/Separation/base:distance', NAMESPACES).text
            except AttributeError:
                distance = 'N/A'

            # IAF
            try:
                starname = element.find('./arrivalSequenceData/starName', NAMESPACES).text
                iaf = starname.split('-')[-1]
                tto_iaf = element.find('.//*[@name="' + iaf + '"]/tto/base:time', NAMESPACES).text
                eto_iaf = element.find('.//*[@name="' + iaf + '"]/projectSequenceFixData/eto_Stabilized/base:time', NAMESPACES).text
            except AttributeError:
                iaf = 'N/A'
                tto_iaf = 'N/A'
                eto_iaf = 'N/A'
                
            # get manual time:
            try:
                man_rwy_time = element.find('./arrivalSequenceData/arrivalStatus/base:manuallySequencedAtRwy/base:manualTime/base:time', NAMESPACES).text
            except AttributeError:
                man_rwy_time = 'N/A'


            ########################################################################            
            ## CASE: Flight got DESEQUENCED
            ########################################################################
            desequenced = element.find('./arrivalSequenceData/arrivalStatus/base:deSequenced', NAMESPACES)
            
            if desequenced is not None and desequenced.text == 'true':
                fill_sequence(DESEQUENCED, identifier, callsign, 'N/A', 'N/A', 'N/A', 'N/A', 'N/A', 'N/A', 'N/A', 'N/A', 'N/A')
                return
            
            ########################################################################
            ## CASE: Flight got TERMINATED
            ########################################################################
            try:
                is_terminated = element.attrib['isTerminated']
            except KeyError:
                is_terminated = 'false'

            terminated = element.find('./terminateFlightPlanData', NAMESPACES)
            
            if terminated is not None or is_terminated == 'true':
                fill_sequence(TERMINATED, identifier, callsign, 'N/A', 'N/A', 'N/A', 'N/A', 'N/A', 'N/A', 'N/A', 'N/A', 'N/A')
                return

            ########################################################################
            ## CASE: Flight in SEQUENCE:
            ########################################################################
            tto_RwyOrdered = element.find('./arrivalSequenceData/sequenceFix[last()]/tto/base:time', NAMESPACES)
            if tto_RwyOrdered is None:
                return
            
            fill_sequence(
                tto_RwyOrdered.text,
                identifier, 
                callsign, 
                runwayId, 
                sequence_number, 
                frozen_reason, 
                quality_stage, 
                distance, 
                iaf,
                tto_iaf,
                eto_iaf,
                man_rwy_time
                )
            
        def handle_slot(element):
            # Runway Slot = FREEZE GAP

            # Spacing Slot:
            slot_id = element.attrib['slotId']
            runwayId = element.find('./runwayId').text
            remark = element.find('./remark').text
            remark_splitted = remark.split(';')
            
            tto_RwyOrdered = element.find('./projectSlotData/sequenceFix[last()]/projectSequenceFixData/tto_RwyOrdered/base:time', NAMESPACES).text
            
            self.sequence.append(dict(
                {
                    'order': tto_RwyOrdered
                ,   'identifier': slot_id
                ,   'callsign': 'SLOT'
                ,   'runway': runwayId
                ,   'sequence_number': 'N/A'
                ,   'frozen_status': remark_splitted[3]
                ,   'quality_stage': remark_splitted[0]
                ,   'distance': remark_splitted[1]
                ,   'iaf': remark_splitted[2]
                ,   'tto_iaf': 'N/A'
                ,   'eto_iaf': 'N/A'
                ,   'man_rwy_time': 'N/A'
                }))
                
        def handle_terminated_slot(element):
            slot_id = element.attrib['slotId']
            
            self.sequence.append(dict(
                {
                    'order': TERMINATED
                ,   'identifier': slot_id
                ,   'callsign': 'SLOT'
                ,   'runway': 'TERMINATED'
                ,   'sequence_number': 'N/A'
                ,   'frozen_status': 'N/A'
                ,   'quality_stage': 'N/A'
                ,   'distance': 'N/A'  
                ,   'iaf': 'N/A'
                ,   'tto_iaf': 'N/A' 
                ,   'eto_iaf': 'N/A'    
                ,   'man_rwy_time': 'N/A'
                }))
                
        def handle_component_status(element):
            self.systemstatus.append(element.attrib)

        def handle_complete_sequence(element):
            pass

        def handle_separation(element):
            start_time = getattr(self, 'start_time', 'N/A')
            end_time = getattr(self, 'end_time', 'N/A')
            
            runwayElement = element.find('.[@base:parameterName]', NAMESPACES)
            try:
                runway = runwayElement.attrib['{http://www.orthogon.com/osyris/backendInterface/base}parameterName']
            except AttributeError:
                runway = 'N/A'
                
            ## Runway Start Time
            start_timeElement = element.find('./base:startTime/base:time', NAMESPACES)
            if start_timeElement is not None:
               start_time = start_timeElement.text
               
            start_timeElement = element.find('./base:startTime/base:timeFlag', NAMESPACES)
            if start_timeElement is not None:
                start_time = start_timeElement.text
            
            ## Runway End Time
            end_timeElement = element.find('./base:endTime/base:time', NAMESPACES)
            if end_timeElement is not None:
                end_time = end_timeElement.text
            
            end_timeElement = element.find('./base:endTime/base:timeFlag', NAMESPACES)
            if end_timeElement is not None:
                end_time = end_timeElement.text
                
            distance = element.find('./minimumSeparation/base:distance', NAMESPACES).text
            
            self.separation.append(dict(
                {
                    'strategyname': 'Separation'
                ,   'strategyvalue': runway
                ,   'rwy_start_time': start_time
                ,   'rwy_end_time': end_time
                ,   'distance': distance
                }))
            
        def handle_strategies(element):
            rwy_start_time = getattr(self, 'rwy_start_time', 'N/A')
            rwy_end_time = getattr(self, 'rwy_end_time', 'N/A')
            farp_start_time = getattr(self, 'farp_start_time', 'N/A')
            farp_end_time = getattr(self, 'farp_end_time', 'N/A')
            
            ## Check that the correct path is handled
            airportStrategy = element.find('./airportStrategy', NAMESPACES)
            if airportStrategy is not None:
                return
            
            strategydataElement = element.find('./strategyData', NAMESPACES)
            
            try: 
                strategyname = strategydataElement.attrib['{http://www.orthogon.com/osyris/backendInterface/base}name']
            except AttributeError:
                strategyname = 'N/A'
            
            try:
                strategyvalue = strategydataElement.attrib['{http://www.orthogon.com/osyris/backendInterface/base}value']
            except AttributeError:
                strategyvalue = 'N/A'

            ## Runway Start Time
            rwy_start_timeElement = element.find('./RunwayStartTime/base:time', NAMESPACES)
            if rwy_start_timeElement is not None:
               rwy_start_time = rwy_start_timeElement.text
               
            rwy_start_timeElement = element.find('./RunwayStartTime/base:timeFlag', NAMESPACES)
            if rwy_start_timeElement is not None:
                rwy_start_time = rwy_start_timeElement.text
            
            ## Runway End Time
            rwy_end_timeElement = element.find('./RunwayEndTime/base:time', NAMESPACES)
            if rwy_end_timeElement is not None:
                rwy_end_time = rwy_end_timeElement.text
            
            rwy_end_timeElement = element.find('./RunwayEndTime/base:timeFlag', NAMESPACES)
            if rwy_end_timeElement is not None:
                rwy_end_time = rwy_end_timeElement.text
                
            ## FARP Start Time
            farp_start_timeElement = element.find('./FARPStartTime/base:time', NAMESPACES)
            if farp_start_timeElement is not None:
                farp_start_time = farp_start_timeElement.text            

            farp_start_timeElement = element.find('./FARPStartTime/base:timeFlag', NAMESPACES)
            if farp_start_timeElement is not None:
                farp_start_time = farp_start_timeElement.text 
            
            ## FARP End Time
            farp_end_timeElement = element.find('./FARPEndTime/base:time', NAMESPACES)
            if farp_end_timeElement is not None:
                farp_end_time = farp_end_timeElement.text 

            farp_end_timeElement = element.find('./FARPEndTime/base:timeFlag', NAMESPACES)
            if farp_end_timeElement is not None:
                farp_end_time = farp_end_timeElement.text
            
            self.strategy.append(dict(
                {
                    'strategyname': strategyname
                ,   'strategyvalue': strategyvalue
                ,   'rwy_start_time': rwy_start_time
                ,   'rwy_end_time': rwy_end_time
                ,   'farp_start_time': farp_start_time
                ,   'farp_end_time': farp_end_time
                }))

        handlers = \
               { './/flight':                                  handle_flight
               , './/spacingSlot':                             handle_slot
               , './/runwaySlot':                              handle_slot
               , './/terminateSlot':                           handle_terminated_slot
               , './/componentStatus':                         handle_component_status
               , './/completeSequence':                        handle_complete_sequence
               , './/download':                                handle_complete_sequence
               , './/runwaySeparation':                        handle_separation
               , './/airportStrategies':                       handle_strategies
               }

        for handler in handlers.items():
            for element in root.iterfind(handler[0], NAMESPACES):
                handler[1](element)

    def get_commands(self):
        return self.commands
    
    def get_systemstatus(self):
        return self.systemstatus
        
    def get_sequence(self):
        return self.sequence
        
    def get_separation(self):
        return self.separation
    
    def get_strategy(self):
        return self.strategy
