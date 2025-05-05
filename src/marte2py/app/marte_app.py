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
import argparse
import json
import logging
import sys
import time

from marte2py.core.l2objects import ObjectRegistryDatabase
from marte2py.core.l5gams import RealTimeApplication

#These imports are needed to force class registration 
from marte2py.components import gams 
from marte2py.components import interfaces 
from marte2py.components import datasources 

###
# Globals
###
logger = logging.getLogger(__name__)

# Create handlers
console_handler = logging.StreamHandler()

# Create formatters and add it to handlers
console_handler_format = logging.Formatter('%(asctime)s - %(filename)s:%(lineno)d - %(levelname)s - %(message)s')
console_handler.setFormatter(console_handler_format)

# Add handlers to the logger
root_logger = logging.getLogger()
root_logger.addHandler(console_handler)

"""
DEFAULT_CLASS_REGISTER = {
    'IOGAM': IOGAM,
    'FlattenedStructIOGAM': FlattenedStructIOGAM,
    'IntrospectionStructure': IntrospectionStructure,
    'ReferenceContainer': ReferenceContainer,
    'RealTimeApplication': RealTimeApplication,
    'RealTimeState': RealTimeState,
    'RealTimeThread': RealTimeThread,
    'GAMScheduler': GAMScheduler,
    'TimingDataSource': TimingDataSource,
    'GAMDataSource': GAMDataSource,
    'LinuxTimer': LinuxTimer,
    'LoggerDataSource': LoggerDataSource,
    'UDP::UDPReceiver': UDPReceiver,
    'EPICSPVADataSource::EPICSPVAInput': EPICSPVAInput,
    'EPICSPVADataSource::EPICSPVAOutput': EPICSPVAOutput,
    'EPICSCA::EPICSCAOutput': EPICSCAOutput
}
"""



if __name__ == '__main__':

    parser = argparse.ArgumentParser(description = 'MARTe PSHProxyApp creator (for the 55.A0).', formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    logOptions = ['CRITICAL', 'ERROR', 'WARNING', 'INFO', 'DEBUG']
    parser.add_argument('-l', '--loglevel', type=str, help='Log level, one of: CRITICAL, ERROR, WARNING, INFO, DEBUG', default='INFO', choices=logOptions)
    parser.add_argument('-f', '--marte_config_file', type=str, help='MARTe configuration file.', required=True)
    parser.add_argument('-a', '--marte_rt_app_name', type=str, help='MARTe RealTimeApplication name.', default='ProxyApp')
    parser.add_argument('-s', '--marte_rt_app_first_state', type=str, help='MARTe RealTimeApplication default state.', default='Idle')

    args = parser.parse_args()
    
    log_criticalities = [logging.CRITICAL, logging.ERROR, logging.WARNING, logging.INFO, logging.DEBUG]
    log_criticality = log_criticalities[logOptions.index(args.loglevel)]
    root_logger.setLevel(log_criticality)
    console_handler.setLevel(log_criticality)

    ok = True
    try:
        with open(args.marte_config_file, 'r') as f:
            marte_app_config = json.load(f)
    except Exception as e:
        logger.critical(f'Failed to load json from {args.marte_config_file}. Error: {e}')
        ok = False

    if ok:
        ord = ObjectRegistryDatabase()
        ok = ord.initialise(marte_app_config)

    if ok:
        rt_app = ord.find(args.marte_rt_app_name)
        ok = rt_app is not None
        if not ok:
            logger.critical(f'Failed to find the RealTimeApplication with name {args.marte_rt_app_name}.')

    if ok:
        ok = isinstance(rt_app, RealTimeApplication)
        if not ok:
            logger.critical(f'The object with name {args.marte_rt_app_name} is not of type RealTimeApplication')
    
    if ok:
        ok = rt_app.configure()
    if ok:
        ok = rt_app.prepare_next_state(args.marte_rt_app_first_state)
    if ok:
        ok = rt_app.run()
    if ok:
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            ok = rt_app.stop()

    ret = 0
    if not ok:
        ret = 1

    sys.exit(ret)