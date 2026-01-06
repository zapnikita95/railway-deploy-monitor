# 🚀 Инструкция по деплою на Railway

## Шаг 1: Создание GitHub репозитория

### Вариант A: Через GitHub CLI

```bash
cd /Users/nikitazaporohzets/Desktop/scripts/railway_monitor

# Инициализируйте git
git init
git add .
git commit -m "Initial commit: Railway Deploy Monitor"

# Создайте репозиторий на GitHub
gh repo create railway-deploy-monitor --public --source=. --remote=origin

# Отправьте код
git push -u origin main
```

### Вариант B: Вручную

1. Перейдите на https://github.com/new
2. Название репозитория: `railway-deploy-monitor`
3. Создайте репозиторий
4. Выполните:

```bash
cd /Users/nikitazaporohzets/Desktop/scripts/railway_monitor

git init
git add .
git commit -m "Initial commit: Railway Deploy Monitor"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/railway-deploy-monitor.git
git push -u origin main
```

## Шаг 2: Деплой на Railway

### 1. Создайте новый проект

1. Перейдите на https://railway.app/new
2. Нажмите "New Project"
3. Выберите "Deploy from GitHub repo"
4. Выберите репозиторий `railway-deploy-monitor`

### 2. Настройте переменные окружения

В настройках проекта Railway:

1. Перейдите в "Variables"
2. Добавьте следующие переменные:

**Обязательные:**
```
RAILWAY_TOKEN=d4dbc177-9baf-4d9b-94ee-b621df5289b5
RAILWAY_PROJECT_ID=bd2ce9f3-3fb4-4b98-98fe-8904d6e89e95
```

**Для Telegram уведомлений:**
```
TELEGRAM_BOT_TOKEN=8554485843:AAGjUENvZYopvdbfyYG_B-wkrKq5WOjXoyI
TELEGRAM_CHAT_ID=301810276
```

**Опциональные (настройки):**
```
RAILWAY_CHECK_INTERVAL=60
RAILWAY_LOG_CONTEXT_BEFORE=30
RAILWAY_LOG_CONTEXT_AFTER=50
```

### 3. Настройте процесс

1. Перейдите в "Settings" → "Services"
2. Найдите ваш сервис
3. В разделе "Start Command" выберите "Use Procfile"
4. Убедитесь, что выбран процесс `worker`

### 4. Запустите деплой

Railway автоматически определит, что это Python проект и установит зависимости из `requirements.txt`.

Процесс `worker` будет запущен и будет работать 24/7, проверяя деплои каждые 60 секунд.

## Шаг 3: Проверка работы

1. Перейдите в "Deployments" в Railway dashboard
2. Убедитесь, что деплой успешен
3. Перейдите в "Logs" - вы должны видеть:
   ```
   🔍 Railway Deploy Monitor
   ✅ Подключение к Railway API успешно
   🔄 Запущен непрерывный мониторинг
   ```

4. При падении деплоя вы получите уведомление в Telegram!

## 🔧 Обновление

При обновлении кода:

```bash
cd /Users/nikitazaporohzets/Desktop/scripts/railway_monitor
git add .
git commit -m "Update: описание изменений"
git push
```

Railway автоматически задеплоит новую версию.

## 📊 Мониторинг

- **Логи**: Railway dashboard → Ваш сервис → Logs
- **Статус**: Railway dashboard → Ваш сервис → Metrics
- **Уведомления**: Telegram (если настроено)

## ⚠️ Важно

- Скрипт работает как **worker процесс** (не веб-сервер)
- Он будет работать постоянно, пока не остановите
- Railway может перезапускать процесс при обновлениях
- Состояние сохраняется в `/tmp/` (может сбрасываться при перезапуске)

## 💰 Стоимость

Worker процессы на Railway обычно бесплатны в рамках free tier, но проверьте актуальные тарифы на https://railway.app/pricing

