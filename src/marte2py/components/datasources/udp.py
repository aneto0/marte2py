#!/usr/bin/python3
__copyright__ = '''
    Copyright 2025 F4E | European Joint Undertaking for ITER and
    the Development of Fusion Energy ('Fusion for Energy').
    Licensed under the EUPL, Version 1.1 or - as soon they will be approved
    by the European Commission - subsequent versions of the EUPL (the "Licence")
    You may not use this work except in compliance with the Licence.
    You may obtain a copy of the Licence at: http://ec.europa.eu/idabc/eupl

    Unless required by applicable law or agreed to in writing,
    software distributed under the Licence is distributed on an "AS IS"
    basis, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express
    or implied. See the Licence permissions and limitations under the Licence.
'''
__license__ = 'EUPL'
__author__ = 'Andre Neto'
__date__ = '05/05/2025'

###
# Imports
###
import logging
import selectors
import socket
import struct
import threading
import time

from marte2py.core import l1portability
from marte2py.core.l5gams import DataSource, SignalDirection
from marte2py.core.l5gams import MemoryMapInputBroker, MemoryMapSynchronisedInputBroker

class UDPReceiver(DataSource):

    def __init__(self, name):
        super().__init__(name)
        self._port = 0
        self._running = False
        self._synch_broker_set = False
        self._synch_data_source = False
        self._lock = threading.Lock()
        self._read_buffer_mem = []
        self._thread = None
        self._udp_struct_format = None
        self._udp_packet_size = 0

    def initialise(self, cfg_data):
        ok = super().initialise(cfg_data)
        if ok:
            (ok, self._port) = self.read_parameter(cfg_data, 'Port', required=True)
        if ok:
            self._thread = threading.Thread(target=self._listen, daemon=True)
            self._thread.start()
        return ok

    def get_broker_class(self, signal_name, signal_direction):
        ret = None
        if signal_direction == SignalDirection.INPUT:
            if not self._synch_broker_set:
                ret = MemoryMapSynchronisedInputBroker
                self._synch_broker_set = True
            else:
                ret = MemoryMapInputBroker
            if signal_name in self._signals_def:
                if 'Frequency' in self._signals_def[signal_name]:
                    self._synch_data_source
        return ret
    
    def setup(self):
        ok = super().setup()
        if ok:
            (ok, self._udp_struct_format) = self._resolve_struct_format()
        if ok:
            self._udp_packet_size = struct.calcsize(self._udp_struct_format)
            self._logger.debug(f'The expected UDP packet size is {self._udp_packet_size}')
        return ok

    def destroy(self):
        if self._running:
            self._udp_packet_sizeself._logger.info(f'Closing port {self._port}')
            self._running = False
            self._thread.join()
            self._sel.close()

    def synchronise(self):
        with self._lock:
            unpacked_data = list(struct.unpack(self._udp_struct_format, self._read_buffer_mem))
            unpacked_data_idx = 0

            for signal_name in self._signals_def:
                signal_def = self.signals_def[signal_name]
                signal_value = signal_def['Value']
                if isinstance(signal_value, list):
                    end_idx = unpacked_data_idx + len(signal_value)
                    signal_def['Value'] = list(unpacked_data[unpacked_data_idx:end_idx])
                    unpacked_data_idx += len(signal_value)
                else:
                    signal_def['Value'] = unpacked_data[unpacked_data_idx:unpacked_data_idx + 1][0]
                    unpacked_data_idx += 1
 
        return True
    
    def _resolve_struct_format(self):
        ret = '!'
        for signal_name in self._signals_def:
            signal_def = self._signals_def[signal_name]
            signal_type = signal_def['Type']
            signal_n_elements = signal_def['NumberOfElements']
            ok = signal_type in l1portability.MARTE2_TYPE_TO_STRUCT
            if ok:
                if signal_n_elements > 1:
                    ret += f'{signal_n_elements}'
                ret += l1portability.MARTE2_TYPE_TO_STRUCT[signal_type]
            else:
                self._logger.critical(f'For signal with name {signal_name}, MARTe2 type {signal_type} is not supported.')
                break
        return (ok, ret)
    
    def _listen(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(('0.0.0.0', self._port))
        sock.setblocking(False)
        self._sel = selectors.DefaultSelector()
        self._sel.register(sock, selectors.EVENT_READ, data=None)

        self._logger.info(f'Going to listen on port {self._port}')
        self._running = True

        n_errs = 0
        max_errs = 10
        sel_timeout_time = 0.1
        while self._running:
            events = self._sel.select(timeout = sel_timeout_time)
            for key, _ in events:
                try:
                    data, addr = key.fileobj.recvfrom(self._udp_packet_size)
                    n_errs = 0
                    with self._lock:
                        self._read_buffer_mem = bytes(data[:])
                except Exception as e:
                    self._logger.critical(f'Failed to listen for port {self._port}: {e}')
                    n_errs += 1
                    if n_errs > max_errs:
                        self._logger.critical(f'Failed to listen for more than {max_errs} times on port {self._port}. Going to retry in 10 seconds')
                        time.sleep(10)

 