# Инструкции для Claude — «Веллобанда» (bike-computer-navigator)

## Обязательное правило: резервная копия на Google Диске

Каждый раз, когда в `main` выходит новая версия (поднят `APP_BUILD` в `dima/index.html` и `dima/version.json`, сборка
слита и опубликована на GitHub Pages), **в той же сессии замени резервную копию на Google Диске** этой версией:

- Папка: «Velocomp — резервная копия кода», id `1gmf9hOg7IWTqLjuX8MYPYFTrbwAlZU66`
  (https://drive.google.com/drive/folders/1gmf9hOg7IWTqLjuX8MYPYFTrbwAlZU66).
- Загрузить три файла новой версии N (из `main` после слияния):
  - `bike-computer-navigator-vN.zip` — `git archive --format=zip --prefix=bike-computer-navigator-main/ main`
  - `velocomp-vN-site.zip` — `git archive --format=zip main:dima`
  - `velocomp-vN.patch` — `git format-patch -1 main --stdout` (коммит выпуска)
- Обновить `КАК ВОССТАНОВИТЬ Velocomp.txt` (номер сборки и имена файлов).
- **Заменить, а не добавить:** файлы прошлой версии и старую инструкцию отправить в корзину. Файлы, которые загружал сам
  пользователь, подключение удалить не может — попросить пользователя удалить их и проверить папку после этого.
- Проверить, что размеры загруженных файлов на Диске совпадают с локальными.

## Выпуск версии

- Работа идёт в ветке `claude/vN`, выпуск — запрос на слияние в `main` (squash), только после явного «да» пользователя.
- Перед выпуском — тесты из `tests/` (Playwright; браузер в `/opt/pw-browsers`), новые проверки — в отдельный файл теста.
- После слияния — дождаться публикации GitHub Pages и проверить `version.json` на сайте.

## Общение

- С пользователем — по-русски, обращаться в мужском роде.
