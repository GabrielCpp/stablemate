from ostler.words import *

class Bar(Around):
    """The bar every page has."""
    entries = "all"; on = page
    frame = Column(Row(Icon("boat", name="Studio", width="24px"), Space(), Link("Pictures", goes=Goes("/"))), Inside())
