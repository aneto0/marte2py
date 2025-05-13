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
from marte2py.core import l1portability

class MARTeObject:

    def __init__(self, name):
        self._name = name
        self._parent = None
        self._logger = logging.getLogger(f'{self.__class__.__name__}:{name}') #To allow logging the class name (as opposed to the package name)

    @property
    def name(self):
        return self._name
    
    @property
    def parent(self):
        return self._parent

    @parent.setter
    def parent(self, new_parent):
        self._parent = new_parent

    def initialise(self, cfg_data):
        return True
    
    def destroy(self):
        pass
    
    def read_parameter(self, cfg_data, parameter_name, required = True, default_value = None):
        ret = None
        ok = True
        if parameter_name in cfg_data:
            ret = cfg_data[parameter_name]
        if ret is None:
            if required:
                ok = False
                self._logger.critical(f'For object with name {self.name} the parameter {parameter_name} was not specified')
            else:
                ret = default_value
        if ok:
            self._logger.debug(f'For object with name {self.name} the parameter {parameter_name} was loaded with value {ret}')
        return (ok, ret)
    
    def _load_class_instance(self, obj_name, cfg_data):
        obj_inst = None
        ok = 'Class' in cfg_data
        if ok: 
            class_name = cfg_data['Class']
            ok = class_name in ObjectRegistryDatabase.CLASS_REGISTER
            if ok:
                obj_inst = ObjectRegistryDatabase.CLASS_REGISTER[class_name](obj_name)
                self._logger.debug(f'Successfully loaded {obj_name} of type {class_name}')
            else:
                self._logger.critical(f'For {obj_name} Class name {class_name} is not registered')
        else:
            self._logger.critical(f'Class does not exist in object {obj_name}')
        return obj_inst

    def _expand_structured_signal(self):
        pass

    def __str__(self) -> str:
        depth = -1
        parent = self.parent
        while parent is not None:
            parent = parent.parent
            depth += 1
        spaces = ' ' * depth * 2
        ret = f'{spaces}{self.name} - {type(self)}\n'
        return ret

class ReferenceContainer(MARTeObject):

    def __init__(self, name):
        super().__init__(name)
        self._children = {}
 
    def initialise(self, cfg_data):
        ok = super().initialise(cfg_data)
        if ok:
            for node_name in cfg_data:
                node_data = cfg_data[node_name]
                if node_name[0] in ObjectRegistryDatabase.NEW_INSTANCE_PREFIX:
                    node_name = node_name[1:]
                    obj_inst = self._load_class_instance(node_name, node_data)
                    ok = obj_inst is not None
                    if ok:
                        ok = obj_inst.initialise(node_data)
                        if not ok:
                            self._logger.critical(f'Failed to initialise object {node_name}')
                    if ok:
                        obj_inst.parent = self
                        self._children[node_name] = obj_inst
                    if not ok:
                        break
        return ok
    
    @property
    def children(self):
        return self._children
    
    def _add_objs_to_destruction_array(self, arr):
        for child in self:
            if isinstance(child, ReferenceContainer):
                child._add_objs_to_destruction_array(arr)
            arr.insert(0, child)


    def find(self, path):
        ret = None
        path_r = path.split('.')
        current_node_name = path_r[0]
        if current_node_name in self._children:
            if len(path_r) == 1:
                ret = self._children[current_node_name]
            else:
                child = self._children[current_node_name]
                if isinstance(child, ReferenceContainer):
                    ret = child.find(path_r[1:])
        return ret
    
    def __iter__(self):
        return iter(self._children.values())

    def __str__(self) -> str:
        depth = -1
        parent = self.parent
        while parent is not None:
            parent = parent.parent
            depth += 1
        spaces = ' ' * depth * 2
        ret = f'{spaces}{self.name} - {type(self)}\n'
        for child_name in self._children:
            child = self._children[child_name]
            ret += f'{str(child)}'
        return ret

class IntrospectionStructure(MARTeObject):

    def __init__(self, name):
        super().__init__(name)

    def initialise(self, cfg_data):
        ok = super().initialise(cfg_data)
        if ok:
            self._logger.debug(f'Initialising {self.name}')
            type_name = self.name
            ObjectRegistryDatabase.TYPE_REGISTER[type_name] = cfg_data
            if type_name not in ObjectRegistryDatabase.FLATTENED_TYPES_REGISTER:
                ObjectRegistryDatabase.FLATTENED_TYPES_REGISTER[type_name] = {}
                        
            for member_name in cfg_data:
                member_cfg_data = cfg_data[member_name]
                if isinstance(member_cfg_data, dict):
                    ok = 'Type' in member_cfg_data
                    if not ok:
                        self._logger.critical(f'Type is not defined for member {member_name}')
                    if ok:
                        member_type = member_cfg_data['Type']
                        ok = 'NumberOfElements' in member_cfg_data
                        if not ok:
                            self._logger.critical(f'NumberOfElements is not defined for member {member_name}')
                    if ok:
                        n_elements = member_cfg_data['NumberOfElements']
                    if ok and l1portability.is_type_structured(member_type):
                        ok = member_type in ObjectRegistryDatabase.FLATTENED_TYPES_REGISTER
                        if not ok:
                            self._logger.critical(f'{member_type} not available in the FLATTENED_TYPES_REGISTER')
                        if ok: 
                            registered_type = ObjectRegistryDatabase.FLATTENED_TYPES_REGISTER[member_type]
                            if n_elements > 1:
                                for n in range(n_elements):
                                    for registered_type_member_name in registered_type:
                                        full_member_type = registered_type[registered_type_member_name]['type']
                                        full_member_n_elements = registered_type[registered_type_member_name]['n_elements']
                                        full_member_name = f'{member_name}[{n}].{registered_type_member_name}'
                                        ObjectRegistryDatabase.FLATTENED_TYPES_REGISTER[type_name][full_member_name] = {
                                            'type': full_member_type,
                                            'n_elements': full_member_n_elements,
                                        }
                            else:
                                for registered_type_member_name in registered_type:
                                    full_member_type = registered_type[registered_type_member_name]['type']
                                    full_member_n_elements = registered_type[registered_type_member_name]['n_elements']
                                    full_member_name = f'{member_name}.{registered_type_member_name}'
                                    ObjectRegistryDatabase.FLATTENED_TYPES_REGISTER[type_name][full_member_name] = {
                                        'type': full_member_type,
                                        'n_elements': full_member_n_elements,
                                    }
                    elif ok:
                        ObjectRegistryDatabase.FLATTENED_TYPES_REGISTER[type_name][member_name] = {
                            'type': member_type,
                            'n_elements': n_elements,
                        }
                    if not ok:
                        break
            return ok

class ObjectRegistryDatabase(ReferenceContainer):


    logger = logging.getLogger(__name__)

    NEW_INSTANCE_PREFIX = ['+', '$', '_']

    CLASS_REGISTER = {
    }

    TYPE_REGISTER = {
    }

    FLATTENED_TYPES_REGISTER = {
    }

    def __init__(self):
        super().__init__('')
        self._cfg_data = None

    @staticmethod
    def register_class(class_name, class_type):
        if class_name not in ObjectRegistryDatabase.CLASS_REGISTER:
            ObjectRegistryDatabase.logger.info(f'Registering class {class_name} with class type: {class_type}')
            ObjectRegistryDatabase.CLASS_REGISTER[class_name] = class_type

    def initialise(self, cfg_data):
        self._cfg_data = cfg_data
        ok = super().initialise(self._cfg_data)
        return ok

    def destroy(self):
        all_objs = []
        self._add_objs_to_destruction_array(all_objs)
        for obj in all_objs:
            obj.destroy()

