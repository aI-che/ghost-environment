"""Interactive approval for a single reviewed plan."""


def confirm(question):
    try:
        print(f"{question} [y/N] ", end="", flush=True)
        return input().strip().lower() == "y"
    except EOFError:
        return False
