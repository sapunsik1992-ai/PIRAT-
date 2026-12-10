# Pirat

Учебный проект для дипломной работы «Backend-приложение для автоматизации закупок». В основе — REST API на Django REST Framework и веб-витрина на Next.js. Покупатель может изучать каталог, собирать корзину, оформлять заказ и общаться с продавцом; продавец управляет каталогом и видит свои заказы. Администратор управляет заказами и данными проекта.

Проект подготовлен для локальной проверки и не является инструкцией по публичному production-развёртыванию. Онлайн-оплата не подключена, каталог при первом запуске заполняется демонстрационными товарами.

## Быстрый запуск в Windows

Нужны Python 3.10+, Node.js 20.9+ и npm. Из корня проекта запустите:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_local.ps1
```

Скрипт создаст виртуальное окружение и установит зависимости при необходимости, применит миграции, загрузит демонстрационный каталог и откроет отдельные окна Django и Next.js.

- Витрина: http://localhost:3000
- API: http://127.0.0.1:8000/api/
- Django admin: http://127.0.0.1:8000/admin/

Окно Django выводит письма подтверждения регистрации и заказа. Чтобы создать администратора, в новом окне PowerShell из корня проекта выполните:

```powershell
Set-Location .\backend
.\.venv\Scripts\python.exe manage.py createsuperuser
```

Чтобы проверить кабинет продавца, создайте пользователя с типом `shop` и свяжите его с магазином через Django admin. У такого пользователя в меню появится пункт «Заказы продавца».

## Запуск через Docker Compose

Нужны Docker Desktop и команда `docker compose`. Из корня проекта выполните:

```powershell
docker compose up --build
```

Compose запускает локальные Django и Next.js, применяет миграции и загружает демонстрационный каталог. Администратор создаётся отдельно:

```powershell
docker compose exec backend python manage.py createsuperuser
```

Остановить контейнеры можно сочетанием `Ctrl+C`; для остановки в фоне используйте `docker compose down`. SQLite-файл хранится в Docker volume `backend_data`.

## Проверки

```powershell
Set-Location .\backend
$env:DJANGO_DEBUG = "true"
$env:DJANGO_SECRET_KEY = "local-test-key"
python manage.py test
python manage.py check
```

Frontend:

```powershell
Set-Location .\app
npm ci
npm run lint
npx tsc --noEmit
npm run build
```

## Возможности проекта

- Регистрация с подтверждением email, вход и восстановление пароля.
- Каталог, фильтрация, варианты цифровых товаров и демонстрационный импорт прайса в YAML.
- Корзина покупателя, оформление заказа без онлайн-оплаты и история заказов.
- Отдельный чат покупателя с продавцом по заказу; код подтверждения передаётся по email и проверяется продавцом.
- Кабинет продавца с управлением приёмом заказов и просмотром своих позиций заказа.
- Панель Django admin для управления данными и статусами заказов.

## API

Приватные маршруты требуют заголовок `Authorization: Token <ключ>`.

| Метод | Путь | Назначение |
| --- | --- | --- |
| POST | `/api/auth/register/` | Регистрация покупателя |
| POST | `/api/auth/confirm/` | Подтверждение email и получение токена |
| POST | `/api/auth/login/` | Вход |
| GET | `/api/auth/me/` | Профиль и роль текущего пользователя |
| POST | `/api/auth/password-reset/` | Запрос сброса пароля |
| POST | `/api/auth/password-reset/confirm/` | Установка нового пароля |
| GET | `/api/products/` | Каталог с фильтрами |
| GET | `/api/basket/` | Корзина пользователя |
| POST | `/api/basket/items/` | Добавление позиции в корзину |
| POST | `/api/orders/confirm/` | Создание заказа |
| GET | `/api/orders/` | История заказов покупателя |
| GET/POST | `/api/orders/<order_id>/shops/<shop_id>/messages/` | Чат по заказу |
| POST | `/api/orders/<order_id>/shops/<shop_id>/verify-code/` | Проверка кода подтверждения продавцом или администратором |
| GET | `/api/supplier/orders/` | Заказы продавца; администратор видит заказы всех магазинов |
| POST | `/api/supplier/import/` | Импорт прайса поставщика |
| PATCH | `/api/orders/<id>/state/` | Изменение статуса заказа администратором |

Требования диплома: [python-final-diplom](https://github.com/netology-code/python-final-diplom).
