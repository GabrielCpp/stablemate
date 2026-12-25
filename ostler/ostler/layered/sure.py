from __future__ import annotations

from ostler.layered.grammar import word


class Sure:
    pass


@word("out", "The answer was captured from the real thing. It takes the date and the file that holds the capture.")
class seen(Sure):
    def __init__(self, date, capture):
        self.date, self.capture = (date, capture)


@word(
    "out",
    "The place said no. It takes how sure the book is, and `reason`: the path of the reason in the answer, or the text that stands for it. `otherwise` is the text when that path holds nothing.",
)
class refused(Sure):
    def __init__(self, sure=None, *, reason=None, otherwise=None):
        self.sure, self.reason, self.otherwise = (sure, reason, otherwise)


@word("out", "Nobody saw it. The reason to believe it.")
class assumed(Sure):
    def __init__(self, why):
        self.why = why

    def __repr__(self):
        return f"assumed({self.why!r})"


class Ours(Sure):
    def __repr__(self):
        return "ours"


ours = Ours()


@word("out", "Nobody knows. The question to answer first. It may stand wherever a value belongs, and so may assumed.")
class asked(Sure):
    def __init__(self, question):
        self.question = question

    def __repr__(self):
        return f"asked({self.question!r})"
