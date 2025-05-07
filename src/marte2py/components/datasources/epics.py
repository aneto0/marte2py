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

###
# Globals
###
logger = logging.getLogger(__name__)

try:
    import pvaccess
except Exception as ImportError:
    logger.critical(f'pvaccess it not available on this platform the PVADataSources will not work')


from marte2py.core.l5gams import DataSource

class EPICSCAOutput(DataSource):

    def __init__(self, name):
        super().__init__(name)

class EPICSPVAInput(DataSource):

    def __init__(self, name):
        super().__init__(name)

class EPICSPVAOutput(DataSource):

    def __init__(self, name):
        super().__init__(name)

