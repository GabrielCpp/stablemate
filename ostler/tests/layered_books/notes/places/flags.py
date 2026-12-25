from ostler.words import *

class Flags(Place):
    """The switches the team turns without a release."""
    at = At(library, "launchdarkly-server-sdk")
    signed_by = "nobody"
    sample = "captures/flags.json"
