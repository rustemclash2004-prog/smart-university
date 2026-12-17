Төменде `README.md` файлының қазақ тіліне аударылған нұсқасы берілген (Git merge-конфликт белгілері — `<<<<<<< HEAD`, `=======`, `>>>>>>>` — тазартылды):

```markdown
# 🎓 Smart University — LabReserve

Университеттің зертханалық жабдықтарын брондау жүйесі: студенттер мен оқытушыларға арналған веб-интерфейс,
REST API, қайталама брондаудан қорғау, өтінімдерді әкімшінің растауы, хабарландырулар және пайдалану статистикасы.

![Веб-интерфейс: брондау](./docs/img/ui-booking.png)

## 1. Мәселе және мақсат

Жабдық ауызша, чаттар мен кестелер арқылы брондалады: екі адам бір құралды алады, әкімші жүктемені көрмейді,
ал студент құралдың қашан бос екенін білмейді. **Мақсат** — бос уақыт көрінетін, өтінім бір минутта жасалатын,
ал брондаулардың қиылысуы техникалық тұрғыдан мүмкін болмайтын бірыңғай жүйе құру.

## 2. Мүмкіндіктер

- **Орыс және қазақ тілдеріндегі веб-интерфейс** (басты бет `/`): каталог, күннің бос еместік шкаласы, уақытты бір басумен таңдау,
  «Менің брондарым» (ауыстыру және бас тарту), хабарландырулар; әкімші үшін: өтінімдер, басқару, статистика.
- **Бос жабдықты іздеу** қажетті уақытқа және нақты құралдың бос еместік кестесін қарау.
- **Брондау** қиылысуларды, жұмыс сағаттарын және техникалық жай-күйін тексерумен; брондауды ауыстыру және бас тарту.
- **Жабдыққа қызмет көрсету**: ТҚК (техникалық қызмет көрсету) кезінде құралды брондауға болмайды.
- **Интерфейстің екі тілі**: орыс және қазақ, жоғарғы панельдегі «РУС / ҚАЗ» ауыстырғышы, таңдау есте сақталады.
- **Екі қадамды келісу**: брондауды алдымен әкімші, содан кейін проректор растайды; шешімдер журналы, бас тарту себептері, әр қатысушыға хабарландырулар.
- **Өтініштер**: БЖ орнатуға, жабдық сатып алуға, жөндеуге, қолжетімділікке өтінімдер; әр түрге арналған өз келісу жолы, нәтижесімен орындалуы.
- **Рөлдер** (студент, оқытушы, әкімші, проректор), JWT, бөтен деректерді қорғау (BOLA/IDOR).
- **Хабарландырулар** (Strategy паттерні бойынша арналар), **пайдалану статистикасы**, health-check, қателердің бірыңғай форматы.
- **Alembic** миграциялары, **PostgreSQL**, Docker Compose, CI/CD (GitHub Actions).

## 3. Технологиялар

Python 3.11+ · FastAPI · SQLAlchemy 2 (async) · PostgreSQL 16 · Alembic · JWT (PyJWT) + bcrypt · pytest ·
Docker / Docker Compose · GitHub Actions · Postman/Newman · ruff · mypy · bandit.

## 4. Жылдам іске қосу (Docker)

```bash
git clone <репозиторий-URL> && cd smart_university
cp .env.example .env            # міндетті емес: құпиясөздер мен SECRET_KEY ауыстырыңыз
docker compose up --build       # миграциялар қолданылады, PostgreSQL мен API іске қосылады
docker compose exec web python -m app.seed   # демо-деректер (қалауыңыз бойынша)

```

| Нәрсе | Мекенжай |
| --- | --- |
| Веб-интерфейс | http://localhost:8000/ |
| API құжаттамасы (Swagger) | http://localhost:8000/docs |
| Health-check | http://localhost:8000/health |

`app.seed` орындалғаннан кейінгі демо-аккаунттар (`DEMO_MODE=true` болғанда кіру бетінде жылдам кіру батырмалары бар):
`admin@university.edu` / `admin12345`, `prorector@university.edu` / `prorector12345`, `teacher@university.edu` / `teacher12345`, `student@university.edu` / `student12345`.

Тоқтату: `docker compose down` (деректер volume-да сақталады), `docker compose down -v` — деректермен бірге жою.

## 5. Docker-сыз іске қосу

```powershell
py -3.12 -m venv .venv ; .venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
$env:ADMIN_EMAIL="admin@university.edu"; $env:ADMIN_PASSWORD="admin12345"; $env:DEMO_MODE="true"
python -m app.seed
python -m uvicorn app.main:app --reload

```

Әдепкі бойынша SQLite (`test.db`) қолданылады; PostgreSQL үшін `DATABASE_URL` мәнін көрсетіп, `alembic upgrade head` командасын орындаңыз.

## 6. Баптаулар

Барлық параметрлер орта айнымалылары (environment variables) арқылы беріледі (қараңыз: [.env.example](https://www.google.com/search?q=./.env.example) және [docs/reference/configuration.md](https://www.google.com/search?q=./docs/reference/configuration.md)).
Негізгілері: `DATABASE_URL`, `SECRET_KEY`, `ADMIN_EMAIL`/`ADMIN_PASSWORD`, `CAMPUS_UTC_OFFSET_HOURS` (әдепкі бойынша 5, Ақтөбе),
`REQUIRE_AUTH_FOR_RESERVATIONS`, `REQUIRE_VICE_RECTOR_APPROVAL`, `DEMO_MODE`.

## 7. Рөлдер мен қолжетімділік

| Әрекет | Студент / Оқытушы | Әкімші | Проректор |
| --- | --- | --- | --- |
| Каталог, бос уақыт | ✅ (токенсіз) | ✅ | ✅ |
| Брондау, ауыстыру, **өз** брондарынан бас тарту | ✅ | ✅ (кез келген) | тек өзінікі |
| Брондауларды қарау | өзінікі | барлығы | барлығы |
| Өтініш беру (БЖ, жабдық, жөндеу) | ✅ | ✅ | ✅ |
| Брондаулар мен өтініштерді келісудің **1-қадамы** | ❌ | ✅ | ❌ |
| Келісудің **2-қадамы** (проректордың растауы) | ❌ | ❌ | ✅ |
| Өтініштерді орындау («орындалуда», «орындалды») | ❌ | ✅ | ❌ |
| Зертханалар, жабдық, қызмет көрсету, рөлдер, статистика | ❌ | ✅ | ❌ |

**Брондау қалай өтеді:** `pending` → әкімші келісті → `admin_approved` → проректор растады → `approved`. Себебін көрсетіп, кез келген қадамда бас тартуға болады.
Жабдық сатып алу да осы жолмен өтеді (әкімші, содан кейін проректор), ал БЖ орнату, жөндеу және қолжетімділік әкімші арқылы шешіледі. Екінші қадам `REQUIRE_VICE_RECTOR_APPROVAL=false` баптауымен өшіріледі.
Проректорды әкімші тағайындайды (`PATCH /users/{id}/role`), тіркелу кезінде бұл рөл қолжетімсіз ([ADR-0005](https://www.google.com/search?q=./docs/adr/0005-two-step-approval-and-service-requests.md)).

`REQUIRE_AUTH_FOR_RESERVATIONS=false` режимі (әдепкі бойынша) `user_id` арқылы **токенсіз** брондауға мүмкіндік береді;
егер токен берілсе, ол әрдайым қолданылады және бөтен деректер қорғалады. Нақты пайдалану үшін `true` мәнін қосыңыз
(толығырақ: [ADR-0003](https://www.google.com/search?q=./docs/adr/0003-authentication-and-optional-anonymous-mode.md)).

## 8. API

Ресурстар: `/api/v1/{auth, users, laboratories, equipment, equipment-statuses, reservations, requests, notifications, maintenance, statistics}`.
Толық тізім — [docs/reference/api.md](https://www.google.com/search?q=./docs/reference/api.md) және `/docs` мекенжайындағы Swagger. Қателер бірыңғай форматта қайтарылады:

```json
{"error": {"code": "CONFLICT", "message": "Бұл уақыт басқа брондаумен бос емес", "details": {"conflict_with": "reservation", "conflict_id": 7}}}

```

## 9. Тесттер және сапа

```bash
pytest -v                     # 165 тесттік функция (unit, integration, e2e, concurrency, migrations, i18n)
pytest --cov                  # тармақтарды қамту (branch coverage), шегі 80%
ruff check . && mypy app && bandit -r app -c pyproject.toml -ll
newman run postman/Smart_University.postman_collection.json -e postman/Docker.postman_environment.json

```

Толығырақ: [docs/reference/testing.md](https://www.google.com/search?q=./docs/reference/testing.md), [docs/reference/quality.md](https://www.google.com/search?q=./docs/reference/quality.md).

## 10. CI/CD

GitHub Actions: ruff, mypy (ақпараттық), bandit, pip-audit → Python 3.11 және 3.12 нұсқаларында қамту мен артефактілер арқылы тесттер →
Docker-образды жинау, Trivy сканерлеуі, стекті іске қосу, smoke-тест және Newman → GHCR-ге staging-образды жариялау (`main` тармағы).

## 11. Құжаттама

Индекс: [docs/index.md](https://www.google.com/search?q=./docs/index.md). **Курстың әдістемелік материалдарына сәйкестігі: [docs/conformance.md](https://www.google.com/search?q=./docs/conformance.md).**
Қосымша: [CHANGELOG](https://www.google.com/search?q=./CHANGELOG.md) · [CONTRIBUTING](https://www.google.com/search?q=./CONTRIBUTING.md) · [SECURITY](https://www.google.com/search?q=./SECURITY.md) · [RUNBOOK](https://www.google.com/search?q=./RUNBOOK.md).

## 12. Жоба құрылымы

```
app/            main.py (қосымша), routers/, services/, models.py, schemas.py, auth.py, exceptions.py, static/index.html (веб-интерфейс)
migrations/     Alembic: 0001 схема, 0002 қызмет көрсету және жауаптылар (M:N), 0003 қиылысулардан қорғау (PostgreSQL), 0004 проректор, өтініштер, шешімдер журналы
tests/          unit, integration, security, concurrency, e2e, migrations
postman/        коллекция (01-07 қалталары), орталар (environments), data-файл
docs/           талаптар, архитектура (C4, ER, UML), ADR, SQL, процестер, курсқа сәйкестігі

```

## 13. Шектеулер және дамыту

Токенсіз ашық брондау режимі (саналы түрдегі шешім, баптау арқылы өшіріледі), e-mail/Telegram арқылы жеткізу жоқ
(арнаның заглушкасы бар), қайталанатын брондаулар мен rate limiting жоқ. Қараңыз: [docs/explanation/tech-debt.md](https://www.google.com/search?q=./docs/explanation/tech-debt.md).

Лицензия: [MIT](https://www.google.com/search?q=./LICENSE).

```

```
