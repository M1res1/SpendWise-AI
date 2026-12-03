"""Domain errors. Services raise these; app/main.py turns them into HTTP responses,
so the service layer never depends on FastAPI."""


class NotFoundError(Exception):
    def __init__(self, what: str, id_: int):
        super().__init__(f"{what} {id_} not found")


class ValidationError(Exception):
    pass
