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

from marte2py.core.l2objects import ObjectRegistryDatabase, MARTeObject, ReferenceContainer, IntrospectionStructure

ObjectRegistryDatabase.register_class('Object', MARTeObject)
ObjectRegistryDatabase.register_class('ReferenceContainer', ReferenceContainer)
ObjectRegistryDatabase.register_class('IntrospectionStructure', IntrospectionStructure)

from marte2py.core.l5gams import RealTimeApplication, RealTimeState, RealTimeThread, TimingDataSource, GAMScheduler
ObjectRegistryDatabase.register_class('RealTimeApplication', RealTimeApplication)
ObjectRegistryDatabase.register_class('RealTimeState', RealTimeState)
ObjectRegistryDatabase.register_class('RealTimeThread', RealTimeThread)
ObjectRegistryDatabase.register_class('GAMScheduler', GAMScheduler)
ObjectRegistryDatabase.register_class('TimingDataSource', TimingDataSource)

from marte2py.core.l5gams import DataSource, GAMDataSource
ObjectRegistryDatabase.register_class('DataSource', DataSource)
ObjectRegistryDatabase.register_class('GAMDataSource', GAMDataSource)

from marte2py.core.l5gams import GAM, IOGAM, FlattenedStructIOGAM
ObjectRegistryDatabase.register_class('GAM', GAM)
ObjectRegistryDatabase.register_class('IOGAM', IOGAM)
ObjectRegistryDatabase.register_class('FlattenedStructIOGAM', FlattenedStructIOGAM)