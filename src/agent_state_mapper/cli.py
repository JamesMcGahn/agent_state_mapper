import questionary
from questionary import Choice
from contextlib import contextmanager
from collections.abc import Generator
from io import StringIO


class CLI:
    def __init__(self):
        self._capture_buffer: StringIO | None = None

    @contextmanager
    def capture_output(self) -> Generator[StringIO]:
        previous_capture = self._capture_buffer
        self._capture_buffer = StringIO()
        try:
            yield self._capture_buffer
        finally:
            self._capture_buffer = previous_capture

    def _print(
        self, message: str, *, style: str | None = None, end: str = "\n"
    ) -> None:
        questionary.print(message, style=style, end=end)
        if self._capture_buffer is not None:
            self._capture_buffer.write(message + end)

    def print_progress(self, message: str) -> None:
        width = max(len(message), getattr(self, "_progress_width", 0))
        print(f"\r{message:<{width}}", end="", flush=True)
        self._progress_width = width

    def end_progress(self) -> None:
        if getattr(self, "_progress_width", 0):
            print(flush=True)
            self._progress_width = 0

    def print_error(self, message: str) -> None:
        self.end_progress()
        self._print(f"ERROR: {message}", style="bold fg:red")

    def print_info(self, message: str) -> None:
        self.end_progress()
        self._print(message)

    def print_warn(self, message: str) -> None:
        self.end_progress()
        self._print(message, style="bold fg:yellow")

    def print_status(self, message: str) -> None:
        self.end_progress()
        self._print(message, style="bold fg:cyan")

    def print_color(self, message: str, color: str) -> None:
        self.end_progress()
        self._print(message, style=f"bold fg:{color}")

    def select(self, question: str, choices: list[Choice]) -> Choice:
        question = questionary.select(question, choices)
        return question.ask()

    def text_input(self, question: str) -> str:
        question = questionary.text(question)
        return question.ask()

    def number_input(self, question: str, range: tuple[int, int]) -> int:
        min, max = range

        def validate_number(value):
            try:
                num = int(value)
                if num < min or num > max:
                    return f"Number must be between {min} and {max}."
                return True
            except ValueError, TypeError:
                return "Please enter a valid number."

        num_input = questionary.text(question, validate=validate_number).ask()
        if num_input is None:
            return 0
        return int(num_input)

    def password_input(self, question: str) -> str:
        question = questionary.password(question)
        return question.ask()

    def checkbox(self, question: str, choices: list[Choice]) -> list[Choice] | None:
        question = questionary.checkbox(question, choices=choices)
        return question.ask()

    def path_input(self, question: str) -> str | None:
        return questionary.path(question).ask()

    def print_key_value(
        self,
        label: str,
        value: str | int,
        width: int = 34,
    ) -> None:
        width = max(width, len(label) + 2)
        self.print_info(f"{label:<{width}}{value}")

    def print_section_header(self, title: str, color: str = "green") -> None:
        self.print_info("")
        self.print_color(title, color)
        self.print_color("----------------------------------------------------", color)
        self.print_info("")

    def print_separator(self, color: str = "green") -> None:
        self.print_info("")
        self.print_color("----------------------------------------------------", color)

    def print_key_value_colored(
        self, label: str, status: str, status_color: str, width: int = 34
    ) -> None:
        self.end_progress()
        width = max(width, len(label) + 2)
        self._print(
            f"{label:<{width}}",
            end="",
        )
        self._print(
            status,
            style=f"bold fg:{status_color}",
        )
