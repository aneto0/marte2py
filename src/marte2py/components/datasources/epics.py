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

from concurrent.futures import ThreadPoolExecutor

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
        self._ignored_pv_name= []
        self._max_workers = 1 #It is implemented for max_workers > 1, but the backend when using caput_many is core dumping with max_workers>2... with chids, it seems to support more workers but I didn't see any performance improvement
        self._pv_names = []
        self._caput_executor = ThreadPoolExecutor(max_workers=self._max_workers)
        self._caput_executor_status = [None] * self._max_workers
        self._chids = {}
        self._ignored_pv_names = []


    def initialise(self, cfg_data):
        ok = super().initialise(cfg_data)
        if 'IgnorePVNames' in cfg_data:
            self._ignored_pv_names = cfg_data['IgnorePVNames']
        return ok
    
    def setup(self):
        ok = True
        if CAACCESS_SUPPORTED:
            ignored_signal_names = []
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
                    if ignore_pv:
                        ignored_signal_names.append(signal_name)
                        self._logger.warning(f'The PVName {pv_name} was forced to be ignored for signal with name {signal_name}')
                    else:
                        self._pv_names.append(pv_name)
                else:
                    self._logger.critical(f'The PVName is not defined for signal with name {signal_name}')
                    break
            for ignored_signal_name in ignored_signal_names:
                del(self._signals_def[ignored_signal_name])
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
            pv_values = []
            for signal_name in self._signals_def:
                signal_cfg = self._signals_def[signal_name]
                pv_name = signal_cfg['PVName']
                if pv_name in self._banned_pvs:
                    last_ban_time = self._banned_pvs[pv_name]
                    delta_time = time.time() - last_ban_time
                    if delta_time > self._ban_period:
                        del(self._banned_pvs[pv_name])

                if pv_name not in self._banned_pvs:
                    #pv_names.append(pv_name)
                    pv_value = self._signals_def[signal_name]['Value']
                    pv_values.append(pv_value)
                    

            chunk_size = int(len(self._pv_names) / self._max_workers)
            pv_names_i = [self._pv_names[i:i + chunk_size] for i in range(0, len(self._pv_names), chunk_size)]
            pv_values_i = [pv_values[i:i + chunk_size] for i in range(0, len(pv_values), chunk_size)]

            for f, caput_executor_status in enumerate(self._caput_executor_status):
                if caput_executor_status is None or caput_executor_status.done():
                    caput_executor_status_n = self._caput_executor.submit(self._async_caput_many, pv_names_i[f], pv_values_i[f])
                    self._caput_executor_status[f] = caput_executor_status_n

        return ok

    def _async_caput_many(self, pv_names, pv_values):
        #epics.caput_many(pv_names, pv_values)
        pvs_created = pv_names[0] in self._chids
        if not pvs_created:
            for pv_name in pv_names:
                try:
                    if pv_name not in self._chids:
                        self._chids[pv_name] = ca.create_channel(pv_name)
                except Exception as e:
                    logger.critical(f'Failed to caput_many with error: {e}')

            ca.pend_io(1.0)

        for pv_name, pv_value in zip(pv_names, pv_values):
            ca.put(self._chids[pv_name], pv_value, wait=False)
        ca.flush_io()

        """
        for pv_name, pv_value in zip(pv_names, pv_values):
            try:
                ret = epics.get_pv(pv_name).put(pv_value, wait=False)
                #ret = epics.caput(pv_name, pv_value, wait=False)
                #print(ret)
            except Exception as e:
                logger.critical(f'Failed to caput_many with error: {e}')
        """

 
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

