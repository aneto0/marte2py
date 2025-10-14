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
import struct
import threading
import time

from enum import Enum
from marte2py.core import l1portability
from marte2py.core.l2objects import ObjectRegistryDatabase, MARTeObject, ReferenceContainer

class SignalDirection(Enum):
    INPUT = 1
    OUTPUT = 2

class GAM(MARTeObject):

    def __init__(self, name):
        super().__init__(name)
        self._input_signals = {}
        self._output_signals = {}
        self._required_input_signals = False
        self._required_output_signals = False
        self._input_signals_def = {}
        self._output_signals_def = {}

    @property
    def input_signals_def(self):
        return self._input_signals_def
    
    @property
    def output_signals_def(self):
        return self._output_signals_def

    def initialise(self, cfg_data):
        ok = super().initialise(cfg_data)
        self._cfg_data = cfg_data
        if ok and self._required_input_signals:
            ok = 'InputSignals' in cfg_data
            if ok:
                for signal_name in cfg_data['InputSignals']:
                    signal = cfg_data['InputSignals'][signal_name]
                    if isinstance(signal, dict):
                        self._input_signals_def[signal_name] = signal
            else:
                self._logger.critical('InputSignals not found in the input configuration')
        if ok:
            if self._required_output_signals:
                ok = 'OutputSignals' in cfg_data
                if ok:
                    for signal_name in cfg_data['OutputSignals']:
                        signal = cfg_data['OutputSignals'][signal_name]
                        if isinstance(signal, dict):
                            self._output_signals_def[signal_name] = signal
                else:
                    self._logger.critical('OutputSignals not found in the input configuration')

        return ok
    
    def setup(self):
        return True
    
    def execute(self):
        return True

    def get_timing_signal_name(self):
        return f'{self.name}_ExecTime'

class IOGAM(GAM):

    def __init__(self, name):
        super().__init__(name)

    def initialise(self, cfg_data):
        self._required_input_signals = True
        self._required_output_signals = True
        ok = super().initialise(cfg_data)
        self._struct_input_format = ''
        self._struct_output_format = ''
        return ok
    
    def setup(self):
        (ok, self._struct_input_format) = self._resolve_struct_format(self._input_signals_def)
        if ok:
            (ok, self._struct_output_format) = self._resolve_struct_format(self._output_signals_def)
        if ok:
            input_size = struct.calcsize(self._struct_input_format)
            output_size = struct.calcsize(self._struct_output_format)
            ok = input_size == output_size
            if not ok:
                self._logger.critical(f'For function {self.name} the signals input size ({input_size}) does not match the output size ({output_size})')

        return ok
    
    def execute(self):
        input_signals_values = []

        for signal_name in self._input_signals_def:
            input_signal_def = self._input_signals_def[signal_name]
            input_signal_value = input_signal_def['Value']
            if isinstance(input_signal_value, list):
                input_signals_values += input_signal_value
            else:
                input_signals_values.append(input_signal_value)

        packed_input_data = struct.pack(self._struct_input_format, *input_signals_values)
        unpacked_output_data = list(struct.unpack(self._struct_output_format, packed_input_data))
        unpacked_output_data_idx = 0
        for output_signal_name in self._output_signals_def:
            output_signal_def = self._output_signals_def[output_signal_name]
            output_signal_value = output_signal_def['Value']
            if isinstance(output_signal_value, list):
                end_idx = unpacked_output_data_idx + len(output_signal_value)
                output_signal_def['Value'] = list(unpacked_output_data[unpacked_output_data_idx:end_idx])
                unpacked_output_data_idx += len(output_signal_value)
            else:
                output_signal_def['Value'] = unpacked_output_data[unpacked_output_data_idx:unpacked_output_data_idx + 1][0]

                unpacked_output_data_idx += 1
            
        return True
    
    def _resolve_struct_format(self, signals_def):
        ret = '<'
        ok = True
        for signal_name in signals_def:
            signal_def = signals_def[signal_name]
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

    
class FlattenedStructIOGAM(IOGAM):

    def __init__(self, name):
        super().__init__(name)

    def initialise(self, cfg_data):
        self._required_input_signals = True
        self._required_output_signals = True
        ok = super().initialise(cfg_data)

        if ok:
            ok = 'InputSignals' in cfg_data
            if not ok:
                self._logger.critical('InputSignals shall be set')

        signal_names = list(cfg_data['InputSignals'].keys())
        for signal_name in signal_names:
            signal_dict = cfg_data['InputSignals'][signal_name]
            data_source_name = None
            if ok:
                (ok, data_source_name) = self.read_parameter(signal_dict, 'DataSource', required=True)
            signal_type = None
            if ok:
                (ok, signal_type) = self.read_parameter(signal_dict, 'Type', required=True)
            signal_n_elements = 1
            if ok:
                (ok, signal_n_elements) = self.read_parameter(signal_dict, 'NumberOfElements', required=False, default_value=1)
            if ok:
                del(cfg_data['InputSignals'][signal_name])
                ok = signal_type in ObjectRegistryDatabase.TYPE_REGISTER
                if not ok:
                    self._logger.critical(f'Could not find the structured signal type {signal_type}')
            if ok:
                struct_def = ObjectRegistryDatabase.TYPE_REGISTER[signal_type]
                signal_path_tracker = [(signal_name, signal_n_elements, None)]
                ok = self._traverse_struct_signal(struct_def, signal_path_tracker, cfg_data['InputSignals'], data_source_name)
            if not ok:
                break
        return ok
 
    def _traverse_struct_signal(self, struct_def, signal_path_tracker, gam_signal_dict, data_source_name):
        ok = True
        for struct_member_name in struct_def:
            struct_member = struct_def[struct_member_name]
            if isinstance(struct_member, dict):
                struct_member_n_elements = struct_member['NumberOfElements']
                struct_member_n_dimensions = 0
                if 'NumberOfDimensions' in struct_member:
                    struct_member_n_dimensions = struct_member['NumberOfDimensions'] #Multidimensions still not supported
                struct_member_type  = struct_member['Type']
                if struct_member_n_dimensions > 1:
                    ok = False
                    self._logger.critical(f'NumberOfDimensions > 1 is not supported')
                    break
                if struct_member_type == 'char8':
                    struct_member_n_elements = 1
                
                if l1portability.is_type_structured(struct_member_type):
                    signal_path_tracker.append((struct_member_name, struct_member_n_elements, None))
                    ok = struct_member_type in ObjectRegistryDatabase.TYPE_REGISTER
                    if ok:
                        member_struct_def = ObjectRegistryDatabase.TYPE_REGISTER[struct_member_type]
                        ok = self._traverse_struct_signal(member_struct_def, signal_path_tracker, gam_signal_dict, data_source_name)
                    else:
                        self._logger.critical(f'Could not find the structured signal type {struct_member_type}')
                        break
                else:
                    signal_path_tracker.append((struct_member_name, struct_member_n_elements, struct_member_type))
                    ok = self._write_signal('', signal_path_tracker, gam_signal_dict, data_source_name)

                signal_path_tracker.pop()
            if not ok:
                break

        return ok

    def _write_signal(self, full_path_name, signal_path_tracker, gam_signal_dict, data_source_signal):
        ok = True
        signal_path_name = signal_path_tracker[0][0]
        signal_path_n_elements = signal_path_tracker[0][1]
        signal_path_type = signal_path_tracker[0][2]
        full_path_name += signal_path_name
        if signal_path_type is None:
            if signal_path_n_elements > 1:
                for i in range(signal_path_n_elements):
                    full_path_name_arr = f'{full_path_name}[{i}].'
                    ok = self._write_signal(full_path_name_arr, signal_path_tracker[1:], gam_signal_dict, data_source_signal)
                    if not ok:
                        break
            else:
                full_path_name += '.'
                ok = self._write_signal(full_path_name, signal_path_tracker[1:], gam_signal_dict, data_source_signal)
        else:
            signal_n = len(gam_signal_dict)
            signal_name = f'S{signal_n}'
            gam_signal_dict[signal_name] = {
                'Type': signal_path_type,
                'NumberOfElements': signal_path_n_elements,
                'DataSource': data_source_signal,
                'Alias': full_path_name
            }
        return ok
        
class BrokerI():

    def __init__(self):
        self._copy_table = []
        self._fun = None
        self._data_source = None
        self._name = None
        self._synchronising = False
        self._logger = logging.getLogger(__name__)

    def setup(self, fun, data_source):
        self._fun = fun
        self._data_source = data_source
        self._name = f'{type(self)} - fun: {self._fun.name} - data_source: {self._data_source.name}'
        return True
    
    @property
    def name(self):
        return self._name

    @property
    def synchronising(self):
        return self._synchronising

    @property
    def fun(self):
        return self._fun
    
    @property
    def data_source(self):
        return self._data_source
    
    def get_timing_signal_name(self):
        return None
    
    def execute(self):
        for cpy in self._copy_table:
            if isinstance(cpy[0]['Value'], list) or isinstance(cpy[1]['Value'], list):
                cpy[0]['Value'] = list(cpy[1]['Value']) #Deep copy the list
            else:
                cpy[0]['Value'] = cpy[1]['Value']
        return True

class MemoryMapInputBroker(BrokerI):

    def __init__(self):
        super().__init__()

    def setup(self, fun, data_source):
        super().setup(fun, data_source)
        for input_signal_name in fun.input_signals_def:
            input_signal_def = fun.input_signals_def[input_signal_name]
            if 'Alias' in input_signal_def:
                input_signal_name = input_signal_def['Alias']
            if input_signal_def['DataSource'] == data_source.name:
                data_source_signal_def = data_source.signals_def[input_signal_name]
                self._copy_table.append((input_signal_def, data_source_signal_def))
        
        self._logger.debug(f'Going to copy {len(self._copy_table)} signals from {data_source.name} to {fun.name}')
        return True
    
    def get_timing_signal_name(self):
        return f'{self.fun.name}_ReadTime'

class MemoryMapOutputBroker(BrokerI):

    def __init__(self):
        super().__init__()

    def setup(self, fun, data_source):
        super().setup(fun, data_source)
        for output_signal_name in fun.output_signals_def:
            output_signal_def = fun.output_signals_def[output_signal_name]
            if 'Alias' in output_signal_def:
                output_signal_name = output_signal_def['Alias']
            if output_signal_def['DataSource'] == data_source.name:
                data_source_signal_def = data_source.signals_def[output_signal_name]
                self._copy_table.append((data_source_signal_def, output_signal_def))
        
        self._logger.debug(f'Going to copy {len(self._copy_table)} signals from {fun.name} to {data_source.name}')
        return True
    
    def get_timing_signal_name(self):
        return f'{self.fun.name}_ExecTime'

class MemoryMapSynchronisedInputBroker(MemoryMapInputBroker):

    def __init__(self):
        super().__init__()
        self._synchronising = True

    def execute(self):
        ok = self._data_source.synchronise()
        if ok:
            ok = super().execute()
        return ok
    
class MemoryMapSynchronisedOutputBroker(MemoryMapOutputBroker):

    def __init__(self):
        super().__init__()
        self._synchronising = True

    def execute(self):
        ok = super().execute()
        if ok:
            ok = self._data_source.synchronise()
        return ok



class DataSource(ReferenceContainer):

    def __init__(self, name):
        super().__init__(name)
        self._signals_def = {}
        self._is_locked = False

    def initialise(self, cfg_data):
        ok = super().initialise(cfg_data)
        self._cfg_data = cfg_data
        if 'Signals' in cfg_data:
            if 'Locked' in cfg_data['Signals']:
                try:
                    self._is_locked = int(cfg_data['Signals']['Locked']) != 0
                except Exception as ignored:
                    pass
            for signal_name in cfg_data['Signals']:
                signal = cfg_data['Signals'][signal_name]
                if isinstance(signal, dict):
                    self._signals_def[signal_name] = signal
        else:
            self._signals_def = {} 

        return ok
    
    def get_input_brokers(self, rt_app):
        ok = True
        ret = {}
        broker_classes = {}

        for signal_name in self._signals_def:
            broker_class = self.get_broker_class(signal_name, SignalDirection.INPUT)
            if broker_class is not None:
                if 'Consumers' in self._signals_def[signal_name]:
                    for consumer_name in self._signals_def[signal_name]['Consumers']:
                        if consumer_name not in broker_classes:
                            broker_classes[consumer_name] = []
                        if broker_class not in broker_classes[consumer_name]:
                            broker_classes[consumer_name].append(broker_class)

        for consumer_name in broker_classes:
            fun = rt_app.functions.find(consumer_name)
            for broker_class in broker_classes[consumer_name]:
                broker = broker_class()
                ok = broker.setup(fun, self)
                if ok:
                    if consumer_name not in ret:
                        ret[consumer_name] = []
                    ret[consumer_name].append(broker)
                else:
                    self._logger.critical(f'Failed to setup input broker for function {consumer_name}')
                    break
            if not ok:
                break

        return (ok, ret)

    def get_output_brokers(self, rt_app):
        ok = True
        ret = {}
        broker_classes = {}

        for signal_name in self._signals_def:
            broker_class = self.get_broker_class(signal_name, SignalDirection.OUTPUT)
            if broker_class is not None:
                if 'Producers' in self._signals_def[signal_name]:
                    for producer_name in self._signals_def[signal_name]['Producers']:
                        if producer_name not in broker_classes:
                            broker_classes[producer_name] = []
                        if broker_class not in broker_classes[producer_name]:
                            broker_classes[producer_name].append(broker_class)

        for producer_name in broker_classes:
            fun = rt_app.functions.find(producer_name)
            for broker_class in broker_classes[producer_name]:
                broker = broker_class()
                ok = broker.setup(fun, self)
                if ok:
                    if producer_name not in ret:
                        ret[producer_name] = []
                    ret[producer_name].append(broker)
                else:
                    self._logger.critical(f'Failed to setup output broker for function {producer_name}')
                    break
            if not ok:
                break

        return (ok, ret)

    def get_broker_class(self, signal_name, signal_direction):
        ret = MemoryMapInputBroker
        if signal_direction == SignalDirection.OUTPUT:
            ret = MemoryMapOutputBroker
        return ret
    
    def synchronise(self):
        return True

    def prepare_next_state(self, next_state):
        return True
    
    def stop(self):
        return True
    
    def setup(self):
        return True

    @property
    def is_locked(self):
        return self._is_locked
 
    @property
    def signals_def(self):
        return self._signals_def
    
class GAMDataSource(DataSource):

    def __init__(self, name):
        super().__init__(name)

    
class RealTimeState(ReferenceContainer):

    def __init__(self, name):
        super().__init__(name)

class RealTimeThread(ReferenceContainer):

    def __init__(self, name):
        super().__init__(name)
        self._function_names = []

    @property
    def function_names(self):
        return self._function_names

    def initialise(self, cfg_data):
        ok = super().initialise(cfg_data)
        if ok:
            ok = 'Functions' in cfg_data
            if ok:
                self._function_names = cfg_data['Functions']
            else:
                self._logger.critical(f'Functions are not defined for the RealTimeThread {self.name}')
        return ok

class GAMScheduler(MARTeObject):

    def __init__(self, name):
        super().__init__(name)
        self._executables = {}
        self._current_rt_threads = []
        self._current_state = None
        self._running = False
        self._timings_data_source = None
        self._last_start_time = 0

    def configure_scheduler(self, rt_app):
        ok = True
        for state in rt_app.states:
            ok = self._configure_scheduler_state(rt_app, state)
            if not ok:
                self._logger.critical(f'Failed to configure state with name {state.name}')
                break
        if ok:
            self._timings_data_source = rt_app.timings_data_source
        return ok
    
    def prepare_next_state(self, current_state, next_state):
        self._logger.info(f'Changing to state {next_state} from state {current_state}')
        ok = next_state in self._executables
        if ok:
            self._current_state = next_state
            self._running = True
        else:
            self._logger.critical(f'The state {next_state} does not exist in the executable list')
        return ok
    
    def execute(self):
        rt_thread_names = list(self._executables[self._current_state].keys())
        for rt_thread_name in rt_thread_names:
            self._logger.info(f'In state {self._current_state} starting thread {rt_thread_name}')
            rt_thread = threading.Thread(target=self._thread_execute, args=(rt_thread_name, ))
            rt_thread.start()
            self._current_rt_threads.append(rt_thread)

        return True
    
    def stop(self):
        self._running = False
        self._logger.info(f'Stopping scheduler. Going to wait for all the threads to stop.')
        for rt_thread in self._current_rt_threads:
            rt_thread.join()
        self._logger.info(f'Scheduler stopped.')

    def _thread_execute(self, rt_thread_name):
        while self._running:
            self._execute_single_cycle(self._current_state, rt_thread_name)
    
    def _execute_single_cycle(self, state_name, thread_name):
        ok = True
        start_time_us = int(time.time() * 1e6)
        for idx, executable in enumerate(self._executables[state_name][thread_name]):
            ok = executable.execute()
            exec_time_us = int(time.time() * 1e6) - start_time_us
            self._timings_data_source.update_timing_signal(executable.get_timing_signal_name(), exec_time_us)
            if not ok:
                self._logger.critical(f'Failed to execute single cycle: {executable.name}')
                break
        
        current_time = int(time.time() * 1e6)
        if self._last_start_time != 0:
            signal_name = f'{state_name}.{thread_name}_CycleTime'
            cycle_time = current_time - self._last_start_time
            self._timings_data_source.update_timing_signal(signal_name, cycle_time)
        self._last_start_time = current_time

        return ok
        

    def _configure_scheduler_state(self, rt_app, state):
        rt_threads = state.find('Threads')
        ok = rt_threads is not None
        if ok:
            for rt_thread in rt_threads:
                ok = self._configure_scheduler_rt_thread(rt_app, state, rt_thread)
                if not ok:
                    self._logger.critical(f'Failed to configure thread with name {rt_thread.name}')
                    break
        else:
            self._logger.critical(f'Threads not found in the State {state.name}')
        return ok
    
    def _configure_scheduler_rt_thread(self, rt_app, state, rt_thread):
        ok = True
        for rt_thread_function_name in rt_thread.function_names:
            input_brokers = []
            output_brokers = []
            fun = rt_app.functions.find(rt_thread_function_name)
            if fun is not None:
                if fun.name in rt_app.input_brokers:
                    for input_broker in rt_app.input_brokers[fun.name]:
                        if input_broker.synchronising:
                            input_brokers = [input_broker] + input_brokers
                        else:
                            input_brokers.append(input_broker)

                if fun.name in rt_app.output_brokers:
                    for output_broker in rt_app.output_brokers[fun.name]:
                        if output_broker.synchronising:
                            output_brokers.append(output_broker)
                        else:
                            output_brokers = [output_broker] + output_brokers
                if state.name not in self._executables:
                    self._executables[state.name] = {}
                if rt_thread.name not in self._executables[state.name]:
                    self._executables[state.name][rt_thread.name] = []
                for input_broker in input_brokers:
                    self._executables[state.name][rt_thread.name].append(input_broker)
                self._executables[state.name][rt_thread.name].append(fun)
                for output_broker in output_brokers:
                    self._executables[state.name][rt_thread.name].append(output_broker)
            else:
                ok = False
                self._logger.critical(f'Could not find {rt_thread_function_name} in the functions list')
                break
        return ok

class TimingDataSource(DataSource):

    def __init__(self, name):
        super().__init__(name)

    def add_timing_signal(self, signal_name):
        self._signals_def[signal_name] = {
            'Type': 'uint32',
            'Value': 0
        }

    def update_timing_signal(self, signal_name, time_us):
        self._signals_def[signal_name]['Value'] = time_us

class RealTimeApplication(ReferenceContainer):

    def __init__(self, name):
        super().__init__(name)
        self._cfg_data = []
        self._functions = None
        self._data_sources = None
        self._states = None
        self._scheduler = None
        self._input_brokers = {}
        self._output_brokers = {}
        self._current_state = None

    @property
    def functions(self):
        return self._functions
    
    @property
    def data_sources(self):
        return self._data_sources

    @property
    def states(self):
        return self._states
    
    @property
    def input_brokers(self):
        return self._input_brokers
    
    @property
    def output_brokers(self):
        return self._output_brokers
    
    @property
    def timings_data_source(self):
        return self._timings_data_source

    def configure(self):
        self._logger.info(f'Going to configure the RealTimeApplication with name: {self.name}')

        self._functions = self.find('Functions')
        ok = self._functions is not None
        if not ok:
            self._logger.critical('Functions not found in the RealTimeApplication')
        if ok:
            ok = self._flatten_functions_types(self._functions)
        if ok:
            self._data_sources = self.find('Data')
            ok = self._data_sources is not None
            if not ok:
                self._logger.critical('Data not found in the RealTimeApplication')

        if ok:
            self._states = self.find('States')
            ok = self._states is not None
            if not ok:
                self._logger.critical('States not found in the RealTimeApplication')
        
        if ok:
            self._scheduler = self.find('Scheduler')
            ok = self._scheduler is not None
            if not ok:
                self._logger.critical('Scheduler not found in the RealTimeApplication')

        if ok:
            ok = self._add_timing_signals()
        if ok:
            ok = self._flatten_data_sources_types(self._data_sources)
        if ok:
            ok = self._resolve_signals_all_states()
        if ok:
            ok = self._resolve_data_sources_brokers()
        if ok:
            ok = self._setup_functions()
        if ok:
            ok = self._setup_data_sources()
        if ok:
            ok = self._scheduler.configure_scheduler(self)
        return ok

    def prepare_next_state(self, next_state):
        ok = True
        for data_source in self._data_sources:
            ok = data_source.prepare_next_state(next_state)
            if not ok:
                self._logger.critical(f'Failed to prepare_next_state for DataSource: {data_source.name}')
                break
        if ok:
            ok = self._scheduler.prepare_next_state(self._current_state, next_state)
        if ok:
            self._current_state = next_state
        return ok

    def run(self):
        ok = self._scheduler.execute()
        return ok
    
    def stop(self):
        for data_source in self._data_sources:
            if not data_source.stop():
                self._logger.critical(f'Failed to stop DataSource: {data_source.name}')
        ok = self._scheduler.stop()
        return ok
    
    def _add_timing_signals(self):
        self._timings_data_source = self.data_sources.find('Timings')
        ok = self._timings_data_source is not None
        if ok:
            for fun in self._functions:
                self._timings_data_source.add_timing_signal(f'{fun.name}_ReadTime')
                self._timings_data_source.add_timing_signal(f'{fun.name}_ExecTime')
                self._timings_data_source.add_timing_signal(f'{fun.name}_WriteTime')
        else:
            self._logger.critical(f'Timings DataSource missing')
        if ok:
            for state in self._states:
                for rt_threads in state:
                    for rt_thread in rt_threads:
                        self._timings_data_source.add_timing_signal(f'{state.name}.{rt_thread.name}_CycleTime')
        return ok
    
    def _flatten_functions_types(self, functions_container):
        ok = True
        for fun in functions_container:
            ok = isinstance(fun, GAM)
            if not ok:
                ok = isinstance(fun, ReferenceContainer)
            if not ok:
                self._logger.critical(f'The Function with name {fun.name} is not an instance of a GAM or of a ReferenceContainer')
                break
            if ok:
                if isinstance(fun, GAM):
                    ok = self._flatten_signal_def(fun.input_signals_def, fun.name, is_data_source=False)
                    if ok:
                        ok = self._flatten_signal_def(fun.output_signals_def, fun.name, is_data_source=False)
                else:
                    ok = self._flatten_functions_types(fun)
            if not ok:
                break

        return ok
    
    def _flatten_data_sources_types(self, data_sources_container):
        ok = True
        for data_source in data_sources_container:
            ok = isinstance(data_source, DataSource)
            if not ok:
                ok = isinstance(data_source, ReferenceContainer)
            if not ok:
                self._logger.critical(f'The DataSource with name {data_source.name} is not an instance of a DataSource or of a ReferenceContainer')
                break
            if ok:
                if isinstance(data_source, DataSource):
                    ok = self._flatten_signal_def(data_source.signals_def, data_source.name, is_data_source=True)
                else:
                    ok = self._flatten_data_sources_types(data_source)
            if not ok:
                break

        return ok
    
    def _resolve_signals_all_states(self):
        ok = True
        all_function_names_in_all_states = []
        for state in self._states:
            rt_threads = state.find('Threads')
            ok = rt_threads is not None
            if ok:
                for rt_thread in rt_threads:
                    for rt_thread_function_name in rt_thread.function_names:
                        if rt_thread_function_name not in all_function_names_in_all_states:
                            all_function_names_in_all_states.append(rt_thread_function_name)
            else:
                self._logger.critical(f'Threads not found in the State {state.name}')
                break

        if ok:
            ok = self._resolve_signals(all_function_names_in_all_states)
        return ok
    
    def _resolve_signals(self, fun_list):
        ok = True
        for fun_name in fun_list:
            fun = self._functions.find(fun_name)
            ok = fun is not None
            if not ok:
                self._logger.critical(f'The function with name {fun_name} does not exist')
            if ok:
                for signal_name in fun.input_signals_def:
                    fun_signal_def = fun.input_signals_def[signal_name]
                    ok = self._resolve_signal(signal_name, fun_name, fun_signal_def, SignalDirection.INPUT)
                    if not ok:
                        self._logger.critical(f'Failed to resolve input signal {signal_name} for function with name {fun_name}')
                        break
            if ok:
                for signal_name in fun.output_signals_def:
                    fun_signal_def = fun.output_signals_def[signal_name]
                    ok = self._resolve_signal(signal_name, fun_name, fun_signal_def, SignalDirection.OUTPUT)
                    if not ok:
                        self._logger.critical(f'Failed to resolve output signal {signal_name} for function with name {fun_name}')
                        break
            if not ok:
                break
        return ok
    
    def _resolve_signal(self, signal_name, fun_name, fun_signal_def, signal_direction):
        ok = 'DataSource' in fun_signal_def
        if not ok:
            self._logger.critical(f'Signal with name {signal_name} does not have a DataSource defined')
        if ok:
            data_source_name = fun_signal_def['DataSource']
            data_source = self._data_sources.find(data_source_name)
            ok = data_source is not None
            if not ok:
                self._logger.critical(f'The DataSource {data_source_name} for signal with name {signal_name} does not exist')
        if ok:
            properties = {'Type': None, 'NumberOfElements' : 1}
            qualified_name = signal_name
            if 'Alias' in fun_signal_def:
                qualified_name = fun_signal_def['Alias']
            else:
                fun_signal_def['Alias'] = qualified_name
            if qualified_name not in data_source.signals_def:
                ok = not data_source.is_locked
                if ok:
                    data_source.signals_def[qualified_name] = {}
                    for prop_name in properties:
                        if prop_name in fun_signal_def:
                            data_source.signals_def[qualified_name][prop_name] = fun_signal_def[prop_name]
                else:
                    self._logger.critical(f'Trying to add {qualified_name} to DataSource {data_source_name} which is Locked')
            if ok:
                data_source_signal_def = data_source.signals_def[qualified_name]
            if ok:
                for prop_name in properties:
                    fun_signal_prop = None
                    data_source_signal_prop = None
                    if prop_name in fun_signal_def:
                        fun_signal_prop = fun_signal_def[prop_name]
                    if prop_name in data_source_signal_def:
                        data_source_signal_prop = data_source_signal_def[prop_name]
                    
                    prop_default = properties[prop_name]
                    ok = not ((fun_signal_prop is None) and (data_source_signal_prop is None))
                    if ok:
                        if fun_signal_prop is None:
                            fun_signal_def[prop_name] = data_source_signal_def[prop_name]
                        elif data_source_signal_def is None:
                            data_source_signal_def[prop_name] = fun_signal_def[prop_name]
                        else:
                            ok = fun_signal_def[prop_name] == data_source_signal_def[prop_name]
                            if not ok:
                                self._logger.critical(f'For signal with name {signal_name} the property {prop_name} has different values in the Function ({prop_name} = {fun_signal_def[prop_name]}) and in the DataSource ({prop_name} = {data_source_signal_def[prop_name]})')
                    else:
                        if prop_default is not None:
                            ok = True
                            fun_signal_def[prop_name] = prop_default 
                            data_source_signal_def[prop_name] = prop_default 
                        else:
                            self._logger.critical(f'For signal with name {signal_name} the property {prop_name} shall be defined either in the Function or in the DataSource')

                    if not ok:
                        break
            if ok:
                synch_properties = ['Frequency', 'Trigger']
                for synch_prop in synch_properties:
                    if synch_prop in fun_signal_def:
                        data_source_signal_def[synch_prop] = fun_signal_def[synch_prop]
                        self._logger.debug(f'Setting {synch_prop} for signal {signal_name} from function {fun_name} in data source {data_source_name}')
            if ok:
                if 'Consumers' not in data_source_signal_def:
                    data_source_signal_def['Consumers'] = []
                if 'Producers' not in data_source_signal_def:
                    data_source_signal_def['Producers'] = []
                if signal_direction == SignalDirection.INPUT:
                    data_source_signal_def['Consumers'].append(fun_name)
                elif signal_direction == SignalDirection.OUTPUT:
                    data_source_signal_def['Producers'].append(fun_name)
            if ok:
                n_elements = fun_signal_def['NumberOfElements']
                if n_elements > 1:
                    fun_signal_def['Value'] = [0] * n_elements
                    data_source_signal_def['Value'] = [0] * n_elements
                else:
                    fun_signal_def['Value'] = 0
                    data_source_signal_def['Value'] = 0

        return ok
    
    def _flatten_signal_def(self, signals_def, obj_name, is_data_source):
        ok = True
        signals_to_add = {}
        for signal_name in signals_def:
            signal_def = signals_def[signal_name]
            if not is_data_source:
                ok = 'DataSource' in signal_def
                if ok:
                    data_source = signal_def['DataSource']
                else:
                    self._logger.critical(f'DataSource not defined for signal {signal_name} in {obj_name}')
            if ok:
                type_defined = 'Type' in signal_def
                if type_defined:
                    signal_type = signal_def['Type']
                if type_defined and l1portability.is_type_structured(signal_type):
                    alias = None
                    if 'Alias' in signal_def:
                        alias = signal_def['Alias']
                    #self._logger.debug(f'Signal type {signal_type} is structured')
                    ok = signal_type in ObjectRegistryDatabase.FLATTENED_TYPES_REGISTER
                    if ok:
                        for i, signal_member_name in enumerate(ObjectRegistryDatabase.FLATTENED_TYPES_REGISTER[signal_type]):
                            signal_member_type_i = ObjectRegistryDatabase.FLATTENED_TYPES_REGISTER[signal_type][signal_member_name]['type']
                            signal_member_n_els_i = ObjectRegistryDatabase.FLATTENED_TYPES_REGISTER[signal_type][signal_member_name]['n_elements']
                            if alias is None or is_data_source: 
                                qualified_name = f'{signal_name}.{signal_member_name}'
                            else:
                                qualified_name = f'{alias}.{signal_member_name}'
                            signals_to_add[qualified_name] = {
                                'Type': signal_member_type_i,
                                'NumberOfElements': signal_member_n_els_i
                            }
                            if not is_data_source:
                                signals_to_add[qualified_name]['DataSource'] = data_source
                    else:
                        self._logger.critical(f'Signal with type {signal_type} is not registered')
                        break
                else:
                    signals_to_add[signal_name] = signal_def
            else:
                self._logger.critical(f'Type not defined for signal {signal_name} in {obj_name}')
                ok = False
                break
        if ok:
            signals_def.clear()
            signals_def.update(signals_to_add)
        return ok
    
    def _resolve_data_sources_brokers(self):
        ok = True
        for data_source in self._data_sources:
            (ok, brokers) = data_source.get_input_brokers(self)
            if not ok:
                self._logger.critical(f'Failed to get input brokers for {data_source.name}')
            if ok:
                for fun_name in brokers:
                    if fun_name in self._input_brokers:
                        self._input_brokers[fun_name] += brokers[fun_name]
                    else:
                        self._input_brokers[fun_name]= brokers[fun_name]
            if ok:
                (ok, brokers) = data_source.get_output_brokers(self)
                if not ok:
                    self._logger.critical(f'Failed to get output brokers for {data_source.name}')
            if ok:
                for fun_name in brokers:
                    if fun_name in self._output_brokers:
                        self._output_brokers[fun_name] += brokers[fun_name]
                    else:
                        self._output_brokers[fun_name] = brokers[fun_name]
            if not ok:
                break
        return ok
    
    def _setup_functions(self):
        ok = True
        for fun in self._functions:
            ok = fun.setup()
            if not ok:
                self._logger.critical(f'Failed to setup Function: {fun.name}')
                break
        return ok

    def _setup_data_sources(self):
        ok = True
        for data_source in self._data_sources:
            ok = data_source.setup()
            if not ok:
                self._logger.critical(f'Failed to setup DataSource: {data_source.name}')
                break
        return ok
 

