from ostler.words import *

own_address = Setting(str, sources=("PUBLIC_ADDRESS",), missing=Exact("PUBLIC_ADDRESS is not set."))
