# Сервис управления рассылками (Django)

## Запуск
```bash
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                 # замените SECRET_KEY
docker compose up -d                                 # PostgreSQL и Redis
python manage.py migrate
python manage.py create_managers_group
python manage.py createsuperuser
python manage.py runserver
```
Без Docker: в `.env` поставьте `DB_ENGINE=sqlite` и `CACHE_ENABLED=False`.

Письма по умолчанию выводятся в консоль, включая ссылки подтверждения и сброса пароля.

## Команды
- `python manage.py send_mailing <id>` — отправить рассылку
- `python manage.py create_managers_group --email user@example.com` — назначить менеджера
- `python manage.py test` — тесты

## Роли
- Пользователь: CRUD своих клиентов, сообщений и рассылок, своя статистика.
- Менеджер: просмотр всех данных и пользователей, блокировка, отключение рассылок.

## Принятые решения
- Email получателя уникален во всей системе (так в ТЗ), поэтому два пользователя не могут добавить один адрес.
- `is_active` у рассылки добавлен для отключения менеджером: статус зависит только от дат.
- «Отправлено сообщений» — число успешных попыток.
- Отключённая рассылка не считается активной.
- Серверный кеш (Redis): счётчики главной, статистика и списки клиентов, сообщений и рассылок; сбрасывается при изменениях.
- Клиентский кеш: `Cache-Control: private, max-age=60` на главной и в статистике. Списки и формы браузер не кеширует, чтобы после добавления или удаления не показывать старые данные.
- Отправка синхронная: для больших списков нужна очередь (например, Celery).
