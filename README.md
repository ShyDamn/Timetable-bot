# 📅 Timetable-bot

[![CC BY-NC-ND 4.0][cc-by-nc-nd-shield]][cc-by-nc-nd]

Telegram-бот для получения актуального расписания занятий Воронежского государственного университета (ВГУ). Бот предоставляет студентам удобный доступ к расписанию, уведомлениям о предстоящих парах и поиску свободных аудиторий.

## ✨ Возможности

- 📚 **Расписание на день/неделю** — получение расписания на сегодня, завтра, текущую или следующую неделю
- 🔔 **Уведомления** — автоматические напоминания о предстоящих парах
- 🏫 **Поиск свободных аудиторий** — быстрый поиск свободных аудиторий по дню, времени и типу недели
- 👤 **Персонализация** — настройка уведомлений и выбор группы
- 🔄 **Автоматическое обновление** — расписание обновляется автоматически каждые 10 минут
- 📊 **Админ-панель** — управление ботом для администраторов

## 🛠 Технологии

- **Python 3.10+** — основной язык разработки
- **Aiogram 3.3** — фреймворк для Telegram ботов
- **PostgreSQL** — база данных для хранения пользователей
- **Redis** — хранилище состояний (FSM) и кэширование
- **APScheduler** — планировщик задач для уведомлений
- **Docker** — контейнеризация приложения

## 📋 Требования

- Python 3.10 или выше
- Poetry 1.8.3 или новее
- Docker и Docker Compose
- Telegram Bot Token (получить у [@BotFather](https://t.me/BotFather))

## 🚀 Установка и запуск

### 1. Клонирование репозитория

    ```bash
    git clone https://github.com/k0te1ch/Timetable-bot.git
    cd Timetable-bot
    ```

### 2. Настройка окружения

Создайте файл `.env` в корне проекта на основе примера:

```env
# Telegram Bot
API_TOKEN=your_bot_token_here
PARSE_MODE=HTML

# Database
DATABASE_URL=postgresql+asyncpg://user:password@postgres:5432/dbname
DB_USER=user
DB_PASSWORD=password
DB_TABLE=dbname

# Redis
REDIS_URL=redis://redis:6379/0

# Настройки
ENABLE_APSCHEDULER=true
SKIP_UPDATES=false
LOCAL=false
```

### 3. Запуск через Docker Compose

    ```bash
# Сборка и запуск контейнеров
    docker-compose --env-file .env build
    docker-compose up -d --force-recreate
    ```

### 4. Первый запуск (миграции БД)

```bash
# Выполнение миграций
docker exec -it bot-container python app/bot.py makemigrations -s False
docker exec -it bot-container python app/bot.py migrate -s False
```

Миграции также применяются автоматически при запуске контейнера через `docker-entrypoint.sh`.

### 5. Локальный запуск (без Docker)

```bash
# Установка зависимостей
poetry shell
poetry install

# Настройка переменных окружения
cp .env.example .env
# Отредактируйте .env файл

# Запуск миграций
python app/bot.py makemigrations -s False
python app/bot.py migrate -s False

# Запуск бота
python app/bot.py run
```

## 📖 Использование

### Команды бота

- `/start` — регистрация и начало работы
- `/admin` — админ-панель (только для администраторов)

### Основные функции

1. **Получение расписания:**
   - На сегодня
   - На завтра
   - На текущую неделю
   - На следующую неделю

2. **Поиск свободных аудиторий:**
   - Выбор дня недели
   - Выбор времени
   - Выбор типа недели (числитель/знаменатель)

3. **Настройки:**
   - Включение/выключение уведомлений
   - Обратная связь
   - Удаление аккаунта

## 🏗 Архитектура проекта

```
app/
├── bot.py                 # Инициализация бота и диспетчера
├── cli.py                 # CLI команды (run, migrate, makemigrations)
├── config.py              # Конфигурация и переменные окружения
├── context.py             # Текстовые строки интерфейса
├── database/              # Работа с БД
│   ├── models/           # Модели данных
│   └── services/         # Сервисы для работы с БД
├── handlers/              # Обработчики сообщений и callback'ов
├── keyboards/             # Клавиатуры бота
├── services/              # Сервисы (scheduler, redis, context)
├── utils/                 # Утилиты (парсинг расписания, календарь)
└── filters/              # Фильтры для обработчиков
```

## 🔧 Разработка

### Структура проекта

- **Handlers** — обработчики команд и callback'ов
- **Services** — бизнес-логика и сервисы
- **Database** — модели и сервисы для работы с БД
- **Utils** — вспомогательные утилиты

### Команды разработки

```bash
# Создание миграций
python app/bot.py makemigrations -m "описание изменений"

# Применение миграций
python app/bot.py migrate

# Просмотр миграций
python app/bot.py showmigrations
```

## ❓ Часто задаваемые вопросы

**Q: Бот постоянно перезапускается в Docker, что делать?**  
A: Проверьте настройки в `.env` файле. Удалите volumes и контейнеры, перепроверьте конфигурацию и попробуйте снова.

**Q: Docker не запускается, в чем проблема?**  
A: Убедитесь, что включен режим виртуализации в BIOS, активированы Hyper-V или WSL2 в компонентах Windows.

**Q: Как получить токен бота?**  
A: Используйте [@BotFather](https://t.me/BotFather) в Telegram для создания бота и получения токена.

**Q: Как узнать chat_id для обратной связи?**  
A: Перешлите сообщение из канала/бота в [@getmyid_bot](https://t.me/getmyid_bot) или используйте веб-версию Telegram — ID будет указан в ссылке канала.

**Q: Как запустить make на Windows?**  
A: Скачайте [GnuWin](https://sourceforge.net/projects/gnuwin32), найдите `make.exe` в корневой директории и добавьте путь в переменную окружения PATH.

## 📱 Примеры использования

### Бот для ВГУ

- Telegram: [@TimetableVSU_bot](https://t.me/TimetableVSU_bot)

## 👥 Разработчики

- **k0te1ch**
  - Telegram: [@k0te1ch](https://t.me/k0te1ch)
  - VK: [@k0te1ch](https://vk.com/k0te1ch)

- **ShyDamn**
  - Telegram: [@ShyDamn](https://t.me/ShyDamn)
  - VK: [@ShyDamn](https://vk.com/fandomdan)

## 📄 Лицензия

Этот проект распространяется под лицензией
[Creative Commons Attribution-NonCommercial-NoDerivs 4.0 International License][cc-by-nc-nd].

Подробности в файле LICENSE.

[cc-by-nc-nd]: http://creativecommons.org/licenses/by-nc-nd/4.0/
[cc-by-nc-nd-shield]: https://img.shields.io/badge/License-CC%20BY--NC--ND%204.0-lightgrey.svg
