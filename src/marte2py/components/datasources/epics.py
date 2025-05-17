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
import copy
import json
import logging
import time
import threading
from marte2py.core.l5gams import DataSource, SignalDirection
from marte2py.core.l5gams import MemoryMapOutputBroker, MemoryMapSynchronisedOutputBroker
from marte2py.core.l5gams import MemoryMapInputBroker, MemoryMapSynchronisedInputBroker

try:
    import pvaccess
    PVACCESS_SUPPORTED = True
except Exception as e:
    logger = logging.getLogger(__name__)
    logger.critical(f'pvaccess it not available on this platform the PVADataSources will not work - {e}')
    PVACCESS_SUPPORTED = False

try:
    import epics 
    from epics import ca
    CAACCESS_SUPPORTED = True
except Exception as e:
    logger = logging.getLogger(__name__)
    logger.critical(f'epics ca it not available on this platform the EPICSCA DataSources will not work - {e}')
    CAACCESS_SUPPORTED = False

class EPICSCAOutput(DataSource):

    def __init__(self, name):
        super().__init__(name)
        self._pv_connect_timeout = 1.0
        self._banned_pvs = {}
        self._ban_period = 600
        self._synch_broker_set = False
        self._context_set = False
        self._ignored_pv_names = []

    def initialise(self, cfg_data):
        ok = super().initialise(cfg_data)
        if 'IgnorePVNames' in cfg_data:
            self._ignored_pv_names = cfg_data['IgnorePVNames']
        return ok
    
    def setup(self):
        ok = True
        if CAACCESS_SUPPORTED:
            for signal_name in self._signals_def:
                signal_cfg = self._signals_def[signal_name]
                ok = 'PVName' in signal_cfg
                if ok:
                    pv_name = signal_cfg['PVName']
                    ignore_pv = False
                    for ignore_pv_name in self._ignored_pv_names:
                        ignore_pv = ignore_pv_name in pv_name
                        if ignore_pv:
                            break
                    if not ignore_pv:
                        pv = epics.PV(pv_name) 
                        #if not pv.connected:
                            #pv.connection_timeout = self._pv_connect_timeout
                            #if not pv.connect():
                                #self._logger.critical(f'Failed to connect to PV {pv} for signal with name {signal_name}. Will retry at execution time.')
                    else:
                        self._logger.warning(f'The PVName {pv_name} was forced to be ignored for signal with name {signal_name}')
                        pv = None
                    signal_cfg['pv'] = pv
                else:
                    self._logger.critical(f'The PVName is not defined for signal with name {signal_name}')
                    break
        return ok

    def get_broker_class(self, signal_name, signal_direction):
        ret = None
        if signal_direction == SignalDirection.OUTPUT:
            if not self._synch_broker_set:
                ret = MemoryMapSynchronisedOutputBroker
                self._synch_broker_set = True
            else:
                ret = MemoryMapOutputBroker
        return ret
 
    def synchronise(self):
        ok = True
        if CAACCESS_SUPPORTED:
            #if not self._context_set:
            #    ca.use_initial_context()
            #    self._context_set = True

            for signal_name in self._signals_def:
                signal_cfg = self._signals_def[signal_name]
                pv = self._signals_def[signal_name]['pv']
                if pv is None:
                    continue
                pv_name = signal_cfg['PVName']
                #pv = epics.PV(pv_name) 
                if pv_name in self._banned_pvs:
                    last_ban_time = self._banned_pvs[pv_name]
                    delta_time = time.time() - last_ban_time
                    if delta_time > self._ban_period:
                        del(self._banned_pvs[pv_name])

                if pv_name not in self._banned_pvs:
                    value = self._signals_def[signal_name]['Value']
                    try:
                        if not pv.connected:
                            pv.connection_timeout = self._pv_connect_timeout
                            time.sleep(0.01) #Loading too many PVs too fast was leading to connection issues. Breath
                            if not pv.reconnect():
                                self._logger.critical(f'Failed to connect to PV {pv} for signal with name {signal_name}. No more attempts will be perfomed for the next {self._ban_period} seconds')
                                self._banned_pvs[pv_name] = time.time()
                        if pv.connected:
                            pv.put(value)
                        #ret = epics.caput(pv_name, value, wait=False, timeout=0.2)
                        #if ret is None:
                        #    self._logger.critical(f'Failed to connect to PV {pv_name} for signal with name {signal_name}. No more attempts will be perfomed for the next {self._ban_period} seconds')
                        #    self._banned_pvs[pv_name] = time.time()
                    except Exception as e:
                        self._logger.critical(f'Failed to write value: {value} to PV {pv_name} for signal with name {signal_name}. Exception: {e}. No more attempts will be perfomed for the next {self._ban_period} seconds')
                        self._banned_pvs[pv_name] = time.time()


        return ok
 
class EPICSPVACommon(DataSource):
    
    def __init__(self, name):
        super().__init__(name)
        self._channel_names = []
        self._top_signal_names = []
        self._field_names = []
        self._channel_values = {}
        self._synch_broker_set = False

    def initialise(self, cfg_data):
        ok = super().initialise(cfg_data)
        if ok:
            ok = 'Signals' in cfg_data
            if not ok:
                self._logger.critical(f'The Signals node shall be defined')
        if ok:
            for signal_name in cfg_data['Signals']:
                signal_cfg = cfg_data['Signals'][signal_name]
                alias = signal_name
                field_name = 'value'
                if 'Alias' in signal_cfg:
                    alias = signal_cfg['Alias']
                    del(signal_cfg['Alias'])
                if 'Field' in signal_cfg:
                    field_name = signal_cfg['Field']
                    del(signal_cfg['Field'])
                self._channel_names.append(alias)
                self._top_signal_names.append(signal_name)
                self._field_names.append(field_name)

        return ok

    def setup(self):
        ok = True
        if PVACCESS_SUPPORTED:
            for top_signal_name, channel_name in zip(self._top_signal_names, self._channel_names):
                value = None
                try:
                    c = pvaccess.Channel(channel_name)
                    v = c.get()
                    self._channel_values[channel_name] = json.loads(v.toJSON(True))
                except Exception as e:
                    self._logger.critical(f'Failed to load value from {channel_name}: {e}')
                    ok = False
                    break
                for signal_name in self._signals_def:
                    full_signal_path_arr = signal_name.split('.')
                    #Ignore the MARTe2 signal name, but use it to get the right channel to signal mapping
                    if full_signal_path_arr[0] == top_signal_name:
                        pva_dict_path = self._channel_values[channel_name]['value']
                        for signal_path_el in full_signal_path_arr[1:-1]: #Skip the actual signal name
                            signal_path_el_is_arr = False
                            if '[' in signal_path_el:
                                signal_path_el_is_arr = True
                                signal_path_arr_idx  = int(signal_path_el.split('[')[-1].split(']')[0])
                                signal_path_el = signal_path_el.split('[')[0]
                            if signal_path_el in pva_dict_path:
                                pva_dict_path = pva_dict_path[signal_path_el]
                                if signal_path_el_is_arr:
                                    pva_dict_path = pva_dict_path[signal_path_arr_idx]
                            else:
                                self._logger.critical(f'Could not find signal path {signal_name} in the PVA struct')
                                ok = False
                            if not ok:
                                break
                        if not ok:
                            break
                    self._signals_def[signal_name]['pva_dict_path'] = pva_dict_path
                    self._signals_def[signal_name]['pva_dict_member'] = full_signal_path_arr[-1]
        else:
            self._logger.critical(f'pvaccess is not supported')
        return ok


class EPICSPVAInput(EPICSPVACommon):
    
    def __init__(self, name):
        super().__init__(name)

    def get_broker_class(self, signal_name, signal_direction):
        ret = None
        if signal_direction == SignalDirection.INPUT:
            if not self._synch_broker_set:
                ret = MemoryMapSynchronisedInputBroker
                self._synch_broker_set = True
            else:
                ret = MemoryMapInputBroker
        return ret

    def setup(self):
        ok = super().setup()
        return ok


    def synchronise(self):
        ok = True
        if PVACCESS_SUPPORTED:
            all_channels_values = []
            for top_signal_name, channel_name in zip(self._top_signal_names, self._channel_names):
                value = None
                try:
                    c = pvaccess.Channel(channel_name)
                    v = c.get()
                    channel_values = json.loads(v.toJSON(True))
                    self._get_channel_values(channel_values, all_channels_values)
                except Exception as e:
                    self._logger.critical(f'Failed to load value from {channel_name}: {e}')
                    ok = False
                    break
            if ok:
                ok = len(all_channels_values) == len(self._signals_def)
                if ok:
                    for idx, signal_name in enumerate(self._signals_def):
                        channel_value = all_channels_values[idx]
                        self._signals_def[signal_name] = channel_value
                else:
                    self._logger.critical(f'Found {len(self._signals_def)} signals while read only {len(all_channels_values)} values from PVA')
        return ok

    def _get_channel_values(self, pva_channel_values, ret):
        ok = True
        for member_name in pva_channel_values:
            pva_channel_value = pva_channel_values[member_name]
            if isinstance(pva_channel_value, dict):
                self._get_channel_values(pva_channel_value, ret)
            elif isinstance(pva_channel_value, list):
                if isinstance(pva_channel_value[0], dict):
                    for pva_channel_value_i in pva_channel_value:
                        self._get_channel_values(pva_channel_value_i, ret)
                else:
                    ret.append(pva_channel_value)
            else:
                ret.append(pva_channel_value)

        return ok

class EPICSPVAOutput(EPICSPVACommon):
    
    def __init__(self, name):
        super().__init__(name)

    def get_broker_class(self, signal_name, signal_direction):
        ret = None
        if signal_direction == SignalDirection.OUTPUT:
            if not self._synch_broker_set:
                ret = MemoryMapSynchronisedOutputBroker
                self._synch_broker_set = True
            else:
                ret = MemoryMapOutputBroker
        return ret
 
    def setup(self):
        ok = super().setup()
        return ok

    def synchronise(self):
        ok = True
        if PVACCESS_SUPPORTED:
            for signal_name in self._signals_def:
                signal_def = self._signals_def[signal_name]
                pva_dict_path = signal_def['pva_dict_path']
                pva_dict_member = signal_def['pva_dict_member']
                pva_dict_path[pva_dict_member] = signal_def['Value']
            for channel_name in self._channel_names:
                val_json = 'value='
                val_json += json.dumps(self._channel_values[channel_name]['value'])
                try:
                    c = pvaccess.Channel(channel_name)
                    c.parsePut([val_json], 'value', True)
                except Exception as e:
                    self._logger.critical(f'Failed to write value for {channel_name}: {e}')
                    break
        return ok

