# Практическая работа №10 — Docker Compose

**Выполнил:** Шатохин Лев

## Результат

Все три сервиса `app1`, `app2` и `nginx` находятся в состоянии `healthy`. Адрес приложения: **https://localhost/**.

При последовательной проверке 20 HTTPS-запросов все ответы имели статус `200`; приложения строго чередовались: `app1 → app2 → app1 → app2`. Каждый backend обработал по 10 запросов. Результат сохранён в [evidence/verification.json](evidence/verification.json).

## Архитектура

```text
Браузер
  │ HTTPS, localhost:443
  ▼
nginx — завершение TLS и round robin
  ├── HTTP → app1:8080 ──┐
  └── HTTP → app2:8080 ──┤
                        └── /storage/index.html, общий read-only mount
```

На компьютер опубликован только HTTPS-порт nginx: `127.0.0.1:443 → 443`. Порты приложений доступны внутри сети Compose. nginx расшифровывает HTTPS и обращается к Flask по внутреннему HTTP.

## Найденные ошибки и исправления

| № | Исходная проблема | Исправление |
|---|---|---|
| 1 | В Compose опубликовано `445:445`, но nginx слушает `443`. | Порт заменён на `127.0.0.1:443:443`, соответствующий `https://localhost`. |
| 2 | `proxy_pass http://app` ссылается на отсутствующий upstream. | Указано действительное имя `http://loadbalancer`. |
| 3 | nginx обращается к `app1:81` и `app2:81`, а Flask использует `8080` и `80`. | Оба приложения и upstream согласованы на порту `8080`. |
| 4 | Dockerfile app2 запускает отсутствующий в его образе `app1.py`. | Команда исправлена на `python3 app2.py`. |
| 5 | Flask ищет шаблон в стандартном каталоге `templates`; HTML смонтирован в `/storage`. | В обоих приложениях задан `template_folder='/storage'`. Read-only mount сохранён. |
| 6 | Приложения обрабатывают только `/hello`, хотя в задании требуется корневой URL. | Добавлен маршрут `/`; `/hello` сохранён как дополнительный маршрут. |
| 7 | app2 не передаёт в шаблон `source_app`. | Передаётся `source_app='app2'`; app1 возвращает `app1`. |
| 8 | HTML начинается с закрывающего `</h1>`. | Исправлен открывающий тег `<h1>`. |
| 9 | Сертификат и ключ не попадают в образ nginx; используются несогласованные относительные пути. | В образ копируются `localhost.crt` и `localhost.key`, в конфигурации заданы абсолютные пути `/etc/nginx/certs/…`. |
| 10 | Исходный сертификат истёк 15.08.2023 и не содержит SAN для localhost. | Создана новая учебная самоподписанная пара с SAN `localhost`, `127.0.0.1`, `::1`, действующая до 26.11.2027. Старые образцы `www.example.com.*` не используются и исключены из build context. |
| 11 | `server_name` содержит `www.example.com`, а проверяется localhost. | Установлен `server_name localhost`. |
| 12 | `least_conn` выбирает сервер по числу активных соединений и не задаёт требуемый порядок. | Используется round robin по умолчанию; `zone loadbalancer 64k` разделяет состояние upstream между nginx workers. |
| 13 | Обычный `depends_on` задаёт порядок запуска, но не подтверждает готовность HTTP-сервера и шаблона. | Добавлены HTTP-healthcheck обоих приложений и `condition: service_healthy` перед запуском nginx. У nginx есть собственный HTTPS-healthcheck. |
| 14 | Запрос иконки браузера мог бы занять следующий ход балансировщика, а кэш — скрыть новый ответ. | `/favicon.ico` возвращает `204` непосредственно из nginx; ответы приложения получают `Cache-Control: no-store`. `/healthz` также обслуживается без обращения к backend. |
| 15 | В приложениях включён `debug=True`, а nginx разрешает TLS 1.0/1.1. | Для учебного запуска отключён debug; оставлены TLS 1.2 и TLS 1.3. |

## Сертификат

Исходная пара из задания заменена для работающего nginx новой парой `nginx/localhost.crt` и `nginx/localhost.key`. Файл `nginx/localhost.cnf` задаёт имя сервера и SAN. Ключ относится только к локальному стенду.

Фактические параметры сертификата:

- CN: `localhost`.
- SAN: `DNS:localhost`, `IP:127.0.0.1`, `IP:::1`.
- Начало действия: `26.11.2026 14:23:43 UTC`.
- Окончание действия: `26.11.2027 14:23:43 UTC`.
- При проверке согласован **TLS 1.3**, имя `localhost` успешно проверено.

Пара создана через OpenSSL:

```powershell
openssl req -x509 -nodes -newkey rsa:2048 -sha256 -days 365 -config nginx/localhost.cnf -keyout nginx/localhost.key -out nginx/localhost.crt
docker compose up -d --build --wait --wait-timeout 90
```

## Сборка и запуск

Все команды выполняются в корне репозитория:

```powershell
Set-Location 'C:\Users\Kotenka\Desktop\cloud hw\docker-lab10'
docker compose config --quiet
docker compose build
docker compose up -d --wait --wait-timeout 90
docker compose ps
docker compose exec -T nginx nginx -t
```

Итоговое состояние:

| Контейнер | Статус | Публикация порта |
|---|---|---|
| `docker-lab10-app1-1` | running, healthy | Нет; `8080/tcp` внутри Docker |
| `docker-lab10-app2-1` | running, healthy | Нет; `8080/tcp` внутри Docker |
| `docker-lab10-nginx-1` | running, healthy | `127.0.0.1:443 → 443/tcp` |

Проверка nginx завершилась сообщениями:

```text
nginx: the configuration file /etc/nginx/nginx.conf syntax is ok
nginx: configuration file /etc/nginx/nginx.conf test is successful
```

## Проверка HTTPS и балансировки

В проект добавлен [scripts/verify.py](scripts/verify.py). Скрипт проверяет контейнеры и HTTPS-ответы:

```powershell
python -u scripts/verify.py
```

Если команда `python` не найдена, можно использовать `py -3.12 -u scripts/verify.py`.

Проверки выполнены, итог `passed: true` в [verification.json](evidence/verification.json):

| Проверка | Фактический результат |
|---|---|
| Синтаксис Compose | Успешно |
| Синтаксис nginx | Успешно |
| Состояние контейнеров | Все три running и healthy |
| Пользователь Flask | `www:www` в обоих контейнерах |
| Общий шаблон | `/storage` подключён read-only в обоих контейнерах |
| Прямые порты Flask на компьютере | Не опубликованы |
| TLS и имя сервера | TLS 1.3, проверка localhost успешна |
| 20 запросов к `/` | Все HTTP 200; app1 — 10, app2 — 10 |
| Порядок ответов | Строгое чередование app1/app2 |
| `/favicon.ico` | HTTP 204, очередь backend не меняется |
| `/healthz` | HTTP 200 и `ok`, очередь backend не меняется |
| Ещё 4 запроса к `/` между favicon и healthcheck | Сохранено чередование app1/app2 |
| Дополнительный маршрут `/hello` | HTTP 200 |

Последовательность основной серии:

```text
app1 app2 app1 app2 app1 app2 app1 app2 app1 app2
app1 app2 app1 app2 app1 app2 app1 app2 app1 app2
```

Скрипт получает фактический публичный сертификат из работающего контейнера и доверяет ему только в рамках своего процесса.

Чередование проверено при последовательных запросах без других клиентов. При одновременном обращении нескольких клиентов ходы общей очереди распределяются между всеми запросами.

## Скриншоты выполнения

### Состояние контейнеров

На снимке Docker Desktop видны запущенные контейнеры `nginx`, `app1` и `app2`, а также опубликованный порт 443 у nginx. Состояние `healthy` дополнительно подтверждено автоматической проверкой в `evidence/verification.json`.

![Контейнеры nginx, app1 и app2 запущены в Docker Desktop](evidence/screenshots/docker.jpg)

**Работающий стенд Docker Compose.**

### Ответ первого приложения

![Страница https://localhost с приветствием от app1](evidence/screenshots/hello_from_app1.jpg)

**Ответ `Hello World from app1!` через HTTPS-прокси.**

### Ответ второго приложения

![Страница https://localhost с приветствием от app2](evidence/screenshots/hello_from_app2.jpg)

**Ответ `Hello World from app2!` по тому же адресу.**

### Автоматическая проверка балансировки

На снимке видны все 20 успешных запросов, чередование приложений и итоговое сообщение `PASS`.

![Проверка verify.py завершилась успешно](evidence/screenshots/verify.jpg)

**Проверка контейнеров, TLS, read-only mount и round robin.**

### Конфигурация nginx и HTTPS-ответ

На снимке показаны успешный `nginx -t`, запрос `curl.exe -k -i https://localhost/`, ответ `HTTP/1.1 200 OK`, заголовок `Cache-Control: no-store` и HTML-приветствие от app2. Ключ `-k` используется только для ручного запроса к самоподписанному сертификату; `verify.py` проверяет сертификат и имя сервера.

![Успешная проверка nginx и реальный HTTPS-ответ HTTP 200](evidence/screenshots/nginx.jpg)

**Проверка конфигурации nginx и ответа приложения.**

### Параметры сертификата

На снимке видны CN `localhost`, актуальный срок действия и SAN для `localhost`, IPv4 и IPv6 loopback.

![Рисунок 6 — Проверка сертификата localhost через OpenSSL](evidence/screenshots/openssl.jpg)

**Имя сервера, срок действия и Subject Alternative Name сертификата.**

## Завершение

Для остановки стенда:

```powershell
docker compose down
```

Скриншоты добавлены в отчёт ссылками на `evidence/screenshots/`. 
