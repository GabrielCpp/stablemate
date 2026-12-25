from ostler.words import *

class SignInTry(Record):
    """One press on Sign in. Its key comes back with the person, so nobody can send in another's."""
    state = Field(str, drawn="uuid 4")
    code = Field(str, least=1)
