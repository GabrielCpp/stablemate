"""The app the `lender` sample book describes, with a way to break it once."""

from datetime import UTC, datetime, timedelta

from ostler.layered.play.calling import Came

USAGE = Came(2, "", "usage: lender add TITLE | lend ID PERSON [--days N] | back ID | list [--out]\n")
CLOSED = Came(1, "", "The list cannot be opened.\n")


class LenderApp:
    def __init__(self, broken=""):
        self.items, self.broken, self.gone = [], broken, False

    def call(self, method, path, headers, body):
        raise NotImplementedError

    def cut(self):
        self.gone = True
        return True

    def restore(self):
        self.gone = False

    def printed(self):
        return None

    def command(self, words, text="", settings=None):
        match words:
            case ["add", title]:
                return self.add(title.strip())
            case ["lend", number, person]:
                return self.lend(number, person, 14)
            case ["lend", number, person, "--days", days] if days.isdigit() and 1 <= int(days) <= 90:
                return self.lend(number, person, int(days))
            case ["back", number]:
                return self.back(number)
            case ["list"] | ["list", "--out"]:
                return self.show(len(words) == 2)
        return USAGE

    def add(self, title):
        if not 1 <= len(title) <= 80:
            return Came(1, "", "A title has 1 to 80 characters.\n")
        if self.gone:
            return CLOSED
        self.items.append({"id": len(self.items) + 1, "title": title, "person": None, "due": None})
        return Came(0, f"Added {len(self.items)}: {title}\n")

    def found(self, number):
        item = next((each for each in self.items if str(each["id"]) == number), None)
        if item is None and not (number.isdecimal() and str(int(number)) == number):
            return None, Came(1, "", f"No item {number}.\n")
        if self.gone:
            return None, CLOSED
        return item, Came(1, "", f"No item {number}.\n")

    def lend(self, number, person, days):
        item, told = self.found(number)
        if item is None:
            return told
        if item["person"] and self.broken != "twice":
            return Came(3, "", f"{item['title']} is already with {item['person']}.\n")
        due = datetime.now(UTC).date() + timedelta(days=days + (self.broken == "late"))
        item.update(person=person, due=due.isoformat())
        return Came(0, f"{item['title']} is with {person} until {item['due']}\n")

    def back(self, number):
        item, told = self.found(number)
        if item is None:
            return told
        item.update(person=None, due=None)
        return Came(0, f"{item['title']} is back\n")

    def show(self, out):
        if self.gone:
            return CLOSED
        rows = sorted((each for each in self.items if each["person"] or not out), key=lambda each: each["title"].lower())
        lines = [f"{each['id']}  {each['title']}" + (f"  {each['person']}, {each['due']}" if each["person"] else "") for each in rows]
        if self.broken == "bare":
            lines = [line.partition("  ")[2] for line in lines]
        return Came(0, "".join(f"{line}\n" for line in lines or ["Nothing here."]))
