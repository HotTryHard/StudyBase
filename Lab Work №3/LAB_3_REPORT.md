# Лабораторная работа №3

**ФИО:** Бородулин Михаил Андреевич  
**Группа:** РИС-23-4  
**Вариант:** Разработка веб-приложения для сбора и интеллектуального анализа учебной информации из различных образовательных источников с целью формирования ответов на запросы пользователя.  
**Ссылки на предыдущие работы:** ЛР №1 (https://github.com/HotTryHard/StudyBase/tree/submit-labs/Lab%20Work%20%E2%84%961/docs), ЛР №2 (https://github.com/HotTryHard/StudyBase/tree/submit-labs/Lab%20Work%20%E2%84%962/docs).  
**Выбранный вариант использования:** UC-04 [FR-04] Добавить материал по URL.

**Тема:** Использование принципов проектирования на уровне методов и классов.

**Цель:** Получить опыт проектирования и реализации модулей с использованием принципов KISS, YAGNI, DRY, SOLID и др.

## Краткое описание выбранного варианта использования

Для сквозной реализации выбран сценарий UC-04 [FR-04] Добавить материал по URL в контейнере catalog (Python 3.12 / FastAPI / SQLAlchemy 2). Этот сценарий наиболее насыщен предметной логикой каталога: проверка внутреннего межсервисного токена (X-Internal-Token), проверка владения коллекцией, валидация и нормализация URL, расширяемая классификация типа источника, дедупликация среди активных материалов коллекции и атомарная запись материала вместе с событием material.submitted в таблицу outbox (Transactional Outbox). В сквозном срезе участвуют четыре компонента catalog: HTTP Controllers, Catalog Use Cases, Material / Collection и Pg Repositories / Unit of Work.

## 1. Диаграммы модели C4 (контейнеры и компоненты)

### 1.1. Диаграмма контейнеров (C4-L2)

Взята контейнерная диаграмма из ЛР №2 (интерактивный ракурс); выделены детализируемый контейнер **catalog** и его база данных **PostgreSQL (catalog_db)**. Исходник: [lab3_c4_containers.puml](lab3_c4_containers.puml).

![C4-L2 с выделением контейнера catalog](lab3_c4_containers.png)

### 1.2. Диаграмма компонентов catalog (C4-L3)

Взята компонентная диаграмма catalog из ЛР №2; выделены четыре компонента, образующие синхронный сквозной срез UC-04 [FR-04]. Асинхронная отправка из outbox в RabbitMQ (Outbox Relay → Event Publisher) оставлена за границей реализуемого среза. Исходник: [lab3_c4_components_catalog.puml](lab3_c4_components_catalog.puml).

![C4-L3 с выделением компонентов UC-04](lab3_c4_components_catalog.png)

| № | Компонент C4-L3 | Роль | Функциональное требование | Файлы с кодом |
| --- | --- | --- | --- | --- |
| [1] | HTTP Controllers | Программный интерфейс (API) | FR-04 | src/sb_catalog/entrypoints/http/router.py, schemas.py, error_handlers.py |
| [2] | Catalog Use Cases | Служба (Application Service) | FR-04 | src/sb_catalog/application/use_cases/submit_material.py, application/ports.py, application/dto.py |
| [3] | Material / Collection | Предметная область (Domain) | FR-04 | src/sb_catalog/domain/models.py, url_normalizer.py, source_classifier.py, errors.py |
| [4] | Pg Repositories / Unit of Work | Хранилище (Infrastructure) | FR-04 | src/sb_catalog/infrastructure/db/repositories.py, models.py, session.py, infrastructure/clock.py |

Сборка зависимостей (composition root) и точка входа приложения вынесены в src/sb_catalog/bootstrap.py и src/sb_catalog/main.py.

## 2. Диаграмма последовательности

Диаграмма показывает полный синхронный жизненный цикл запроса UC-04 [FR-04] от доверенного шлюза gateway до PostgreSQL (catalog_db) и обратно через действительные компоненты C4-L3 с указанием методов, параметров и четырёх альтернативных ветвей (401, 404, 422, 409). Исходник: [lab3_sequence_uc04.puml](lab3_sequence_uc04.puml).

![Диаграмма последовательности UC-04](lab3_sequence_uc04.png)

**Пояснения к сценарию:**

1. gateway передаёт POST /api/v1/collections/{collection_id}/materials с заголовками X-User-Id и X-Internal-Token в HTTP Controllers. При отсутствии или несовпадении X-Internal-Token (сравнение через hmac.compare_digest) запрос немедленно отклоняется с кодом 401 INTERNAL_AUTH_FAILED - клиент не может подставить чужой X-User-Id в обход шлюза (NFR-04).
2. HTTP Controllers валидирует DTO и вызывает SubmitMaterialByUrl.execute(cmd). Служба проверяет владение коллекцией в PostgreSQL; чужая и несуществующая коллекция возвращают одинаковый ответ 404 COLLECTION_NOT_FOUND.
3. В предметной области UrlNormalizer.normalize(url) проверяет схему (http/https) и длину (≤ 2048 символов; при нарушении - 422 INVALID_URL), очищает tracking-параметры и вычисляет dedup_key, а SourceClassifier.classify(canonical_url) определяет source_type.
4. Проверка find_by_dedup_key ищет совпадение среди активных (deleted_at IS NULL) материалов коллекции; при наличии дубликата возвращается 409 DUPLICATE_MATERIAL с полем existing_id.
5. В основном потоке создаются агрегат Material (статус queued) и событие OutboxEvent (material.submitted), которые записываются атомарно в одной транзакции UnitOfWork, после чего клиенту возвращается 202 Accepted. При ошибке записи outbox транзакция откатывается целиком (NFR-03).

## 3. Модель базы данных (catalog_db, ERD)

База данных catalog_db контейнера catalog содержит пять связанных сущностей: коллекции, материалы, историю прохождения шагов конвейера, таблицу транзакционного outbox и таблицу inbox для идемпотентности входящих событий. Исходник: [lab3_erd_catalog_db.puml](lab3_erd_catalog_db.puml).

![ERD модели catalog_db](lab3_erd_catalog_db.png)

**Пояснения к модели и кратностям:**

- collections (1) - materials (0..*): новая коллекция может не содержать материалов, а каждый материал принадлежит ровно одной коллекции. На паре (collection_id, dedup_key) действует частичный уникальный индекс WHERE deleted_at IS NULL, поэтому дубликаты среди активных материалов запрещены (FR-04), но после soft-delete (FR-08) тот же URL можно добавить повторно.
- materials (1) - material_stage_runs (0..*): фиксируется история каждого шага и прогона (run_id, stage), что обеспечивает отображение статуса (FR-06) и повтор с упавшего шага (FR-07).
- materials (1) - outbox (1..*): каждый созданный материал в той же транзакции порождает как минимум одно событие (material.submitted), а при повторе или удалении - дополнительные события (NFR-03).
- materials (0..1) - inbox (0..*): хранит обработанные пары (consumer, event_id) для идемпотентности проекции статуса; опциональная ссылка material_id (0..1) связывает запись с материалом, не блокируя системные события без привязки к материалу.

## 4. Реализация кода и применение основных принципов разработки

Сквозной срез UC-04 [FR-04] реализован в src/sb_catalog/ (локальный запуск и тесты работают на SQLite через aiosqlite, а при передаче DATABASE_URL=postgresql+asyncpg://... подключается PostgreSQL).

### Сводная таблица принципов

| Принцип | Где применён | Фрагмент / суть | Пояснение |
| --- | --- | --- | --- |
| **KISS** | src/sb_catalog/infrastructure/clock.py (стр. 5–12), bootstrap.py | Минималистичные SystemClock, Uuid7Generator и ручной bootstrap.py без DI-фреймворков | Прозрачный код без избыточных абстракций, лёгкая отладка и тестирование |
| **YAGNI** | src/sb_catalog/domain/models.py (стр. 21–29) | Collection содержит только owner_id без таблиц совместного доступа и биллинга; catalog не делает сетевых HEAD-запросов | Не раздувает схему и логику функциями, выходящими за границы первой версии |
| **DRY** | src/sb_catalog/entrypoints/http/error_handlers.py (стр. 8–17) | Централизованный register_error_handlers для всех CatalogError и RequestValidationError | Исключает дублирование try/except в роутерах и гарантирует единый JSON-формат ошибок |
| **SRP** | src/sb_catalog/entrypoints/http/router.py (стр. 15–24) | Роутер только проверяет вход/заголовки и передаёт SubmitMaterialCommand в сценарий | Изменение HTTP-слоя, бизнес-правил или SQL изолировано в соответствующих модулях |
| **OCP** | src/sb_catalog/domain/source_classifier.py (стр. 37–50) | SourceClassifier обходит реестр правил SourceRule без ветвлений if/elif по типам | Новые правила распознавания URL добавляются новым классом правила без правки classify |
| **LSP** | tests/test_material_store_contract.py (стр. 48–55), repositories.py, tests/fakes.py | Общие контрактные тесты прогоняются на InMemoryMaterialStore и SqlAlchemyMaterialStore | Подтверждает взаимозаменяемость реализаций порта MaterialStore и идентичность постусловий |
| **ISP** | src/sb_catalog/application/ports.py (стр. 7–17) | Раздельные узкие Protocol-интерфейсы: CollectionOwnershipReader, MaterialStore, OutboxWriter | Сценарий зависит только от нужных методов и изолирован от S3, Redis и администрирования |
| **DIP** | src/sb_catalog/application/use_cases/submit_material.py (стр. 10–21) | SubmitMaterialByUrl получает UnitOfWork, Clock, IdGenerator через абстракции | Слои domain и application не импортируют fastapi и sqlalchemy и тестируются изолированно |

### 4.1. KISS - «делай проще»

**Где:** src/sb_catalog/infrastructure/clock.py (строки 5–12).

```python
class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class Uuid7Generator:
    def new_id(self) -> str:
        return str(uuid7())
```


Пояснение: часы и генератор идентификаторов (как и ручная сборка в bootstrap.py) решают ровно по одной простой задаче без дополнительного DI-фреймворка и сложной иерархии классов.

### 4.2. YAGNI - «не понадобится - не делай»
**Где:** src/sb_catalog/domain/models.py (строки 21–29).
```Python
@dataclass
class Collection:
    id: str
    owner_id: str
    title: str
    description: str
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None
```

Пояснение: модель хранит только одного владельца (owner_id). Совместный доступ (collection_members), биллинг и сетевые HEAD-запросы в catalog сознательно не реализованы, так как не требуются первой версии (ЛР №1).

### 4.3. DRY - «не повторяйся»
Где: src/sb_catalog/entrypoints/http/error_handlers.py (строки 8–17).
```Python
def register_error_handlers(app: FastAPI):
    @app.exception_handler(CatalogError)
    async def catalog_error(request: Request, exc: CatalogError):
        return JSONResponse(status_code=exc.status_code, content=ErrorResponse(error=ErrorDetail(
            code=exc.code, message=exc.message, details=exc.details)).model_dump())

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return JSONResponse(status_code=422, content=ErrorResponse(error=ErrorDetail(
            code="VALIDATION_ERROR", message="Invalid request", details={})).model_dump())
```

Пояснение: преобразование предметных исключений и ошибок валидации в единый JSON-формат централизовано в одном месте; эндпоинтам не нужно повторять одинаковые блоки try/except.

### 4.4. SRP - принцип единственной ответственности
Где: src/sb_catalog/entrypoints/http/router.py (строки 15–24).
```Python
router = APIRouter(dependencies=[Depends(require_internal_token)])


@router.post("/api/v1/collections/{collection_id}/materials", status_code=202, response_model=MaterialResponse,
             responses={code: {"model": ErrorResponse} for code in (401, 404, 409, 422)})
async def submit_material(collection_id: UUID, body: SubmitMaterialRequest, request: Request,
                          x_user_id: Annotated[UUID, Header()]):
    return await request.app.state.submit_material.execute(SubmitMaterialCommand(
        collection_id=str(collection_id), user_id=str(x_user_id), url=body.url,
        title_hint=body.title_hint, language=body.language))
```
Пояснение: HTTP-роутер отвечает исключительно за транспортный слой (авторизация внутреннего токена, парсинг DTO и передача команды). Нормализация URL, бизнес-правила и SQL-запросы вынесены в отдельные слои.

### 4.5. OCP - принцип открытости/закрытости
Где: src/sb_catalog/domain/source_classifier.py (строки 37–50).
```Python
class SourceClassifier:
    def __init__(self, rules: Sequence[SourceRule]):
        self.rules = tuple(rules)

    @classmethod
    def default(cls) -> "SourceClassifier":
        return cls([YouTubeRule(), ExtensionRule(), FallbackAutoRule()])

    def classify(self, canonical_url: str) -> SourceType:
        for rule in self.rules:
            result = rule.match(canonical_url)
            if result is not None:
                return result
        raise ValueError("No source rule matched; configure a fallback")
```

Пояснение: новое правило распознавания URL (например, для отдельной площадки) добавляется новым классом SourceRule перед FallbackAutoRule без изменения алгоритма classify (добавление нового значения перечисления SourceType при этом остаётся отдельным изменением контракта).

### 4.6. LSP - принцип подстановки Барбары Лисков
Где: tests/test_material_store_contract.py (строки 48–55).
```Python
async def test_duplicate_keeps_transaction_usable(store):
    row = material()
    await store.save_material(row)
    with pytest.raises(DuplicateMaterialError) as error:
        await store.save_material(material())
    assert error.value.details == {"existing_id": row.id}
    assert await store.find_by_dedup_key(COLLECTION, "key") == row.id
    await store.save_material(material(dedup_key="other"))
```

Пояснение: фикстура store параметризована реализациями InMemoryMaterialStore и SqlAlchemyMaterialStore. Одинаковый набор контрактных тестов подтверждает, что обе реализации соблюдают общие постусловия (DuplicateMaterialError с existing_id, сохранность исходной записи и работоспособность последующих операций). SQL-специфичная проверка ограничений БД вынесена в отдельный tests/test_sqlalchemy_constraints.py.

### 4.7. ISP - принцип разделения интерфейсов
Где: src/sb_catalog/application/ports.py (строки 7–17).
```Python
class CollectionOwnershipReader(Protocol):
    async def get_for_owner(self, collection_id: str, user_id: str) -> Collection | None: ...


class MaterialStore(Protocol):
    async def find_by_dedup_key(self, collection_id: str, dedup_key: str) -> str | None: ...
    async def save_material(self, material: Material) -> None: ...


class OutboxWriter(Protocol):
    async def add_event(self, event: OutboxEvent) -> None: ...
```
Пояснение: чтение коллекции, сохранение материала и запись в outbox разнесены по узким Protocol-интерфейсам. Сценарий SubmitMaterialByUrl не зависит от методов S3, Redis, удаления или администрирования.

### 4.8. DIP - принцип инверсии зависимостей
Где: src/sb_catalog/application/use_cases/submit_material.py (строки 10–21).
```Python
class SubmitMaterialByUrl:
    def __init__(self, uow_factory: Callable[[], UnitOfWork], normalizer: UrlNormalizer,
                 classifier: SourceClassifier, clock: Clock, ids: IdGenerator):
        self._uow_factory, self._normalizer, self._classifier = uow_factory, normalizer, classifier
        self._clock, self._ids = clock, ids

    async def execute(self, cmd: SubmitMaterialCommand) -> MaterialResult:
        async with self._uow_factory() as uow:
            if await uow.collections.get_for_owner(cmd.collection_id, cmd.user_id) is None:
                raise CollectionNotFoundError(cmd.collection_id)
            normalized = self._normalizer.normalize(cmd.url)
            source_type = self._classifier.classify(normalized.canonical_url)
```
Пояснение: прикладной сценарий зависит от абстракций UnitOfWork, Clock и IdGenerator, а не от SQLAlchemy и системного времени; конкретные инфраструктурные реализации внедряются только в bootstrap.py.

### Проверка сборки и тестов
Запуск автоматических тестов (проверены успешное добавление 202, проверка X-Internal-Token 401, изоляция владения 404, валидация URL 422, дедупликация 409, повторное добавление после soft-delete, атомарный откат при ошибке записи outbox, правила OCP и контракт LSP):

## 5. Дополнительные принципы разработки
### 5.1. BDUF - масштабное проектирование прежде всего

Что это: стремление детально спроектировать всю систему, алгоритмы и параметры до начала написания кода.
Применимость в проекте: в StudyBase критичны параметры ML/LLM-контура (выбор моделей, порог not_found_threshold, промпты проверяющего, качество реранкинга), которые невозможно достоверно подобрать «на бумаге» без замеров на эталонном наборе из 60 вопросов (FR-15, NFR-05). Заранее детально проектировать функции этапа развития (OCR FR-17, поиск противоречий FR-18) также избыточно - требования к ним уточнятся после базового запуска.
Заключение: отклоняем в строгом виде; фиксируем только границы сервисов, контракты событий и ключевую схему БД, а параметры поиска и промпты калибруем итеративно по результатам sb-eval.

### 5.2. SoC - разделение ответственности

Что это: разбиение системы на части с непересекающимися зонами ответственности на уровне архитектуры и кода.
Применимость в проекте: на уровне контейнеров интерактивный контур (gateway, catalog, qa) отделён от фонового конвейера (fetcher, parser, transcriber, chunker, indexer), а CPU-разбор PDF отделён от GPU-расшифровки видео - это напрямую обеспечивает NFR-02. На уровне кода catalog ответственность разнесена по слоям entrypoints, application, domain, infrastructure: контроллер не содержит бизнес-логики, а предметная область не зависит от FastAPI и SQLAlchemy.
Заключение: применяем как базовый принцип и на уровне сервисов, и внутри модулей.

### 5.3. MVP - минимально жизнеспособный продукт

Что это: выпуск первой версии с минимальным набором функций, который решает главную задачу пользователя и позволяет проверить ключевые метрики.
Применимость в проекте: основная ценность StudyBase - поиск по учебным материалам разных форматов с проверяемыми цитатами и защитой от выдумок. Поэтому в первую версию включены только FR-01–FR-16 (Must/Should), а OCR сканов (FR-17, Could), поиск противоречий (FR-18, Won't), совместные коллекции и мобильный клиент вынесены за границы MVP.
Заключение: применяем для чёткого ограничения объёма первой версии и быстрого выхода на измеримый базовый прогон NFR-05.

### 5.4. PoC - доказательство концепции

Что это: быстрая экспериментальная проверка технической реализуемости наиболее рискованных частей системы до полномасштабной разработки.
Применимость в проекте: для типового CRUD (identity, базовый catalog) PoC не требуется - технологии стандартные и предсказуемые. Но в StudyBase есть две зоны высокого технического риска: (1) удержание faithfulness ≥ 0,95 (NFR-05) в бюджете p95 ≤ 20 с (NFR-01) связкой Qdrant + TEI + VerifierAgent; (2) реальная скорость faster-whisper и изоляция нагрузки на целевом GPU-сервере (NFR-02). Короткий PoC по этим точкам снимает главный риск до разработки остальной инфраструктуры.
Заключение: применяем точечно для проверки ML/LLM-контура и производительности на целевом железе, не тратя время на PoC для стандартного CRUD.