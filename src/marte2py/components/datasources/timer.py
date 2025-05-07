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

class LinuxTimer(DataSource):

    def __init__(self, name):
        super().__init__(name)
        self._period_usecs = 1
        self._counter = 0
        self._synch_time_next_cycle_us = 0
        self._sleep_nature = 'Default'

    def initialise(self, cfg_data):
        ok = super().initialise(cfg_data)
        if ok:
            (ok, self._sleep_nature) = self.read_parameter(cfg_data, 'SleepNature', required=True)
            if ok:
                sleep_natures = ['Busy', 'SemiBusy', 'Default']
                ok = self._sleep_nature in sleep_natures
                if ok:
                    logger.info(f'The selected SleepNature is {self._sleep_nature}')
                else:
                    logger.critical(f'The SleepNature {self._sleep_nature} is not supported. The supported SleepNature types are {sleep_natures}')
            return ok

    def get_broker_class(self, signal_name, signal_direction):
        ret = None
        if signal_direction == SignalDirection.INPUT:
            if signal_name in self._signals_def:
                if 'Frequency' in self._signals_def[signal_name]:
                    frequency = self._signals_def[signal_name]['Frequency']
                    if frequency > 0:
                        self._period_usecs = int(1e6/frequency)
                        ret = MemoryMapSynchronisedInputBroker
                else:
                    ret = MemoryMapInputBroker
        return ret
    
    def setup(self):
        ok = len(self._signals_def) >= 2 and len(self._signals_def) <= 5
        if not ok:
            logger.critical(f'The number of input signals shall be between 2 and 5')
        if ok:
            expected_types = ['int32', 'int32', 'int64', 'int64', 'int64']
            for idx, signal_name in enumerate(self._signals_def):
                signal_def = self._signals_def[signal_name]
                signal_def_type = signal_def['Type']
                ok = expected_types[idx] in signal_def_type
                if not ok:
                    logger.critical(f'The signal {signal_name} shall be a signed or unsigned {expected_types[idx]} and instead is {signal_def_type}')

        return ok


    def synchronise(self):
        synch_time_us = int(time.time() * 1e6)
        sleep_time_diff_us = 0
        if self._synch_time_next_cycle_us != 0:
            sleep_time_us = self._synch_time_next_cycle_us - synch_time_us
            while sleep_time_us < 0: #Lost counts
                sleep_time_us += self._period_usecs
                self._counter += 1

            sleep_time_before_sleep_us = int(time.time() * 1e6)
            if 'Busy' in self._sleep_nature:
                time_to_busy_sleep = (sleep_time_before_sleep_us + sleep_time_us) / 1e6
                while time.time() < time_to_busy_sleep:
                    pass
            else:
                sleep_time_s = float(sleep_time_us) / 1e6 
                time.sleep(sleep_time_s) 
            sleep_time_diff_us = (int(time.time() * 1e6) - sleep_time_before_sleep_us) - self._period_usecs #over/under splept?
        synch_time_us = int(time.time() * 1e6)
        self._synch_time_next_cycle_us = synch_time_us + self._period_usecs - sleep_time_diff_us
        
        for idx, signal_name in enumerate(self._signals_def):
            if idx == 0:
                self._signals_def[signal_name]['Value'] = self._counter
            elif idx == 1:
                self._signals_def[signal_name]['Value'] = int(self._counter * self._period_usecs)
        self._counter += 1
        return True
