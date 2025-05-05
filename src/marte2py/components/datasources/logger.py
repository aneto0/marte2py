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
import time

from marte2py.core.l5gams import DataSource, SignalDirection
from marte2py.core.l5gams import MemoryMapInputBroker, MemoryMapSynchronisedInputBroker, MemoryMapOutputBroker, MemoryMapSynchronisedOutputBroker

###
# Globals
###
logger = logging.getLogger(__name__)

class LoggerDataSource(DataSource):

    def __init__(self, name):
        super().__init__(name)
        self._signal_to_print_names = []
        self._synch_set = False

    def get_broker_class(self, signal_name, signal_direction):
        ret = None
        if signal_direction == SignalDirection.OUTPUT:
            if signal_name in self._signals_def:
                if not self._synch_set:
                    ret = MemoryMapSynchronisedOutputBroker
                    self._synch_set = True
                else:
                    ret = MemoryMapOutputBroker
                self._signal_to_print_names.append(signal_name)
        return ret

    def synchronise(self):
        for signal_name in self._signal_to_print_names:
            signal_value = self._signals_def[signal_name]['Value']
            logger.info(f'{signal_name} = {signal_value}')
        return True


