# Octopet 🐙🐱

Octopet следит за GitHub Actions в фоне. При смене статуса появляется уведомление размером 256 × 66 с названием репозитория, workflow и новым статусом. Окно исчезает через 5,5 секунды, а клик по нему открывает запуск на GitHub. При запуске приложения и добавлении репозитория текущие статусы используются как начальная точка.

В меню значка Octopet выберите **Watched repositories…**. Отключите автоматический выбор, чтобы отметить отдельные репозитории галочками. Доступны поиск и ручное добавление через `owner/repository`. После сохранения пустой ручной список приостанавливает отслеживание. На системах без трея меню открывается кнопкой ☰.

## Вход в GitHub

Используется [OAuth Device Flow](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps#device-flow). Чтобы войти, выберите «Sign in with GitHub…» в меню. Дальше:

1. кот получает у GitHub одноразовый код, копирует его в буфер и открывает `github.com/login/device`;
2. вы вставляете код, и GitHub показывает, какие разрешения запрашивает Octopet;
3. после «Authorize» кот получает токен и сохраняет его в системном хранилище: Windows Credential Manager, macOS Keychain или Secret Service на Linux. Если хранилища нет, токен ляжет в файл `token` рядом с конфигом с правами 600.

Выйти — «Sign out» в меню. Токен из `OCTOPET_TOKEN` / `GITHUB_TOKEN` / `GH_TOKEN`, если такая переменная задана, имеет приоритет (для продвинутых сценариев).

### Один раз: зарегистрировать OAuth App

Device Flow требует client id приложения. Он публичный (это не секрет), поэтому его можно вшить в exe.

1. GitHub → **Settings → Developer settings → OAuth Apps → New OAuth App** (или для организации: настройки организации → Developer settings).
2. Application name: `Octopet`; Homepage URL: любой, например ссылка на этот репозиторий; Authorization callback URL: тоже любой, при Device Flow он не используется.
3. После создания поставьте галку **Enable Device Flow** и сохраните.
4. Скопируйте **Client ID** (вида `Ov23li…`) и сделайте одно из трёх:
   - соберите exe с ним: `.\build_windows.ps1 -ClientId Ov23li…`;
   - пропишите в [octopet/_client_id.py](octopet/_client_id.py);
   - добавьте `"client_id": "Ov23li…"` в `config.json`.

Разрешения задаются полем `scope` в конфиге:

- `"repo"` (по умолчанию) — нужен, чтобы видеть Actions приватных репозиториев. У OAuth App нет отдельного read-only scope для приватных репозиториев, поэтому GitHub покажет полный доступ к ним.
- `""` — без scope, только публичные репозитории.

Если хотите строго «Actions: read-only», создайте вместо OAuth App **GitHub App**: права *Actions: Read* и *Metadata: Read*, включите *Enable Device Flow*, отключите *Expire user authorization tokens*, установите приложение на нужные репозитории. Его Client ID подставляется так же; код входа тот же.

## Windows: один `octopet.exe`

[Скачать octopet.exe](https://github.com/jf3tt/github-workflow-helper/releases/latest/download/octopet.exe) — единственный файл, около 40 МБ: Python, Qt и keyring уже внутри, ничего устанавливать не нужно. Чтобы кот стартовал вместе с Windows, положите ярлык на exe в `shell:startup` (Win+R → `shell:startup`).

Собрать заново (PowerShell, из корня репозитория; нужен Python 3.9–3.14 через `py`):

```powershell
.\build_windows.ps1 -ClientId Ov23liXXXXXXXXXXXXXX
```

Скрипт создаёт `.venv-win`, ставит PySide6-Essentials, keyring и PyInstaller, выкидывает неиспользуемые модули Qt и вшивает client id и иконку `assets\octopet.ico` (её генерирует [tools/make_icon.py](tools/make_icon.py) из пиксельного спрайта).

## Релизы и автообновление Windows

Тег `vX.Y.Z` запускает сборку. GitHub Actions проверяет соответствие тега версии в `octopet/__init__.py` и публикует `octopet.exe` в GitHub Releases. Для первого релиза предназначен тег `v0.2.0`. Репозиторий релизов передаётся сборке через `GITHUB_REPOSITORY`. При локальной сборке его можно указать через `-ReleaseRepo owner/repository`.

Для автообновления нужен публично доступный релиз. Приложение проверяет новые стабильные версии после запуска и каждые шесть часов, сверяет скачанный файл с размером и SHA-256 из GitHub и перезапускается после замены exe. Прежний файл остаётся в папке `.octopet-update-*` рядом с программой. Для замены нужно право записи в папку с exe. Автообновление можно отключить в меню **Automatic updates**, а **Check for updates…** запускает проверку вручную. Журнал находится рядом с `config.json` в файле `updates.log`.

## Запуск из исходников (любая ОС)

```bash
python -m venv .venv
```

```bash
.venv/bin/pip install .
```

```bash
.venv/bin/octopet
```

## Управление

- **Значок в трее** открывает меню выбора репозиториев, входа, обновления и отключения уведомлений.
- **Клик по уведомлению** открывает соответствующий запуск на GitHub.

## Конфиг

`config.json` лежит в:

- Windows: `%APPDATA%\octopet\`
- macOS: `~/Library/Application Support/octopet/`
- Linux: `~/.config/octopet/`

```json
{
  "repos": ["owner/repo", "owner/another"],
  "auto_repos": 5,
  "client_id": "",
  "scope": "repo",
  "poll_seconds": 20,
  "watch_recent": false,
  "notify": true
}
```

При `watch_recent: true` приложение автоматически следит за `auto_repos` репозиториями с самыми свежими пушами. При `false` используется только список `repos`. С авторизацией опрос идёт каждые `poll_seconds` секунд. Запросы идут с ETag, так что неизменившиеся ответы почти не расходуют лимит.

## CI

Workflow [.github/workflows/build.yml](.github/workflows/build.yml) по тегу `v*` (или вручную) собирает одиночный бинарник под Windows, Linux и macOS. Для Windows client id берётся из переменной репозитория `OCTOPET_CLIENT_ID` (Settings → Secrets and variables → Actions → Variables).

## Особенности платформ

- **Linux / Wayland**: Wayland не даёт приложениям держаться поверх окон и задавать свою позицию. Если уведомление не остаётся сверху или появляется не у края экрана, запустите через XWayland: `QT_QPA_PLATFORM=xcb octopet`. Для значка в трее на GNOME нужно расширение AppIndicator.
- **macOS**: кот виден, даже когда приложение не в фокусе.

## Структура

- `octopet/pet.py` — компактные уведомления, меню трея, выбор репозиториев и окно входа.
- `octopet/auth.py` — Device Flow и хранение токена.
- `octopet/art.py` — загрузка и кеш артов Octodex.
- `octopet/github.py` — опрос REST API Actions (stdlib).
- `octopet/sprites.py` — пиксельный кот (запасной вариант и иконка).
- `octopet/config.py` — конфиг.

Неофициальный проект, не связан с GitHub. Octocat и арты Octodex © GitHub, Inc.
