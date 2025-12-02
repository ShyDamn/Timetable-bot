#!/bin/bash
set -e

echo "Ожидание готовности базы данных..."
# Ждём немного, чтобы PostgreSQL точно был готов (healthcheck уже проверил)
sleep 3

# Создаём директорию для миграций, если её нет
mkdir -p /app/migrations/versions

echo "Применение миграций базы данных..."
python app/bot.py migrate || echo "Предупреждение: миграции не применены или уже применены"

echo "Запуск бота..."
exec "$@"

