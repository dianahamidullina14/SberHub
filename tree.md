# Дерево рабочей папки

Снимок получен через `list_files(recursive=True)`. Часть служебных/скрытых объектов
возвращена как `blocked` (доступ запрещён) — они отмечены отдельно.

## Корень

- `.env` — `blocked`
- `.env.example`
- `.gitignore`
- `.kerman` — `blocked`
- `.venv/` (виртуальное окружение Python)
- `README.md`
- `app/`
- `instuction.md`
- `local_agent/`
- `local_agent_classroom.egg-info/`
- `logs/`
- `pyproject.toml`
- `requirements.txt`
- `tests/`
- `work/`
- `пустой.txt`
- `tree.md` (этот файл)

## app/

- `.kerman` — `blocked`
- `space-collector/`
  - `README.md`
  - `game.js`
  - `game.new.js`
  - `index.html`
  - `style.css`

## local_agent/

- `__init__.py`
- `cli.py`
- `clients.py`
- `config.py`
- `diagnostics.py`
- `dir_create.py`
- `file_browser.py`
- `file_create.py`
- `file_edit.py`
- `harness.py`
- `history.py`
- `logging_utils.py`
- `run.py`
- `tools.py`
- `transcript.py`
- `workspace.py`
- `__pycache__/` (собранные модули .pyc)

## local_agent_classroom.egg-info/

- `PKG-INFO`
- `SOURCES.txt`
- `dependency_links.txt`
- `entry_points.txt`
- `requires.txt`
- `top_level.txt`

## tests/

- `test_week2.py`
- `test_week3.py`
- `__pycache__/`

## logs/

- `20261216-193220-947000.jsonl`
- `20261216-193412-844400.jsonl`
- `20261216-193546-212800.jsonl`
- `20261216-193643-733700.jsonl`
- `20261216-193807-687800.jsonl`
- `20261216-193956-332100.jsonl`
- `20261216-194116-116200.jsonl`
- `20261216-194338-97000.jsonl`
- `20261217-161039-687600.jsonl`
- `20261217-161153-783900.jsonl`
- `20261217-161211-710100.jsonl`
- `20261217-161229-88200.jsonl`
- `20261217-161238-938700.jsonl`
- `20261217-161248-841600.jsonl`
- `20261217-161305-310400.jsonl`
- `20261217-161453-83400.jsonl`
- `20261217-185447-710100.jsonl`
- `20261217-191534-548200.jsonl`

## work/

- `games/`
  - `.kerman` — `blocked`
  - `bad-site.html`
  - `snake.html`
  - `quest/`
    - `answer.txt`
    - `index.csv`
    - `archive/`
      - `packet-12.txt`
      - `packet-17.txt`

## .venv/ (сокращённо)

- `Include/`
- `Lib/site-packages/`
  - `annotated_types/`, `annotated_types-0.8.0.dist-info/`
  - `anyio/`, `anyio-4.16.0.dist-info/`
  - `dotenv/`, `python_dotenv-1.2.3.dist-info/`
  - `h11/`, `h11-0.16.0.dist-info/`
  - `httpcore2/`, `httpcore2-2.18.1.dist-info/`
  - `httpx2/`, `httpx2-2.18.1.dist-info/`
  - `idna/`, `idna-3.22.dist-info/`
  - `jiter/`, `jiter-0.19.0.dist-info/`
  - `openai/`, `openai-3.8.0.dist-info/`
  - `pip/`, `pip-26.3.1.dist-info/`
  - `pydantic/`, `pydantic-2.14.4.dist-info/`
  - `pydantic_core/`, `pydantic_core-2.50.5.dist-info/`
  - `sniffio/`, `sniffio-1.3.1.dist-info/`
  - `truststore/`, `truststore-0.10.5.dist-info/`
  - `typing_inspection/`, `typing_inspection-0.4.5.dist-info/`
  - `typing_extensions.py`, `typing_extensions-4.16.0.dist-info/`
  - `local_agent_classroom-0.1.0.dist-info/`
  - `__editable__.local_agent_classroom-0.1.0.pth`
  - `__editable___local_agent_classroom_0_1_0_finder.py`
  - `__pycache__/`
- `Scripts/`
  - `Activate.ps1`, `activate`, `activate.bat`, `deactivate.bat`
  - `dotenv.exe`, `httpx2.exe`, `idna.exe`
  - `pip.exe`, `pip3.exe`, `pip3.12.exe`
  - `python.exe`, `pythonw.exe`, `sber.exe`
- `pyvenv.cfg`

## Примечания

- Выдача `list_files` была усечена (`truncated: true`), поэтому содержимое
  `.venv/Lib/site-packages/*` показано не полностью (пакеты перечислены только
  на верхнем уровне). Папка `work/games/quest/archive/` дочитана отдельным
  запросом: `packet-12.txt`, `packet-17.txt`.
- Объекты `.env`, `.kerman` в корне, `app/.kerman`, `work/games/.kerman`
  недоступны для чтения (`blocked`).
