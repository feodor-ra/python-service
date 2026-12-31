# Инструкции сервиса `orders`

Это эталонная реализация стандарта `python-service`: HTTP API на FastAPI, consumer на FastStream и Alembic-миграции в одном устанавливаемом пакете. Назначение — быть живой сверкой правил скилла, а не
 production-шаблоном: переноси решения по одному, а не каталог целиком.

- Роли процессов: `orders serve` (HTTP), `orders consume` (сообщения + health), `orders migrate`
  (разовая команда). Отдельного outbox-раннера здесь нет: `OutboxRow` пишется в одной транзакции с
  заказом, но публикация не реализована — правила публикации читай в скилле.
- Обязательные интеграции: `serve` — БД; `consume` — БД и NATS. Transport — Core NATS без durable
  redelivery; контракт `ack`/`reject` проверяется шпионами, а не реальным брокером.
- При любой разработке в этом каталоге применяй skill `python-service` (`skills/python-service/SKILL.md`
  на уровень выше). Изменение правила скилла, затрагивающее эталон, сопровождай правкой здесь и
  прогоном `just lint test build`. Хуки проверяй из `demo/` командой
  `uv run --locked pre-commit run --config pre-commit-config.yaml --all-files`.
- Тесты лежат рядом с кодом как `<module>.test.py`, собираются `pytest-dotted`; общие
  фикстуры — в корневом `conftest.py`. Внешние сервисы не нужны.
