# ЛР 3. Учёт оборудования

Запуск из этой папки при открытом Docker Desktop.

```sh
docker compose up --build -d
docker compose ps
```

`--build` собирает образы шлюза и каталога по их Dockerfile. `up` создаёт и запускает контейнеры, сеть и том. В сети Compose шлюз обращается к `catalog:8000`, каталог обращается к `db:5432`. Compose разрешает эти имена сервисов внутри сети. Для запросов с Mac используется `localhost:8000`.

- [Документация API](http://localhost:8000/docs) позволяет отправлять запросы из браузера.
- [Каталог оборудования](http://localhost:8000/api/items) возвращает список из PostgreSQL. Параметр `min_quantity` задаёт нижнюю границу, включая её. `PATCH /api/items/{id}` принимает JSON с полем `quantity`.
- [Проверка шлюза](http://localhost:8000/healthz) возвращает состояние процесса `gateway`. [Проверка всей цепочки](http://localhost:8000/api/status) запрашивает `/healthz` каталога, где выполняется `SELECT 1` в PostgreSQL.

При остановке каталога запрос списка возвращает `503`. После запуска каталога состояние цепочки снова можно проверить по `/api/status`.

```sh
docker compose stop catalog
curl -i http://localhost:8000/api/items
docker compose logs --tail=30 gateway
docker compose start catalog
```

Для демонстрации сохранности сравните список до и после пересоздания контейнеров.

```sh
docker compose down
docker compose up -d --wait
curl -fsS http://localhost:8000/api/items
```

Том `pgdata` сохраняется при `down`. Флаг `-v` у `down` удаляет том с данными. [Справка Docker Compose](https://docs.docker.com/reference/cli/docker/compose/down/)

## Команды первого упражнения

- `docker image ls` выводит локальные образы. `docker ps` показывает работающие контейнеры, `docker ps -a` также показывает остановленные.
- `docker run --name demo-nginx -d -p 127.0.0.1:8080:80 nginx:alpine` создаёт и запускает контейнер nginx в фоне. Порт `8080` на Mac ведёт на порт `80` контейнера.
- `docker logs demo-nginx` показывает журнал. `docker stop demo-nginx` останавливает контейнер. `docker rm demo-nginx` удаляет остановленный контейнер.
