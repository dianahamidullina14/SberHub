"""Ограничение времени вызова. Поток нельзя убить, поэтому мы просто перестаём ждать."""

import threading


class CallTimeout(Exception):
    """Вызов не уложился в отведённое время."""


class ModelTimeout(RuntimeError):
    """Модель не ответила за model_timeout. Отличается от таймаута инструмента."""

    def __init__(self, seconds):
        super().__init__(f"Таймаут модели: ответ не получен за {seconds} с")
        self.seconds = seconds


def call_with_timeout(fn, timeout, *args, **kwargs):
    box = {}

    def target():
        try:
            box["value"] = fn(*args, **kwargs)
        except BaseException as error:  # передадим исключение в основной поток
            box["error"] = error

    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        raise CallTimeout()
    if "error" in box:
        raise box["error"]
    return box["value"]
