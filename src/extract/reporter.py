from collections.abc import Callable


class ExtractionReporter:
    def __init__(
        self,
        on_log: Callable[[str, str], None] | None = None,
        on_progress: Callable[[int, int, str], None] | None = None,
    ) -> None:
        self.on_log = on_log
        self.on_progress = on_progress

    def log(self, nivel: str, mensagem: str) -> None:
        if self.on_log is not None:
            self.on_log(nivel, mensagem)
        else:
            print(f"[{nivel}] {mensagem}")

    def progress(self, atual: int, total: int, arquivo: str) -> None:
        if self.on_progress is not None:
            self.on_progress(atual, total, arquivo)
