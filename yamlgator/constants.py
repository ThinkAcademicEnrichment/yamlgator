import io
import re
import ast
import yarl
import yaml
import astor
import pathlib
import typing

from copy import copy,deepcopy
from collections import OrderedDict
from functools import partial,reduce
from dataclasses import dataclass
from enum import Enum


try:
    from icecream import ic
    ic.configureOutput(includeContext=True)
except ImportError:  # Graceful fallback if IceCream isn't installed.
    ic = lambda *a: None if not a else (a[0] if len(a) == 1 else a)  # noqa

SPEC_VERSION = "1.1"

KEYCHAIN_SEP = r'/'
KEY_OR_KEYCHAIN_OP = r'))'
KEYCHAIN_LEFT_BOUND = r'{'
KEYCHAIN_RIGHT_BOUND = r'}'

TRUE_VALUES = \
    ("y","Y","yes","Yes","YES",)\
    + ("true","True","TRUE",)\
    + ("on","On","ON",)

FALSE_VALUES = \
    ("n","N","no","No","NO",)\
    + ("false","False","FALSE",)\
    + ("off","Off","OFF")

YAML_EXTENSIONS = {"yaml", "yml"}
PLAINTEXT_EXTENSIONS = {"txt",}

# Add any non-keychain mode fragments here if applicable (e.g., {"/", "raw"})
RESERVED_FRAGMENTS = {"/"}

class REGEXES:
    
    BOOL_VALUE = r'|'.join(TRUE_VALUES) + r'|' + r'|'.join(FALSE_VALUES)

    KEY = r'[a-zA-Z0-9_][a-zA-Z0-9_\.-]*'
    KEYCHAIN = rf'/?(?:{KEY}/)*'

    BOOL_TYPE_KEY = rf'(?:use|is)-{KEY}'
    PATH_TYPE_KEY = rf'{KEY}-(?:path|dir)$'
    URL_TYPE_KEY = rf'{KEY}-url$'

def bool_factory(x):
    if not re.match(REGEXES.BOOL_VALUE, x):
        raise Exception(f"{x} is not a recognized boolean string")
    if x in TRUE_VALUES:
        x = True
    elif x in FALSE_VALUES:
        x = False
    return x

DEFAULT_KEY_TYPES = dict(
    path = (REGEXES.PATH_TYPE_KEY, (pathlib.Path,)),
    url = (REGEXES.URL_TYPE_KEY,(yarl.URL,)),
    bool = (REGEXES.BOOL_TYPE_KEY,(bool_factory,))
)

def is_variable_token(token):
    if str(token)[:len(KEY_OR_KEYCHAIN_OP)] == KEY_OR_KEYCHAIN_OP:
        return True
    return False
