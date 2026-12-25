from ostler.words import *

client_id = Setting(str, sources=("SIGN_IN_CLIENT",), missing=Exact("SIGN_IN_CLIENT is not set."))
