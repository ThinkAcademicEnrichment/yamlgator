class DEBUG:
    Transformer = False 
    KeyChainTransformer = False 
 
    ValueTransformer = False 
    KeyTransformer = False 

    PathValueTransformer = False 
    YAMLTransformer = False 
    PythonTransformer = False
    PlainTextTransformer = False 

    AtTransformer = False 

    IfTransformer = False 
    IfKeyTransformer = False 

    BangTransformer = False 
    ImportTransformer = False 

    ForTransformer = False
 
from .Transformer import Transformer,TransformerException
from .KeyTransformer import KeyTransformer,KeyTransformerUtility
from .AtTransformer import AtTransformer,AtTransformerUtility
from .IfTransformer import IfTransformer,IfKeyTransformer,IfKeyTransformerUtility,IfTransformerUtility
from .BangTransformer import BangTransformerException,BangTransformer,BangTransformerUtility
from .ImportTransformer import ImportTransformer,ImportTransformerUtility
from .ForTransformer import ForKeyTransformer,ForKeyTransformerUtility

# to eliminate circular imports due to the use of ValueTransformer in ValueValidator
# eventually all utilities will be here
from .ValueTransformer import ValueTransformer
from .YAMLTransformer import YAMLTransformer
from ..validators.ValueValidator import ValueValidator
from ..validators.PathValidator import PathValidator
from .PlainTextTransformer import PlainTextTransformer

class ValueTransformerUtility(ValueTransformer,ValueValidator):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)

class YAMLTransformerUtility(YAMLTransformer,PathValidator):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

class PlainTextTransformerUtility(PlainTextTransformer,PathValidator):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)