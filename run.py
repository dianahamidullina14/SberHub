"""Один запрос пользователя к harness с настоящим DeepSeek Flash."""

import argparse
import logging
import sys
from pathlib import Path

from clients import DeepSeekModel
from config import Config
from diagnostics import describe_error
import harness


def setup_logging():
    handler = logging.FileHandler(Path(__file__).with_name("harness.log"), encoding="utf-8")
    logger = logging.getLogger("harness")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, usage='%(prog)s "запрос пользователя"', add_help=False,
    )
    parser.add_argument("question", nargs="?", help="Запрос пользователя в кавычках")
    parser.add_argument("-h", "--help", action="help", help="Показать справку")
    args = parser.parse_args(argv)
    if not args.question or not args.question.strip():
        print('Ошибка: передайте непустой запрос, например: python run.py "Сложи 18 и 24"', file=sys.stderr)
        return 2

    setup_logging()
    model = None
    try:
        model = DeepSeekModel()
        result = harness.run(model, args.question, Config.from_env())
        if result.status == "max_steps":
            print(f"Остановлено: достигнут лимит шагов max_steps ({result.steps}). "
                  "Финального ответа модели нет.", file=sys.stderr)
            return 3
        if not isinstance(result.answer, str) or not result.answer.strip():
            raise RuntimeError("Программа завершилась без текстового ответа.")
        print(f"Ответ: {result.answer}")
        return 0
    except Exception as error:
        print(f"Ошибка: {describe_error(error)}", file=sys.stderr)
        return 1
    finally:
        if model is not None:
            model.close()


if __name__ == "__main__":
    sys.exit(main())
