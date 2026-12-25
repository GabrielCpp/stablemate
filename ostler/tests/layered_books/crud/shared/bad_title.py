from ostler.words import *
from ..rules.says import says

bad_title = Shows(call, status=400, body=says("title must be 1 to 80 characters"))
