from ostler.words import *

class Prompt(Place):
    """The words sent to the model. They are a file of the book, copied letter for letter."""
    at = At(file, "prompts/review.md")
    sample = "files/review.md"
    read_by = "the model"
