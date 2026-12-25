from ostler.words import *

class NoSuchPage(Screen):
    address = "anything else"
    open_to = "everyone"
    layout = Column(Heading("There is no such page."))
