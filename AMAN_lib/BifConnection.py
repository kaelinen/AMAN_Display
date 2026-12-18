import socket
import xml.etree.ElementTree as ET
from datetime import datetime
from time import sleep

### Constants for Connection ###
SERVER = 'localhost'
PORT = 25796

BUFFER_SIZE = 1024
MESSAGE_SEPARATOR = '\x04'
ENCODING = 'ascii'
CLIENT_NAME = 'trace'

### NAMESPACES ####
NAMESPACES = {
        'osyris': 'http://www.orthogon.com/osyris/backendInterface/osyris',
        'base': 'http://www.orthogon.com/osyris/backendInterface/base',
        'complex': 'http://www.orthogon.com/osyris/backendInterface/complex',
        'data': 'http://www.orthogon.com/osyris/backendInterface/data'
        }

### MESSAGE_HEADER ###
BASE_MESSAGE='<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>\
<osyris:BackendIf\
 xmlns:osyris="http://www.orthogon.com/osyris/backendInterface/osyris"\
 xmlns:base="http://www.orthogon.com/osyris/backendInterface/base"\
 xmlns:complex="http://www.orthogon.com/osyris/backendInterface/complex"\
 xmlns:data="http://www.orthogon.com/osyris/backendInterface/data"\
 messageTime="{{messageTime}}" version="{{bifVersion}}"\
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"\
 xsi:noNamespaceSchemaLocation="OsyrisBackendSchema.xsd">{{message}}\
</osyris:BackendIf>{separator}'.format(
        separator=MESSAGE_SEPARATOR)

### MESSAGE_BODY ###
INIT='<osyris:communication><osyris:init><osyris:clientDescription>{clientDescription}\
</osyris:clientDescription></osyris:init></osyris:communication>'.format(
        clientDescription=CLIENT_NAME)
        
HEARTBEAT='<osyris:communication><osyris:heartbeat/></osyris:communication>'

DOWNLOAD='<osyris:communication><osyris:requestDownload>{airportDownloads}\
</osyris:requestDownload></osyris:communication>'

class BifConnection(object):
    def __init__(self):
        self.client = None
        self.Disconnect()
        
    def Connect(self, server=SERVER, port=PORT):
        self.Disconnect()
        while not self.client:
            try:
                self.client = socket.create_connection((server, port))
            except:
                print("Trying to connect to {}:{} in 1 Second ...".format(server, port))
                sleep(1)
                
    def Disconnect(self):
        if self.client:
            self.client.close()
            
        self.client = None
        self.unparsedContent = ""
        self.bifVersion = None
        self.download_requested = False
        
    def GetFromBif(self):
        raw_msgs = []
        while not raw_msgs:
            newUnparsedContent = self.client.recv(BUFFER_SIZE).decode(ENCODING)
            if len(newUnparsedContent) == 0:
                self.Disconnect()
                return []
            
            self.unparsedContent += newUnparsedContent
            raw_msgs = self.unparsedContent.split(MESSAGE_SEPARATOR)
            self.unparsedContent = raw_msgs.pop()
        
        if not self.bifVersion:
            root = ET.fromstring(raw_msgs[0])
            self.bifVersion = root.get('version')
            
        return raw_msgs
        
    def SendToBif(self, msg):
        content = BASE_MESSAGE.format(
                messageTime=datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ'),
                bifVersion=self.bifVersion,
                message=msg)
        if self.client:
            self.client.sendall(content.encode(ENCODING))
       
    def HandleCommunication(self, root):
        ## Extracting the received message for response
        msg_name = root[0][0].tag.split('}')[-1]
    
        if msg_name == 'heartbeat':
            if not self.download_requested:
                print('[INFO] Sending INIT message')
                self.SendToBif(INIT)
            print('[INFO] Sending HEARTBEAT message')
            self.SendToBif(HEARTBEAT)
            
        if msg_name == 'connectionAccepted':
            if not self.download_requested:
                print('[INFO] Sending RequestDownload message')
                self.SendToBif(DOWNLOAD.format(
                    airportDownloads=''.join(
                        '<airportDownload airportId="{airport}"><whatIf>false</whatIf></airportDownload>'\
                            .format(airport='LSZH'))))
                self.download_requested = True
    
    ### Override HandleConnection for your Message Handling
    def HandleConnection(self, root, raw_msg):
        return True
              
    def MainLoop(self, server=SERVER, port=PORT):
        keep_running = True
        while keep_running:
            self.Connect(server, port)
            while self.client and keep_running:
                raw_msgs = self.GetFromBif()
                for raw_msg in raw_msgs:
                    root = ET.fromstring(raw_msg)
                    self.HandleCommunication(root)
                    keep_running = self.HandleConnection(root, raw_msg)
