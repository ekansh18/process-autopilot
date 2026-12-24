class CannotRead(ValueError):
    """The file can't be used. The message is written for the person who uploaded it."""


class ColumnsNeeded(CannotRead):
    """The table is fine, but someone has to say which column is which."""

    def __init__(self, columns: list[str], guess: dict[str, str | None]):
        super().__init__("Choose which columns hold the case, the step and the time.")
        self.columns, self.guess = columns, guess
