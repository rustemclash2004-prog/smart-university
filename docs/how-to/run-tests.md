# Запуск тестов и проверок

```powershell
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest -v                       # все тесты
python -m pytest -m regression            # регрессионный набор
python -m pytest -m "auth and negative"   # группа по маркерам
python -m pytest --cov                    # покрытие (ветвления), порог 80%
python -m ruff check . --fix              # стиль и импорты
python -m mypy app                        # типы (информативно)
python -m bandit -r app -c pyproject.toml -ll
```
Newman (нужен Node.js и запущенный стек): `npx newman run postman/Smart_University.postman_collection.json -e postman/Docker.postman_environment.json`.
Data-driven проверка правил времени: добавьте `-d postman/data/reservation_cases.json --folder "03 Negative scenarios"`.
