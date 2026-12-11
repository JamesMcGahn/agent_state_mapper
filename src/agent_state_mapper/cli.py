import questionary
from questionary import Choice


class CLI:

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
        questionary.print(f"ERROR: {message}", style="bold fg:red")

    def print_info(self, message: str) -> None:
        self.end_progress()
        questionary.print(message)

    def print_warn(self, message: str) -> None:
        self.end_progress()
        questionary.print(message, style="bold fg:yellow")

    def print_status(self, message: str) -> None:
        self.end_progress()
        questionary.print(message, style="bold fg:cyan")

    def print_color(self, message: str, color: str) -> None:
        self.end_progress()
        questionary.print(message, style=f"bold fg:{color}")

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

    def checkbox(self, question: str, choices: list[Choice]) -> Choice:
        question = questionary.checkbox(question, choices=choices)
        return question.ask()
