from ostler.words import *
from ..rules.says import says

no_note = Shows(call, status=404, body=says("no such note"))
