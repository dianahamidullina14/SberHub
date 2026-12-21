"""Один запрос к агенту; workspace — папка, из которой вызвали команду."""

import argparse
import logging
from pathlib import Path
import sys

from .clients import DeepSeekModel
from .config import Config
from .diagnostics import describe_error
from . import harness
from .transcript import Transcript


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog=Path(sys.argv[0]).name.removesuffix(".exe"), description=__doc__,
        epilog='Пример: %(prog)s "Что в файле README.md?"',
    )
    parser.add_argument("question", nargs="+", help="Запрос, с кавычками или без")
    args = parser.parse_args(argv)
    question = " ".join(args.question).strip()
    if not question:
        parser.error("передайте непустой запрос")

    model = None
    log = None
    try:
        # Зафиксируйте папку запуска до первого обращения к модели.
        root = Path.cwd().resolve(strict=True)
        config = Config.from_env(workspace_root=root)
        config.bind_workspace(root)
        if config.log_events:
            logging.basicConfig(level=logging.INFO, format="%(message)s")
        model = DeepSeekModel(config=config)
        log = Transcript(model, root)
        result = harness.run(log, question, config)
        log.write("finish", reason=result.reason, last_message=result.messages[log.sent:],
                  total_tokens=log.tokens)
        if result.reason == "max_steps":
            raise RuntimeError(
                f"max_steps: достигнут лимит {config.max_steps} запросов к модели"
            )
        print(f"Ответ: {result.answer}")
        return 0
    except Exception as error:
        if log is not None:
            log.write("error", error=f"{type(error).__name__}: {error}")
        print(f"Ошибка: {describe_error(error)}", file=sys.stderr)
        return 1
    finally:
        if log is not None:
            print(f"Лог: {log.path} | токенов: {log.tokens}", file=sys.stderr)
        if model is not None:
            model.close()