"""What a play says when a step stops inside the player, before any line of the book is reached."""

from ostler.book.errors import BookError
from ostler.servicebook.bugs import failure


def test_a_control_that_never_shows_is_told_with_no_line_of_the_player():
    try:
        raise BookError('button "Send reply" did not appear on the screen')
    except BookError as stopped:
        finding = failure('Answers "Somebody answers", step 3', stopped)

    told = finding.text()
    assert 'button "Send reply" did not appear on the screen' in told
    assert 'Answers "Somebody answers", step 3' in told
    assert ".py" not in told
    assert "raise " not in told
