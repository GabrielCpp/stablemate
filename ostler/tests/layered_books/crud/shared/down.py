from ostler.words import *
from ..rules.says import says

down = Shows(call, status=503, body=says("try again later"))
